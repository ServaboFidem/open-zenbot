"""The routes a paired phone uses to make speech itself: the Narrator's words, and Phonon's files from the computer."""

from __future__ import annotations

import hashlib
import json

import httpx
import pytest

from src.generation.speech import Speech, SpeechConfig
from src.harness.api import Harness, create_app
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.harness.phone_speech_routes import phone_speech_router
from src.kokoro.model import ModelFile
from src.memory.ledger import Ledger
from src.phonon import files as pf
from src.phonon import stt_files as sf
from src.phonon.files import PhononFiles
from src.phonon.stt_files import SttFiles
from src.providers.interface import ProviderUnavailable
from src.skills.catalog import Catalog

from .conftest import ScriptedProvider, completion

BARE = {"zen_bare": True}
CONFIG = b'{"stand-in": "config"}'
CONFIG_PIN = ModelFile("config.json", len(CONFIG), hashlib.sha256(CONFIG).hexdigest(),
                       "https://huggingface.co/gradium/x/resolve/abc/config.json")
TOKENS = b"a 0\nb 1\n"
TOKENS_PIN = ModelFile("tokens.txt", len(TOKENS), hashlib.sha256(TOKENS).hexdigest(),
                       "https://huggingface.co/csukuangfj/x/resolve/abc/tokens.txt")


def _app(vault, tmp_path, narration=("Spoken words.",), narrator=True, enabled=False):
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    replies = [n if isinstance(n, Exception) else completion(n) for n in narration]
    h = Harness(config=cfg, provider=ScriptedProvider(replies), ledger=Ledger(vault), catalog=Catalog())
    if narrator:
        h.add_bot(Bot(name="Narrator", role="Reads aloud.", instructions="Speak.", id="narrator", narrates=True))
    h.speech = Speech(SpeechConfig(enabled=enabled), key_ref=lambda: None, ledger=h.ledger)
    h.phonon_files = PhononFiles(vault, files=(CONFIG_PIN,), free_bytes=lambda p: 10_000_000_000,
                                 transport=httpx.MockTransport(lambda r: httpx.Response(200, content=CONFIG)),
                                 ledger=h.ledger)
    h.stt_files = SttFiles(vault, files=(TOKENS_PIN,), free_bytes=lambda p: 10_000_000_000,
                           transport=httpx.MockTransport(lambda r: httpx.Response(200, content=TOKENS)),
                           ledger=h.ledger)
    app = create_app(h)
    return h, httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost")


def _speech_entries(h):
    return [e.data for e in h.ledger.iter() if e.kind == "speech"]


async def test_narrate_answers_the_narrators_text_even_with_read_aloud_off(vault, tmp_path):
    h, c = _app(vault, tmp_path, enabled=False)
    async with c:
        r = await c.post("/speech/narrate", json={"text": "# Title\n\nSECRET-REPLY body."})
    assert r.status_code == 200 and r.json() == {"text": "Spoken words."}
    [entry] = _speech_entries(h)
    assert entry["phone"] is True and entry["stage"] == "narrate"
    assert entry["chars_in"] == len("# Title\n\nSECRET-REPLY body.") and entry["chars_out"] == len("Spoken words.")
    assert "SECRET-REPLY" not in json.dumps(entry) and "Spoken words" not in json.dumps(entry)


async def test_narrate_without_a_narrator_is_409_and_empty_or_long_text_is_422(vault, tmp_path):
    _, c = _app(vault, tmp_path, narrator=False)
    async with c:
        r = await c.post("/speech/narrate", json={"text": "hi"})
        assert r.status_code == 409 and r.json()["detail"] == "No Narrator bot is loaded, so replies cannot be read aloud."
        for text in ("", "   ", "SECRET-LONG" + "x" * 20_000):
            r = await c.post("/speech/narrate", json={"text": text})
            assert r.status_code == 422 and "SECRET-LONG" not in r.text
        r = await c.post("/speech/narrate", json={"text": 5, "extra": "SECRET-ECHO"})
        assert r.status_code == 422 and "SECRET-ECHO" not in r.text


async def test_narrate_failure_is_502_and_the_ledger_holds_sizes_only(vault, tmp_path):
    h, c = _app(vault, tmp_path, narration=(ProviderUnavailable("down", cause="network"),))
    async with c:
        r = await c.post("/speech/narrate", json={"text": "SECRET-REPLY"})
    assert r.status_code == 502
    assert r.json()["detail"] == "The Narrator could not rewrite this reply. Try again in a moment."
    [entry] = _speech_entries(h)
    assert entry["phone"] is True and entry["stage"] == "narrate" and entry["error"]
    assert "SECRET-REPLY" not in json.dumps(entry)


async def test_an_empty_narration_is_502(vault, tmp_path):
    _, c = _app(vault, tmp_path, narration=("   ",))
    async with c:
        r = await c.post("/speech/narrate", json={"text": "hello"})
    assert r.status_code == 502 and r.json()["detail"] == "The Narrator returned nothing to read."


async def test_files_route_serves_only_pinned_names(vault, tmp_path):
    _, c = _app(vault, tmp_path)
    async with c:
        assert (await c.get("/speech/phone/files/..%2Fproviders.json")).status_code == 404  # no route matches
        for name in ("x.json", "model.q8.gguf.part", "CONFIG.JSON", "..providers.json"):
            r = await c.get(f"/speech/phone/files/{name}")
            assert r.status_code == 404 and r.json()["detail"] == "No such file.", name


async def test_files_route_is_409_before_the_download_and_streams_after(vault, tmp_path):
    h, c = _app(vault, tmp_path)
    async with c:
        r = await c.get("/speech/phone/files/config.json")
        assert r.status_code == 409 and r.json()["detail"] == "The voice is not downloaded on the computer yet."
        assert (await c.post("/speech/phone/download", json={})).status_code == 200
        await h.phonon_files._task
        r = await c.get("/speech/phone/files/config.json")
    assert r.status_code == 200 and r.content == CONFIG
    assert r.headers["cache-control"] == "no-store"


async def test_status_lists_the_pinned_files(vault, tmp_path):
    _, c = _app(vault, tmp_path)
    async with c:
        r = await c.get("/speech/phone/status")
    body = r.json()
    assert r.status_code == 200 and body["state"] == "absent"
    assert body["files"] == [{"name": "config.json", "size": len(CONFIG), "sha256": CONFIG_PIN.sha256}]


async def test_status_after_download_is_ready(vault, tmp_path):
    h, c = _app(vault, tmp_path)
    async with c:
        r = await c.post("/speech/phone/download", json={})
        assert r.status_code == 200 and r.json()["state"] in ("downloading", "ready")
        await h.phonon_files._task
        assert (await c.get("/speech/phone/status")).json()["state"] == "ready"


async def test_every_phone_speech_route_needs_the_sign_in(vault, tmp_path):
    _, c = _app(vault, tmp_path)
    async with c:
        assert (await c.post("/speech/narrate", json={"text": "hi"}, extensions=BARE)).status_code == 401
        assert (await c.get("/speech/phone/status", extensions=BARE)).status_code == 401
        assert (await c.post("/speech/phone/download", json={}, extensions=BARE)).status_code == 401
        assert (await c.get("/speech/phone/files/config.json", extensions=BARE)).status_code == 401
        assert (await c.get("/speech/phone/stt/status", extensions=BARE)).status_code == 401
        assert (await c.post("/speech/phone/stt/download", json={}, extensions=BARE)).status_code == 401
        assert (await c.get("/speech/phone/stt/files/tokens.txt", extensions=BARE)).status_code == 401


async def test_every_post_needs_a_json_body(vault, tmp_path):
    h, c = _app(vault, tmp_path)
    posts = [r for r in phone_speech_router(h).routes if "POST" in (getattr(r, "methods", None) or ())]
    assert posts
    async with c:
        for route in posts:
            assert (await c.post(route.path)).status_code == 422
            assert (await c.post(route.path, data={"a": "b"})).status_code == 422
            assert (await c.post(route.path, content="{}", headers={"content-type": "text/plain"})).status_code == 422


def test_the_harness_builds_phonon_files_in_models_phonon(vault, tmp_path):
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    assert isinstance(h.phonon_files, PhononFiles) and h.phonon_files.files == pf.FILES
    assert h.phonon_files.dir.name == "phonon"
    assert isinstance(h.stt_files, SttFiles) and h.stt_files.files == sf.FILES
    assert h.stt_files.dir.name == "stt"


async def test_stt_files_route_serves_only_pinned_names_and_streams_after_download(vault, tmp_path):
    h, c = _app(vault, tmp_path)
    async with c:
        r = await c.get("/speech/phone/stt/files/unknown.onnx")
        assert r.status_code == 404 and r.json()["detail"] == "No such file."
        r = await c.get("/speech/phone/stt/files/tokens.txt")
        assert r.status_code == 409 and r.json()["detail"] == "Speech recognition is not downloaded on the computer yet."
        assert (await c.post("/speech/phone/stt/download", json={})).status_code == 200
        await h.stt_files._task
        status = (await c.get("/speech/phone/stt/status")).json()
        assert status["state"] == "ready"
        assert status["files"] == [{"name": "tokens.txt", "size": len(TOKENS), "sha256": TOKENS_PIN.sha256}]
        r = await c.get("/speech/phone/stt/files/tokens.txt")
    assert r.status_code == 200 and r.content == TOKENS
    assert r.headers["cache-control"] == "no-store"
