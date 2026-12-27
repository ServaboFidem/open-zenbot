"""Routes for a paired phone that makes speech itself (Phonon, on the phone): the Narrator's words for a reply, and
Phonon's pinned files, fetched once by the computer and served to the phone, which talks to nothing else.

Every POST takes a required JSON body; no route returns or logs the text; the files route serves only the pinned names.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.events.routes import NothingIn
from src.generation.speech import SpeechError
from src.phonon.files import NAMES
from src.phonon.stt_files import NAMES as STT_NAMES

from .speech_routes import READ_FAILED, TEXT_MAX, UNAVAILABLE, narrator

NO_FILE = "No such file."
NOT_YET = "The voice is not downloaded on the computer yet."
STT_NOT_YET = "Speech recognition is not downloaded on the computer yet."
log = logging.getLogger(__name__)


class NarrateIn(BaseModel):
    text: Any = None  # checked in the route: a validation error would echo the reply back


def phone_speech_router(h) -> APIRouter:
    """`h` is the Harness; it is read only inside the routes."""
    r = APIRouter()

    def files():
        if h.phonon_files is None:
            raise HTTPException(503, UNAVAILABLE)
        return h.phonon_files

    def status() -> dict[str, Any]:
        f = files()
        return {**f.status(), "files": [{"name": x.name, "size": x.size, "sha256": x.sha256} for x in f.files]}

    def stt_files():
        if h.stt_files is None:
            raise HTTPException(503, UNAVAILABLE)
        return h.stt_files

    def stt_status() -> dict[str, Any]:
        f = stt_files()
        return {**f.status(), "files": [{"name": x.name, "size": x.size, "sha256": x.sha256} for x in f.files]}

    @r.post("/speech/narrate")
    async def narrate(body: NarrateIn) -> dict[str, str]:
        if not isinstance(body.text, str) or not body.text.strip():
            raise HTTPException(422, "There is nothing to read.")
        if len(body.text) > TEXT_MAX:
            raise HTTPException(422, "That reply is too long to read aloud.")
        if h.speech is None:
            raise HTTPException(503, UNAVAILABLE)
        try:
            text = await h.speech.narrate(body.text, narrator(h), h._model_for)
        except SpeechError as e:
            raise HTTPException(e.status, str(e)) from None
        except Exception as e:  # the reply is in this call's frames: no traceback leaves for the error tracker
            log.warning("narrating for a phone failed: %s", type(e).__name__)
            raise HTTPException(502, READ_FAILED) from None
        return {"text": text}

    @r.get("/speech/phone/status")
    async def phone_status() -> dict[str, Any]:
        return status()

    @r.post("/speech/phone/download")
    async def phone_download(_: NothingIn) -> dict[str, Any]:
        files().start_download()  # False when already running or in place: the status says which
        return status()

    @r.get("/speech/phone/files/{name}")
    async def phone_file(name: str) -> FileResponse:
        if name not in NAMES:
            raise HTTPException(404, NO_FILE)
        f = files()
        pin = next((x for x in f.files if x.name == name), None)
        if pin is None:
            raise HTTPException(404, NO_FILE)
        if not f._in_place(pin):
            raise HTTPException(409, NOT_YET)
        return FileResponse(f.path(name), media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @r.get("/speech/phone/stt/status")
    async def phone_stt_status() -> dict[str, Any]:
        return stt_status()

    @r.post("/speech/phone/stt/download")
    async def phone_stt_download(_: NothingIn) -> dict[str, Any]:
        stt_files().start_download()
        return stt_status()

    @r.get("/speech/phone/stt/files/{name}")
    async def phone_stt_file(name: str) -> FileResponse:
        if name not in STT_NAMES:
            raise HTTPException(404, NO_FILE)
        f = stt_files()
        pin = next((x for x in f.files if x.name == name), None)
        if pin is None:
            raise HTTPException(404, NO_FILE)
        if not f._in_place(pin):
            raise HTTPException(409, STT_NOT_YET)
        return FileResponse(f.path(name), media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    return r
