"""Offline tests for the strictly read-only UniFi HTTP & WebSocket client."""

from __future__ import annotations

import json
import ssl

import httpx
import pytest

from src.unifi.client import UniFiClient, UniFiError, parse_protect_event, stream_protect_events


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
