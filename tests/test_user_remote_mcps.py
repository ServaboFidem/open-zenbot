"""Tests for user-added remote MCP servers: validation, vault-settings persistence,
transport/auth probing (Streamable HTTP & HTTP+SSE), and `/mcps/remote` API routes."""

from __future__ import annotations

import json
import ssl
from pathlib import Path

import httpx
import pytest

from src.harness.api import Harness, create_app
from src.harness.config import HarnessConfig
from src.harness.mcp_client import McpRegistry, ServerConfig
from src.harness.mcp_keys import McpKeys
from src.harness.tools import ToolRunner
from src.harness.user_mcps import (
    FILE as USER_MCPS_FILE,
    TOKEN_VAR,
    RemoteMcpEntry,
    RemoteMcpError,
    UserMcps,
    probe_remote_mcp,
    suggest_name,
    validate_name,
    validate_remote_url,
)
from src.memory.ledger import Ledger
from src.skills.catalog import Catalog
from src.vault_settings import settings_dir

from .conftest import TEST_TOKEN


# -- Validation & store ---------------------------------------------------


def test_validate_remote_url_allows_only_clean_http_https():
    assert validate_remote_url("https://mcp.example.com/mcp") == "https://mcp.example.com/mcp"
    assert validate_remote_url("http://127.0.0.1:9000/sse") == "http://127.0.0.1:9000/sse"
    for bad in (
        "",
        "file:///etc/passwd",
        "stdio://foo",
        "ftp://example.com/mcp",
        "https://user:pass@example.com/mcp",
        "https://bad url/mcp",
        "http://[::1",
    ):
        with pytest.raises(RemoteMcpError):
            validate_remote_url(bad)


def test_validate_name_and_suggest_name():
    assert validate_name("My-Remote_1") == "my-remote_1"
    with pytest.raises(RemoteMcpError):
        validate_name("files", reserved={"files"})
    with pytest.raises(RemoteMcpError):
        validate_name("bad name!")
    assert suggest_name("https://www.linear.app/mcp") == "linear"


def test_user_mcps_stores_beside_vault_and_keeps_tokens_in_mcp_keys(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    entry = RemoteMcpEntry(name="remote1", url="https://mcp.example.com/mcp", transport="sse", auth_required=True, use="Remote tools.")
    UserMcps().with_server(entry).save(vault)
    McpKeys().with_keys("remote1", {TOKEN_VAR: "secret-tok-123456"}).save(vault)

    # Stored beside the vault, never inside the vault
    stored_path = settings_dir(vault) / USER_MCPS_FILE
    assert stored_path.is_file()
    assert not (vault / USER_MCPS_FILE).exists()
    raw = stored_path.read_text(encoding="utf-8")
    assert "secret-tok-123456" not in raw

    loaded = UserMcps.load(vault)
    configs = loaded.to_server_configs(McpKeys.load(vault).servers)
    assert len(configs) == 1
    cfg = configs[0]
    assert cfg.name == "remote1"
    assert cfg.transport == "sse"
    assert cfg.user_defined is True
    assert cfg.headers == {"Authorization": "Bearer secret-tok-123456"}
    assert cfg.keys == [TOKEN_VAR]


# -- Probing (Streamable HTTP vs HTTP+SSE & auth) -------------------------


async def test_probe_detects_streamable_http_no_auth():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.method == "POST"
        return httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "result": {"serverInfo": {"name": "Linear MCP"}}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await probe_remote_mcp("https://mcp.example.com/mcp", http_client=client)
    assert res["ok"] is True
    assert res["transport"] == "streamable_http"
    assert res["auth_required"] is False
    assert res["server_info"] == "Linear MCP"


async def test_probe_detects_streamable_http_auth_required_then_accepts_token():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.headers.get("authorization") != "Bearer good-tok":
            return httpx.Response(401, json={"error": "unauthorized"})
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"serverInfo": {"name": "Private MCP"}}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        unauth = await probe_remote_mcp("https://mcp.example.com/mcp", http_client=client)
        assert unauth["ok"] is False
        assert unauth["auth_required"] is True
        assert unauth["transport"] == "streamable_http"

        authed = await probe_remote_mcp("https://mcp.example.com/mcp", token="good-tok", http_client=client)
        assert authed["ok"] is True
        assert authed["transport"] == "streamable_http"
        assert authed["auth_required"] is True


async def test_probe_detects_sse_transport_and_auth():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            return httpx.Response(405)  # legacy HTTP+SSE endpoint refuses POST on SSE URL
        if req.headers.get("authorization") != "Bearer sse-tok":
            return httpx.Response(401)
        return httpx.Response(
            200,
            content=b"event: endpoint\ndata: /messages?session_id=123\n\n",
            headers={"content-type": "text/event-stream"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        unauth = await probe_remote_mcp("https://sse.example.com/sse", http_client=client)
        assert unauth["ok"] is False
        assert unauth["auth_required"] is True
        assert unauth["transport"] == "sse"

        authed = await probe_remote_mcp("https://sse.example.com/sse", token="sse-tok", http_client=client)
        assert authed["ok"] is True
        assert authed["transport"] == "sse"


async def test_probe_handles_ssl_failure_via_http_failures():
    def handler(req: httpx.Request) -> httpx.Response:
        raise ssl.SSLError("bad record mac")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await probe_remote_mcp("https://broken.example.com/mcp", http_client=client)
    assert res["ok"] is False
    assert "SSLError" in res["error"]


async def test_probe_rejects_jsonrpc_error_and_empty_sse():
    def err_handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "error": {"code": -32600, "message": "Invalid"}})
        return httpx.Response(200, content=b"", headers={"content-type": "text/event-stream"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as client:
        res = await probe_remote_mcp("https://broken.example.com/mcp", http_client=client)
    assert res["ok"] is False
    assert res["transport"] is None


async def test_probe_falls_back_to_sse_when_post_returns_401():
    def auth_sse_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    async with httpx.AsyncClient(transport=httpx.MockTransport(auth_sse_handler)) as client:
        res = await probe_remote_mcp("https://sse.example.com/sse", http_client=client)
    assert res["ok"] is False
    assert res["auth_required"] is True
    assert res["transport"] == "sse"

    def open_sse_handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            return httpx.Response(403)
        return httpx.Response(
            200,
            content=b"event: endpoint\ndata: /messages\n\n",
            headers={"content-type": "text/event-stream"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(open_sse_handler)) as client:
        res2 = await probe_remote_mcp("https://sse.example.com/events", http_client=client)
    assert res2["ok"] is True
    assert res2["transport"] == "sse"
    assert res2["auth_required"] is False


def test_user_mcps_strict_load_refuses_corrupt_json(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    path = settings_dir(vault) / USER_MCPS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not valid json", encoding="utf-8")

    # Non-strict startup load degrades gracefully; strict write-path load raises
    assert UserMcps.load(vault).servers == {}
    with pytest.raises(RemoteMcpError):
        UserMcps.load(vault, strict=True)


async def test_mcp_registry_set_use_replaces_catalog_and_remove_unregisters():
    cfg = ServerConfig(
        name="custom-remote",
        url="https://mcp.example.com/mcp",
        use="Original hint.",
        transport_kind="streamable_http",
        user_defined=True,
    )
    reg = McpRegistry([cfg])
    tools = ToolRunner()
    catalog = Catalog()
    reg._tools, reg._catalog = tools, catalog
    srv = reg._servers["custom-remote"]
    srv.state = "connected"
    srv.tools = ["ping"]
    srv.listed = [type("_Tool", (), {"name": "ping", "description": "Ping", "input_schema": {"type": "object", "properties": {}}})()]
    reg._register_safely(srv)

    assert "custom-remote.ping" in tools.names()
    assert [e.use for e in catalog.mcps() if e.ref == "custom-remote"] == ["Original hint."]

    assert reg.set_use("custom-remote", "Updated routing hint.") is True
    assert [e.use for e in catalog.mcps() if e.ref == "custom-remote"] == ["Updated routing hint."]

    assert await reg.remove("custom-remote") is True
    assert "custom-remote" not in reg.status()
    assert "custom-remote.ping" not in tools.names()
    assert [e for e in catalog.mcps() if e.ref == "custom-remote"] == []


# -- HTTP routes ----------------------------------------------------------


async def test_remote_mcp_routes_add_list_and_delete(tmp_path: Path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    mcp_cfg = tmp_path / "mcp.json"
    mcp_cfg.write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")

    h = Harness(HarnessConfig(vault_root=vault, mcp_config=mcp_cfg, api_token=TEST_TOKEN), None, Ledger(vault), Catalog())
    h.mcps = McpRegistry([])

    # Avoid real network connect when reconnect() is called inside POST /mcps/remote
    async def fake_reconnect(cfg):
        h.mcps._servers[cfg.name] = type(
            "_FakeServer",
            (),
            {"config": cfg, "state": "connected", "tools": ["ping"], "error": None, "use": cfg.use, "deps": []},
        )()

    async def fake_remove(name):
        return h.mcps._servers.pop(name, None) is not None

    monkeypatch.setattr(h.mcps, "reconnect", fake_reconnect)
    monkeypatch.setattr(h.mcps, "remove", fake_remove)

    app = create_app(h)
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8765", headers=headers) as client:
        # Rejects non-HTTP URLs
        bad = await client.post("/mcps/remote/probe", json={"url": "file:///etc/passwd"})
        assert bad.status_code == 422

        # Add remote MCP server with token
        r = await client.post(
            "/mcps/remote",
            json={
                "name": "my-remote",
                "url": "https://mcp.example.com/mcp",
                "transport": "streamable_http",
                "auth_required": True,
                "token": "tok-super-secret-9876",
                "use": "Remote ticket tools.",
            },
        )
        assert r.status_code == 201
        body = r.json()
        assert "my-remote" in body
        assert body["my-remote"]["user_defined"] is True
        assert body["my-remote"]["transport"] == "streamable_http"
        # Token value never leaks back in GET /mcps
        assert "tok-super-secret-9876" not in json.dumps(body)
        assert body["my-remote"]["keys"] == [{"name": TOKEN_VAR, "source": "saved", "hint": "9876"}]

        # Persisted in vault-settings/user_mcps.json (no secret) + mcp_keys.json (secret)
        assert "my-remote" in UserMcps.load(vault).servers
        assert McpKeys.load(vault).for_server("my-remote") == {TOKEN_VAR: "tok-super-secret-9876"}

        # Reusing an existing custom server name is rejected (409) without overwriting token/URL
        dup = await client.post(
            "/mcps/remote",
            json={
                "name": "my-remote",
                "url": "https://other.example.com/mcp",
                "transport": "streamable_http",
                "auth_required": False,
            },
        )
        assert dup.status_code == 409
        assert UserMcps.load(vault).servers["my-remote"].url == "https://mcp.example.com/mcp"
        assert McpKeys.load(vault).for_server("my-remote") == {TOKEN_VAR: "tok-super-secret-9876"}

        # Edit usage hint in-place without dropping the token
        u = await client.patch("/mcps/remote/my-remote", json={"use": "Updated ticket routing hint."})
        assert u.status_code == 200
        assert u.json()["my-remote"]["use"] == "Updated ticket routing hint."
        assert UserMcps.load(vault).servers["my-remote"].use == "Updated ticket routing hint."
        assert McpKeys.load(vault).for_server("my-remote") == {TOKEN_VAR: "tok-super-secret-9876"}

        # Editing unknown/shipped server answers 404
        u404 = await client.patch("/mcps/remote/nonexistent", json={"use": "nope"})
        assert u404.status_code == 404

        # Delete removes both config and key
        d = await client.delete("/mcps/remote/my-remote")
        assert d.status_code == 200
        assert "my-remote" not in d.json()
        assert "my-remote" not in UserMcps.load(vault).servers
        assert McpKeys.load(vault).for_server("my-remote") == {}

        # Deleting nonexistent server answers 404
        d2 = await client.delete("/mcps/remote/nonexistent")
        assert d2.status_code == 404
