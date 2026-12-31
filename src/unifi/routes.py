"""The /unifi HTTP routes: status, settings, API key, live probe/snapshot, event history, test alert, and SSE stream.

Every POST and PUT takes a required JSON body so a cross-site page cannot send one without a preflight.
PUT /key parses the raw body directly so a malformed request never echoes a key in a 422 response."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from src.events.routes import NothingIn
from src.unifi.client import UniFiError
from src.unifi.service import UniFiService

log = logging.getLogger(__name__)
HEARTBEAT_S = 25.0


class SettingsIn(BaseModel):
    enabled: bool | None = None
    host: str | None = None
    port: int | None = None
    verify_ssl: bool | None = None
    ca_file: str | None = None
    tls_server_name: str | None = None
    default_site: str | None = None
    doorbell_watch: bool | None = None
    notify_desktop: bool | None = None
    notify_sonos: bool | None = None
    notify_sms: bool | None = None
    sonos_volume: int | None = None
    sonos_speakers: list[str] | None = None
    cooldown_seconds: int | None = None


def _http_for(err: UniFiError) -> HTTPException:
    if err.kind == "auth":
        return HTTPException(401, "UniFi did not accept this API key.")
    if err.kind == "forbidden":
        return HTTPException(403, "This API key lacks permission for that UniFi endpoint.")
    if err.kind == "not_found":
        return HTTPException(404, "That UniFi resource was not found on the console.")
    if err.kind == "rate_limit":
        return HTTPException(429, "UniFi rate-limited the request. Try again shortly.")
    if err.kind == "tls":
        return HTTPException(502, "Could not verify the UniFi console TLS certificate. Check Verify TLS, CA file, or TLS server name.")
    if err.kind == "network":
        return HTTPException(502, "Could not reach the local UniFi console. Check the host and port.")
    return HTTPException(502, str(err) or "UniFi request failed.")


def unifi_router(
    service: UniFiService,
    sync_mcp: Callable[[], Awaitable[None]] | None = None,
) -> APIRouter:
    r = APIRouter(prefix="/unifi")

    async def sync() -> None:
        if sync_mcp is not None:
            await sync_mcp()

    @r.get("/status")
    async def status() -> dict[str, Any]:
        return service.status()

    @r.put("/settings")
    async def save_settings(body: SettingsIn) -> dict[str, Any]:
        patch = {k: getattr(body, k) for k in body.model_fields_set}
        try:
            st = await service.update_settings(**patch)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        await sync()
        return st

    @r.put("/key")
    async def save_key(request: Request) -> dict[str, Any]:
        ctype = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            raise HTTPException(422, "Send a JSON body with {\"key\": \"...\"}.")
        try:
            raw = await request.json()
        except Exception:  # noqa: BLE001
            raise HTTPException(422, "Send a valid JSON body.") from None
        if not isinstance(raw, dict) or "key" not in raw:
            raise HTTPException(422, "Missing key field.")
        try:
            st = await service.set_key(raw["key"])
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        except Exception as exc:  # noqa: BLE001 - never leak key via exception frames
            log.warning("unifi key save failed: %s", type(exc).__name__)
            raise HTTPException(500, "The key could not be saved.") from None
        await sync()
        return st

    @r.delete("/key")
    async def forget_key() -> dict[str, Any]:
        try:
            st = await service.forget_key()
        except Exception as exc:  # noqa: BLE001
            log.warning("unifi key delete failed: %s", type(exc).__name__)
            raise HTTPException(500, "The key could not be removed.") from None
        await sync()
        return st

    @r.post("/test-connection")
    async def test_connection(_: NothingIn) -> dict[str, Any]:
        if not service.configured:
            raise HTTPException(409, "Set your UniFi console host and API key first.")
        try:
            return await service.test_connection()
        except LookupError as e:
            raise HTTPException(409, str(e)) from None
        except UniFiError as err:
            raise _http_for(err) from None

    @r.post("/refresh")
    async def refresh(_: NothingIn) -> dict[str, Any]:
        if not service.active:
            raise HTTPException(409, "UniFi is not enabled and configured.")
        try:
            await service.refresh_snapshot()
        except LookupError as e:
            raise HTTPException(409, str(e)) from None
        except UniFiError as err:
            raise _http_for(err) from None
        return service.status()

    @r.get("/cameras/{camera_id}/snapshot")
    async def camera_snapshot(camera_id: str, high_quality: bool = False) -> Response:
        if not service.active:
            raise HTTPException(409, "UniFi is not enabled and configured.")
        try:
            raw, media_type = await service.camera_snapshot(camera_id, high_quality=high_quality)
        except LookupError as e:
            raise HTTPException(409, str(e)) from None
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        except UniFiError as err:
            raise _http_for(err) from None
        return Response(content=raw, media_type=media_type, headers={"Cache-Control": "no-store"})

    @r.get("/events")
    async def events(limit: int = 50, kind: str = "", unread: bool = False) -> dict[str, Any]:
        rows = service.store.recent(limit=limit, kind=kind.strip() or None, unread_only=unread)
        return {
            "events": rows,
            "unread": service.store.unread_count(kind="doorbell_ring"),
            "notify_desktop": service.settings.notify_desktop,
        }

    @r.post("/events/{event_id}/read")
    async def mark_event_read(event_id: str, _: NothingIn) -> dict[str, Any]:
        if service.store.get(event_id) is None:
            raise HTTPException(404, "No such event.")
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        count = service.store.mark_read(event_id, at=now)
        return {"read": count, "unread": service.store.unread_count(kind="doorbell_ring")}

    @r.post("/events/read-all")
    async def mark_all_read(_: NothingIn) -> dict[str, Any]:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        count = service.store.mark_read(None, at=now)
        return {"read": count, "unread": 0}

    @r.post("/test-alert")
    async def test_alert(_: NothingIn) -> dict[str, Any]:
        try:
            event = await service.test_alert()
        except PermissionError as e:
            raise HTTPException(429, str(e)) from None
        return {"event": event}

    @r.get("/events/stream")
    async def stream() -> StreamingResponse:
        async def gen():
            q = service.subscribe()
            try:
                yield 'data: {"kind": "connected"}\n\n'
                while True:
                    try:
                        event = await asyncio.wait_for(q.get(), timeout=HEARTBEAT_S)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            finally:
                service.unsubscribe(q)

        return StreamingResponse(gen(), media_type="text/event-stream")

    return r
