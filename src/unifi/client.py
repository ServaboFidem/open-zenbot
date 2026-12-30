"""Strictly read-only HTTP & WebSocket client for a local UniFi OS console.

Only sends GET requests and opens Protect event-subscription WebSockets. The API key travels exclusively in
the X-API-Key header and never appears in URLs, exceptions, or logs."""

from __future__ import annotations

import json
import ssl
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import httpx

from src.providers.http_failures import HTTP_FAILURES
from src.unifi.settings import clean_text

TIMEOUT_S = 15.0
MAX_BYTES = 5_000_000
WS_OPEN_TIMEOUT_S = 15.0
WS_PING_S = 20.0


class UniFiError(Exception):
    """Typed failure from a local UniFi console request or TLS setup."""

    def __init__(self, kind: str, message: str = "", status: int = 0) -> None:
        super().__init__(message or kind)
        self.kind = kind
        self.status = status


@dataclass
class ProtectEvent:
    event_id: str
    action: str
    event_type: str
    device_id: str
    occurred_at_ms: int | None
    smart_detect_types: list[str] = field(default_factory=list)


def _format_host(host: str) -> str:
    bare = host.strip()
    if ":" in bare and not bare.startswith("["):
        return f"[{bare}]"
    return bare


def build_ssl_context(verify_ssl: bool, ca_file: str = "") -> ssl.SSLContext:
    """Build a TLS context for the local UniFi console."""
    try:
        if ca_file:
            return ssl.create_default_context(cafile=ca_file)
        if verify_ssl:
            return ssl.create_default_context()
    except (ssl.SSLError, OSError) as exc:
        raise UniFiError("tls", type(exc).__name__) from None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _extract_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    return []


def _is_doorbell(cam: dict[str, Any]) -> bool:
    flags = cam.get("featureFlags")
    if isinstance(flags, dict) and flags.get("isDoorbell") is True:
        return True
    if cam.get("isDoorbell") is True:
        return True
    if cam.get("chimeDuration") is not None:
        return True
    for key in ("type", "model", "modelKey", "marketName"):
        raw = cam.get(key)
        if isinstance(raw, str):
            low = raw.lower()
            if "doorbell" in low or "g4-doorbell" in low or "g6-entry" in low:
                return True
    return False


def _sanitize_camera(cam: dict[str, Any]) -> dict[str, Any]:
    raw_state = cam.get("state") or cam.get("connectionState") or ("connected" if cam.get("isConnected") else "unknown")
    return {
        "id": clean_text(cam.get("id") or "", 120),
        "name": clean_text(cam.get("name") or cam.get("marketName") or "Camera", 120),
        "model": clean_text(cam.get("model") or cam.get("type") or "", 120),
        "state": clean_text(str(raw_state), 40).lower(),
        "is_doorbell": _is_doorbell(cam),
    }


def _device_online(dev: dict[str, Any]) -> bool:
    state = dev.get("state")
    if isinstance(state, str):
        return state.strip().upper() in ("ONLINE", "CONNECTED", "ADOPTED")
    if isinstance(state, (int, float)) and not isinstance(state, bool):
        return state == 1
    if isinstance(dev.get("connected"), bool):
        return dev["connected"]
    return True


def _pick_site(sites: list[dict[str, Any]], preferred: str) -> dict[str, Any] | None:
    if not sites:
        return None
    want = (preferred or "").strip().casefold()
    if want:
        for site in sites:
            for field_name in ("internalReference", "name", "id"):
                val = site.get(field_name)
                if isinstance(val, str) and val.strip().casefold() == want:
                    return site
    return sites[0]


def _int_or_none(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def parse_protect_event(payload: object) -> ProtectEvent | None:
    """Parse a Protect Integration API v1 event envelope or flat event payload."""
    if not isinstance(payload, dict):
        return None
    action = ""
    item: dict[str, Any]
    if isinstance(payload.get("item"), dict):
        action = clean_text(str(payload.get("type") or ""), 40).lower()
        item = payload["item"]
    else:
        item = payload
    event_id = clean_text(str(item.get("id") or payload.get("id") or ""), 160)
    event_type = clean_text(str(item.get("type") or ""), 64)
    if not event_type:
        return None
    device_id = clean_text(
        str(item.get("device") or item.get("camera") or item.get("cameraId") or item.get("deviceId") or ""),
        160,
    )
    occurred = _int_or_none(item.get("start") if item.get("start") is not None else item.get("timestamp"))
    raw_smart = item.get("smartDetectTypes")
    smart = (
        [clean_text(str(x), 40) for x in raw_smart if clean_text(str(x), 40)]
        if isinstance(raw_smart, list)
        else []
    )
    return ProtectEvent(
        event_id=event_id,
        action=action,
        event_type=event_type,
        device_id=device_id,
        occurred_at_ms=occurred,
        smart_detect_types=smart,
    )


class UniFiClient:
    """Read-only HTTP client for UniFi Network & Protect Integration v1 APIs."""

    def __init__(
        self,
        host: str,
        port: int,
        api_key: str,
        *,
        verify_ssl: bool = True,
        ca_file: str = "",
        tls_server_name: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = TIMEOUT_S,
    ) -> None:
        self.host = host
        self.port = int(port)
        self._api_key = api_key
        self.verify_ssl = bool(verify_ssl)
        self.ca_file = ca_file
        self.tls_server_name = tls_server_name
        self._base_url = f"https://{_format_host(host)}:{self.port}"
        self._transport = transport
        self._timeout = timeout
        self._http: httpx.AsyncClient | None = None

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            ssl_ctx = build_ssl_context(self.verify_ssl, self.ca_file)
            self._http = httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=False,
                trust_env=False,
                verify=ssl_ctx,
                transport=self._transport,
            )
        return self._http

    async def __aenter__(self) -> "UniFiClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._http is not None:
            http, self._http = self._http, None
            await http.aclose()

    async def _get(self, path: str) -> Any:
        url = f"{self._base_url}{path}"
        headers = {"Accept": "application/json", "X-API-Key": self._api_key}
        extensions = {"sni_hostname": self.tls_server_name} if self.tls_server_name else None
        client = self._client()
        try:
            async with client.stream("GET", url, headers=headers, extensions=extensions) as resp:
                status = resp.status_code
                if status == 401:
                    raise UniFiError("auth", "UniFi rejected the API key.", status=status)
                if status == 403:
                    raise UniFiError("forbidden", "This API key does not have permission for this endpoint.", status=status)
                if status == 404:
                    raise UniFiError("not_found", "Endpoint not found on this console.", status=status)
                if status == 429:
                    raise UniFiError("rate_limit", "UniFi rate-limited the request.", status=status)
                if status < 200 or status >= 300:
                    raise UniFiError("provider", f"UniFi answered HTTP {status}.", status=status)
                buf = bytearray()
                async for chunk in resp.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_BYTES:
                        raise UniFiError("provider", "UniFi response exceeded size limit.", status=status)
        except ssl.SSLError as exc:
            raise UniFiError("tls", type(exc).__name__) from None
        except HTTP_FAILURES as exc:
            raise UniFiError("network", type(exc).__name__) from None
        if not buf:
            return {}
        try:
            return json.loads(buf.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise UniFiError("provider", "UniFi returned invalid JSON.") from None

    async def network_info(self) -> dict[str, Any]:
        data = await self._get("/proxy/network/integration/v1/info")
        return data if isinstance(data, dict) else {}

    async def sites(self) -> list[dict[str, Any]]:
        return _extract_list(await self._get("/proxy/network/integration/v1/sites"))

    async def devices(self, site_id: str) -> list[dict[str, Any]]:
        return _extract_list(await self._get(f"/proxy/network/integration/v1/sites/{quote(site_id, safe='')}/devices"))

    async def clients(self, site_id: str) -> list[dict[str, Any]]:
        return _extract_list(await self._get(f"/proxy/network/integration/v1/sites/{quote(site_id, safe='')}/clients"))

    async def protect_cameras(self) -> list[dict[str, Any]]:
        return [_sanitize_camera(c) for c in _extract_list(await self._get("/proxy/protect/integration/v1/cameras"))]

    async def probe(self) -> dict[str, Any]:
        """Verify reachability and permissions for Network and Protect independently."""
        network_ok = False
        protect_ok = False
        site_count = 0
        camera_count = 0
        doorbell_count = 0
        app_version = ""
        network_error = ""
        protect_error = ""

        try:
            info = await self.network_info()
            sites = await self.sites()
            network_ok = True
            site_count = len(sites)
            app_version = clean_text(str(info.get("applicationVersion") or info.get("version") or ""), 64)
        except UniFiError as err:
            if err.kind == "auth":
                raise
            network_error = err.kind

        try:
            cameras = await self.protect_cameras()
            protect_ok = True
            camera_count = len(cameras)
            doorbell_count = sum(1 for c in cameras if c["is_doorbell"])
        except UniFiError as err:
            if err.kind == "auth":
                raise
            protect_error = err.kind

        return {
            "network_ok": network_ok,
            "protect_ok": protect_ok,
            "site_count": site_count,
            "camera_count": camera_count,
            "doorbell_count": doorbell_count,
            "application_version": app_version,
            "network_error": network_error,
            "protect_error": protect_error,
        }

    async def snapshot(self, default_site: str = "default") -> dict[str, Any]:
        """Collect a concise read-only snapshot of Network health and Protect cameras."""
        sites = await self.sites()
        chosen = _pick_site(sites, default_site)
        site_id = clean_text(str((chosen or {}).get("id") or ""), 120)
        site_name = clean_text(str((chosen or {}).get("name") or (chosen or {}).get("internalReference") or default_site), 120)

        devices_online = 0
        devices_offline = 0
        client_count = 0
        if site_id:
            devs = await self.devices(site_id)
            devices_online = sum(1 for d in devs if _device_online(d))
            devices_offline = len(devs) - devices_online
            clis = await self.clients(site_id)
            client_count = len(clis)

        protect_ok = True
        cameras: list[dict[str, Any]] = []
        try:
            cameras = await self.protect_cameras()
        except UniFiError as err:
            if err.kind == "auth":
                raise
            protect_ok = False

        return {
            "site_id": site_id,
            "site_name": site_name,
            "site_count": len(sites),
            "devices_total": devices_online + devices_offline,
            "devices_online": devices_online,
            "devices_offline": devices_offline,
            "client_count": client_count,
            "protect_ok": protect_ok,
            "cameras": cameras,
            "camera_count": len(cameras),
            "doorbell_count": sum(1 for c in cameras if c["is_doorbell"]),
        }


async def stream_protect_events(
    host: str,
    port: int,
    api_key: str,
    *,
    verify_ssl: bool = True,
    ca_file: str = "",
    tls_server_name: str = "",
    ws_connect: Callable[..., Any] | None = None,
    on_connected: Callable[[], None] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Yield decoded JSON dicts from the local Protect events WebSocket."""
    using_real = ws_connect is None
    if ws_connect is None:
        from websockets.asyncio.client import connect as real_connect

        ws_connect = real_connect

    url = f"wss://{_format_host(host)}:{int(port)}/proxy/protect/integration/v1/subscribe/events"
    ssl_ctx = build_ssl_context(verify_ssl, ca_file)
    kwargs: dict[str, Any] = {
        "additional_headers": {"X-API-Key": api_key},
        "ssl": ssl_ctx,
        "open_timeout": WS_OPEN_TIMEOUT_S,
        "ping_interval": WS_PING_S,
        "ping_timeout": WS_PING_S,
    }
    if using_real:
        kwargs["proxy"] = None
    if tls_server_name:
        kwargs["server_hostname"] = tls_server_name

    try:
        async with ws_connect(url, **kwargs) as ws:
            if on_connected is not None:
                on_connected()
            async for raw in ws:
                if not isinstance(raw, (str, bytes)):
                    continue
                try:
                    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                    parsed = json.loads(text)
                except (UnicodeDecodeError, ValueError):
                    continue
                if isinstance(parsed, dict):
                    yield parsed
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status == 401:
            raise UniFiError("auth", "UniFi rejected the API key.", status=401) from None
        if status == 403:
            raise UniFiError("forbidden", "This API key lacks permission for Protect events.", status=403) from None
        if status == 404:
            raise UniFiError("not_found", "Protect events endpoint not found on this console.", status=404) from None
        raise
