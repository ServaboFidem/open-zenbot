"""Offline tests for UniFiService: MCP config, Protect doorbell watcher, cooldown, stale filter, Sonos & Telnyx dispatch."""

from __future__ import annotations

from types import SimpleNamespace
from pathlib import Path

import httpx
import pytest

from src.unifi.service import UniFiService


def _fake_transport():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/proxy/protect/integration/v1/cameras":
            return httpx.Response(200, json=[{"id": "db-1", "name": "Front Porch", "featureFlags": {"isDoorbell": True}, "state": "CONNECTED"}])
        if req.url.path == "/proxy/network/integration/v1/sites":
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Home"}]})
        if req.url.path == "/proxy/network/integration/v1/sites/s1/devices":
            return httpx.Response(200, json={"data": [{"state": "ONLINE"}]})
        if req.url.path == "/proxy/network/integration/v1/sites/s1/clients":
            return httpx.Response(200, json={"data": [{}, {}]})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_mcp_server_config_is_strictly_read_only_discovery(vault: Path, ledger):
    svc = UniFiService(vault, ledger, env={})
    assert svc.mcp_server_config() is None

    svc_on = UniFiService(
        vault,
        ledger,
        env={"UNIFI_API_KEY": "my-secret-unifi-key", "UNIFI_LOCAL_HOST": "192.168.1.1"},
        transport=_fake_transport(),
    )
    cfg = svc_on.mcp_server_config()
    assert cfg is not None
    assert cfg.name == "unifi" and cfg.command == "uvx" and cfg.args == ["unifi-mcp-server==0.16.0"]
    assert cfg.env["UNIFI_API_TYPE"] == "local"
    assert cfg.env["UNIFI_READ_ONLY"] == "true"
    assert cfg.env["UNIFI_STDIO_ROLE"] == "viewer"
    assert cfg.env["UNIFI_TOOL_MODE"] == "discovery"
    assert cfg.env["UNIFI_LOCAL_HOST"] == "192.168.1.1"
    assert cfg.env["UNIFI_API_KEY"] == "my-secret-unifi-key"


async def test_doorbell_ring_dispatches_sse_sonos_clamped_and_sms_with_cooldown(vault: Path, ledger):
    now = [1_700_000_000.0]
    mono = [100.0]
    announced: list[tuple] = []
    sms_sent: list[tuple] = []

    sonos = SimpleNamespace(
        settings=SimpleNamespace(enabled=True, max_volume=35),
        rooms=[SimpleNamespace(name="Kitchen")],
    )

    async def fake_say(text: str) -> bytes:
        return f"WAV:{text}".encode()

    async def fake_announce(names, wav: bytes, volume: int):
        announced.append((names, wav.decode(), volume))

    async def fake_sms(key: str, kind: str, text: str) -> tuple[bool, str]:
        sms_sent.append((key, kind, text))
        return True, "sent"

    svc = UniFiService(
        vault,
        ledger,
        env={"UNIFI_API_KEY": "secret-key-1234", "UNIFI_LOCAL_HOST": "192.168.1.1"},
        transport=_fake_transport(),
        say=fake_say,
        announce=fake_announce,
        sonos=sonos,
        speech_ready=lambda: True,
        send_sms=fake_sms,
        sms_ready=lambda: True,
        clock=lambda: now[0],
        mono=lambda: mono[0],
    )
    await svc.update_settings(doorbell_watch=False, sonos_volume=80, cooldown_seconds=30, sonos_speakers=["Kitchen"])
    svc.cameras = await svc.refresh_cameras()
    q = svc.subscribe()

    # Stale event (>120s old) is ignored
    await svc._handle_frame({
        "type": "add",
        "item": {"id": "old-1", "type": "ring", "device": "db-1", "start": int((now[0] - 200) * 1000)},
    })
    assert svc.store.recent() == []

    # Fresh event dispatches across all channels; Sonos clamped 80 -> 35 ceiling
    await svc._handle_frame({
        "type": "add",
        "item": {"id": "ring-1", "type": "ring", "device": "db-1", "start": int((now[0] - 1) * 1000)},
    })
    await svc.settle()
    first = q.get_nowait()
    assert first["id"] == "ring-1" and first["device_name"] == "Front Porch"
    assert announced == [(["Kitchen"], "WAV:Someone is at the Front Porch.", 35)]
    assert sms_sent == [("unifi:ring:ring-1", "doorbell", "Doorbell rang at Front Porch.")]
    stored = svc.store.get("ring-1")
    assert stored is not None and stored["channels"]["sonos"] == "sent" and stored["channels"]["sms"] == "sent"

    # Ring within cooldown window is ignored
    mono[0] += 10.0
    await svc._handle_frame({
        "type": "add",
        "item": {"id": "ring-2", "type": "ring", "device": "db-1", "start": int(now[0] * 1000)},
    })
    await svc.settle()
    assert svc.store.get("ring-2") is None

    # Test alert is rate limited to 10s
    alert = await svc.test_alert()
    await svc.settle()
    assert alert["metadata"]["test"] is True
    with pytest.raises(PermissionError):
        await svc.test_alert()
    svc.unsubscribe(q)
    await svc.close()


async def test_telnyx_send_alert_enforces_dedupe_and_daily_cap(vault: Path, ledger):
    import json
    from datetime import datetime
    from src.telnyx.service import DAILY_CAP, TelnyxService
    from src.telnyx.settings import TelnyxKeys, TelnyxNumber
    from src.vault_settings import settings_dir

    sent_payloads: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        sent_payloads.append(json.loads(req.content))
        return httpx.Response(200, json={"data": {"id": f"msg-{len(sent_payloads)}"}})

    settings_dir(vault).mkdir(parents=True, exist_ok=True)
    (settings_dir(vault) / "telnyx_texts.json").write_text(
        json.dumps({"phone": "+15551234567", "before": True, "rundown": False, "lead_minutes": 15, "evening": "20:00"}),
        encoding="utf-8",
    )
    TelnyxKeys(api_key="KEY-TEST-12345").save(vault)
    TelnyxNumber(id="n1", phone="+15550001111", profile_id="p1").save(vault)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        svc = TelnyxService(vault, ledger, lambda: None, http=http)
        assert svc.alert_ready() is True
        now = datetime(2026, 12, 30, 12, 0, 0)
        ok, reason = await svc.send_alert("unifi:ring:1", "doorbell", "Doorbell rang https://evil.example/x", now=now)
        assert (ok, reason) == (True, "sent")
        assert "[link]" in sent_payloads[0]["text"]
        assert "evil.example" not in sent_payloads[0]["text"]

        # Duplicate key refused
        ok2, reason2 = await svc.send_alert("unifi:ring:1", "doorbell", "Repeat", now=now)
        assert (ok2, reason2) == (False, "duplicate")

        # Fill up daily cap and verify next alert is capped
        for i in range(2, DAILY_CAP + 1):
            ok_i, _ = await svc.send_alert(f"unifi:ring:{i}", "doorbell", f"Ring {i}", now=now)
            assert ok_i is True
        ok_cap, reason_cap = await svc.send_alert("unifi:ring:over", "doorbell", "Over cap", now=now)
        assert (ok_cap, reason_cap) == (False, "capped")


async def test_watcher_transitions_to_watching_before_any_frame_arrives(vault: Path, ledger):
    import asyncio

    opened = asyncio.Event()
    closed = asyncio.Event()

    class QuietWS:
        async def __aenter__(self):
            opened.set()
            return self

        async def __aexit__(self, *args):
            closed.set()
            return False

        def __aiter__(self):
            return self

        async def __anext__(self):
            await asyncio.Event().wait()

    svc = UniFiService(
        vault,
        ledger,
        env={"UNIFI_API_KEY": "secret-key-1234", "UNIFI_LOCAL_HOST": "192.168.1.1"},
        transport=_fake_transport(),
        ws_connect=lambda url, **kwargs: QuietWS(),
    )
    q = svc.subscribe()
    await svc.start()
    await asyncio.wait_for(opened.wait(), timeout=2.0)
    await asyncio.sleep(0.05)

    assert svc.watcher_state == "watching"
    assert svc.watcher_error == ""
    assert q.get_nowait() == {"kind": "watcher_state", "watcher_state": "watching", "watcher_error": ""}

    await svc.close()
    assert closed.is_set()
    assert svc.watcher_state == "off"
    svc.unsubscribe(q)


def _snapshot_service(vault: Path, ledger, uplink: dict, before_reply=None) -> UniFiService:
    async def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/proxy/network/integration/v1/sites":
            return httpx.Response(200, json={"data": [{"id": "s1", "name": "Home"}]})
        if path == "/proxy/network/integration/v1/sites/s1/devices":
            return httpx.Response(200, json={"data": [{"id": "gw1", "state": "ONLINE", "features": ["gateway"]}]})
        if path.endswith("/statistics/latest"):
            if before_reply is not None:
                await before_reply()
            return httpx.Response(200, json={"uplink": uplink})
        if path == "/proxy/protect/integration/v1/cameras":
            return httpx.Response(200, json=[{"id": "db-1", "name": "Porch"}])
        return httpx.Response(404 if "/clients" not in path else 200, json={"data": []})

    return UniFiService(
        vault,
        ledger,
        env={"UNIFI_API_KEY": "secret-key-1234", "UNIFI_LOCAL_HOST": "192.168.1.1"},
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.parametrize("patch", [{"host": "192.168.1.2"}, {"port": 8443}, {"default_site": "branch"}])
async def test_changing_console_or_site_drops_readings_from_the_old_one(vault: Path, ledger, patch):
    svc = _snapshot_service(vault, ledger, {"rxRateBps": 10, "txRateBps": 0})
    await svc.update_settings(doorbell_watch=False)
    await svc.refresh_snapshot()
    await svc.update_settings(cooldown_seconds=45)
    assert len(svc.throughput_history) == 1 and svc.last_snapshot is not None

    await svc.update_settings(**patch)
    assert svc.active is True
    assert svc.throughput_history == [] and svc.cameras == []
    assert svc.last_snapshot is None and svc.last_snapshot_at == ""


async def test_refresh_in_flight_across_a_site_change_is_not_recorded(vault: Path, ledger):
    async def switch_site() -> None:
        await svc.update_settings(default_site="branch")

    svc = _snapshot_service(vault, ledger, {"rxRateBps": 10, "txRateBps": 5}, before_reply=switch_site)
    await svc.update_settings(doorbell_watch=False)
    await svc.refresh_snapshot()
    assert svc.throughput_history == [] and svc.last_snapshot is None and svc.cameras == []


async def test_throughput_history_keeps_unknown_apart_from_zero(vault: Path, ledger):
    svc = _snapshot_service(vault, ledger, {"rxRateBps": 0})
    await svc.refresh_snapshot()
    assert [(s["rx_bps"], s["tx_bps"]) for s in svc.throughput_history] == [(0.0, None)]
