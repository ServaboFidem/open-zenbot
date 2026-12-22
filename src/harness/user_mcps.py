"""User-added remote MCP servers: stored beside the vault in `vault-settings/user_mcps.json`.

Only remote HTTP(S) servers are permitted here (never local stdio commands). Non-secret
metadata (url, transport, auth mode, description) lives in `user_mcps.json`; bearer tokens
live in the owner-only `vault-settings/mcp_keys.json` under the server's name and key
`AUTH_TOKEN`, never in `user_mcps.json` and never returned to the GUI.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from src.memory.exclusion import exclusion
from src.providers.http_failures import HTTP_FAILURES
from src.vault_settings import settings_dir

from .mcp_client import DEFAULT_TIMEOUT, ServerConfig

FILE = "user_mcps.json"
TOKEN_VAR = "AUTH_TOKEN"
TRANSPORTS = ("streamable_http", "sse")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
PROBE_TIMEOUT = 10.0
MAX_PROBE_BYTES = 65_536

_INIT_PAYLOAD: dict[str, Any] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "open-zenbot", "version": "0.6.0"},
    },
}


class RemoteMcpError(ValueError):
    """Invalid remote MCP server configuration."""


def validate_name(name: str, *, reserved: set[str] | None = None) -> str:
    clean = (name or "").strip().lower()
    if not clean or not NAME_RE.fullmatch(clean):
        raise RemoteMcpError(
            "Server name must be 1-64 lowercase letters, digits, hyphens, or underscores, starting with a letter or digit."
        )
    if reserved and clean in reserved:
        raise RemoteMcpError(f"Server name {clean!r} is already used by a built-in MCP server.")
    return clean


def validate_remote_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        raise RemoteMcpError("Enter a remote MCP server URL.")
    if any(ch.isspace() or ord(ch) < 32 for ch in raw):
        raise RemoteMcpError("URL must not contain spaces or control characters.")
    try:
        parsed = urlparse(raw)
        hostname = parsed.hostname
        username = parsed.username
        password = parsed.password
    except ValueError as e:
        raise RemoteMcpError(f"Invalid URL: {e}") from None
    if parsed.scheme not in ("http", "https"):
        raise RemoteMcpError("Only remote http:// or https:// MCP server URLs are supported.")
    if not hostname:
        raise RemoteMcpError("Enter a valid http:// or https:// URL with a host name.")
    if username or password:
        raise RemoteMcpError("Do not put credentials in the URL; enter your token separately.")
    return raw


@dataclass
class RemoteMcpEntry:
    name: str
    url: str
    transport: str = "streamable_http"  # "streamable_http" | "sse"
    auth_required: bool = False
    use: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "transport": self.transport,
            "auth_required": self.auth_required,
            "use": self.use,
        }


@dataclass
class UserMcps:
    servers: dict[str, RemoteMcpEntry] = field(default_factory=dict)

    @classmethod
    def load(cls, vault_root: Path, *, strict: bool = False) -> "UserMcps":
        path = settings_dir(vault_root) / FILE
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return cls()
        except OSError as e:
            if strict:
                raise RemoteMcpError(f"Could not read {FILE}: {e}") from None
            return cls()
        try:
            raw = json.loads(text)
        except ValueError as e:
            if strict:
                raise RemoteMcpError(f"{FILE} is not valid JSON ({e}); fix or remove it before saving changes.") from None
            return cls()
        servers = raw.get("servers") if isinstance(raw, dict) else None
        if not isinstance(servers, dict):
            if strict:
                raise RemoteMcpError(f"{FILE} has an unexpected structure; fix or remove it before saving changes.")
            return cls()
        out: dict[str, RemoteMcpEntry] = {}
        for name, spec in servers.items():
            if not isinstance(spec, dict):
                continue
            try:
                clean_name = validate_name(str(name))
                clean_url = validate_remote_url(str(spec.get("url") or ""))
            except RemoteMcpError:
                continue
            tr = str(spec.get("transport") or "streamable_http")
            if tr not in TRANSPORTS:
                tr = "streamable_http"
            out[clean_name] = RemoteMcpEntry(
                name=clean_name,
                url=clean_url,
                transport=tr,
                auth_required=bool(spec.get("auth_required", False)),
                use=str(spec.get("use") or "").strip(),
            )
        return cls(servers=out)

    def save(self, vault_root: Path) -> None:
        path = settings_dir(vault_root) / FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        data = {"servers": {n: e.to_dict() for n, e in self.servers.items()}}
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(path)

    def with_server(self, entry: RemoteMcpEntry) -> "UserMcps":
        servers = dict(self.servers)
        servers[entry.name] = entry
        return UserMcps(servers=servers)

    def without_server(self, name: str) -> "UserMcps":
        servers = {k: v for k, v in self.servers.items() if k != name}
        return UserMcps(servers=servers)

    def to_server_configs(self, saved_keys: dict[str, dict[str, str]] | None = None) -> list[ServerConfig]:
        out: list[ServerConfig] = []
        for entry in self.servers.values():
            tok = ((saved_keys or {}).get(entry.name) or {}).get(TOKEN_VAR, "").strip()
            headers = {"Authorization": f"Bearer {tok}"} if tok else {}
            if tok:
                exclusion.register_secret_value(tok)
            out.append(
                ServerConfig(
                    name=entry.name,
                    url=entry.url,
                    headers=headers,
                    use=entry.use,
                    timeout=DEFAULT_TIMEOUT,
                    keys=[TOKEN_VAR] if entry.auth_required or tok else [],
                    transport_kind=entry.transport,
                    user_defined=True,
                )
            )
        return out


def _auth_headers(token: str | None) -> dict[str, str]:
    tok = (token or "").strip()
    if tok:
        exclusion.register_secret_value(tok)
        return {"Authorization": f"Bearer {tok}"}
    return {}


def _parse_init_json(text: str) -> dict[str, Any] | None:
    """Extract a JSON-RPC initialize result from either plain JSON or an SSE `data:` frame."""
    stripped = text.strip()
    if not stripped:
        return None
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
            return obj if isinstance(obj, dict) else None
        except ValueError:
            return None
    for line in stripped.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload and payload != "[DONE]":
                try:
                    obj = json.loads(payload)
                    if isinstance(obj, dict):
                        return obj
                except ValueError:
                    continue
    return None


async def _read_bounded(r: httpx.Response, limit: int = MAX_PROBE_BYTES) -> str:
    chunks: list[bytes] = []
    total = 0
    async for chunk in r.aiter_bytes():
        if not chunk:
            continue
        remaining = limit - total
        if remaining <= 0:
            break
        chunks.append(chunk[:remaining])
        total += min(len(chunk), remaining)
        if total >= limit:
            break
    return b"".join(chunks).decode("utf-8", errors="replace")


async def _probe_streamable_http(client: httpx.AsyncClient, url: str, headers: dict[str, str]) -> dict[str, Any]:
    req_headers = {
        **headers,
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    async with client.stream("POST", url, json=_INIT_PAYLOAD, headers=req_headers) as r:
        if r.status_code in (401, 403):
            return {
                "status": "auth_required",
                "transport": "streamable_http",
                "http_status": r.status_code,
            }
        if r.status_code in (404, 405):
            return {"status": "not_supported", "http_status": r.status_code}
        if r.status_code >= 400:
            return {"status": "error", "http_status": r.status_code, "error": f"Server returned HTTP {r.status_code}."}
        ctype = r.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if ctype in ("application/json", "text/event-stream"):
            body = await _read_bounded(r)
            parsed = _parse_init_json(body)
            if parsed and "result" in parsed and "error" not in parsed:
                result = parsed.get("result") if isinstance(parsed.get("result"), dict) else {}
                info = result.get("serverInfo") if isinstance(result.get("serverInfo"), dict) else {}
                return {
                    "status": "ok",
                    "transport": "streamable_http",
                    "server_info": str(info.get("name") or ""),
                }
        return {"status": "not_supported", "http_status": r.status_code}


async def _probe_sse(client: httpx.AsyncClient, url: str, headers: dict[str, str]) -> dict[str, Any]:
    req_headers = {**headers, "Accept": "text/event-stream"}
    async with client.stream("GET", url, headers=req_headers) as r:
        if r.status_code in (401, 403):
            return {"status": "auth_required", "transport": "sse", "http_status": r.status_code}
        if r.status_code >= 400:
            return {"status": "error", "http_status": r.status_code, "error": f"Server returned HTTP {r.status_code}."}
        ctype = r.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if ctype != "text/event-stream":
            return {"status": "not_supported", "http_status": r.status_code}
        # Confirm it emits an SSE event (typically `event: endpoint` + `data: ...`) within a short window.
        try:
            async def _first_event() -> bool:
                async for line in r.aiter_lines():
                    s = line.strip()
                    if s.startswith("event:") or s.startswith("data:"):
                        return True
                return False

            got_event = await asyncio.wait_for(_first_event(), timeout=3.0)
        except asyncio.TimeoutError:
            got_event = False
        if not got_event:
            return {"status": "not_supported", "http_status": r.status_code}
        return {"status": "ok", "transport": "sse", "server_info": ""}


async def _list_tools_live(url: str, transport: str, headers: dict[str, str], timeout: float = PROBE_TIMEOUT) -> list[str]:
    """Open a real MCP client session over `transport` to verify handshake + list tools."""
    from contextlib import AsyncExitStack

    from mcp.client.session import ClientSession

    async with AsyncExitStack() as stack:
        if transport == "sse":
            from mcp.client.sse import sse_client

            read, write = await stack.enter_async_context(sse_client(url, headers=headers or None))
        else:
            from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

            http_client = create_mcp_http_client(headers=headers or None)
            streams = await stack.enter_async_context(streamable_http_client(url, http_client=http_client))
            read, write = streams[0], streams[1]
        session = await stack.enter_async_context(ClientSession(read, write, read_timeout_seconds=timeout))
        await asyncio.wait_for(session.initialize(), timeout)
        listed = (await asyncio.wait_for(session.list_tools(), timeout)).tools
        return sorted(t.name for t in listed)


async def probe_remote_mcp(
    url: str,
    *,
    token: str | None = None,
    transport: str = "auto",
    verify_tools: bool = False,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Poll a remote MCP URL to detect whether auth is required and whether it speaks
    Streamable HTTP (`streamable_http`) or legacy HTTP+SSE (`sse`).

    When `token` is supplied (or `verify_tools=True` and no auth is required), optionally
    performs a full MCP `initialize` + `list_tools` check so the user gets live confirmation.
    """
    clean_url = validate_remote_url(url)
    headers = _auth_headers(token)
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=PROBE_TIMEOUT, follow_redirects=True)
    try:
        detected: dict[str, Any] | None = None
        if transport in ("auto", "streamable_http"):
            res = await _probe_streamable_http(client, clean_url, headers)
            if res["status"] == "ok":
                detected = res
            elif res["status"] == "auth_required":
                detected = res
                if transport == "auto":
                    # An HTTP+SSE endpoint behind auth middleware can reject POST with 401/403 too;
                    # probe GET SSE so an unauthenticated SSE endpoint or /sse path isn't misclassified.
                    sse_res = await _probe_sse(client, clean_url, headers)
                    if sse_res["status"] == "ok" or (
                        sse_res["status"] == "auth_required"
                        and urlparse(clean_url).path.rstrip("/").endswith("/sse")
                    ):
                        detected = sse_res
            elif transport == "streamable_http":
                return {
                    "ok": False,
                    "auth_required": False,
                    "transport": "streamable_http",
                    "error": res.get("error") or f"Endpoint did not respond as Streamable HTTP (HTTP {res.get('http_status', '?')}).",
                    "tools": [],
                }
        if detected is None and transport in ("auto", "sse"):
            res = await _probe_sse(client, clean_url, headers)
            if res["status"] in ("ok", "auth_required"):
                detected = res
            else:
                return {
                    "ok": False,
                    "auth_required": False,
                    "transport": None,
                    "error": res.get("error") or "Could not detect Streamable HTTP or HTTP+SSE MCP transport at this URL.",
                    "tools": [],
                }
        assert detected is not None
        tr = detected["transport"]
        if detected["status"] == "auth_required":
            msg = (
                "The server rejected that token (HTTP %s). Check your token and try again." % detected["http_status"]
                if token
                else "Authentication required. Enter your bearer token to connect."
            )
            return {
                "ok": False,
                "auth_required": True,
                "transport": tr,
                "error": msg if token else "",
                "tools": [],
            }
        tools: list[str] = []
        if verify_tools:
            try:
                tools = await _list_tools_live(clean_url, tr, headers, timeout=PROBE_TIMEOUT)
            except Exception as e:  # noqa: BLE001
                return {
                    "ok": False,
                    "auth_required": bool(token),
                    "transport": tr,
                    "error": f"Connected, but MCP handshake failed: {type(e).__name__}: {e}"[:300],
                    "tools": [],
                }
        return {
            "ok": True,
            "auth_required": bool(token),
            "transport": tr,
            "server_info": detected.get("server_info", ""),
            "error": "",
            "tools": tools,
        }
    except HTTP_FAILURES as e:
        return {
            "ok": False,
            "auth_required": False,
            "transport": None,
            "error": f"Could not reach the server ({type(e).__name__}).",
            "tools": [],
        }
    finally:
        if owns_client:
            await client.aclose()


def suggest_name(url: str) -> str:
    """Derive a clean default server slug from a remote URL's hostname."""
    try:
        host = (urlparse(url).hostname or "remote-mcp").lower()
    except ValueError:
        host = "remote-mcp"
    host = re.sub(r"^www\.", "", host)
    stem = host.split(".")[0] or "remote-mcp"
    slug = re.sub(r"[^a-z0-9_-]+", "-", stem).strip("-_")
    if not slug or not slug[0].isalnum():
        slug = "remote-mcp"
    return slug[:64]


def chmod_owner_only(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
