"""Pinned Moonshine Tiny + Silero VAD files on the computer, served to paired phones."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from src.kokoro.model import ModelFile
from src.memory.ledger import Kind
from src.phonon.stt_files import FILES, NAMES, SttFiles
from src.vault_settings import models_dir

A = b"moonshine-bytes-" * 30
B = b"silero-vad-bytes-" * 40
HF = "https://huggingface.co/"
GH = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
BIG = lambda p: 10_000_000_000  # noqa: E731


def stand_ins() -> tuple[ModelFile, ...]:
    return (
        ModelFile("tokens.txt", len(A), hashlib.sha256(A).hexdigest(), HF + "csukuangfj/x/resolve/abc/tokens.txt"),
        ModelFile("silero_vad.onnx", len(B), hashlib.sha256(B).hexdigest(), GH + "silero_vad.onnx"),
    )


BODIES = {"tokens.txt": A, "silero_vad.onnx": B}


def build(tmp_path: Path, handler, **kw) -> SttFiles:
    kw.setdefault("free_bytes", BIG)
    kw.setdefault("files", stand_ins())
    return SttFiles(tmp_path / "vault", transport=httpx.MockTransport(handler), **kw)


def plain(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=BODIES[request.url.path.rsplit("/", 1)[-1]])


async def test_downloads_every_file_into_models_stt(tmp_path: Path):
    m = build(tmp_path, plain)
    await m.download()
    assert m.status()["state"] == "ready"
    d = models_dir(tmp_path / "vault") / "stt"
    assert m.dir == d
    assert (d / "tokens.txt").read_bytes() == A and (d / "silero_vad.onnx").read_bytes() == B


async def test_follows_hf_and_github_release_redirects(tmp_path: Path):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen.append(url)
        name = url.rsplit("/", 1)[-1]
        if url.startswith(HF + "csukuangfj/"):
            return httpx.Response(302, headers={"location": "https://us.aws.cdn.hf.co/" + name})
        if url.startswith(GH):
            return httpx.Response(302, headers={"location": "https://release-assets.githubusercontent.com/" + name})
        return httpx.Response(200, content=BODIES[name])

    m = build(tmp_path, handler)
    await m.download()
    assert m.status()["state"] == "ready"
    assert any(u.startswith("https://us.aws.cdn.hf.co/") for u in seen)
    assert any(u.startswith("https://release-assets.githubusercontent.com/") for u in seen)


async def test_refuses_a_redirect_to_another_host(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host in ("huggingface.co", "github.com"):
            return httpx.Response(302, headers={"location": "https://evil.example/x"})
        return httpx.Response(200, content=A)

    m = build(tmp_path, handler)
    await m.download()
    assert m.status()["state"] == "failed" and m.status()["error"] == "source_changed"


async def test_ledger_entry_names_stt_and_holds_no_url(tmp_path: Path):
    class Ledger:
        def __init__(self) -> None:
            self.entries: list[tuple] = []

        def append(self, kind, bot_id, session_id, **data):
            self.entries.append((kind, data))

    led = Ledger()
    m = build(tmp_path, plain, ledger=led)
    await m.download()
    kind, data = led.entries[-1]
    assert kind == Kind.speech and data["event"] == "model" and data["source"] == "stt" and data["ok"] is True
    assert "huggingface" not in repr(data) and "github" not in repr(data) and str(tmp_path) not in repr(data)


def test_the_real_stt_pins_are_complete():
    assert {f.name: (f.size, f.sha256) for f in FILES} == {
        "preprocess.onnx": (6_800_738, "f33addce61a143460fe753b5ee5b7db255e5140b5b779c065b94f6c83ff0bf4e"),
        "encode.int8.onnx": (18_249_187, "8774dfba578de027ec6595c2c654a0836434489bc963a0db124a7f181f571acb"),
        "uncached_decode.int8.onnx": (53_216_096, "216737000dd5881a17aa043f6bbd286add33e4c3b0ae257153e2ec15438bdc41"),
        "cached_decode.int8.onnx": (45_264_830, "2aff28bba6a03d8dcf5c9feac45462629bae37317442299f28115ad09da773f6"),
        "tokens.txt": (436_688, "1165c2aeb9f72f457a83be2d459a09054f27490acd9b41bd43794dfd25e296ea"),
        "silero_vad.onnx": (643_854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    }
    assert NAMES == frozenset(f.name for f in FILES)
