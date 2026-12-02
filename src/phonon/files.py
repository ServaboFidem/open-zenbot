"""Phonon's four pinned files in `<vault>-models/phonon/`, a private folder, fetched from Hugging Face for phones.

The phone talks only to the computer, so the computer fetches the files once (pinned by URL, size and SHA-256) and
serves them under `/speech/phone/files/{name}`. The download is Kokoro's (`KokoroModel`): a part file renamed into
place when size and hash match, redirects followed by hand. Hugging Face answers a small file with a relative
redirect on `huggingface.co` and a large one with a redirect to its CDN on a `*.hf.co` host.
"""

from __future__ import annotations

import httpx

from src.kokoro.model import KokoroModel, ModelFile

_MODEL = "https://huggingface.co/gradium/phonon-31m-en/resolve/8f7a37c94a4c58b04c8287300c53f11d2e208eae/"
_EASTON = ("https://huggingface.co/gradium/phonon-voices/resolve/da6c9ec0d47be8df5c87c730a3aa97187f3229c3/"
           "voices/LMDIYE0Oa377Qh6Z.safetensors")

FILES: tuple[ModelFile, ...] = (
    ModelFile("config.json", 4634, "b5d0f88353638370d94035b7d73d7d6577c0554d78f8d7ecfd40490aae39ae85",
              _MODEL + "config.json"),
    ModelFile("tokenizer.json", 277967, "691a00068fa7b989f2f3e5ae5daa2d1a5bb319f2d5360deafcfb19a8bb6e7936",
              _MODEL + "tokenizer.json"),
    ModelFile("model.q8.gguf", 64512352, "a7d9aad2cd6dc66473f24a08bc6d2939030ef4d751ef82349361fbef3272dbae",
              _MODEL + "model.q8.gguf"),
    ModelFile("Easton.safetensors", 256136, "45c582673cb20edb04ddcca2b5a8865ddfb0a82599efadb269021e87d20fbdd4",
              _EASTON),
)
NAMES = frozenset(f.name for f in FILES)


def allowed(url: httpx.URL) -> bool:
    """https, `huggingface.co` or a host ending `.hf.co`, no user info, the default port."""
    host = url.host or ""
    return (url.scheme == "https" and (host == "huggingface.co" or host.endswith(".hf.co"))
            and not url.userinfo and url.port in (None, 443))


class PhononFiles(KokoroModel):
    SUBDIR = "phonon"
    SOURCE = "phonon"

    def __init__(self, vault_root, *, files: tuple[ModelFile, ...] = FILES, **kw) -> None:
        super().__init__(vault_root, files=files, **kw)

    def allowed_url(self, url: httpx.URL) -> bool:
        return allowed(url)
