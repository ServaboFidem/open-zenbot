"""The Webcam service: camera capture, local facial recognition, background presence watcher,
and welcome-back alerts (desktop/in-app SSE + optional local computer speaker greeting)."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.memory.ledger import Kind, Ledger
from src.vault_settings import settings_dir
from src.webcam.capture import (
    WebcamCamera,
    WebcamError,
    crop_face_thumbnail_b64,
    decode_image_bytes,
    draw_annotations,
    encode_jpeg,
)
from src.webcam.face import FaceEngine, match_embedding
from src.webcam.models import WebcamModels
from src.webcam.settings import (
    DB_FILE,
    DEFAULT_GREETING,
    WebcamSettings,
    check_away_after,
    check_cooldown,
    check_device_index,
    check_greeting,
    check_person_name,
    check_poll_interval,
    check_threshold,
    clean_text,
)
from src.webcam.store import WebcamStore

log = logging.getLogger(__name__)

KEEP_S = 30 * 86400.0
PRUNE_EVERY_S = 3600.0
TEST_GREETING_GAP_S = 10.0
SNAPSHOT_FRESH_S = 2.0
MAX_IMAGE_BYTES = 10 * 1024 * 1024
GREETING_KINDS = ("welcome_back", "first_today")


def _iso_now(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _default_local_now() -> datetime:
    return datetime.now().astimezone()


def time_of_day_context(local_dt: datetime) -> dict[str, Any]:
    """Classify the local system clock into a human-friendly time-of-day period."""
    hour = local_dt.hour
    if hour >= 23 or hour < 5:
        period, label = "late_night", "Up late"
    elif hour < 7:
        period, label = "early_morning", "Up early"
    elif hour < 12:
        period, label = "morning", "Morning"
    elif hour < 17:
        period, label = "afternoon", "Afternoon"
    elif hour < 21:
        period, label = "evening", "Evening"
    else:
        period, label = "night", "Night"
    return {
        "iso": local_dt.isoformat(timespec="seconds"),
        "date": local_dt.strftime("%Y-%m-%d"),
        "time": local_dt.strftime("%H:%M"),
        "hour": hour,
        "period": period,
        "label": label,
    }


def _format_greeting(
    template: str,
    name: str,
    *,
    period: str = "afternoon",
    first_today: bool = False,
    is_test: bool = False,
) -> str:
    who = clean_text(name, 60) or "there"
    using_default = clean_text(template, 160) in ("", DEFAULT_GREETING)
    if using_default:
        if first_today:
            if period == "late_night":
                text = f"You're up late, {who}!"
            elif period == "early_morning":
                text = f"You're up early, {who}! Good morning."
            elif period == "morning":
                text = f"Good morning, {who}!"
            elif period == "afternoon":
                text = f"Good afternoon, {who}!"
            else:
                text = f"Good evening, {who}!"
        else:
            if period == "late_night":
                text = f"Still up late, {who}? Welcome back."
            elif period == "early_morning":
                text = f"Welcome back, {who} — still early!"
            else:
                text = f"Welcome back, {who}!"
    else:
        try:
            text = template.format(name=who)
        except (AttributeError, KeyError, ValueError, IndexError):
            text = f"Welcome back, {who}!"
    if is_test:
        return f"Test greeting: {text}"
    return text


class WebcamService:
    def __init__(
        self,
        vault_root: Path,
        ledger: Ledger | None = None,
        *,
        camera: Any = None,
        face_engine: Any = None,
        models: WebcamModels | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        say: Callable[[str], Awaitable[bytes]] | None = None,
        speech_ready: Callable[[], bool] | None = None,
        profile: Callable[[], Any] | None = None,
        remember: Callable[[str, list[str]], Awaitable[Any]] | None = None,
        clock: Callable[[], float] = time.time,
        local_now: Callable[[], datetime] = _default_local_now,
        mono: Callable[[], float] = time.monotonic,
        on_change: Callable[[bool], None] | None = None,
    ) -> None:
        self.vault_root = Path(vault_root)
        self.ledger = ledger
        self.settings = WebcamSettings.load(self.vault_root)
        self.models = models or WebcamModels(self.vault_root, transport=transport, ledger=ledger)
        self.store = WebcamStore(settings_dir(self.vault_root) / DB_FILE)
        self._camera = camera or WebcamCamera()
        self._face_engine = face_engine or FaceEngine(self.models.yunet_path, self.models.sface_path)
        self._say = say
        self._speech_ready = speech_ready
        self._profile_fn = profile
        self._remember_fn = remember
        self._clock = clock
        self._local_now = local_now
        self._mono = mono
        self.on_change = on_change

        self.watcher_state = "off"  # off | watching | models_missing | error
        self.watcher_error = ""
        self.present_people: dict[str, dict[str, Any]] = {}
        self.unknown_faces = 0
        self.last_frame_at = ""
        self.last_detections: list[dict[str, Any]] = []
        self._last_annotated_jpeg: bytes | None = None
        self._last_raw_jpeg: bytes | None = None
        self._last_frame_mono: float | None = None
        self._last_greeted_mono: dict[str, float] = {}
        self._last_test_mono: float | None = None
        self._last_prune_ts = 0.0
        self._subs: list[asyncio.Queue[dict[str, Any]]] = []
        self._watch_task: asyncio.Task[Any] | None = None
        self._tasks: set[asyncio.Task[Any]] = set()
        self._gen = 0
        self._enabled_gen = 0

    def __repr__(self) -> str:
        return "WebcamService()"

    @property
    def active(self) -> bool:
        return bool(self.settings.enabled)

    def _speech_ok(self) -> bool:
        return bool(self._say and self._speech_ready and self._speech_ready())

    def _profile(self) -> Any:
        return self._profile_fn() if self._profile_fn is not None else None

    def list_memory_people(self) -> list[dict[str, Any]]:
        """List people registered in ZenBot's memory (`PeopleRegistry`), owner first."""
        prof = self._profile()
        if prof is None or getattr(prof, "people", None) is None:
            return []
        entries = prof.people.all()
        entries.sort(key=lambda e: (not bool(e.is_owner), e.name.casefold()))
        return [
            {
                "name": e.name,
                "aliases": list(e.aliases or []),
                "relation": e.relation or "",
                "tier": e.tier or "known",
                "is_owner": bool(e.is_owner),
            }
            for e in entries
        ]

    def _memory_entry(self, memory_person: str) -> dict[str, Any] | None:
        if not memory_person:
            return None
        prof = self._profile()
        if prof is None or getattr(prof, "people", None) is None:
            return {"name": memory_person, "relation": "", "is_owner": False, "aliases": []}
        entry = prof.people.find(memory_person)
        if entry is None:
            return {"name": memory_person, "relation": "", "is_owner": False, "aliases": []}
        return {
            "name": entry.name,
            "relation": entry.relation or "",
            "is_owner": bool(entry.is_owner),
            "aliases": list(entry.aliases or []),
        }

    def _resolve_memory_link(self, display_name: str, requested: str | None) -> str:
        """Resolve which `PeopleRegistry` person an enrolled face links to.

        - `requested is None`: auto-match by display_name/alias if present in `PeopleRegistry`.
        - `requested == ""`: explicitly unlinked.
        - `requested` non-empty: match existing entry or create one in `PeopleRegistry`.
        """
        prof = self._profile()
        people_reg = getattr(prof, "people", None) if prof is not None else None
        if requested is None:
            if people_reg is None:
                return ""
            found = people_reg.find(display_name)
            return found.name if found is not None else ""
        cleaned = clean_text(requested, 60)
        if not cleaned:
            return ""
        if people_reg is None:
            return cleaned
        found = people_reg.find(cleaned)
        if found is not None:
            return found.name
        created = people_reg.add(cleaned)
        return created.name

    def _recall_person_facts(self, memory_person: str, limit: int = 3) -> list[str]:
        """Read-only lookup of top recalled Hindsight/graph facts for a linked person."""
        if not memory_person:
            return []
        prof = self._profile()
        graph = getattr(prof, "graph", None) if prof is not None else None
        if graph is None:
            return []
        try:
            if hasattr(graph, "graph_context"):
                lines = graph.graph_context(memory_person, ["shared"], limit=limit, timeout=3.0)
                if lines:
                    return [str(x) for x in lines if x][:limit]
            if hasattr(graph, "search"):
                hits = graph.search(memory_person, ["shared"], limit=limit)
                fact_list = getattr(hits, "facts", hits)
                return [str(f.text) for f in fact_list if getattr(f, "text", None)][:limit]
        except Exception:  # noqa: BLE001 - never break detection if memory store is busy/offline
            return []
        return []

    async def _remember_milestone(self, text: str, memory_person: str) -> None:
        """Record a low-noise milestone fact in Hindsight when opt-in is enabled."""
        if not self.settings.remember_in_hindsight or not memory_person:
            return
        try:
            if self._remember_fn is not None:
                await self._remember_fn(text, [memory_person])
                return
            prof = self._profile()
            if prof is not None and hasattr(prof, "remember_shared"):
                await prof.remember_shared(
                    text,
                    bot_id="webcam",
                    source="webcam",
                    entities=[memory_person],
                    stores=["personal"],
                )
        except Exception as exc:  # noqa: BLE001 - e.g. OwnerUnknown or store unavailable
            log.debug("webcam hindsight milestone skipped: %s", type(exc).__name__)

    def list_people_enriched(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for p in self.store.list_people():
            mem = self._memory_entry(p.get("memory_person", ""))
            out.append({
                **p,
                "memory_is_owner": bool(mem["is_owner"]) if mem else False,
                "memory_relation": mem["relation"] if mem else "",
            })
        return out

    def _people_presence_summary(self, now_ts: float, today: str) -> list[dict[str, Any]]:
        people = self.store.list_people()
        states = self.store.all_presence_states()
        out: list[dict[str, Any]] = []
        for p in people:
            pid = p["id"]
            mp = str(p.get("memory_person") or "")
            mem = self._memory_entry(mp)
            live = self.present_people.get(pid)
            st = states.get(pid)
            mem_fields = {
                "memory_person": mp,
                "is_owner": bool(mem["is_owner"]) if mem else False,
                "relation": mem["relation"] if mem else "",
            }
            if live is not None:
                out.append({
                    "id": pid,
                    "name": p["name"],
                    "state": "present",
                    "confidence": live["confidence"],
                    "first_seen_today_at": st["first_seen_today_at"] if st and st["last_seen_date"] == today else live["first_seen_at"],
                    "last_seen_at": live["last_seen_at"],
                    "away_seconds": 0,
                    "sessions_today": st["sessions_today"] if st and st["last_seen_date"] == today else 1,
                    **mem_fields,
                })
            elif st is not None and st["last_seen_date"] == today:
                away_anchor = st["away_since_ts"] if st["away_since_ts"] is not None else st["last_seen_ts"]
                out.append({
                    "id": pid,
                    "name": p["name"],
                    "state": "away",
                    "confidence": 0.0,
                    "first_seen_today_at": st["first_seen_today_at"],
                    "last_seen_at": st["last_seen_at"],
                    "away_seconds": max(0, int(round(now_ts - away_anchor))),
                    "sessions_today": st["sessions_today"],
                    **mem_fields,
                })
            else:
                out.append({
                    "id": pid,
                    "name": p["name"],
                    "state": "not_seen_today",
                    "confidence": 0.0,
                    "first_seen_today_at": "",
                    "last_seen_at": st["last_seen_at"] if st else "",
                    "away_seconds": None,
                    "sessions_today": 0,
                    **mem_fields,
                })
        return out

    def status(self) -> dict[str, Any]:
        now_ts = self._clock()
        now_mono = self._mono()
        local_ctx = time_of_day_context(self._local_now())
        self._expire_absent(now_mono, now_ts)
        present = sorted(self.present_people.values(), key=lambda p: p["name"].casefold())
        return {
            "enabled": self.settings.enabled,
            "active": self.active,
            "models": self.models.status(),
            "watcher_state": self.watcher_state,
            "watcher_error": self.watcher_error,
            "settings": self.settings.to_dict(),
            "enrolled_count": self.store.people_count(),
            "local_time": local_ctx,
            "present": [
                {
                    "id": p["id"],
                    "name": p["name"],
                    "confidence": p["confidence"],
                    "first_seen_at": p["first_seen_at"],
                    "last_seen_at": p["last_seen_at"],
                }
                for p in present
            ],
            "people_presence": self._people_presence_summary(now_ts, local_ctx["date"]),
            "unknown_faces": self.unknown_faces,
            "last_frame_at": self.last_frame_at,
            "last_detections": self.last_detections,
            "unread_alerts": self.store.unread_count(kinds=GREETING_KINDS),
            "channels": {
                "desktop": self.settings.notify_desktop,
                "spoken": self.settings.notify_spoken,
                "speech_ready": self._speech_ok(),
            },
        }

    # --- Settings & lifecycle ---

    async def update_settings(self, **patch: Any) -> dict[str, Any]:
        s = replace(self.settings)
        if "enabled" in patch:
            if not isinstance(patch["enabled"], bool):
                raise ValueError("enabled must be a boolean.")
            s.enabled = patch["enabled"]
        if "presence_watch" in patch:
            if not isinstance(patch["presence_watch"], bool):
                raise ValueError("presence_watch must be a boolean.")
            s.presence_watch = patch["presence_watch"]
        if "notify_desktop" in patch:
            if not isinstance(patch["notify_desktop"], bool):
                raise ValueError("notify_desktop must be a boolean.")
            s.notify_desktop = patch["notify_desktop"]
        if "notify_spoken" in patch:
            if not isinstance(patch["notify_spoken"], bool):
                raise ValueError("notify_spoken must be a boolean.")
            s.notify_spoken = patch["notify_spoken"]
        if "remember_in_hindsight" in patch:
            if not isinstance(patch["remember_in_hindsight"], bool):
                raise ValueError("remember_in_hindsight must be a boolean.")
            s.remember_in_hindsight = patch["remember_in_hindsight"]
        for key, fn in (
            ("device_index", check_device_index),
            ("poll_interval_seconds", check_poll_interval),
            ("away_after_seconds", check_away_after),
            ("greeting_cooldown_seconds", check_cooldown),
            ("match_threshold", check_threshold),
            ("greeting_template", check_greeting),
        ):
            if key in patch:
                setattr(s, key, fn(patch[key]))
        was_enabled = self.settings.enabled
        s.save(self.vault_root)
        self.settings = s
        if s.enabled != was_enabled:
            self._enabled_gen += 1
        if self.on_change is not None:
            self.on_change(self.active)
        await self._reconcile_watcher()
        return self.status()

    async def start(self) -> None:
        await self._reconcile_watcher()

    async def close(self) -> None:
        self._gen += 1
        task, self._watch_task = self._watch_task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        tasks = list(self._tasks)
        self._tasks.clear()
        for t in tasks:
            if not t.done():
                t.cancel()
        for t in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t
        await self.models.close()
        self.watcher_state = "off"

    async def _reconcile_watcher(self) -> None:
        self._gen += 1
        gen = self._gen
        task, self._watch_task = self._watch_task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        if gen != self._gen:
            return
        if not self.settings.enabled or not self.settings.presence_watch:
            self.watcher_state = "off"
            self.watcher_error = ""
            return
        if not self.models.ready():
            self.watcher_state = "models_missing"
            self.watcher_error = "Download the face recognition models to start presence watching."
            return
        self.watcher_state = "watching"
        self.watcher_error = ""
        self._watch_task = asyncio.create_task(self._watch_loop(gen))

    async def _watch_loop(self, gen: int) -> None:
        while gen == self._gen and self.settings.enabled and self.settings.presence_watch:
            try:
                if not self.models.ready():
                    self.watcher_state = "models_missing"
                    self.watcher_error = "Face recognition models are not installed."
                else:
                    await self.detect_now()
                    self.watcher_state = "watching"
                    self.watcher_error = ""
            except WebcamError as err:
                self.watcher_state = "error"
                self.watcher_error = str(err)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.warning("webcam watcher tick failed: %s", type(exc).__name__)
                self.watcher_state = "error"
                self.watcher_error = "Could not read from the webcam."
            await asyncio.sleep(self.settings.poll_interval_seconds)

    # --- Devices & models ---

    async def list_devices(self) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._camera.list_devices)

    def start_model_download(self) -> dict[str, Any]:
        started = self.models.start_download()
        task = getattr(self.models, "_task", None)
        if started and task is not None:
            def _on_done(_t: Any) -> None:
                if self.models.ready() and self.settings.enabled and self.settings.presence_watch:
                    t = asyncio.create_task(self._reconcile_watcher())
                    self._tasks.add(t)
                    t.add_done_callback(self._tasks.discard)
            task.add_done_callback(_on_done)
        return {"started": started, "models": self.models.status()}

    async def remove_models(self) -> dict[str, Any]:
        ok = await self.models.remove()
        self._face_engine.reset()
        await self._reconcile_watcher()
        return {"removed": ok, "models": self.models.status()}

    # --- Detection, recognition, enrollment & snapshots ---

    def _expire_absent(
        self,
        now_mono: float,
        now_ts: float | None = None,
        *,
        exclude: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        away_s = float(self.settings.away_after_seconds)
        skip = exclude or set()
        expired = [
            (pid, info) for pid, info in list(self.present_people.items())
            if pid not in skip and (now_mono - float(info["last_seen_mono"])) >= away_s
        ]
        departed: list[dict[str, Any]] = []
        if not expired:
            return departed
        ts = self._clock() if now_ts is None else now_ts
        iso = _iso_now(ts)
        for pid, info in expired:
            self.present_people.pop(pid, None)
            self.store.mark_presence_away(pid, away_at=iso, away_ts=ts)
            ev_id = uuid.uuid4().hex[:16]
            self.store.record_event(
                ev_id,
                kind="person_away",
                person_id=pid,
                person_name=info["name"],
                summary=f"{info['name']} stepped away.",
                confidence=0.0,
                occurred_at=iso,
                received_at=ts,
                channels={"desktop": "off", "spoken": "off"},
                metadata={"away_after_seconds": self.settings.away_after_seconds},
            )
            departed.append({"id": pid, "name": info["name"], "away_at": iso})
        return departed

    def _prune_if_due(self, now_ts: float) -> None:
        if now_ts - self._last_prune_ts >= PRUNE_EVERY_S:
            self._last_prune_ts = now_ts
            self.store.prune_older_than(now_ts - KEEP_S)

    async def detect_now(self) -> dict[str, Any]:
        """Capture a live frame, run YuNet+SFace recognition, update presence state, and fire greetings if due."""
        result, _ = await self._detect_with_jpeg()
        return result

    async def _detect_with_jpeg(self) -> tuple[dict[str, Any], bytes]:
        if not self.settings.enabled:
            raise WebcamError("unavailable", "Webcam is disabled. Enable it in Settings > Webcam.")
        if not self.models.ready():
            raise WebcamError("models_missing", "Download the face recognition models first.")
        start_enabled_gen = self._enabled_gen

        frame = await asyncio.to_thread(self._camera.capture_frame, self.settings.device_index)
        faces = await asyncio.to_thread(self._face_engine.detect_and_embed, frame)
        samples = self.store.all_samples()

        now_ts = self._clock()
        now_mono = self._mono()
        now_iso = _iso_now(now_ts)
        local_ctx = time_of_day_context(self._local_now())
        today = local_ctx["date"]
        self._prune_if_due(now_ts)

        detections: list[dict[str, Any]] = []
        seen_known: dict[str, dict[str, Any]] = {}
        unknown_count = 0

        for face in faces:
            matched, score = match_embedding(face.embedding, samples, self.settings.match_threshold)
            if matched is not None:
                pid = str(matched["person_id"])
                pname = str(matched["person_name"])
                mp = str(matched.get("memory_person") or "")
                det = {
                    "box": face.box,
                    "detector_score": face.score,
                    "person_id": pid,
                    "person_name": pname,
                    "memory_person": mp,
                    "confidence": score,
                }
                detections.append(det)
                prev = seen_known.get(pid)
                if prev is None or score > prev["confidence"]:
                    seen_known[pid] = {"id": pid, "name": pname, "memory_person": mp, "confidence": score}
            else:
                unknown_count += 1
                detections.append({
                    "box": face.box,
                    "detector_score": face.score,
                    "person_id": None,
                    "person_name": None,
                    "confidence": score,
                })

        raw_jpg = await asyncio.to_thread(encode_jpeg, frame)
        annotated = await asyncio.to_thread(draw_annotations, frame, detections)
        ann_jpg = await asyncio.to_thread(encode_jpeg, annotated)

        # Discard stale results if the webcam was disabled (or toggled) while capture/encoding ran
        if not self.settings.enabled or self._enabled_gen != start_enabled_gen:
            raise WebcamError("unavailable", "Webcam was disabled during capture.")

        # Revalidate enrolled IDs so a person deleted mid-scan cannot be restored or violate foreign keys
        live_ids = {p["id"] for p in self.store.list_people()}
        seen_known = {pid: info for pid, info in seen_known.items() if pid in live_ids}

        # Expire only people NOT seen in the current frame so poll_interval_seconds > away_after_seconds
        # never falsely expires a continuously detected person.
        self._expire_absent(now_mono, now_ts, exclude=set(seen_known))

        self._last_raw_jpeg = raw_jpg
        self._last_annotated_jpeg = ann_jpg
        self._last_frame_mono = now_mono
        self.last_frame_at = now_iso
        self.last_detections = detections
        self.unknown_faces = unknown_count

        arrivals: list[dict[str, Any]] = []
        for pid, info in seen_known.items():
            was_present = pid in self.present_people
            prev_state = self.store.get_presence_state(pid)
            if was_present:
                self.present_people[pid]["last_seen_at"] = now_iso
                self.present_people[pid]["last_seen_mono"] = now_mono
                self.present_people[pid]["confidence"] = info["confidence"]
                first_at = (
                    prev_state["first_seen_today_at"]
                    if prev_state and prev_state["last_seen_date"] == today
                    else now_iso
                )
                sessions = (
                    prev_state["sessions_today"]
                    if prev_state and prev_state["last_seen_date"] == today
                    else 1
                )
                self.store.upsert_presence_seen(
                    person_id=pid,
                    seen_at=now_iso,
                    seen_ts=now_ts,
                    seen_date=today,
                    first_seen_today_at=first_at,
                    sessions_today=sessions,
                )
            else:
                first_today = prev_state is None or prev_state["last_seen_date"] != today
                away_seconds = (
                    max(0, int(round(now_ts - prev_state["last_seen_ts"])))
                    if prev_state is not None
                    else None
                )
                first_at = now_iso if first_today else prev_state["first_seen_today_at"]
                sessions = 1 if first_today else int(prev_state["sessions_today"]) + 1
                self.present_people[pid] = {
                    "id": pid,
                    "name": info["name"],
                    "memory_person": info.get("memory_person", ""),
                    "confidence": info["confidence"],
                    "first_seen_at": now_iso,
                    "last_seen_at": now_iso,
                    "last_seen_mono": now_mono,
                }
                last_g = self._last_greeted_mono.get(pid)
                if last_g is not None:
                    cooldown_ok = (now_mono - last_g) >= float(self.settings.greeting_cooldown_seconds)
                elif prev_state is not None and prev_state.get("last_greeting_at"):
                    try:
                        prev_g_ts = datetime.fromisoformat(
                            str(prev_state["last_greeting_at"]).replace("Z", "+00:00")
                        ).timestamp()
                        cooldown_ok = (now_ts - prev_g_ts) >= float(self.settings.greeting_cooldown_seconds)
                    except ValueError:
                        cooldown_ok = True
                else:
                    cooldown_ok = True
                if first_today or cooldown_ok:
                    self._last_greeted_mono[pid] = now_mono
                    ev = await self._fire_welcome_back(
                        person_id=pid,
                        person_name=info["name"],
                        confidence=info["confidence"],
                        occurred_at=now_iso,
                        received_at=now_ts,
                        local_ctx=local_ctx,
                        first_today=first_today,
                        away_seconds=away_seconds,
                        is_test=False,
                    )
                    arrivals.append(ev)
                    if first_today and info.get("memory_person"):
                        mp = info["memory_person"]
                        await self._remember_milestone(
                            f"{mp} first sat down at the computer at {local_ctx['time']} ({local_ctx['label'].lower()}) on {today}.",
                            mp,
                        )
                    self.store.upsert_presence_seen(
                        person_id=pid,
                        seen_at=now_iso,
                        seen_ts=now_ts,
                        seen_date=today,
                        first_seen_today_at=first_at,
                        sessions_today=sessions,
                        last_greeting_kind=ev["kind"],
                        last_greeting_at=now_iso,
                    )
                else:
                    self.store.upsert_presence_seen(
                        person_id=pid,
                        seen_at=now_iso,
                        seen_ts=now_ts,
                        seen_date=today,
                        first_seen_today_at=first_at,
                        sessions_today=sessions,
                    )

        present_sorted = sorted(self.present_people.values(), key=lambda x: x["name"].casefold())
        present_out: list[dict[str, Any]] = []
        for p in present_sorted:
            mp = p.get("memory_person", "")
            facts = await asyncio.to_thread(self._recall_person_facts, mp) if mp else []
            present_out.append({
                "id": p["id"],
                "name": p["name"],
                "memory_person": mp,
                "confidence": p["confidence"],
                "first_seen_at": p["first_seen_at"],
                "last_seen_at": p["last_seen_at"],
                "memory_facts": facts,
            })

        return {
            "captured_at": now_iso,
            "local_time": local_ctx,
            "detections": detections,
            "present": present_out,
            "people_presence": self._people_presence_summary(now_ts, today),
            "unknown_faces": unknown_count,
            "arrivals": arrivals,
        }, ann_jpg

    async def snapshot_jpeg(self, *, annotated: bool = True, fresh: bool = True) -> bytes:
        if not self.settings.enabled:
            raise WebcamError("unavailable", "Webcam is disabled.")
        now_mono = self._mono()
        if (
            not fresh
            and self._last_frame_mono is not None
            and (now_mono - self._last_frame_mono) <= SNAPSHOT_FRESH_S
        ):
            cached = self._last_annotated_jpeg if annotated else self._last_raw_jpeg
            if cached:
                return cached
        if annotated and self.models.ready():
            _, ann_jpg = await self._detect_with_jpeg()
            return ann_jpg
        frame = await asyncio.to_thread(self._camera.capture_frame, self.settings.device_index)
        raw_jpg = await asyncio.to_thread(encode_jpeg, frame)
        self._last_raw_jpeg = raw_jpg
        self._last_annotated_jpeg = None
        self._last_frame_mono = now_mono
        self.last_frame_at = _iso_now(self._clock())
        return raw_jpg

    async def enroll(
        self,
        name: str,
        *,
        person_id: str | None = None,
        image_b64: str | None = None,
        memory_person: str | None = None,
    ) -> dict[str, Any]:
        clean_name = check_person_name(name)
        if not self.models.ready():
            raise WebcamError("models_missing", "Download the face recognition models before enrolling.")
        if image_b64:
            raw_b64 = image_b64.split(",", 1)[-1].strip()
            try:
                raw_bytes = base64.b64decode(raw_b64, validate=True)
            except Exception:  # noqa: BLE001
                raise WebcamError("invalid_image", "Uploaded image is not valid base64.") from None
            if len(raw_bytes) > MAX_IMAGE_BYTES:
                raise WebcamError("invalid_image", "Uploaded image is too large.")
            frame = await asyncio.to_thread(decode_image_bytes, raw_bytes)
        else:
            if not self.settings.enabled:
                raise WebcamError("unavailable", "Enable the webcam before enrolling from the camera.")
            frame = await asyncio.to_thread(self._camera.capture_frame, self.settings.device_index)

        faces = await asyncio.to_thread(self._face_engine.detect_and_embed, frame)
        if not faces:
            raise WebcamError("capture_failed", "No face detected. Face the camera in good lighting and try again.")
        if len(faces) > 1:
            raise WebcamError(
                "capture_failed",
                f"Detected {len(faces)} faces. Make sure only {clean_name} is in frame when enrolling.",
            )
        face = faces[0]
        thumb = await asyncio.to_thread(crop_face_thumbnail_b64, frame, face.box)
        resolved_mp = self._resolve_memory_link(clean_name, memory_person)
        # Keep existing link when adding a sample if caller did not explicitly pass memory_person
        store_mp = resolved_mp if (memory_person is not None or resolved_mp) else None
        person = self.store.enroll_sample(
            name=clean_name,
            vector=face.embedding,
            thumbnail_b64=thumb,
            person_id=person_id,
            memory_person=store_mp,
        )
        if person["sample_count"] == 1 and person.get("memory_person"):
            await self._remember_milestone(
                f"{person['memory_person']} is enrolled for local webcam facial recognition.",
                person["memory_person"],
            )
        mem = self._memory_entry(person.get("memory_person", ""))
        return {
            **person,
            "memory_is_owner": bool(mem["is_owner"]) if mem else False,
            "memory_relation": mem["relation"] if mem else "",
        }

    def link_person(self, person_id: str, memory_person: str) -> dict[str, Any]:
        resolved = self._resolve_memory_link("", memory_person) if memory_person else ""
        person = self.store.link_memory_person(person_id, resolved)
        if person_id in self.present_people:
            self.present_people[person_id]["memory_person"] = resolved
        mem = self._memory_entry(resolved)
        return {
            **person,
            "memory_is_owner": bool(mem["is_owner"]) if mem else False,
            "memory_relation": mem["relation"] if mem else "",
        }

    # --- Welcome-back alerts & SSE ---

    async def _fire_welcome_back(
        self,
        *,
        person_id: str,
        person_name: str,
        confidence: float,
        occurred_at: str,
        received_at: float,
        local_ctx: dict[str, Any] | None = None,
        first_today: bool = False,
        away_seconds: int | None = None,
        is_test: bool = False,
    ) -> dict[str, Any]:
        event_id = uuid.uuid4().hex[:16]
        ctx = local_ctx or time_of_day_context(self._local_now())
        summary = _format_greeting(
            self.settings.greeting_template,
            person_name,
            period=ctx["period"],
            first_today=first_today,
            is_test=is_test,
        )
        kind = "test_greeting" if is_test else ("first_today" if first_today else "welcome_back")
        spoken_state = "off"
        if self.settings.notify_spoken:
            spoken_state = "ready" if self._speech_ok() else "fallback"
        channels: dict[str, str] = {
            "desktop": "sent" if self.settings.notify_desktop else "off",
            "spoken": spoken_state,
        }
        metadata: dict[str, Any] = {
            "test": is_test,
            "first_today": first_today,
            "local_period": ctx["period"],
            "local_time": ctx["time"],
            "local_date": ctx["date"],
        }
        if away_seconds is not None:
            metadata["away_seconds"] = away_seconds
        self.store.record_event(
            event_id,
            kind=kind,
            person_id=person_id,
            person_name=person_name,
            summary=summary,
            confidence=confidence,
            occurred_at=occurred_at,
            received_at=received_at,
            channels=channels,
            metadata=metadata,
        )
        ev = self.store.get_event(event_id) or {
            "id": event_id,
            "kind": kind,
            "person_id": person_id,
            "person_name": person_name,
            "summary": summary,
            "confidence": confidence,
            "occurred_at": occurred_at,
            "received_at": received_at,
            "read_at": None,
            "channels": channels,
            "metadata": metadata,
        }
        self._broadcast({"event": "presence", "data": ev})
        if self.ledger is not None:
            self.ledger.append(
                Kind.webcam,
                "",
                "",
                event="webcam_presence",
                greeting_kind=kind,
                person_name=person_name,
                confidence=confidence,
            )
        return ev

    async def greeting_audio(self, event_id: str) -> bytes:
        """Synthesize WAV audio for a recorded greeting so the local desktop/browser can play it."""
        ev = self.store.get_event(event_id)
        if ev is None:
            raise LookupError("Greeting event not found.")
        if not self._speech_ok() or self._say is None:
            raise WebcamError("unavailable", "Speech model is not configured.")
        wav = await self._say(ev["summary"])
        self.store.update_channels(event_id, {"spoken": "played"})
        return wav

    async def send_test_greeting(self, name: str = "") -> dict[str, Any]:
        now_mono = self._mono()
        if self._last_test_mono is not None and (now_mono - self._last_test_mono) < TEST_GREETING_GAP_S:
            raise ValueError("Wait a few seconds before sending another test greeting.")
        self._last_test_mono = now_mono
        people = self.store.list_people()
        who = clean_text(name, 60) or (people[0]["name"] if people else "Friend")
        now_ts = self._clock()
        return await self._fire_welcome_back(
            person_id="test",
            person_name=who,
            confidence=1.0,
            occurred_at=_iso_now(now_ts),
            received_at=now_ts,
            local_ctx=time_of_day_context(self._local_now()),
            first_today=False,
            is_test=True,
        )

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=32)
        self._subs.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        with contextlib.suppress(ValueError):
            self._subs.remove(q)

    def _broadcast(self, msg: dict[str, Any]) -> None:
        for q in list(self._subs):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass
