"""Offline route tests for /unifi: auth, required JSON bodies, key redaction, settings, probe, events, and test alert."""

from __future__ import annotations

import httpx
from fastapi import FastAPI

from src.unifi.routes import unifi_router
from src.unifi.service import UniFiService


def _app(svc: UniFiService, sync_calls: list[int] | None = None) -> FastAPI:
    app = FastAPI()

    async def sync() -> None:
        if sync_calls is not None:
            sync_calls.append(1)

    app.include_router(unifi_router(svc, sync_mcp=sync))
    return app


async def test_unifi_routes_key_settings_events_and_non_echo(vault, ledger):
    sync_calls: list[int] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/proxy/network/integration/v1/info":
            return httpx.Response(200, json={"applicationVersion": "10.0"})
        if req.url.path == "/proxy/network/integration/v1/sites":
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Home"}]})
        if req.url.path == "/proxy/network/integration/v1/sites/s1/devices":
            return httpx.Response(200, json={"data": [{"state": "ONLINE"}]})
        if req.url.path == "/proxy/network/integration/v1/sites/s1/clients":
            return httpx.Response(200, json={"data": [{}]})
        if req.url.path == "/proxy/protect/integration/v1/cameras":
            return httpx.Response(200, json=[{"id": "db1", "name": "Front Door", "featureFlags": {"isDoorbell": True}}])
        if req.url.path == "/proxy/protect/integration/v1/cameras/db1/snapshot":
            return httpx.Response(200, content=b"\xff\xd8\xff\xe0img", headers={"content-type": "image/jpeg"})
        return httpx.Response(404)

    svc = UniFiService(vault, ledger, env={}, transport=httpx.MockTransport(handler))
    app = _app(svc, sync_calls)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        st = (await c.get("/unifi/status")).json()
        assert st["configured"] is False and st["active"] is False

        # Required JSON body on POST routes
        assert (await c.post("/unifi/test-connection")).status_code == 422
        assert (await c.post("/unifi/refresh")).status_code == 422
        assert (await c.post("/unifi/test-alert")).status_code == 422
        assert (await c.post("/unifi/events/read-all")).status_code == 422

        # Malformed key never echoed in 422
        bad = "bad key with spaces secret123"
        r = await c.put("/unifi/key", json={"key": bad})
        assert r.status_code == 422 and bad not in r.text

        # Save key + host triggers sync
        r = await c.put("/unifi/key", json={"key": "valid-unifi-key-9999"})
        assert r.status_code == 200 and r.json()["key_hint"] == "9999" and "valid-unifi-key-9999" not in r.text
        r = await c.put("/unifi/settings", json={"host": "192.168.1.1", "doorbell_watch": False})
        assert r.status_code == 200 and r.json()["active"] is True
        assert len(sync_calls) == 2

        # Probe & refresh
        probe = (await c.post("/unifi/test-connection", json={})).json()["probe"]
        assert probe["network_ok"] is True and probe["protect_ok"] is True and probe["doorbell_count"] == 1
        refreshed = (await c.post("/unifi/refresh", json={})).json()
        assert refreshed["snapshot"]["devices_online"] == 1

        # Camera snapshot proxy
        snap_res = await c.get("/unifi/cameras/db1/snapshot")
        assert snap_res.status_code == 200
        assert snap_res.content == b"\xff\xd8\xff\xe0img"
        assert snap_res.headers["content-type"].startswith("image/jpeg")
        assert snap_res.headers["cache-control"] == "no-store"
        assert (await c.get("/unifi/cameras/missing/snapshot")).status_code == 404

        # Test alert + mark read
        ev = (await c.post("/unifi/test-alert", json={})).json()["event"]
        assert (await c.post("/unifi/test-alert", json={})).status_code == 429
        listed = (await c.get("/unifi/events")).json()
        assert listed["unread"] == 1 and listed["events"][0]["id"] == ev["id"]
        assert (await c.post(f"/unifi/events/{ev['id']}/read", json={})).json()["unread"] == 0
        assert (await c.post("/unifi/events/missing/read", json={})).status_code == 404

        # Delete key clears it
        deleted = (await c.delete("/unifi/key")).json()
        assert deleted["key_set"] is False
    await svc.close()


async def test_unifi_events_stream_signals_connected_after_subscribe(vault, ledger):
    import json

    svc = UniFiService(vault, ledger, env={})
    router = unifi_router(svc)
    [route] = [r for r in router.routes if r.path == "/unifi/events/stream"]
    resp = await route.endpoint()
    body = resp.body_iterator
    try:
        first = await anext(body)
        assert first == 'data: {"kind": "connected"}\n\n'
        # Queue is already registered when connected arrives
        svc._emit({"kind": "doorbell_ring", "id": "evt-1"})
        second = await anext(body)
        assert second.startswith("data: ")
        assert json.loads(second.removeprefix("data: ").strip()) == {"kind": "doorbell_ring", "id": "evt-1"}
    finally:
        await body.aclose()
    assert len(svc._subs) == 0
    await svc.close()
