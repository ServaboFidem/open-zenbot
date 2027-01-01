"""Offline hermetic tests for src/webcam/: settings, verified model downloads, face matching,
SQLite store, presence & welcome-back state machine, bot tools, and /webcam HTTP routes."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.kokoro.model import ModelFile
from src.skills.catalog import Catalog
from src.vault_settings import settings_dir
from src.webcam.capture import WebcamError, encode_jpeg
from src.webcam.face import DetectedFace, cosine_similarity, l2_normalize, match_embedding
from src.webcam.models import WebcamModels
from src.webcam.routes import webcam_router
from src.webcam.service import WebcamService, time_of_day_context
from src.webcam.settings import WebcamSettings
from src.webcam.store import WebcamStore
from src.webcam.tools import GROUP as WEBCAM_GROUP, NAMES as WEBCAM_TOOL_NAMES, WebcamTools


def _blank_frame(w: int = 320, h: int = 240) -> np.ndarray:
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[:, :] = (40, 60, 80)
    return img


class FakeCamera:
    def __init__(self, frame: np.ndarray | None = None, *, fail: bool = False) -> None:
        self.frame = frame if frame is not None else _blank_frame()
        self.fail = fail
        self.calls = 0

    def list_devices(self, max_index: int = 6) -> list[dict[str, Any]]:
        return [{"index": 0, "name": "Camera 0 (640x480)", "width": 640, "height": 480}]

    def capture_frame(self, device_index: int = 0, warmup_frames: int = 2) -> np.ndarray:
        self.calls += 1
        if self.fail:
            raise WebcamError("unavailable", "No camera connected.")
        return self.frame.copy()


class FakeFaceEngine:
    def __init__(self, faces: list[DetectedFace] | None = None) -> None:
        self.faces: list[DetectedFace] = list(faces) if faces is not None else []
        self.reset_count = 0

    def detect_and_embed(self, frame: np.ndarray) -> list[DetectedFace]:
        return list(self.faces)

    def reset(self) -> None:
        self.reset_count += 1


class FakeModels:
    def __init__(self, ready: bool = True) -> None:
        self._ready = ready
        self.yunet_path = Path("yunet.onnx")
        self.sface_path = Path("sface.onnx")
        self.download_started = False

    def ready(self) -> bool:
        return self._ready

    def status(self) -> dict[str, Any]:
        return {
            "state": "ready" if self._ready else "absent",
            "done": 100 if self._ready else 0,
            "total": 100,
            "error": "",
        }

    def start_download(self) -> bool:
        if self._ready:
            return False
        self.download_started = True
        return True

    async def remove(self) -> bool:
        self._ready = False
        return True

    async def close(self) -> None:
        pass


class FakeTools:
    def __init__(self) -> None:
        self.registered: dict[str, Any] = {}

    def register(self, name: str, desc: str, params: dict, fn: Any, *, group: str = "") -> None:
        self.registered[name] = (desc, params, fn, group)

    def unregister(self, name: str) -> None:
        self.registered.pop(name, None)


# --- Settings & privacy tests ---


def test_settings_live_outside_vault_and_validate(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    s = WebcamSettings(enabled=True, device_index=1, match_threshold=0.42, greeting_template="Hey {name}!")
    s.save(vault)

    saved_path = settings_dir(vault) / "webcam.json"
    assert saved_path.is_file()
    assert not (vault / "webcam.json").exists()

    loaded = WebcamSettings.load(vault)
    assert loaded.enabled is True
    assert loaded.device_index == 1
    assert loaded.match_threshold == 0.42
    assert loaded.greeting_template == "Hey {name}!"


# --- Verified ONNX model download tests ---


@pytest.mark.asyncio
async def test_webcam_models_download_verifies_sha256(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    blob_a = b"yunet-onnx-bytes"
    blob_b = b"sface-onnx-bytes"
    files = (
        ModelFile("yunet.onnx", len(blob_a), hashlib.sha256(blob_a).hexdigest(), "https://media.githubusercontent.com/media/opencv/opencv_zoo/abc/yunet.onnx"),
        ModelFile("sface.onnx", len(blob_b), hashlib.sha256(blob_b).hexdigest(), "https://media.githubusercontent.com/media/opencv/opencv_zoo/abc/sface.onnx"),
    )

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("yunet.onnx"):
            return httpx.Response(200, content=blob_a)
        if req.url.path.endswith("sface.onnx"):
            return httpx.Response(200, content=blob_b)
        return httpx.Response(404)

    models = WebcamModels(
        vault,
        transport=httpx.MockTransport(handler),
        free_bytes=lambda _: 10_000_000_000,
        files=files,
    )
    assert not models.ready()
    await models.download()
    assert models.ready()
    assert models.status()["state"] == "ready"
    assert await models.verify() is True
    assert await models.remove() is True
    assert not models.ready()


# --- Embedding similarity & matching ---


def test_cosine_similarity_and_match_embedding():
    gordon_vec = l2_normalize([1.0, 0.0, 0.0, 0.0])
    alex_vec = l2_normalize([0.0, 1.0, 0.0, 0.0])
    near_gordon = l2_normalize([0.95, 0.31, 0.0, 0.0])
    stranger = l2_normalize([0.0, 0.0, 1.0, 0.0])

    assert cosine_similarity(gordon_vec, gordon_vec) == pytest.approx(1.0)
    assert cosine_similarity(gordon_vec, alex_vec) == pytest.approx(0.0)

    samples = [
        {"person_id": "p1", "person_name": "Gordon", "vector": gordon_vec},
        {"person_id": "p2", "person_name": "Alex", "vector": alex_vec},
    ]
    matched, score = match_embedding(near_gordon, samples, threshold=0.38)
    assert matched is not None and matched["person_name"] == "Gordon"
    assert score > 0.9

    none_match, low_score = match_embedding(stranger, samples, threshold=0.38)
    assert none_match is None
    assert low_score == pytest.approx(0.0)


# --- Store tests ---


def test_store_people_embeddings_and_events(tmp_path: Path):
    store = WebcamStore(tmp_path / "webcam.sqlite3")
    p1 = store.enroll_sample(name="Gordon", vector=[1.0, 0.0], thumbnail_b64="abc")
    assert p1["sample_count"] == 1
    p1_again = store.enroll_sample(name="gordon", vector=[0.9, 0.1])
    assert p1_again["id"] == p1["id"]
    assert p1_again["sample_count"] == 2
    assert len(store.all_samples()) == 2

    assert store.record_event(
        "ev1",
        kind="welcome_back",
        person_id=p1["id"],
        person_name="Gordon",
        summary="Welcome back, Gordon!",
        confidence=0.92,
        occurred_at="2027-01-01T12:00:00Z",
        received_at=1000.0,
        channels={"desktop": "sent"},
    )
    assert store.unread_count(kind="welcome_back") == 1
    assert store.mark_read("ev1", "2027-01-01T12:01:00Z") is True
    assert store.unread_count(kind="welcome_back") == 0

    assert store.delete_person(p1["id"]) is True
    assert store.all_samples() == []


# --- Service presence & welcome-back state machine ---


@pytest.mark.asyncio
async def test_service_enroll_presence_welcome_back_and_cooldown(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    now_mono = [100.0]
    now_ts = [1_700_000_000.0]
    local_clock = [datetime(2027, 1, 1, 6, 15, tzinfo=timezone.utc)]  # early morning!
    gordon_vec = l2_normalize([1.0, 0.0, 0.0, 0.0])
    stranger_vec = l2_normalize([0.0, 0.0, 1.0, 0.0])

    cam = FakeCamera()
    engine = FakeFaceEngine([DetectedFace(box=[40, 30, 80, 80], score=0.98, embedding=gordon_vec)])
    spoken_texts: list[str] = []

    async def fake_say(text: str) -> bytes:
        spoken_texts.append(text)
        return b"RIFF" + text.encode("utf-8")

    svc = WebcamService(
        vault,
        camera=cam,
        face_engine=engine,
        models=FakeModels(ready=True),
        say=fake_say,
        speech_ready=lambda: True,
        clock=lambda: now_ts[0],
        local_now=lambda: local_clock[0],
        mono=lambda: now_mono[0],
    )
    await svc.update_settings(
        enabled=True,
        away_after_seconds=60,
        greeting_cooldown_seconds=300,
        notify_desktop=True,
        notify_spoken=True,
    )

    # Enroll Gordon
    person = await svc.enroll("Gordon")
    assert person["name"] == "Gordon"
    assert person["sample_count"] == 1

    # Subscribe to SSE queue
    q = svc.subscribe()

    # First detection today at 06:15 -> fires first_today with "up early" greeting
    res1 = await svc.detect_now()
    assert len(res1["present"]) == 1
    assert res1["present"][0]["name"] == "Gordon"
    assert res1["local_time"]["period"] == "early_morning"
    assert len(res1["arrivals"]) == 1
    msg = q.get_nowait()
    assert msg["event"] == "presence"
    assert msg["data"]["kind"] == "first_today"
    assert msg["data"]["summary"] == "You're up early, Gordon! Good morning."
    assert msg["data"]["channels"]["spoken"] == "ready"

    # Fetching greeting audio synthesizes WAV for local computer speaker playback
    wav = await svc.greeting_audio(msg["data"]["id"])
    assert wav.startswith(b"RIFF")
    assert spoken_texts == ["You're up early, Gordon! Good morning."]

    # Still present 10s later -> no duplicate greeting
    now_mono[0] += 10.0
    now_ts[0] += 10.0
    res2 = await svc.detect_now()
    assert res2["arrivals"] == []

    # Step away for > away_after_seconds (60s) -> marks person_away
    engine.faces = []
    now_mono[0] += 70.0
    now_ts[0] += 70.0
    res3 = await svc.detect_now()
    assert res3["present"] == []
    assert res3["people_presence"][0]["state"] == "away"
    away_events = svc.store.recent_events(kind="person_away")
    assert len(away_events) == 1

    # Return before cooldown (300s) -> present again, no re-greeting yet
    engine.faces = [DetectedFace(box=[40, 30, 80, 80], score=0.98, embedding=gordon_vec)]
    now_mono[0] += 20.0
    now_ts[0] += 20.0
    res4 = await svc.detect_now()
    assert len(res4["present"]) == 1
    assert res4["arrivals"] == []  # cooldown still active

    # Step away again and return late at night (23:30) after cooldown -> fires welcome_back ("Still up late")!
    engine.faces = []
    now_mono[0] += 70.0
    now_ts[0] += 70.0
    await svc.detect_now()

    local_clock[0] = datetime(2027, 1, 1, 23, 30, tzinfo=timezone.utc)
    engine.faces = [
        DetectedFace(box=[40, 30, 80, 80], score=0.98, embedding=gordon_vec),
        DetectedFace(box=[180, 30, 70, 70], score=0.91, embedding=stranger_vec),
    ]
    now_mono[0] += 250.0
    now_ts[0] += 250.0
    res5 = await svc.detect_now()
    assert len(res5["arrivals"]) == 1
    assert res5["arrivals"][0]["kind"] == "welcome_back"
    assert res5["arrivals"][0]["summary"] == "Still up late, Gordon? Welcome back."
    assert res5["arrivals"][0]["metadata"]["away_seconds"] >= 250
    assert res5["unknown_faces"] == 1

    svc.unsubscribe(q)
    await svc.close()

    # Next day (even after a fresh restart!) at 01:15 AM -> detects first_today + "up late"
    local_clock[0] = datetime(2027, 1, 2, 1, 15, tzinfo=timezone.utc)
    now_mono[0] += 50.0
    now_ts[0] += 6300.0
    engine.faces = [DetectedFace(box=[40, 30, 80, 80], score=0.98, embedding=gordon_vec)]
    svc2 = WebcamService(
        vault,
        camera=cam,
        face_engine=engine,
        models=FakeModels(ready=True),
        clock=lambda: now_ts[0],
        local_now=lambda: local_clock[0],
        mono=lambda: now_mono[0],
    )
    res_next_day = await svc2.detect_now()
    assert len(res_next_day["arrivals"]) == 1
    assert res_next_day["arrivals"][0]["kind"] == "first_today"
    assert res_next_day["arrivals"][0]["summary"] == "You're up late, Gordon!"
    await svc2.close()


def test_time_of_day_context_periods():
    assert time_of_day_context(datetime(2027, 1, 1, 1, 30, tzinfo=timezone.utc))["period"] == "late_night"
    assert time_of_day_context(datetime(2027, 1, 1, 5, 45, tzinfo=timezone.utc))["period"] == "early_morning"
    assert time_of_day_context(datetime(2027, 1, 1, 9, 0, tzinfo=timezone.utc))["period"] == "morning"
    assert time_of_day_context(datetime(2027, 1, 1, 14, 0, tzinfo=timezone.utc))["period"] == "afternoon"
    assert time_of_day_context(datetime(2027, 1, 1, 19, 0, tzinfo=timezone.utc))["period"] == "evening"
    assert time_of_day_context(datetime(2027, 1, 1, 23, 15, tzinfo=timezone.utc))["period"] == "late_night"


@pytest.mark.asyncio
async def test_enroll_rejects_zero_or_multiple_faces(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    engine = FakeFaceEngine([])
    async def fake_say(text: str) -> bytes:
        return b"RIFF" + text.encode("utf-8")

    svc = WebcamService(
        vault,
        camera=FakeCamera(),
        face_engine=engine,
        models=FakeModels(ready=True),
        say=fake_say,
        speech_ready=lambda: True,
    )
    await svc.update_settings(enabled=True)

    with pytest.raises(WebcamError) as exc0:
        await svc.enroll("Gordon")
    assert "No face detected" in str(exc0.value)

    vec = l2_normalize([1.0, 0.0, 0.0, 0.0])
    engine.faces = [
        DetectedFace(box=[10, 10, 50, 50], score=0.9, embedding=vec),
        DetectedFace(box=[100, 10, 50, 50], score=0.9, embedding=vec),
    ]
    with pytest.raises(WebcamError) as exc2:
        await svc.enroll("Gordon")
    assert "2 faces" in str(exc2.value)
    await svc.close()


# --- Bot tools & HTTP routes ---


@pytest.mark.asyncio
async def test_webcam_tools_register_and_run(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    vec = l2_normalize([1.0, 0.0, 0.0, 0.0])
    engine = FakeFaceEngine([DetectedFace(box=[20, 20, 80, 80], score=0.97, embedding=vec)])
    async def fake_say(text: str) -> bytes:
        return b"RIFF" + text.encode("utf-8")

    svc = WebcamService(
        vault,
        camera=FakeCamera(),
        face_engine=engine,
        models=FakeModels(ready=True),
        say=fake_say,
        speech_ready=lambda: True,
    )
    tools = FakeTools()
    catalog = Catalog()
    wtools = WebcamTools(svc)
    svc.on_change = lambda _active: wtools.register(tools, catalog)

    assert wtools.register(tools, catalog) is False
    assert tools.registered == {}

    await svc.update_settings(enabled=True)
    assert set(tools.registered) == set(WEBCAM_TOOL_NAMES)
    assert any(e.ref == WEBCAM_GROUP for e in catalog.mcps())

    await svc.enroll("Gordon")
    who = await wtools.who_is_here()
    payload = json.loads(who.split("\n", 1)[1])
    assert payload["present"][0]["name"] == "Gordon"

    hist = wtools.presence_history()
    hpayload = json.loads(hist.split("\n", 1)[1])
    assert hpayload["total"] >= 1

    await svc.update_settings(enabled=False)
    assert tools.registered == {}
    await svc.close()


def test_webcam_http_routes(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    vec = l2_normalize([1.0, 0.0, 0.0, 0.0])
    engine = FakeFaceEngine([DetectedFace(box=[20, 20, 80, 80], score=0.95, embedding=vec)])
    async def fake_say(text: str) -> bytes:
        return b"RIFF" + text.encode("utf-8")

    svc = WebcamService(
        vault,
        camera=FakeCamera(),
        face_engine=engine,
        models=FakeModels(ready=True),
        say=fake_say,
        speech_ready=lambda: True,
    )

    app = FastAPI()
    app.include_router(webcam_router(svc))
    client = TestClient(app)

    r = client.get("/webcam/status")
    assert r.status_code == 200
    assert r.json()["enabled"] is False

    r = client.put("/webcam/settings", json={"enabled": True, "greeting_template": "Hi {name}!"})
    assert r.status_code == 200
    assert r.json()["enabled"] is True

    r = client.get("/webcam/devices")
    assert r.status_code == 200
    assert r.json()["devices"][0]["index"] == 0

    # Enroll via base64 image
    jpg_b64 = base64.b64encode(encode_jpeg(_blank_frame())).decode("ascii")
    r = client.post("/webcam/faces/enroll", json={"name": "Gordon", "image_b64": jpg_b64})
    assert r.status_code == 200
    pid = r.json()["person"]["id"]

    r = client.post("/webcam/detect", json={})
    assert r.status_code == 200
    assert r.json()["present"][0]["name"] == "Gordon"

    r = client.get("/webcam/snapshot?annotated=true&fresh=false")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content.startswith(b"\xff\xd8")

    r = client.get("/webcam/events")
    assert r.status_code == 200
    assert r.json()["unread"] == 1

    r = client.post("/webcam/events/read-all", json={})
    assert r.status_code == 200
    assert r.json()["unread"] == 0

    r = client.post("/webcam/test-greeting", json={"name": "Gordon"})
    assert r.status_code == 200
    ev = r.json()["event"]
    assert "Hi Gordon!" in ev["summary"]

    r = client.get(f"/webcam/events/{ev['id']}/audio")
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert r.content.startswith(b"RIFF")

    r = client.delete(f"/webcam/faces/{pid}")
    assert r.status_code == 200
    assert r.json()["people"] == []


@pytest.mark.asyncio
async def test_hindsight_memory_linking_recall_and_milestones(tmp_path: Path):
    from src.memory.registry import PeopleRegistry

    vault = tmp_path / "vault"
    vault.mkdir()
    people_reg = PeopleRegistry(tmp_path / "people.json")
    people_reg.set_owner("Gordon Mott", ["Gordon"])
    people_reg.add("Sarah", relation="wife", tier="close")

    class FakeGraph:
        def graph_context(self, query: str, namespaces: list[str], limit: int = 3, timeout: float = 3.0) -> list[str]:
            if "Gordon" in query:
                return ["Gordon loves building local AI tools.", "Gordon prefers dark roast coffee."]
            return []

    class FakeProfile:
        people = people_reg
        graph = FakeGraph()

    remembered: list[tuple[str, list[str]]] = []

    async def fake_remember(text: str, entities: list[str]) -> None:
        remembered.append((text, entities))

    vec = l2_normalize([1.0, 0.0, 0.0, 0.0])
    engine = FakeFaceEngine([DetectedFace(box=[20, 20, 80, 80], score=0.96, embedding=vec)])
    svc = WebcamService(
        vault,
        camera=FakeCamera(),
        face_engine=engine,
        models=FakeModels(ready=True),
        profile=lambda: FakeProfile(),
        remember=fake_remember,
        local_now=lambda: datetime(2027, 1, 1, 6, 30, tzinfo=timezone.utc),
    )
    await svc.update_settings(enabled=True, remember_in_hindsight=True)

    # Lists memory people with owner first
    mem_people = svc.list_memory_people()
    assert mem_people[0]["name"] == "Gordon Mott"
    assert mem_people[0]["is_owner"] is True

    # Auto-matches alias "Gordon" -> canonical "Gordon Mott" in PeopleRegistry
    person = await svc.enroll("Gordon")
    assert person["memory_person"] == "Gordon Mott"
    assert person["memory_is_owner"] is True
    assert len(remembered) == 1
    assert "enrolled for local webcam facial recognition" in remembered[0][0]
    assert remembered[0][1] == ["Gordon Mott"]

    # First detection today recalls Hindsight facts and records one daily milestone
    res = await svc.detect_now()
    assert res["present"][0]["memory_person"] == "Gordon Mott"
    assert "Gordon loves building local AI tools." in res["present"][0]["memory_facts"]
    assert res["people_presence"][0]["is_owner"] is True
    assert len(remembered) == 2
    assert "first sat down at the computer at 06:30 (up early)" in remembered[1][0]

    # Can unlink and relink via link_person
    unlinked = svc.link_person(person["id"], "")
    assert unlinked["memory_person"] == ""
    relinked = svc.link_person(person["id"], "Sarah")
    assert relinked["memory_person"] == "Sarah"
    assert relinked["memory_relation"] == "wife"

    await svc.close()


@pytest.mark.asyncio
async def test_coderabbit_regressions(tmp_path: Path):
    from src.memory.ledger import Kind, Ledger
    from src.webcam.capture import decode_image_bytes

    vault = tmp_path / "vault"
    vault.mkdir()
    ledger = Ledger(tmp_path / "ledger")

    # 1. Unicode case-insensitive enrollment merges Éric and éric (#18)
    store = WebcamStore(tmp_path / "unicode.sqlite3")
    p_a = store.enroll_sample(name="Éric", vector=[1.0, 0.0])
    p_b = store.enroll_sample(name="éric", vector=[0.9, 0.1])
    assert p_a["id"] == p_b["id"]
    assert p_b["sample_count"] == 2

    # 2. Hits object fallback from MemoryGraph.search() (#12)
    class FakeFact:
        def __init__(self, text: str) -> None:
            self.text = text

    class FakeHits:
        def __init__(self, facts) -> None:
            self.facts = facts

    class LocalOnlyGraph:
        def graph_context(self, query, namespaces, limit=3, timeout=3.0):
            return []

        def search(self, query, namespaces, limit=3):
            return FakeHits([FakeFact("Local fact about Gordon.")])

    class LocalProfile:
        people = None
        graph = LocalOnlyGraph()

    now_mono = [100.0]
    now_ts = [1_700_000_000.0]
    vec = l2_normalize([1.0, 0.0, 0.0, 0.0])
    engine = FakeFaceEngine([DetectedFace(box=[20, 20, 80, 80], score=0.95, embedding=vec)])
    svc = WebcamService(
        vault,
        ledger,
        camera=FakeCamera(),
        face_engine=engine,
        models=FakeModels(ready=True),
        profile=lambda: LocalProfile(),
        clock=lambda: now_ts[0],
        local_now=lambda: datetime(2027, 1, 1, 14, 0, tzinfo=timezone.utc),
        mono=lambda: now_mono[0],
    )
    # 3. AttributeError in greeting template falls back cleanly (#11)
    # 4. poll_interval_seconds (60) > away_after_seconds (15) does not expire continuously seen person (#13)
    await svc.update_settings(
        enabled=True,
        poll_interval_seconds=60,
        away_after_seconds=15,
        greeting_cooldown_seconds=300,
        greeting_template="Hello {name.first}!",
    )
    await svc.enroll("Gordon", memory_person="Gordon")

    # 5. Ledger append succeeds with Kind.webcam and greeting_kind (#17)
    res1 = await svc.detect_now()
    assert len(res1["arrivals"]) == 1
    assert res1["arrivals"][0]["summary"] == "Welcome back, Gordon!"
    assert res1["present"][0]["memory_facts"] == ["Local fact about Gordon."]
    entries = ledger.tail(10)
    assert any(e.kind == Kind.webcam and e.data.get("greeting_kind") == "first_today" for e in entries)

    # 60s later with Gordon still in frame -> NOT expired, still 1 session (#13)
    now_mono[0] += 60.0
    now_ts[0] += 60.0
    res2 = await svc.detect_now()
    assert res2["arrivals"] == []
    assert res2["people_presence"][0]["sessions_today"] == 1

    # 6. Raw snapshot invalidates cached annotated JPEG (#16)
    assert svc._last_annotated_jpeg is not None
    await svc.snapshot_jpeg(annotated=False, fresh=True)
    assert svc._last_annotated_jpeg is None

    await svc.close()

    # 7. Restart preserves remaining greeting cooldown from persisted last_greeting_at (#14)
    now_mono[0] += 5.0
    now_ts[0] += 5.0
    svc_restarted = WebcamService(
        vault,
        ledger,
        camera=FakeCamera(),
        face_engine=engine,
        models=FakeModels(ready=True),
        clock=lambda: now_ts[0],
        local_now=lambda: datetime(2027, 1, 1, 14, 1, tzinfo=timezone.utc),
        mono=lambda: now_mono[0],
    )
    res_restart = await svc_restarted.detect_now()
    assert res_restart["arrivals"] == []  # within 300s cooldown after restart
    await svc_restarted.close()

    # 8. presence_history fits whole events within ANSWER_BUDGET as valid JSON (#19)
    for i in range(100):
        svc.store.record_event(
            f"bulk-{i}",
            kind="welcome_back",
            person_id="p1",
            person_name="Gordon",
            summary="A" * 200,
            confidence=0.9,
            occurred_at="2027-01-01T12:00:00Z",
            received_at=2000.0 + i,
        )
    wtools = WebcamTools(svc)
    raw_hist = wtools.presence_history(limit=100)
    parsed = json.loads(raw_hist.split("\n", 1)[1])
    assert parsed["truncated"] is True
    assert parsed["returned"] == len(parsed["events"])
    assert parsed["returned"] < parsed["total"]

    # 9. Invalid image bytes rejected cleanly (#8)
    with pytest.raises(WebcamError):
        decode_image_bytes(b"not-an-image")
