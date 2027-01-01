"""Strictly read-only HTTP & WebSocket client for a local UniFi OS console.

Only sends GET requests and opens Protect event-subscription WebSockets. The API key travels exclusively in
the X-API-Key header and never appears in URLs, exceptions, or logs."""

from __future__ import annotations

import json
import math
import re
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
PAGE_LIMIT = 200  # the Integration API's maximum; its default is 25
MAX_PAGES = 50

# In-wall access points have switch ports, and some report only "switching". Codes and names both occur as `model`.
_IN_WALL_AP = re.compile(r"\b(?:uhdiw|u7iwp?|uaiw6|iw|in-wall)\b", re.IGNORECASE)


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


def _float_or_none(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if not isinstance(value, (int, float, str)):
        return None
    try:
        num = float(value)
    except (ValueError, OverflowError):
        return None
    # "NaN" and "Infinity" parse, but cannot be rounded or sent as JSON.
    return num if math.isfinite(num) else None


def _classify_device(dev: dict[str, Any]) -> str:
    features = dev.get("features")
    if isinstance(features, dict):
        features = [name for name, present in features.items() if present]
    if isinstance(features, list):
        feat_set = {str(f).strip().lower() for f in features}
        if feat_set & {"gateway", "routing", "wan"}:
            return "gateway"
        if feat_set & {"accesspoint", "access_point", "wifi"}:
            return "ap"
        if "switching" in feat_set:
            return "ap" if _IN_WALL_AP.search(str(dev.get("model") or "")) else "switch"

    raw_type = str(dev.get("type") or "").strip().lower()
    if raw_type in ("ugw", "udm", "uxg", "ucg", "gateway"):
        return "gateway"
    if raw_type in ("usw", "switch"):
        return "switch"
    if raw_type in ("uap", "ap", "access_point"):
        return "ap"

    model_text = f"{dev.get('model') or ''} {dev.get('name') or ''}".lower()
    if any(tok in model_text for tok in ("udm", "ucg", "uxg", "usg", "dream machine", "cloud gateway", "gateway")):
        return "gateway"
    if any(tok in model_text for tok in ("usw", "switch", "pro max", "lite 8", "lite 16", "flex mini")):
        return "switch"
    if any(tok in model_text for tok in ("uap", "u6", "u7", "ac-", "access point", "mesh", "in-wall", "nanohd", "flexhd")):
        return "ap"
    return "other"


def _sanitize_device(dev: dict[str, Any]) -> dict[str, Any]:
    online = _device_online(dev)
    raw_state = dev.get("state")
    if isinstance(raw_state, str) and raw_state.strip():
        state = clean_text(raw_state, 40).lower()
    else:
        state = "online" if online else "offline"
    # None means the console did not say, which is not the same as up to date.
    updatable = next((v for v in (dev.get("firmwareUpdatable"), dev.get("upgradable")) if isinstance(v, bool)), None)
    return {
        "id": clean_text(str(dev.get("id") or dev.get("_id") or ""), 120),
        "name": clean_text(str(dev.get("name") or dev.get("model") or "UniFi device"), 120),
        "model": clean_text(str(dev.get("model") or ""), 120),
        "kind": _classify_device(dev),
        "ip": clean_text(str(dev.get("ipAddress") or dev.get("ip") or ""), 64),
        "state": state,
        "online": online,
        "firmware_version": clean_text(str(dev.get("firmwareVersion") or dev.get("version") or ""), 64),
        "firmware_updatable": updatable,
    }


def _client_is_wired(cli: dict[str, Any]) -> bool | None:
    raw_type = str(cli.get("type") or "").strip().upper()
    if raw_type == "WIRED":
        return True
    if raw_type in ("WIRELESS", "WIFI"):
        return False
    if isinstance(cli.get("is_wired"), bool):
        return cli["is_wired"]
    return None


def _monitor_label(target: str) -> str:
    low = target.lower()
    if "microsoft" in low or "msn" in low or "bing" in low or target in ("13.107.4.50", "204.79.197.200"):
        return "Microsoft"
    if "google" in low or target in ("8.8.8.8", "8.8.4.4"):
        return "Google"
    if "cloudflare" in low or target in ("1.1.1.1", "1.0.0.1"):
        return "Cloudflare"
    if "ui.com" in low or "ubnt" in low:
        return "UniFi"
    return clean_text(target, 32) or "WAN"


def _parse_classic_health(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_sub = {str(r.get("subsystem") or "").lower(): r for r in rows if isinstance(r, dict)}
    wan = by_sub.get("wan") or {}
    www = by_sub.get("www") or {}
    lan = by_sub.get("lan") or {}

    isp_name = clean_text(str(wan.get("isp_name") or wan.get("isp_organization") or ""), 80)
    wan_ip = clean_text(str(wan.get("wan_ip") or ""), 64)
    wan_status = clean_text(str(wan.get("status") or www.get("status") or ""), 32).lower()
    lan_ip = clean_text(str(lan.get("lan_ip") or ""), 64)
    gw_name = clean_text(str(wan.get("gw_name") or ""), 120)

    rx_bytes_s = _float_or_none(wan.get("rx_bytes-r"))
    tx_bytes_s = _float_or_none(wan.get("tx_bytes-r"))
    if rx_bytes_s is None:
        rx_bytes_s = _float_or_none(www.get("rx_bytes-r"))
    if tx_bytes_s is None:
        tx_bytes_s = _float_or_none(www.get("tx_bytes-r"))
    rx_bps = (rx_bytes_s * 8.0) if rx_bytes_s is not None and rx_bytes_s >= 0 else None
    tx_bps = (tx_bytes_s * 8.0) if tx_bytes_s is not None and tx_bytes_s >= 0 else None

    availability_pct: float | None = None
    monitors: list[dict[str, Any]] = []
    uptime_stats = wan.get("uptime_stats")
    if isinstance(uptime_stats, dict):
        wan_stats = uptime_stats.get("WAN") or next(iter(uptime_stats.values()), None)
        if isinstance(wan_stats, dict):
            avail = _float_or_none(wan_stats.get("availability"))
            if avail is not None:
                availability_pct = round(max(0.0, min(100.0, avail)), 1)
            raw_mons = wan_stats.get("monitors")
            if isinstance(raw_mons, list):
                for mon in raw_mons[:4]:
                    if not isinstance(mon, dict):
                        continue
                    lat = _float_or_none(mon.get("latency_average"))
                    if lat is None:
                        lat = _float_or_none(mon.get("latency"))
                    target = clean_text(str(mon.get("target") or mon.get("name") or ""), 64)
                    if lat is not None and target:
                        monitors.append({
                            "label": _monitor_label(target),
                            "target": target,
                            "latency_ms": round(lat),
                        })

    latency_ms = _float_or_none(www.get("latency"))
    if latency_ms is None:
        latency_ms = _float_or_none(wan.get("latency"))
    if latency_ms is None and monitors:
        latency_ms = sum(m["latency_ms"] for m in monitors) / len(monitors)

    gw_stats = wan.get("gw_system-stats") if isinstance(wan.get("gw_system-stats"), dict) else {}
    cpu_pct = _float_or_none(gw_stats.get("cpu"))
    mem_pct = _float_or_none(gw_stats.get("mem"))
    uptime_sec = _int_or_none(gw_stats.get("uptime")) or _int_or_none(www.get("uptime"))

    return {
        "isp_name": isp_name,
        "ipv4": wan_ip,
        "status": wan_status,
        "availability_pct": availability_pct,
        "rx_bps": rx_bps,
        "tx_bps": tx_bps,
        "latency_ms": round(latency_ms) if latency_ms is not None else None,
        "monitors": monitors,
        "gw_name": gw_name,
        "lan_ip": lan_ip,
        "cpu_pct": round(cpu_pct, 1) if cpu_pct is not None else None,
        "memory_pct": round(mem_pct, 1) if mem_pct is not None else None,
        "uptime_sec": uptime_sec,
    }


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
        return int(value) if math.isfinite(value) else None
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

    async def _get_bytes(self, path: str, *, accept: str = "image/jpeg") -> tuple[bytes, str]:
        url = f"{self._base_url}{path}"
        headers = {"Accept": accept, "X-API-Key": self._api_key}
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
                ctype = (resp.headers.get("content-type") or "image/jpeg").split(";", 1)[0].strip().lower()
                if ctype not in ("image/jpeg", "image/png", "image/webp"):
                    ctype = "image/jpeg"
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
            raise UniFiError("provider", "UniFi returned an empty snapshot.")
        return bytes(buf), ctype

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

    async def _get_pages(self, path: str) -> list[dict[str, Any]]:
        """Read every page of an Integration API list, up to MAX_PAGES."""
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        offset = 0
        for _ in range(MAX_PAGES):
            payload = await self._get(f"{path}?offset={offset}&limit={PAGE_LIMIT}")
            page = _extract_list(payload)
            # Rows can shift between pages while we read, so an id may come back twice.
            fresh = [r for r in page if not r.get("id") or str(r["id"]) not in seen]
            seen.update(str(r["id"]) for r in fresh if r.get("id"))
            rows.extend(fresh)
            total = _int_or_none(payload.get("totalCount")) if isinstance(payload, dict) else None
            offset += len(page)
            if not fresh or total is None or offset >= total:
                break
        return rows

    async def devices(self, site_id: str) -> list[dict[str, Any]]:
        return await self._get_pages(f"/proxy/network/integration/v1/sites/{quote(site_id, safe='')}/devices")

    async def device_statistics(self, site_id: str, device_id: str) -> dict[str, Any]:
        data = await self._get(
            f"/proxy/network/integration/v1/sites/{quote(site_id, safe='')}"
            f"/devices/{quote(device_id, safe='')}/statistics/latest"
        )
        return data if isinstance(data, dict) else {}

    async def clients(self, site_id: str) -> list[dict[str, Any]]:
        return await self._get_pages(f"/proxy/network/integration/v1/sites/{quote(site_id, safe='')}/clients")

    async def classic_health(self, site_ref: str) -> list[dict[str, Any]]:
        return _extract_list(await self._get(f"/proxy/network/api/s/{quote(site_ref, safe='')}/stat/health"))

    async def classic_sysinfo(self, site_ref: str) -> list[dict[str, Any]]:
        return _extract_list(await self._get(f"/proxy/network/api/s/{quote(site_ref, safe='')}/stat/sysinfo"))

    async def protect_cameras(self) -> list[dict[str, Any]]:
        return [_sanitize_camera(c) for c in _extract_list(await self._get("/proxy/protect/integration/v1/cameras"))]

    async def protect_camera_snapshot(self, camera_id: str, *, high_quality: bool = False) -> tuple[bytes, str]:
        """A still from one camera. Protect answers 400 to highQuality=true for a camera without supportFullHdSnapshot
        (third-party ones), so that camera's standard still is returned instead."""
        path = f"/proxy/protect/integration/v1/cameras/{quote(camera_id, safe='')}/snapshot"
        if high_quality:
            try:
                return await self._get_bytes(f"{path}?highQuality=true")
            except UniFiError as err:
                if err.status != 400:
                    raise
        return await self._get_bytes(f"{path}?highQuality=false")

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
        """Collect a read-only overview snapshot of Network health, gateway telemetry, and Protect cameras."""
        sites = await self.sites()
        chosen = _pick_site(sites, default_site)
        site_id = clean_text(str((chosen or {}).get("id") or ""), 120)
        site_ref = clean_text(str((chosen or {}).get("internalReference") or default_site or "default"), 120)
        site_name = clean_text(str((chosen or {}).get("name") or (chosen or {}).get("internalReference") or default_site), 120)

        network_version = ""
        try:
            info = await self.network_info()
            network_version = clean_text(str(info.get("applicationVersion") or info.get("version") or ""), 64)
        except UniFiError as err:
            if err.kind == "auth":
                raise

        devices_online = 0
        devices_offline = 0
        devices_list: list[dict[str, Any]] = []
        client_count = 0
        clients_wired = 0
        clients_wireless = 0
        if site_id:
            devs = await self.devices(site_id)
            devices_list = [_sanitize_device(d) for d in devs]
            order = {"gateway": 0, "switch": 1, "ap": 2, "other": 3}
            devices_list.sort(key=lambda d: (order.get(d["kind"], 3), d["name"].casefold()))
            devices_online = sum(1 for d in devices_list if d["online"])
            devices_offline = len(devices_list) - devices_online
            clis = await self.clients(site_id)
            client_count = len(clis)
            for c in clis:
                wired = _client_is_wired(c)
                if wired is True:
                    clients_wired += 1
                elif wired is False:
                    clients_wireless += 1

        gateway = next((d for d in devices_list if d["kind"] == "gateway"), None)
        gw_stats: dict[str, Any] = {}
        if site_id and gateway and gateway.get("id"):
            try:
                gw_stats = await self.device_statistics(site_id, gateway["id"])
            except UniFiError:
                gw_stats = {}

        classic_health_data: dict[str, Any] = {}
        try:
            classic_health_data = _parse_classic_health(await self.classic_health(site_ref))
        except UniFiError:
            classic_health_data = {}

        classic_sys: dict[str, Any] = {}
        try:
            sys_rows = await self.classic_sysinfo(site_ref)
            if sys_rows:
                classic_sys = sys_rows[0]
        except UniFiError:
            classic_sys = {}

        protect_ok = True
        cameras: list[dict[str, Any]] = []
        try:
            cameras = await self.protect_cameras()
        except UniFiError as err:
            if err.kind == "auth":
                raise
            protect_ok = False

        uplink = gw_stats.get("uplink") if isinstance(gw_stats.get("uplink"), dict) else {}
        rx_bps = _float_or_none(uplink.get("rxRateBps"))
        tx_bps = _float_or_none(uplink.get("txRateBps"))
        if rx_bps is None:
            rx_bps = classic_health_data.get("rx_bps")
        if tx_bps is None:
            tx_bps = classic_health_data.get("tx_bps")
        rx_bytes = _int_or_none(uplink.get("rxBytes"))
        tx_bytes = _int_or_none(uplink.get("txBytes"))

        uptime_sec = _int_or_none(gw_stats.get("uptimeSec"))
        if uptime_sec is None:
            uptime_sec = classic_health_data.get("uptime_sec") or _int_or_none(classic_sys.get("uptime"))

        cpu_pct = _float_or_none(gw_stats.get("cpuUtilizationPct"))
        if cpu_pct is not None:
            cpu_pct = round(cpu_pct, 1)
        else:
            cpu_pct = classic_health_data.get("cpu_pct")

        memory_pct = _float_or_none(gw_stats.get("memoryUtilizationPct"))
        if memory_pct is not None:
            memory_pct = round(memory_pct, 1)
        else:
            memory_pct = classic_health_data.get("memory_pct")

        if not network_version:
            network_version = clean_text(str(classic_sys.get("version") or ""), 64)
        os_version = clean_text(
            str(classic_sys.get("console_display_version") or (gateway or {}).get("firmware_version") or ""),
            64,
        )
        console_name = (
            (gateway or {}).get("name")
            or classic_health_data.get("gw_name")
            or clean_text(str(classic_sys.get("hostname") or classic_sys.get("name") or ""), 120)
            or site_name
        )
        console_model = (gateway or {}).get("model") or clean_text(str(classic_sys.get("ubnt_device_type") or ""), 80)
        gateway_ip = (gateway or {}).get("ip") or classic_health_data.get("lan_ip") or self.host
        network_update_avail = classic_sys.get("update_available")
        network_up_to_date = (not network_update_avail) if isinstance(network_update_avail, bool) else None
        gateway_updatable = gateway["firmware_updatable"] if gateway else None
        os_up_to_date = (not gateway_updatable) if gateway_updatable is not None else None

        devices_updatable = sum(1 for d in devices_list if d["firmware_updatable"])
        devices_update_unknown = sum(1 for d in devices_list if d["firmware_updatable"] is None)
        topology = {
            "gateways": sum(1 for d in devices_list if d["kind"] == "gateway"),
            "switches": sum(1 for d in devices_list if d["kind"] == "switch"),
            "aps": sum(1 for d in devices_list if d["kind"] == "ap"),
            "other": sum(1 for d in devices_list if d["kind"] == "other"),
            "cameras": len(cameras),
            "clients": client_count,
            "clients_wired": clients_wired,
            "clients_wireless": clients_wireless,
        }

        wan = {
            "isp_name": classic_health_data.get("isp_name") or "",
            "status": classic_health_data.get("status") or "",
            "availability_pct": classic_health_data.get("availability_pct"),
            "ipv4": classic_health_data.get("ipv4") or "",
            "rx_bps": round(rx_bps, 1) if rx_bps is not None else None,
            "tx_bps": round(tx_bps, 1) if tx_bps is not None else None,
            "rx_bytes": rx_bytes,
            "tx_bytes": tx_bytes,
            "latency_ms": classic_health_data.get("latency_ms"),
            "monitors": classic_health_data.get("monitors") or [],
        }

        console = {
            "name": console_name,
            "model": console_model,
            "gateway_ip": gateway_ip,
            "uptime_sec": uptime_sec,
            "network_version": network_version,
            "network_up_to_date": network_up_to_date,
            "os_version": os_version,
            "os_up_to_date": os_up_to_date,
            "cpu_pct": cpu_pct,
            "memory_pct": memory_pct,
        }

        return {
            "site_id": site_id,
            "site_name": site_name,
            "site_count": len(sites),
            "devices_total": devices_online + devices_offline,
            "devices_online": devices_online,
            "devices_offline": devices_offline,
            "devices_updatable": devices_updatable,
            "devices_update_unknown": devices_update_unknown,
            "devices": devices_list[:64],
            "client_count": client_count,
            "protect_ok": protect_ok,
            "cameras": cameras,
            "camera_count": len(cameras),
            "doorbell_count": sum(1 for c in cameras if c["is_doorbell"]),
            "console": console,
            "topology": topology,
            "wan": wan,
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
