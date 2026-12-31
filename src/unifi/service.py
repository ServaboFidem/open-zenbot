"""The UniFi service: local console configuration, read-only MCP config, Protect doorbell watcher,
and multi-channel alert dispatch (desktop/in-app SSE, Sonos spoken announcement, Telnyx SMS, SQLite history)."""

from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.harness.mcp_client import ServerConfig
from src.memory.ledger import Kind, Ledger
from src.unifi.client import (
    UniFiClient,
    UniFiError,
    parse_protect_event,
    stream_protect_events,
)
from src.unifi.settings import (
    EVENTS_FILE,
    UniFiKeys,
    UniFiSettings,
    check_ca_file,
    check_cooldown,
    check_host,
    check_key,
    check_port,
    check_site,
    check_speakers,
    check_tls_server_name,
    check_volume,
    clean_text,
)
from src.unifi.store import UniFiEventStore
from src.vault_settings import settings_dir

log = logging.getLogger(__name__)

MCP_NAME = "unifi"
MCP_PACKAGE = "unifi-mcp-server==0.16.0"
MCP_TIMEOUT_S = 120.0
MCP_USE = (
    "Inspect the local UniFi Network and Protect console in strictly read-only discovery mode: "
    "sites, devices, clients, WiFi/SSIDs, RF channel planning, firewall/VPN posture, traffic/DPI, "
    "cameras, NVRs, sensors, and recent Protect events. Use health_check, search_tools, "
    "describe_tool, and call_read_tool."
)

MAX_EVENT_AGE_S = 120.0
KEEP_S = 30 * 86400.0
SNAPSHOT_FRESH_S = 60.0
THROUGHPUT_HISTORY_MAX = 30
TEST_ALERT_GAP_S = 10.0
BACKOFF_INITIAL_S = 2.0
BACKOFF_MAX_S = 60.0
AUTH_BACKOFF_S = 60.0
PRUNE_EVERY_S = 3600.0


def _iso_now(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_from_ms(ms: int | None, fallback_ts: float) -> str:
    if ms is None:
        return _iso_now(fallback_ts)
    try:
        return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return _iso_now(fallback_ts)


def _spoken_doorbell(device_name: str, is_test: bool) -> str:
    base = clean_text(device_name, 80) or "the front door"
    if is_test:
        return f"This is a test doorbell alert from {base}."
    return f"Someone is at the {base}."


def _sms_doorbell(device_name: str, is_test: bool) -> str:
    base = clean_text(device_name, 80) or "Doorbell"
    if is_test:
        return f"Test doorbell alert from ZenBot: {base}"
    return f"Doorbell rang at {base}."


class UniFiService:
    def __init__(
        self,
        vault_root: Path,
        ledger: Ledger,
        *,
        env: Mapping[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        ws_connect: Callable[..., Any] | None = None,
        say: Callable[[str], Awaitable[bytes]] | None = None,
        announce: Callable[[list[str] | None, bytes, int], Awaitable[Any]] | None = None,
        sonos: Any = None,
        speech_ready: Callable[[], bool] | None = None,
        send_sms: Callable[[str, str, str], Awaitable[tuple[bool, str]]] | None = None,
        sms_ready: Callable[[], bool] | None = None,
        clock: Callable[[], float] = time.time,
        mono: Callable[[], float] = time.monotonic,
        on_change: Callable[[bool], None] | None = None,
    ) -> None:
        self.vault_root = Path(vault_root)
        self.ledger = ledger
        self._env = env
        self._transport = transport
        self._ws_connect = ws_connect
        self._say = say
        self._announce = announce
        self._sonos = sonos
        self._speech_ready = speech_ready
        self._send_sms = send_sms
        self._sms_ready_fn = sms_ready
        self._clock = clock
        self._mono = mono
        self.on_change = on_change

        self.settings = UniFiSettings.load(self.vault_root)
        self.keys = UniFiKeys.load(self.vault_root)
        self.store = UniFiEventStore(settings_dir(self.vault_root) / EVENTS_FILE)
        # Register any effective .env key with the ledger/tool redactor at startup.
        self.keys.effective(self._env_map())

        self.watcher_state = "off"  # off | connecting | watching | unavailable | error
        self.watcher_error = ""
        self.cameras: list[dict[str, Any]] = []
        self.last_snapshot: dict[str, Any] | None = None
        self.last_snapshot_at = ""
        self._last_snapshot_mono: float | None = None
        self.throughput_history: list[dict[str, Any]] = []
        self._cooldowns: dict[str, float] = {}
        self._last_test_mono: float | None = None
        self._last_prune_ts = 0.0
        self._subs: list[asyncio.Queue[dict[str, Any]]] = []
        self._watch_task: asyncio.Task[Any] | None = None
        self._tasks: set[asyncio.Task[Any]] = set()
        self._gen = 0

    def __repr__(self) -> str:
        return "UniFiService()"

    def _env_map(self) -> Mapping[str, str]:
        return os.environ if self._env is None else self._env

    def _effective_key(self) -> tuple[str, str]:
        return self.keys.effective(self._env_map())

    def _effective_host(self) -> tuple[str, str]:
        return self.settings.effective_host(self._env_map())

    @property
    def configured(self) -> bool:
        key, _ = self._effective_key()
        host, _ = self._effective_host()
        return bool(key and host)

    @property
    def active(self) -> bool:
        return bool(self.settings.enabled and self.configured)

    def _scope(self) -> tuple[str, int, str]:
        """The console and site that live readings belong to."""
        env = self._env_map()
        host, _ = self.settings.effective_host(env)
        return host, self.settings.effective_port(env), self.settings.effective_site(env)

    def _log(self, event: str, **data: Any) -> None:
        self.ledger.append(Kind.unifi, "", "", event=event, **data)

    def _client(self) -> UniFiClient:
        env = self._env_map()
        key, _ = self.keys.effective(env)
        host, _ = self.settings.effective_host(env)
        if not key or not host:
            raise LookupError("Set your UniFi console host and API key first.")
        return UniFiClient(
            host=host,
            port=self.settings.effective_port(env),
            api_key=key,
            verify_ssl=self.settings.effective_verify_ssl(env),
            ca_file=self.settings.effective_ca_file(env),
            tls_server_name=self.settings.effective_tls_server_name(env),
            transport=self._transport,
        )

    def mcp_server_config(self) -> ServerConfig | None:
        """Build the strictly read-only stdio MCP config for enuno/unifi-mcp-server, or None when inactive."""
        if not self.active:
            return None
        env = self._env_map()
        key, _ = self.keys.effective(env)
        host, _ = self.settings.effective_host(env)
        verify = self.settings.effective_verify_ssl(env)
        ca_file = self.settings.effective_ca_file(env)
        tls_name = self.settings.effective_tls_server_name(env)
        mcp_env: dict[str, str] = {
            "UNIFI_API_KEY": key,
            "UNIFI_API_TYPE": "local",
            "UNIFI_LOCAL_HOST": host,
            "UNIFI_LOCAL_PORT": str(self.settings.effective_port(env)),
            "UNIFI_LOCAL_VERIFY_SSL": "true" if verify else "false",
            "UNIFI_DEFAULT_SITE": self.settings.effective_site(env),
            "UNIFI_READ_ONLY": "true",
            "UNIFI_STDIO_ROLE": "viewer",
            "UNIFI_TOOL_MODE": "discovery",
            "UNIFI_PROFILE": "all",
        }
        if ca_file:
            mcp_env["UNIFI_LOCAL_CA_FILE"] = ca_file
        if tls_name:
            mcp_env["UNIFI_LOCAL_TLS_SERVER_NAME"] = tls_name
        return ServerConfig(
            name=MCP_NAME,
            command="uvx",
            args=[MCP_PACKAGE],
            env=mcp_env,
            use=MCP_USE,
            timeout=MCP_TIMEOUT_S,
        )

    def _sonos_ready(self) -> bool:
        if self._sonos is None or self._announce is None or self._say is None:
            return False
        if not getattr(self._sonos.settings, "enabled", False):
            return False
        if not getattr(self._sonos, "rooms", None):
            return False
        if getattr(self._sonos.settings, "max_volume", 0) <= 0:
            return False
        if self._speech_ready is not None and not self._speech_ready():
            return False
        return True

    def _sms_ready(self) -> bool:
        if self._send_sms is None:
            return False
        if self._sms_ready_fn is None:
            return True
        return bool(self._sms_ready_fn())

    def _sonos_rooms(self) -> list[str]:
        if self._sonos is None:
            return []
        return sorted({r.name for r in getattr(self._sonos, "rooms", []) if getattr(r, "name", "")}, key=str.casefold)

    def _sonos_ceiling(self) -> int:
        if self._sonos is None:
            return 0
        return int(getattr(self._sonos.settings, "max_volume", 0))

    def status(self) -> dict[str, Any]:
        env = self._env_map()
        return {
            **self.settings.public(env),
            **self.keys.public(env),
            "configured": self.configured,
            "active": self.active,
            "watcher_state": self.watcher_state,
            "watcher_error": self.watcher_error,
            "unread_alerts": self.store.unread_count(kind="doorbell_ring"),
            "cameras": list(self.cameras),
            "snapshot": self.last_snapshot,
            "last_snapshot_at": self.last_snapshot_at,
            "throughput_history": list(self.throughput_history),
            "sonos_ready": self._sonos_ready(),
            "sms_ready": self._sms_ready(),
            "sonos_rooms": self._sonos_rooms(),
            "sonos_ceiling": self._sonos_ceiling(),
        }

    # -- settings & credentials -----------------------------------------------

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change(self.active)

    async def set_key(self, raw: object) -> dict[str, Any]:
        key = check_key(raw)
        next_keys = UniFiKeys(api_key=key)
        next_keys.save(self.vault_root)
        self.keys = next_keys
        self._log("key_saved")
        await self._restart_watcher()
        self._changed()
        return self.status()

    async def forget_key(self) -> dict[str, Any]:
        next_keys = UniFiKeys(api_key="")
        next_keys.save(self.vault_root)
        self.keys = next_keys
        self._log("key_forgotten")
        await self._restart_watcher()
        self._changed()
        return self.status()

    async def update_settings(self, **patch: Any) -> dict[str, Any]:
        cur = self.settings
        updates: dict[str, Any] = {}
        if "enabled" in patch and patch["enabled"] is not None:
            if not isinstance(patch["enabled"], bool):
                raise ValueError("enabled must be true or false.")
            updates["enabled"] = patch["enabled"]
        if "host" in patch:
            updates["host"] = check_host(patch["host"])
        if "port" in patch:
            updates["port"] = None if patch["port"] is None else check_port(patch["port"])
        if "verify_ssl" in patch:
            val = patch["verify_ssl"]
            if val is not None and not isinstance(val, bool):
                raise ValueError("verify_ssl must be true, false, or null.")
            updates["verify_ssl"] = val
        if "ca_file" in patch:
            updates["ca_file"] = check_ca_file(patch["ca_file"])
        if "tls_server_name" in patch:
            updates["tls_server_name"] = check_tls_server_name(patch["tls_server_name"])
        if "default_site" in patch:
            updates["default_site"] = check_site(patch["default_site"])
        for flag in ("doorbell_watch", "notify_desktop", "notify_sonos", "notify_sms"):
            if flag in patch and patch[flag] is not None:
                if not isinstance(patch[flag], bool):
                    raise ValueError(f"{flag} must be true or false.")
                updates[flag] = patch[flag]
        if "sonos_volume" in patch and patch["sonos_volume"] is not None:
            updates["sonos_volume"] = check_volume(patch["sonos_volume"])
        if "sonos_speakers" in patch:
            updates["sonos_speakers"] = check_speakers(patch["sonos_speakers"])
        if "cooldown_seconds" in patch and patch["cooldown_seconds"] is not None:
            updates["cooldown_seconds"] = check_cooldown(patch["cooldown_seconds"])

        old_scope = self._scope()
        candidate = replace(cur, **updates)
        candidate.save(self.vault_root)
        self.settings = candidate
        self._log("settings", enabled=candidate.enabled, doorbell_watch=candidate.doorbell_watch)
        if not self.active or self._scope() != old_scope:
            self.last_snapshot = None
            self.last_snapshot_at = ""
            self._last_snapshot_mono = None
            self.cameras = []
            self.throughput_history = []
        await self._restart_watcher()
        self._changed()
        return self.status()

    # -- live reads -----------------------------------------------------------

    async def test_connection(self) -> dict[str, Any]:
        async with self._client() as client:
            probe = await client.probe()
        if probe["protect_ok"]:
            try:
                async with self._client() as client:
                    self.cameras = await client.protect_cameras()
            except UniFiError:
                pass
        self._log(
            "probe",
            network_ok=probe["network_ok"],
            protect_ok=probe["protect_ok"],
            cameras=probe["camera_count"],
        )
        return {"probe": probe, "status": self.status()}

    async def refresh_snapshot(self) -> dict[str, Any]:
        if not self.active:
            raise LookupError("UniFi is not enabled and configured.")
        scope = self._scope()
        async with self._client() as client:
            snap = await client.snapshot(scope[2])
        if not self.active or self._scope() != scope:
            return snap  # The console or site changed while we were reading; do not keep the old one's data.
        self.last_snapshot = snap
        self.last_snapshot_at = _iso_now(self._clock())
        self._last_snapshot_mono = self._mono()
        wan = snap.get("wan") if isinstance(snap.get("wan"), dict) else {}
        rx_bps = wan.get("rx_bps")
        tx_bps = wan.get("tx_bps")
        if rx_bps is not None or tx_bps is not None:
            self.throughput_history.append({
                "ts": self.last_snapshot_at,
                # None is an unknown rate, drawn as a gap; zero is a measured idle link.
                "rx_bps": None if rx_bps is None else float(rx_bps),
                "tx_bps": None if tx_bps is None else float(tx_bps),
            })
            if len(self.throughput_history) > THROUGHPUT_HISTORY_MAX:
                self.throughput_history = self.throughput_history[-THROUGHPUT_HISTORY_MAX:]
        if snap.get("protect_ok"):
            self.cameras = list(snap.get("cameras") or [])
        self._log(
            "snapshot",
            devices_online=snap["devices_online"],
            devices_offline=snap["devices_offline"],
            clients=snap["client_count"],
            cameras=snap["camera_count"],
        )
        return snap

    async def ensure_snapshot(self) -> dict[str, Any]:
        if (
            self.last_snapshot is not None
            and self._last_snapshot_mono is not None
            and (self._mono() - self._last_snapshot_mono) < SNAPSHOT_FRESH_S
        ):
            return self.last_snapshot
        return await self.refresh_snapshot()

    async def refresh_cameras(self) -> list[dict[str, Any]]:
        if not self.active:
            return []
        async with self._client() as client:
            cams = await client.protect_cameras()
        self.cameras = cams
        return list(cams)

    async def camera_snapshot(self, camera_id: str, *, high_quality: bool = False) -> tuple[bytes, str]:
        if not self.active:
            raise LookupError("UniFi is not enabled and configured.")
        cid = str(camera_id or "").strip()
        if not cid or len(cid) > 120 or any(ch in cid for ch in ("/", "\\", " ", "\t", "\r", "\n")):
            raise ValueError("Invalid camera id.")
        async with self._client() as client:
            return await client.protect_camera_snapshot(cid, high_quality=high_quality)

    # -- Protect doorbell watcher --------------------------------------------

    async def start(self) -> None:
        self._changed()
        await self._restart_watcher()

    async def _restart_watcher(self) -> None:
        self._gen += 1
        if self._watch_task is not None:
            task, self._watch_task = self._watch_task, None
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        if not (self.active and self.settings.doorbell_watch):
            self.watcher_state = "off"
            self.watcher_error = ""
            return
        self.watcher_state = "connecting"
        self.watcher_error = ""
        gen = self._gen
        self._watch_task = asyncio.create_task(self._watch_loop(gen), name="unifi:protect-watch")

    def _set_watcher(self, state: str, error: str = "") -> None:
        changed = (state != self.watcher_state) or (error != self.watcher_error)
        self.watcher_state = state
        self.watcher_error = error
        if changed:
            self._emit({"kind": "watcher_state", "watcher_state": state, "watcher_error": error})

    async def _watch_loop(self, gen: int) -> None:
        backoff = BACKOFF_INITIAL_S
        try:
            while gen == self._gen and self.active and self.settings.doorbell_watch:
                env = self._env_map()
                key, _ = self.keys.effective(env)
                host, _ = self.settings.effective_host(env)
                if not key or not host:
                    self._set_watcher("off")
                    return
                port = self.settings.effective_port(env)
                verify_ssl = self.settings.effective_verify_ssl(env)
                ca_file = self.settings.effective_ca_file(env)
                tls_name = self.settings.effective_tls_server_name(env)

                self._set_watcher("connecting")
                try:
                    async with self._client() as client:
                        self.cameras = await client.protect_cameras()
                    self.watcher_error = ""
                except UniFiError as err:
                    if err.kind == "not_found":
                        self._set_watcher("unavailable", "not_found")
                        self._log("watcher_unavailable", error=err.kind)
                        return
                    self._set_watcher("error", err.kind)
                    wait = AUTH_BACKOFF_S if err.kind in ("auth", "forbidden") else backoff
                    backoff = min(backoff * 2, BACKOFF_MAX_S)
                    await asyncio.sleep(wait)
                    continue

                def mark_watching() -> None:
                    nonlocal backoff
                    if gen == self._gen:
                        backoff = BACKOFF_INITIAL_S
                        self._set_watcher("watching")

                try:
                    async for frame in stream_protect_events(
                        host,
                        port,
                        key,
                        verify_ssl=verify_ssl,
                        ca_file=ca_file,
                        tls_server_name=tls_name,
                        ws_connect=self._ws_connect,
                        on_connected=mark_watching,
                    ):
                        if gen != self._gen:
                            return
                        await self._handle_frame(frame)
                except asyncio.CancelledError:
                    raise
                except UniFiError as err:
                    if gen != self._gen:
                        return
                    self._set_watcher("error", err.kind)
                    log.warning("unifi protect stream failed: %s", err.kind)
                    wait = AUTH_BACKOFF_S if err.kind in ("auth", "forbidden") else backoff
                except Exception as exc:  # noqa: BLE001
                    if gen != self._gen:
                        return
                    self._set_watcher("error", type(exc).__name__)
                    log.warning("unifi protect stream failed: %s", type(exc).__name__)
                    wait = backoff
                else:
                    if gen == self._gen:
                        self._set_watcher("connecting")
                    wait = backoff
                backoff = min(backoff * 2, BACKOFF_MAX_S)
                await asyncio.sleep(wait)
        except asyncio.CancelledError:
            if gen == self._gen:
                self._set_watcher("off")
            raise

    async def _resolve_device_name(self, device_id: str) -> str:
        if device_id:
            for cam in self.cameras:
                if cam.get("id") == device_id:
                    return cam.get("name") or "Doorbell"
            try:
                cams = await self.refresh_cameras()
                for cam in cams:
                    if cam.get("id") == device_id:
                        return cam.get("name") or "Doorbell"
            except (UniFiError, LookupError):
                pass
        return "Doorbell"

    async def _handle_frame(self, frame: dict[str, Any]) -> None:
        ev = parse_protect_event(frame)
        if ev is None or ev.event_type.lower() != "ring":
            return
        now_ts = self._clock()
        if ev.occurred_at_ms is not None and (now_ts - (ev.occurred_at_ms / 1000.0)) > MAX_EVENT_AGE_S:
            return
        now_mono = self._mono()
        cool_key = ev.device_id or "default"
        prev = self._cooldowns.get(cool_key)
        if prev is not None and (now_mono - prev) < self.settings.cooldown_seconds:
            return
        device_name = await self._resolve_device_name(ev.device_id)
        event_id = ev.event_id or f"ring-{uuid.uuid4().hex}"
        summary = f"Doorbell rang at {device_name}."
        channels = {"desktop": "queued" if self.settings.notify_desktop else "off"}
        if not self.store.record(
            event_id,
            kind="doorbell_ring",
            device_id=ev.device_id,
            device_name=device_name,
            summary=summary,
            occurred_at=_iso_from_ms(ev.occurred_at_ms, now_ts),
            received_at=now_ts,
            channels=channels,
            metadata={"action": ev.action, "smart_detect_types": ev.smart_detect_types},
        ):
            return
        self._cooldowns[cool_key] = now_mono
        stored = self.store.get(event_id)
        if stored is not None:
            self._log("doorbell_ring", event_id=event_id)
            self._dispatch_doorbell_alert(stored, is_test=False)
        if now_ts - self._last_prune_ts >= PRUNE_EVERY_S:
            self._last_prune_ts = now_ts
            self.store.prune(now_ts - KEEP_S)

    # -- alert dispatch -------------------------------------------------------

    def _dispatch_doorbell_alert(self, event: dict[str, Any], *, is_test: bool) -> None:
        self._emit(event)
        if self.settings.notify_sonos:
            self._spawn(self._send_sonos_alert(event, is_test=is_test))
        else:
            self.store.update_channels(event["id"], {"sonos": "off"})
        if self.settings.notify_sms:
            self._spawn(self._send_sms_alert(event, is_test=is_test))
        else:
            self.store.update_channels(event["id"], {"sms": "off"})

    async def _send_sonos_alert(self, event: dict[str, Any], *, is_test: bool) -> None:
        if not self._sonos_ready():
            self.store.update_channels(event["id"], {"sonos": "unavailable"})
            return
        assert self._say is not None and self._announce is not None and self._sonos is not None
        ceiling = int(getattr(self._sonos.settings, "max_volume", 0))
        if ceiling <= 0:
            self.store.update_channels(event["id"], {"sonos": "volume_zero"})
            return
        volume = max(1, min(self.settings.sonos_volume, ceiling))
        text = _spoken_doorbell(event.get("device_name", ""), is_test)
        try:
            wav = await self._say(text)
            await self._announce(self.settings.sonos_speakers, wav, volume)
            outcome = "sent"
        except Exception as exc:  # noqa: BLE001
            log.warning("unifi sonos alert failed: %s", type(exc).__name__)
            outcome = "failed"
        self.store.update_channels(event["id"], {"sonos": outcome})
        self._log("alert_channel", channel="sonos", outcome=outcome, test=is_test)
        updated = self.store.get(event["id"])
        if updated is not None:
            self._emit(updated)

    async def _send_sms_alert(self, event: dict[str, Any], *, is_test: bool) -> None:
        if self._send_sms is None:
            self.store.update_channels(event["id"], {"sms": "unavailable"})
            return
        text = _sms_doorbell(event.get("device_name", ""), is_test)
        key = f"unifi:ring:{event['id']}"
        try:
            ok, reason = await self._send_sms(key, "doorbell", text)
            outcome = "sent" if ok else (reason or "failed")
        except Exception as exc:  # noqa: BLE001
            log.warning("unifi sms alert failed: %s", type(exc).__name__)
            outcome = "failed"
        self.store.update_channels(event["id"], {"sms": outcome})
        self._log("alert_channel", channel="sms", outcome=outcome, test=is_test)
        updated = self.store.get(event["id"])
        if updated is not None:
            self._emit(updated)

    async def test_alert(self) -> dict[str, Any]:
        now_mono = self._mono()
        if self._last_test_mono is not None and (now_mono - self._last_test_mono) < TEST_ALERT_GAP_S:
            raise PermissionError("Wait a few seconds between test doorbell alerts.")
        self._last_test_mono = now_mono
        now_ts = self._clock()
        doorbell = next((c for c in self.cameras if c.get("is_doorbell")), None)
        base_name = (doorbell or {}).get("name") or "Front Door"
        device_name = f"{clean_text(base_name, 80)} (Test)"
        event_id = f"test-{uuid.uuid4().hex}"
        channels = {"desktop": "queued" if self.settings.notify_desktop else "off"}
        self.store.record(
            event_id,
            kind="doorbell_ring",
            device_id=(doorbell or {}).get("id") or "test",
            device_name=device_name,
            summary=f"Test doorbell alert from {base_name}.",
            occurred_at=_iso_now(now_ts),
            received_at=now_ts,
            channels=channels,
            metadata={"test": True},
        )
        stored = self.store.get(event_id)
        assert stored is not None
        self._log("test_alert", event_id=event_id)
        self._dispatch_doorbell_alert(stored, is_test=True)
        return stored

    # -- SSE & lifecycle ------------------------------------------------------

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subs.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._subs = [s for s in self._subs if s is not q]

    def _emit(self, event: dict[str, Any]) -> None:
        for q in list(self._subs):
            q.put_nowait(event)

    def _spawn(self, coro: Awaitable[Any]) -> asyncio.Task[Any]:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if task.cancelled() or task.exception() is None:
            return
        log.warning("unifi alert task failed: %s", type(task.exception()).__name__)

    async def settle(self) -> None:
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
            await asyncio.sleep(0)

    async def close(self) -> None:
        self._gen += 1
        if self._watch_task is not None:
            task, self._watch_task = self._watch_task, None
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        await self.settle()
        self.watcher_state = "off"
