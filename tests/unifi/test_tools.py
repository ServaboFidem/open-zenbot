"""Offline tests for built-in read-only UniFi monitor tools."""

from __future__ import annotations

import json
import time

import httpx

from src.harness.tools import ToolRunner
from src.skills.catalog import Catalog
from src.unifi.service import UniFiService
from src.unifi.tools import CONTENT_NOTE, GROUP, NAMES, UniFiTools


async def test_unifi_tools_register_and_return_read_only_sanitized_json(vault, ledger, tmp_path):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/proxy/network/integration/v1/sites":
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Home"}]})
        if req.url.path == "/proxy/network/integration/v1/sites/s1/devices":
            return httpx.Response(200, json={"data": [{"state": "ONLINE"}]})
        if req.url.path == "/proxy/network/integration/v1/sites/s1/clients":
            return httpx.Response(200, json={"data": [{}, {}]})
        if req.url.path == "/proxy/protect/integration/v1/cameras":
            return httpx.Response(200, json=[{"id": "d1", "name": "Front Door", "featureFlags": {"isDoorbell": True}, "state": "CONNECTED"}])
        return httpx.Response(404)

    runner = ToolRunner(tmp_path)
    catalog = Catalog()

    inactive = UniFiService(vault, ledger, env={})
    tools_off = UniFiTools(inactive)
    assert tools_off.register(runner, catalog) is False
    assert all(n not in runner.names() for n in NAMES)

    active = UniFiService(
        vault,
        ledger,
        env={"UNIFI_API_KEY": "secret-1234", "UNIFI_LOCAL_HOST": "192.168.1.1"},
        transport=httpx.MockTransport(handler),
    )
    active.store.record(
        "r1",
        kind="doorbell_ring",
        device_id="d1",
        device_name="Front Door",
        summary="Doorbell rang at Front Door.",
        occurred_at="2026-12-30T05:00:00Z",
        received_at=time.time(),
        channels={"desktop": "queued"},
    )
    ut = UniFiTools(active)
    assert ut.register(runner, catalog) is True
    assert all(n in runner.names() for n in NAMES)
    assert any(e.ref == GROUP for e in catalog.mcps())

    st_raw = await ut.status()
    assert st_raw.startswith(CONTENT_NOTE)
    st = json.loads(st_raw.split("\n", 1)[1])
    assert st["snapshot"]["client_count"] == 2 and st["unread_alerts"] == 1

    cams_raw = await ut.cameras()
    assert cams_raw.startswith(CONTENT_NOTE)
    assert json.loads(cams_raw.split("\n", 1)[1])["cameras"][0]["is_doorbell"] is True

    hist_raw = ut.doorbell_history(limit=10)
    assert hist_raw.startswith(CONTENT_NOTE)
    hist = json.loads(hist_raw.split("\n", 1)[1])
    assert hist["returned"] == 1 and hist["events"][0]["id"] == "r1"
