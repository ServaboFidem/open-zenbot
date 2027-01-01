"""The /webcam HTTP routes: status, settings, devices, model downloads, snapshots, face enrollment,
presence history, test greeting, and SSE stream.

Every POST and PUT takes a required JSON body so a cross-site page cannot send one without a preflight."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from src.events.routes import NothingIn
from src.webcam.capture import WebcamError
from src.webcam.service import GREETING_KINDS, WebcamService

HEARTBEAT_S = 25.0


class WebcamSettingsIn(BaseModel):
    enabled: bool | None = None
    device_index: int | None = None
    presence_watch: bool | None = None
    poll_interval_seconds: int | None = None
    away_after_seconds: int | None = None
    greeting_cooldown_seconds: int | None = None
    match_threshold: float | None = None
    notify_desktop: bool | None = None
    notify_spoken: bool | None = None
    remember_in_hindsight: bool | None = None
    greeting_template: str | None = None


class EnrollFaceIn(BaseModel):
    name: str
    person_id: str | None = None
    image_b64: str | None = None
    memory_person: str | None = None


class LinkFaceIn(BaseModel):
    memory_person: str = ""


class TestGreetingIn(BaseModel):
    name: str = ""


def _http_for(err: WebcamError) -> HTTPException:
    if err.kind == "models_missing":
        return HTTPException(409, str(err))
    if err.kind == "invalid_image":
        return HTTPException(422, str(err))
    if err.kind == "unavailable":
        return HTTPException(503, str(err))
    return HTTPException(502, str(err) or "Webcam operation failed.")


def webcam_router(service: WebcamService) -> APIRouter:
    r = APIRouter(prefix="/webcam")

    @r.get("/status")
    async def status() -> dict[str, Any]:
        return service.status()

    @r.put("/settings")
    async def save_settings(body: WebcamSettingsIn) -> dict[str, Any]:
        patch = {k: getattr(body, k) for k in body.model_fields_set}
        try:
            return await service.update_settings(**patch)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @r.get("/devices")
    async def list_devices() -> dict[str, Any]:
        devices = await service.list_devices()
        return {"devices": devices}

    @r.post("/models/download")
    async def download_models(_: NothingIn) -> dict[str, Any]:
        return service.start_model_download()

    @r.delete("/models")
    async def remove_models() -> dict[str, Any]:
        return await service.remove_models()

    @r.get("/snapshot")
    async def snapshot(annotated: bool = True, fresh: bool = True) -> Response:
        try:
            jpg = await service.snapshot_jpeg(annotated=annotated, fresh=fresh)
        except WebcamError as err:
            raise _http_for(err) from None
        return Response(content=jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @r.post("/detect")
    async def detect_now(_: NothingIn) -> dict[str, Any]:
        try:
            return await service.detect_now()
        except WebcamError as err:
            raise _http_for(err) from None

    @r.get("/memory-people")
    async def memory_people() -> dict[str, Any]:
        return {"people": service.list_memory_people()}

    @r.get("/faces")
    async def list_faces() -> dict[str, Any]:
        return {"people": service.list_people_enriched()}

    @r.post("/faces/enroll")
    async def enroll_face(body: EnrollFaceIn) -> dict[str, Any]:
        try:
            person = await service.enroll(
                body.name,
                person_id=body.person_id,
                image_b64=body.image_b64,
                memory_person=body.memory_person,
            )
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        except LookupError as e:
            raise HTTPException(404, str(e)) from None
        except WebcamError as err:
            raise _http_for(err) from None
        return {"person": person, "people": service.list_people_enriched()}

    @r.put("/faces/{person_id}/link")
    async def link_face(person_id: str, body: LinkFaceIn) -> dict[str, Any]:
        try:
            person = service.link_person(person_id, body.memory_person)
        except LookupError as e:
            raise HTTPException(404, str(e)) from None
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        return {"person": person, "people": service.list_people_enriched()}

    @r.delete("/faces/{person_id}")
    async def delete_face(person_id: str) -> dict[str, Any]:
        deleted = service.store.delete_person(person_id)
        if not deleted:
            raise HTTPException(404, "Person not found.")
        service.present_people.pop(person_id, None)
        return {"deleted": True, "people": service.list_people_enriched()}

    @r.get("/events")
    async def events(limit: int = 50, kind: str = "", unread: bool = False) -> dict[str, Any]:
        rows = service.store.recent_events(limit=limit, kind=kind.strip() or None, unread_only=unread)
        return {
            "events": rows,
            "unread": service.store.unread_count(kinds=GREETING_KINDS),
            "notify_desktop": service.settings.notify_desktop,
        }

    @r.get("/events/{event_id}/audio")
    async def event_audio(event_id: str) -> Response:
        try:
            wav = await service.greeting_audio(event_id)
        except LookupError as e:
            raise HTTPException(404, str(e)) from None
        except WebcamError as err:
            raise _http_for(err) from None
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @r.post("/events/{event_id}/read")
    async def mark_read(event_id: str, _: NothingIn) -> dict[str, Any]:
        when = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        service.store.mark_read(event_id, when)
        return {"unread": service.store.unread_count(kinds=GREETING_KINDS)}

    @r.post("/events/read-all")
    async def mark_all_read(_: NothingIn) -> dict[str, Any]:
        when = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        service.store.mark_all_read(when)
        return {"unread": 0}

    @r.post("/test-greeting")
    async def test_greeting(body: TestGreetingIn) -> dict[str, Any]:
        try:
            ev = await service.send_test_greeting(body.name)
        except ValueError as e:
            raise HTTPException(429, str(e)) from None
        return {"event": ev}

    @r.get("/events/stream")
    async def stream() -> StreamingResponse:
        q = service.subscribe()

        async def gen():
            try:
                yield f"event: hello\ndata: {json.dumps({'watcher_state': service.watcher_state})}\n\n"
                while True:
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=HEARTBEAT_S)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    yield f"event: {msg['event']}\ndata: {json.dumps(msg['data'], ensure_ascii=False)}\n\n"
            finally:
                service.unsubscribe(q)

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return r
