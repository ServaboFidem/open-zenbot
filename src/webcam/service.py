"""The Webcam service: camera capture, local facial recognition, background presence watcher,
and welcome-back alerts (desktop/in-app SSE + optional spoken greeting via Sonos)."""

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
    WebcamSettings,
    check_away_after,
    check_cooldown,
    check_device_index,
    check_greeting,
    check_person_name,
    check_poll_interval,
    check_speakers,
    check_threshold,
    check_volume,
    clean_text,
)
from src.webcam.store import WebcamStore

log = logging.getLogger(__name__)

KEEP_S = 30 * 86400.0
PRUNE_EVERY_S = 3600.0
TEST_GREETING_GAP_S = 10.0
SNAPSHOT_FRESH_S = 2.0
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def _iso_now(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _format_greeting(template: str, name: str, is_test: bool = False) -> str:
    who = clean_text(name, 60) or "there"
    try:
        text = template.format(name=who)
    except (KeyError, ValueError, IndexError):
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
        announce: Callable[[list[str] | None, bytes, int], Awaitable[Any]] | None = None,
        sonos: Any = None,
        speech_ready: Callable[[], bool] | None = None,
        clock: Callable[[], float] = time.time,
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
        self._announce = announce
        self._sonos = sonos
        self._speech_ready = speech_ready
        self._clock = clock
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

    def __repr__(self) -> str:
        return "WebcamService()"

    @property
    def active(self) -> bool:
        return bool(self.settings.enabled)

    def _speech_ok(self) -> bool:
        return bool(self._speech_ready and self._speech_ready())

    def _sonos_ok(self) -> bool:
        return bool(self._sonos is not None and getattr(self._sonos, "enabled", False))

    def _spoken_ready(self) -> bool:
        return bool(self._say and self._announce and self._speech_ok() and self._sonos_ok())

    def status(self) -> dict[str, Any]:
        self._expire_absent(self._mono())
        present = sorted(self.present_people.values(), key=lambda p: p["name"].casefold())
        return {
            "enabled": self.settings.enabled,
            "active": self.active,
            "models": self.models.status(),
            "watcher_state": self.watcher_state,
            "watcher_error": self.watcher_error,
            "settings": self.settings.to_dict(),
            "enrolled_count": self.store.people_count(),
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
            "unknown_faces": self.unknown_faces,
            "last_frame_at": self.last_frame_at,
            "last_detections": self.last_detections,
            "unread_alerts": self.store.unread_count(kind="welcome_back"),
            "channels": {
                "desktop": self.settings.notify_desktop,
                "spoken_ready": self._spoken_ready(),
                "speech_ready": self._speech_ok(),
                "sonos_ready": self._sonos_ok(),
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
        for key, fn in (
            ("device_index", check_device_index),
            ("poll_interval_seconds", check_poll_interval),
            ("away_after_seconds", check_away_after),
            ("greeting_cooldown_seconds", check_cooldown),
            ("match_threshold", check_threshold),
            ("sonos_volume", check_volume),
            ("sonos_speakers", check_speakers),
            ("greeting_template", check_greeting),
        ):
            if key in patch:
                setattr(s, key, fn(patch[key]))
        s.save(self.vault_root)
        self.settings = s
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

    def _expire_absent(self, now_mono: float) -> None:
        away_s = float(self.settings.away_after_seconds)
        expired = [
            pid for pid, info in self.present_people.items()
            if (now_mono - float(info["last_seen_mono"])) >= away_s
        ]
        for pid in expired:
            self.present_people.pop(pid, None)

    def _prune_if_due(self, now_ts: float) -> None:
        if now_ts - self._last_prune_ts >= PRUNE_EVERY_S:
            self._last_prune_ts = now_ts
            self.store.prune_older_than(now_ts - KEEP_S)

    async def detect_now(self) -> dict[str, Any]:
        """Capture a live frame, run YuNet+SFace recognition, update presence state, and fire greetings if due."""
        if not self.settings.enabled:
            raise WebcamError("unavailable", "Webcam is disabled. Enable it in Settings > Webcam.")
        if not self.models.ready():
            raise WebcamError("models_missing", "Download the face recognition models first.")

        frame = await asyncio.to_thread(self._camera.capture_frame, self.settings.device_index)
        faces = await asyncio.to_thread(self._face_engine.detect_and_embed, frame)
        samples = self.store.all_samples()

        now_ts = self._clock()
        now_mono = self._mono()
        now_iso = _iso_now(now_ts)
        self._expire_absent(now_mono)
        self._prune_if_due(now_ts)

        detections: list[dict[str, Any]] = []
        seen_known: dict[str, dict[str, Any]] = {}
        unknown_count = 0

        for face in faces:
            matched, score = match_embedding(face.embedding, samples, self.settings.match_threshold)
            if matched is not None:
                pid = str(matched["person_id"])
                pname = str(matched["person_name"])
                det = {
                    "box": face.box,
                    "detector_score": face.score,
                    "person_id": pid,
                    "person_name": pname,
                    "confidence": score,
                }
                detections.append(det)
                prev = seen_known.get(pid)
                if prev is None or score > prev["confidence"]:
                    seen_known[pid] = {"id": pid, "name": pname, "confidence": score}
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
        self._last_raw_jpeg = raw_jpg
        self._last_annotated_jpeg = ann_jpg
        self._last_frame_mono = now_mono
        self.last_frame_at = now_iso
        self.last_detections = detections
        self.unknown_faces = unknown_count

        arrivals: list[dict[str, Any]] = []
        for pid, info in seen_known.items():
            was_present = pid in self.present_people
            if was_present:
                self.present_people[pid]["last_seen_at"] = now_iso
                self.present_people[pid]["last_seen_mono"] = now_mono
                self.present_people[pid]["confidence"] = info["confidence"]
            else:
                self.present_people[pid] = {
                    "id": pid,
                    "name": info["name"],
                    "confidence": info["confidence"],
                    "first_seen_at": now_iso,
                    "last_seen_at": now_iso,
                    "last_seen_mono": now_mono,
                }
                last_g = self._last_greeted_mono.get(pid)
                if last_g is None or (now_mono - last_g) >= float(self.settings.greeting_cooldown_seconds):
                    self._last_greeted_mono[pid] = now_mono
                    ev = await self._fire_welcome_back(
                        person_id=pid,
                        person_name=info["name"],
                        confidence=info["confidence"],
                        occurred_at=now_iso,
                        received_at=now_ts,
                        is_test=False,
                    )
                    arrivals.append(ev)

        return {
            "captured_at": now_iso,
            "detections": detections,
            "present": [
                {
                    "id": p["id"],
                    "name": p["name"],
                    "confidence": p["confidence"],
                    "first_seen_at": p["first_seen_at"],
                    "last_seen_at": p["last_seen_at"],
                }
                for p in sorted(self.present_people.values(), key=lambda x: x["name"].casefold())
            ],
            "unknown_faces": unknown_count,
            "arrivals": arrivals,
        }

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
            await self.detect_now()
            assert self._last_annotated_jpeg is not None
            return self._last_annotated_jpeg
        frame = await asyncio.to_thread(self._camera.capture_frame, self.settings.device_index)
        raw_jpg = await asyncio.to_thread(encode_jpeg, frame)
        self._last_raw_jpeg = raw_jpg
        self._last_frame_mono = now_mono
        self.last_frame_at = _iso_now(self._clock())
        return raw_jpg

    async def enroll(
        self,
        name: str,
        *,
        person_id: str | None = None,
        image_b64: str | None = None,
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
        person = self.store.enroll_sample(
            name=clean_name,
            vector=face.embedding,
            thumbnail_b64=thumb,
            person_id=person_id,
        )
        return person

    # --- Welcome-back alerts & SSE ---

    async def _fire_welcome_back(
        self,
        *,
        person_id: str,
        person_name: str,
        confidence: float,
        occurred_at: str,
        received_at: float,
        is_test: bool,
    ) -> dict[str, Any]:
        event_id = uuid.uuid4().hex[:16]
        summary = _format_greeting(self.settings.greeting_template, person_name, is_test=is_test)
        kind = "test_greeting" if is_test else "welcome_back"
        channels: dict[str, str] = {
            "desktop": "sent" if self.settings.notify_desktop else "off",
            "spoken": "pending" if self.settings.notify_spoken else "off",
        }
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
            metadata={"test": is_test},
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
            "metadata": {"test": is_test},
        }
        self._broadcast({"event": "presence", "data": ev})
        if self.ledger is not None:
            self.ledger.append(
                Kind.tool,
                "",
                "",
                event="webcam_presence",
                kind=kind,
                person_name=person_name,
                confidence=confidence,
            )
        if self.settings.notify_spoken:
            task = asyncio.create_task(self._deliver_spoken(event_id, summary))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return ev

    async def _deliver_spoken(self, event_id: str, text: str) -> None:
        if not self._spoken_ready():
            self.store.update_channels(event_id, {"spoken": "unavailable"})
            return
        try:
            assert self._say is not None and self._announce is not None
            audio = await self._say(text)
            speakers = self.settings.sonos_speakers or None
            await self._announce(speakers, audio, self.settings.sonos_volume)
            self.store.update_channels(event_id, {"spoken": "sent"})
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("webcam spoken greeting failed: %s", type(exc).__name__)
            self.store.update_channels(event_id, {"spoken": "failed"})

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
