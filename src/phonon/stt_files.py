"""Pinned Moonshine Tiny (English int8) and Silero VAD files in `<vault>-models/stt/`, served to paired phones.

The phone talks only to the computer, so the computer fetches the six files once (pinned by URL, size and SHA-256) and
serves them under `/speech/phone/stt/files/{name}`. The download reuses `KokoroModel`: part file, size and hash check,
renamed into place, redirects followed by hand. Moonshine Tiny comes from Hugging Face (`huggingface.co` / `*.hf.co`)
and Silero VAD from sherpa-onnx's GitHub release (`github.com` / `release-assets.githubusercontent.com` /
`objects.githubusercontent.com`).
"""

from __future__ import annotations

import httpx

from src.kokoro.model import KokoroModel, ModelFile, _allowed as _github_allowed
from src.phonon.files import allowed as _hf_allowed

_MOONSHINE = ("https://huggingface.co/csukuangfj/sherpa-onnx-moonshine-tiny-en-int8/resolve/"
              "bf2b762c076d8ea61e2af0b3851c9564fb77552e/")
_SILERO = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"

FILES: tuple[ModelFile, ...] = (
    ModelFile("preprocess.onnx", 6_800_738,
              "f33addce61a143460fe753b5ee5b7db255e5140b5b779c065b94f6c83ff0bf4e",
              _MOONSHINE + "preprocess.onnx"),
    ModelFile("encode.int8.onnx", 18_249_187,
              "8774dfba578de027ec6595c2c654a0836434489bc963a0db124a7f181f571acb",
              _MOONSHINE + "encode.int8.onnx"),
    ModelFile("uncached_decode.int8.onnx", 53_216_096,
              "216737000dd5881a17aa043f6bbd286add33e4c3b0ae257153e2ec15438bdc41",
              _MOONSHINE + "uncached_decode.int8.onnx"),
    ModelFile("cached_decode.int8.onnx", 45_264_830,
              "2aff28bba6a03d8dcf5c9feac45462629bae37317442299f28115ad09da773f6",
              _MOONSHINE + "cached_decode.int8.onnx"),
    ModelFile("tokens.txt", 436_688,
              "1165c2aeb9f72f457a83be2d459a09054f27490acd9b41bd43794dfd25e296ea",
              _MOONSHINE + "tokens.txt"),
    ModelFile("silero_vad.onnx", 643_854,
              "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
              _SILERO),
)
NAMES = frozenset(f.name for f in FILES)


def allowed(url: httpx.URL) -> bool:
    """https on Hugging Face (`huggingface.co`, `*.hf.co`) or GitHub release hosts, no user info, default port."""
    return _hf_allowed(url) or _github_allowed(url)


class SttFiles(KokoroModel):
    SUBDIR = "stt"
    SOURCE = "stt"

    def __init__(self, vault_root, *, files: tuple[ModelFile, ...] = FILES, **kw) -> None:
        super().__init__(vault_root, files=files, **kw)

    def allowed_url(self, url: httpx.URL) -> bool:
        return allowed(url)
