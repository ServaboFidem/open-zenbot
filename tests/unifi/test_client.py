"""Offline tests for the strictly read-only UniFi HTTP & WebSocket client."""

from __future__ import annotations

import json
import ssl

import httpx
import pytest

from src.unifi.client import UniFiClient, UniFiError, _classify_device, parse_protect_event, stream_protect_events


async def test_client_probe_snapshot_and_api_key_header():
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        assert req.method == "GET"
        assert req.headers["X-API-Key"] == "secret-unifi-key"
        path = req.url.path
        if path == "/proxy/network/integration/v1/info":
            return httpx.Response(200, json={"applicationVersion": "10.0.1"})
        if path == "/proxy/network/integration/v1/sites":
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Home", "internalReference": "default"}]})
        if path == "/proxy/network/integration/v1/sites/s1/devices":
            return httpx.Response(200, json={"data": [{"state": "ONLINE"}, {"state": "OFFLINE"}]})
        if path == "/proxy/network/integration/v1/sites/s1/clients":
            return httpx.Response(200, json={"data": [{}, {}, {}]})
        if path == "/proxy/protect/integration/v1/cameras":
            return httpx.Response(
                200,
                json=[
                    {"id": "d1", "name": "Front\nDoor", "type": "UVC G4 Doorbell Pro", "state": "CONNECTED", "featureFlags": {"isDoorbell": True}},
                    {"id": "c1", "name": "Driveway", "model": "G5 Bullet", "isConnected": True},
                ],
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with UniFiClient("192.168.1.1", 443, "secret-unifi-key", transport=transport) as client:
        probe = await client.probe()
        assert probe["network_ok"] is True and probe["protect_ok"] is True
        assert probe["site_count"] == 1 and probe["camera_count"] == 2 and probe["doorbell_count"] == 1
        snap = await client.snapshot("default")
        assert snap["devices_online"] == 1 and snap["devices_offline"] == 1
        assert snap["client_count"] == 3
        assert snap["cameras"][0]["name"] == "Front Door" and snap["cameras"][0]["is_doorbell"] is True
        assert snap["cameras"][1]["is_doorbell"] is False

    assert all("secret-unifi-key" not in str(r.url) for r in seen)


async def test_client_network_only_console_and_auth_tls_errors():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.startswith("/proxy/protect/"):
            return httpx.Response(404)
        if req.url.path == "/proxy/network/integration/v1/info":
            return httpx.Response(200, json={"version": "9.0"})
        return httpx.Response(200, json={"data": [{"id": "s1", "name": "Default"}]})

    async with UniFiClient("192.168.1.1", 443, "key-1", transport=httpx.MockTransport(handler)) as client:
        probe = await client.probe()
        assert probe["network_ok"] is True and probe["protect_ok"] is False and probe["protect_error"] == "not_found"

    def bad_auth(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    async with UniFiClient("192.168.1.1", 443, "bad-key", transport=httpx.MockTransport(bad_auth)) as client:
        with pytest.raises(UniFiError) as exc:
            await client.probe()
        assert exc.value.kind == "auth"

    def tls_fail(req: httpx.Request) -> httpx.Response:
        raise ssl.SSLError(1, "bad cert")

    async with UniFiClient("192.168.1.1", 443, "key-1", transport=httpx.MockTransport(tls_fail)) as client:
        with pytest.raises(UniFiError) as exc:
            await client.network_info()
        assert exc.value.kind == "tls"


def test_parse_protect_event_handles_v1_envelope_and_flat():
    ev = parse_protect_event({
        "type": "add",
        "item": {"id": "e1", "type": "ring", "device": "cam-1", "start": 1700000000000, "smartDetectTypes": ["person"]},
    })
    assert ev is not None
    assert ev.event_id == "e1" and ev.action == "add" and ev.event_type == "ring"
    assert ev.device_id == "cam-1" and ev.occurred_at_ms == 1700000000000
    assert ev.smart_detect_types == ["person"]

    flat = parse_protect_event({"id": "e2", "type": "motion", "cameraId": "cam-2", "timestamp": 1700000001000})
    assert flat is not None and flat.device_id == "cam-2" and flat.event_type == "motion"
    assert parse_protect_event({"foo": "bar"}) is None


async def test_stream_protect_events_yields_valid_dicts_only():
    captured: dict = {}

    class FakeWS:
        def __init__(self, items):
            self._items = iter(items)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def __aiter__(self):
            return self

        async def __anext__(self):
            try:
                return next(self._items)
            except StopIteration:
                raise StopAsyncIteration

    def fake_connect(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return FakeWS(["not-json", "[]", json.dumps({"type": "add", "item": {"type": "ring", "id": "r1"}})])

    connected = []
    out = [
        frame
        async for frame in stream_protect_events(
            "192.168.1.1",
            443,
            "ws-key",
            verify_ssl=False,
            tls_server_name="unifi.local",
            ws_connect=fake_connect,
            on_connected=lambda: connected.append(True),
        )
    ]
    assert connected == [True]
    assert captured["url"] == "wss://192.168.1.1:443/proxy/protect/integration/v1/subscribe/events"
    assert captured["kwargs"]["additional_headers"] == {"X-API-Key": "ws-key"}
    assert captured["kwargs"]["server_hostname"] == "unifi.local"
    assert len(out) == 1 and out[0]["item"]["id"] == "r1"


async def test_snapshot_enriches_console_topology_wan_and_handles_missing_classic():
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/proxy/network/integration/v1/info":
            return httpx.Response(200, json={"applicationVersion": "11.2.51"})
        if path == "/proxy/network/integration/v1/sites":
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Home", "internalReference": "default"}]})
        if path == "/proxy/network/integration/v1/sites/s1/devices":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "gw1",
                            "name": "581 Chestershire UDM",
                            "model": "UDM Pro",
                            "ipAddress": "192.168.1.1",
                            "state": "ONLINE",
                            "firmwareVersion": "6.1.13",
                            "firmwareUpdatable": False,
                            "features": ["gateway", "switching"],
                        },
                        {
                            "id": "sw1",
                            "name": "Core Switch",
                            "model": "USW Pro 24",
                            "ipAddress": "192.168.1.2",
                            "state": "ONLINE",
                            "firmwareVersion": "7.1.0",
                            "firmwareUpdatable": True,
                            "features": ["switching"],
                        },
                        {
                            "id": "ap1",
                            "name": "Living Room AP",
                            "model": "U6 Pro",
                            "ipAddress": "192.168.1.10",
                            "state": "ONLINE",
                            "features": ["accessPoint"],
                        },
                    ]
                },
            )
        if path == "/proxy/network/integration/v1/sites/s1/devices/gw1/statistics/latest":
            return httpx.Response(
                200,
                json={
                    "uptimeSec": 115461,
                    "cpuUtilizationPct": 14.2,
                    "memoryUtilizationPct": 52.8,
                    "uplink": {"rxRateBps": 5_320_000, "txRateBps": 66_300, "rxBytes": 2_000_000_000_000, "txBytes": 150_000_000_000},
                },
            )
        if path == "/proxy/network/integration/v1/sites/s1/clients":
            return httpx.Response(
                200,
                json={"data": [{"type": "WIRED"}, {"type": "WIRELESS"}, {"type": "WIRELESS"}]},
            )
        if path == "/proxy/network/api/s/default/stat/health":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "subsystem": "wan",
                            "status": "ok",
                            "isp_name": "Breezeline",
                            "wan_ip": "65.60.181.122",
                            "uptime_stats": {
                                "WAN": {
                                    "availability": 100,
                                    "monitors": [
                                        {"target": "www.microsoft.com", "latency_average": 20},
                                        {"target": "www.google.com", "latency_average": 19},
                                        {"target": "1.1.1.1", "latency_average": 24},
                                    ],
                                }
                            },
                        }
                    ]
                },
            )
        if path == "/proxy/network/api/s/default/stat/sysinfo":
            return httpx.Response(200, json={"data": [{"console_display_version": "6.1.13", "update_available": False}]})
        if path == "/proxy/protect/integration/v1/cameras":
            return httpx.Response(200, json=[{"id": "c1", "name": "Porch", "state": "CONNECTED"}])
        return httpx.Response(404)

    async with UniFiClient("192.168.1.1", 443, "key-1", transport=httpx.MockTransport(handler)) as client:
        snap = await client.snapshot("default")

    assert snap["console"]["name"] == "581 Chestershire UDM"
    assert snap["console"]["gateway_ip"] == "192.168.1.1"
    assert snap["console"]["uptime_sec"] == 115461
    assert snap["console"]["network_version"] == "11.2.51"
    assert snap["console"]["os_version"] == "6.1.13"
    assert snap["console"]["cpu_pct"] == 14.2
    assert snap["console"]["memory_pct"] == 52.8
    assert snap["devices_updatable"] == 1
    assert snap["topology"] == {
        "gateways": 1,
        "switches": 1,
        "aps": 1,
        "other": 0,
        "cameras": 1,
        "clients": 3,
        "clients_wired": 1,
        "clients_wireless": 2,
    }
    assert snap["wan"]["isp_name"] == "Breezeline"
    assert snap["wan"]["ipv4"] == "65.60.181.122"
    assert snap["wan"]["availability_pct"] == 100.0
    assert snap["wan"]["rx_bps"] == 5_320_000.0
    assert snap["wan"]["tx_bps"] == 66_300.0
    assert [m["label"] for m in snap["wan"]["monitors"]] == ["Microsoft", "Google", "Cloudflare"]

    # Classic endpoints returning 401/403 must not break the v1 snapshot
    def v1_only(req: httpx.Request) -> httpx.Response:
        if req.url.path.startswith("/proxy/network/api/"):
            return httpx.Response(401)
        return handler(req)

    async with UniFiClient("192.168.1.1", 443, "key-1", transport=httpx.MockTransport(v1_only)) as client:
        snap_v1 = await client.snapshot("default")
    assert snap_v1["console"]["name"] == "581 Chestershire UDM"
    assert snap_v1["wan"]["rx_bps"] == 5_320_000.0
    assert snap_v1["wan"]["isp_name"] == ""


async def test_protect_camera_snapshot_returns_jpeg_and_handles_not_found():
    fake_jpg = b"\xff\xd8\xff\xe0test-jpeg"

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.method == "GET"
        assert req.headers["X-API-Key"] == "secret-snap-key"
        assert "secret-snap-key" not in str(req.url)
        if req.url.path == "/proxy/protect/integration/v1/cameras/cam-1/snapshot":
            assert req.url.params.get("highQuality") == "false"
            return httpx.Response(200, content=fake_jpg, headers={"content-type": "image/jpeg"})
        return httpx.Response(404)

    async with UniFiClient("192.168.1.1", 443, "secret-snap-key", transport=httpx.MockTransport(handler)) as client:
        raw, ctype = await client.protect_camera_snapshot("cam-1")
        assert raw == fake_jpg and ctype == "image/jpeg"
        with pytest.raises(UniFiError) as exc:
            await client.protect_camera_snapshot("missing")
        assert exc.value.kind == "not_found"


async def test_large_snapshot_falls_back_when_the_camera_has_no_full_hd():
    """A camera without supportFullHdSnapshot (third-party ones) answers 400 to highQuality=true."""
    asked: list[tuple[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        cam, hq = req.url.path.split("/")[-2], req.url.params["highQuality"]
        asked.append((cam, hq))
        if cam == "busy":
            return httpx.Response(503)
        if hq == "true" and cam != "full-hd":
            return httpx.Response(400, json={"error": "Camera does not support full HD snapshot", "name": "BAD_REQUEST"})
        if cam == "broken":
            return httpx.Response(400)
        return httpx.Response(200, content=f"{cam}-{hq}".encode(), headers={"content-type": "image/jpeg"})

    async with UniFiClient("192.168.1.1", 443, "key-1", transport=httpx.MockTransport(handler)) as client:
        assert await client.protect_camera_snapshot("full-hd", high_quality=True) == (b"full-hd-true", "image/jpeg")
        assert await client.protect_camera_snapshot("onvif", high_quality=True) == (b"onvif-false", "image/jpeg")
        for cam, status in (("busy", 503), ("broken", 400)):
            with pytest.raises(UniFiError) as exc:
                await client.protect_camera_snapshot(cam, high_quality=True)
            assert exc.value.status == status
    # only a 400 is asked again, and only once
    assert asked == [("full-hd", "true"), ("onvif", "true"), ("onvif", "false"), ("busy", "true"),
                     ("broken", "true"), ("broken", "false")]


def _console(devices=None, clients=None, *, health=None, seen=None):
    """A console that pages like the Integration API: default limit 25, maximum 200, totalCount in the envelope."""
    lists = {"devices": devices or [], "clients": clients or []}

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if seen is not None:
            seen.append(req)
        if path == "/proxy/network/integration/v1/sites":
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Home", "internalReference": "default"}]})
        for name, rows in lists.items():
            if path == f"/proxy/network/integration/v1/sites/s1/{name}":
                offset = int(req.url.params.get("offset", 0))
                limit = int(req.url.params.get("limit", 25))
                if limit > 200:
                    return httpx.Response(400)
                page = rows[offset:offset + limit]
                return httpx.Response(
                    200, json={"offset": offset, "limit": limit, "count": len(page), "totalCount": len(rows), "data": page}
                )
        if path.endswith("/devices/gw1/statistics/latest"):
            return httpx.Response(200, json={"uptimeSec": 60})
        if path == "/proxy/network/api/s/default/stat/health" and health is not None:
            return httpx.Response(200, content=json.dumps({"data": health}))
        if path == "/proxy/protect/integration/v1/cameras":
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    return UniFiClient("192.168.1.1", 443, "key-1", transport=httpx.MockTransport(handler))


async def test_snapshot_reads_every_page_of_devices_and_clients():
    devices = [{"id": f"sw{i}", "name": f"Switch {i}", "features": ["switching"], "state": "ONLINE"} for i in range(230)]
    devices.append({"id": "gw1", "name": "Gateway", "features": ["gateway"], "state": "ONLINE"})
    clients = [{"id": f"c{i}", "type": "WIRED" if i < 210 else "WIRELESS"} for i in range(450)]
    async with _console(devices, clients) as client:
        snap = await client.snapshot("default")
    assert snap["devices_total"] == 231 and snap["topology"]["switches"] == 230
    assert snap["client_count"] == 450
    assert snap["topology"]["clients_wired"] == 210 and snap["topology"]["clients_wireless"] == 240
    # The gateway sits on the second page; its statistics are still read.
    assert snap["console"]["uptime_sec"] == 60


async def test_paging_stops_when_a_console_ignores_offset():
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, json={"totalCount": 1000, "data": [{"id": "a"}, {"id": "b"}]})

    async with UniFiClient("192.168.1.1", 443, "key-1", transport=httpx.MockTransport(handler)) as client:
        rows = await client.clients("s1")
    assert [r["id"] for r in rows] == ["a", "b"]
    assert len(calls) == 2


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-inf", float("nan"), float("inf"), pytest.param(10**400, id="huge")])
async def test_non_finite_telemetry_is_unknown_not_a_failed_snapshot(bad):
    health = [
        {"subsystem": "wan", "status": "ok", "rx_bytes-r": bad, "gw_system-stats": {"cpu": bad, "uptime": bad}},
        {"subsystem": "www", "latency": bad},
    ]
    async with _console(health=health) as client:
        snap = await client.snapshot("default")
    assert snap["wan"]["latency_ms"] is None and snap["wan"]["rx_bps"] is None
    assert snap["console"]["cpu_pct"] is None


@pytest.mark.parametrize(
    ("dev", "kind"),
    [
        ({"model": "UHDIW", "name": "IW HD", "features": ["switching"]}, "ap"),
        ({"model": "U6-IW", "features": {"switching": True}}, "ap"),
        ({"model": "X", "features": ["accessPoint", "switching"]}, "ap"),
        ({"model": "X", "features": {"accessPoint": True, "switching": True}}, "ap"),
        ({"model": "USW Lite 8", "features": ["switching"]}, "switch"),
        ({"model": "USW Lite 8", "name": "In-wall IW closet", "features": ["switching"]}, "switch"),
        ({"model": "UDR", "features": ["gateway", "accessPoint", "switching"]}, "gateway"),
    ],
)
def test_classify_device_separates_in_wall_aps_from_switches(dev, kind):
    assert _classify_device(dev) == kind


async def test_unmeasured_wan_and_firmware_stay_unknown():
    devices = [
        {"id": "gw1", "name": "Gateway", "features": ["gateway"], "state": "ONLINE"},
        {"id": "ap1", "name": "AP", "features": ["accessPoint"], "state": "ONLINE", "firmwareUpdatable": False},
    ]
    async with _console(devices) as client:
        snap = await client.snapshot("default")
    assert snap["wan"]["status"] == ""
    assert snap["console"]["os_up_to_date"] is None
    assert [d["firmware_updatable"] for d in snap["devices"]] == [None, False]
    assert snap["devices_updatable"] == 0 and snap["devices_update_unknown"] == 1
