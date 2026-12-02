"""Phonon's pinned files on the computer, served to paired phones. The network is an httpx.MockTransport."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from src.kokoro.model import ModelFile
from src.memory.ledger import Kind
from src.phonon.files import FILES, NAMES, PhononFiles
from src.vault_settings import models_dir

A = b"config-bytes-" * 30
B = b"model-bytes-" * 70
HF = "https://huggingface.co/"
BIG = lambda p: 10_000_000_000  # noqa: E731


def stand_ins() -> tuple[ModelFile, ...]:
    return (ModelFile("a.json", len(A), hashlib.sha256(A).hexdigest(), HF + "gradium/x/resolve/abc/a.json"),
            ModelFile("b.gguf", len(B), hashlib.sha256(B).hexdigest(), HF + "gradium/x/resolve/abc/b.gguf"))


BODIES = {"a.json": A, "b.gguf": B}


def build(tmp_path: Path, handler, **kw) -> PhononFiles:
    kw.setdefault("free_bytes", BIG)
    kw.setdefault("files", stand_ins())
    return PhononFiles(tmp_path / "vault", transport=httpx.MockTransport(handler), **kw)


def plain(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=BODIES[request.url.path.rsplit("/", 1)[-1]])


async def test_downloads_every_file_into_models_phonon(tmp_path: Path):
    m = build(tmp_path, plain)
    await m.download()
    assert m.status()["state"] == "ready"
    d = models_dir(tmp_path / "vault") / "phonon"
    assert m.dir == d
    assert (d / "a.json").read_bytes() == A and (d / "b.gguf").read_bytes() == B


async def test_follows_a_relative_redirect_on_huggingface_and_a_cdn_hop(tmp_path: Path):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen.append(url)
        name = url.rsplit("/", 1)[-1]
        if url.startswith(HF + "gradium/"):
            return httpx.Response(307, headers={"location": "/api/resolve-cache/" + name})
        if url.startswith(HF + "api/resolve-cache/"):
            return httpx.Response(302, headers={"location": "https://us.aws.cdn.hf.co/" + name})
        if url.startswith("https://us.aws.cdn.hf.co/"):
            return httpx.Response(200, content=BODIES[name])
        return httpx.Response(404)

    m = build(tmp_path, handler)
    await m.download()
    assert m.status()["state"] == "ready"
    assert any(u.startswith(HF + "api/resolve-cache/") for u in seen)
    assert any(u.startswith("https://us.aws.cdn.hf.co/") for u in seen)


async def test_refuses_a_redirect_to_another_host(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "huggingface.co":
            return httpx.Response(302, headers={"location": "https://evil.example/x"})
        return httpx.Response(200, content=A)

    m = build(tmp_path, handler)
    await m.download()
    assert m.status()["state"] == "failed" and m.status()["error"] == "source_changed"
    assert not any(m.dir.iterdir()) if m.dir.exists() else True


async def test_refuses_a_lookalike_host_and_plain_http(tmp_path: Path):
    for bad in ("https://huggingface.co.evil.example/x", "http://us.aws.cdn.hf.co/x",
                "https://evilhf.co/x", "https://u:p@cdn.hf.co/x", "https://cdn.hf.co:8443/x"):
        def handler(request: httpx.Request, bad=bad) -> httpx.Response:
            if str(request.url).startswith(HF):
                return httpx.Response(302, headers={"location": bad})
            return httpx.Response(200, content=A)

        m = build(tmp_path / bad.replace(":", "_").replace("/", "_"), handler)
        await m.download()
        assert m.status()["error"] == "source_changed", bad


async def test_a_wrong_hash_is_source_changed_and_leaves_nothing(tmp_path: Path):
    m = build(tmp_path, lambda r: httpx.Response(200, content=b"x" * len(A) if r.url.path.endswith(".json")
                                                 else B))
    await m.download()
    assert m.status()["error"] == "source_changed"
    assert not (m.dir / "a.json").exists() and not list(m.dir.glob("*.part"))


async def test_ledger_entry_names_phonon_and_holds_no_url(tmp_path: Path):
    class Ledger:
        def __init__(self) -> None:
            self.entries: list[tuple] = []

        def append(self, kind, bot_id, session_id, **data):
            self.entries.append((kind, data))

    led = Ledger()
    m = build(tmp_path, plain, ledger=led)
    await m.download()
    kind, data = led.entries[-1]
    assert kind == Kind.speech and data["event"] == "model" and data["source"] == "phonon" and data["ok"] is True
    assert "huggingface" not in repr(data) and str(tmp_path) not in repr(data)


def test_the_real_pins_are_the_spec_values():
    assert {f.name: (f.size, f.sha256) for f in FILES} == {
        "config.json": (4634, "b5d0f88353638370d94035b7d73d7d6577c0554d78f8d7ecfd40490aae39ae85"),
        "tokenizer.json": (277967, "691a00068fa7b989f2f3e5ae5daa2d1a5bb319f2d5360deafcfb19a8bb6e7936"),
        "model.q8.gguf": (64512352, "a7d9aad2cd6dc66473f24a08bc6d2939030ef4d751ef82349361fbef3272dbae"),
        "Easton.safetensors": (256136, "45c582673cb20edb04ddcca2b5a8865ddfb0a82599efadb269021e87d20fbdd4"),
    }
    assert NAMES == frozenset(f.name for f in FILES)
    base = "https://huggingface.co/gradium/phonon-31m-en/resolve/8f7a37c94a4c58b04c8287300c53f11d2e208eae/"
    urls = {f.name: f.url for f in FILES}
    assert urls["config.json"] == base + "config.json" and urls["model.q8.gguf"] == base + "model.q8.gguf"
    assert urls["Easton.safetensors"] == ("https://huggingface.co/gradium/phonon-voices/resolve/"
                                          "da6c9ec0d47be8df5c87c730a3aa97187f3229c3/voices/LMDIYE0Oa377Qh6Z.safetensors")
