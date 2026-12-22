"""Approvals, rooms, orchestrator, browser skill recorder, and ledger routes."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from src.memory.exclusion import exclusion
from src.providers.interface import ProviderError, UnboundProvider
from src.rooms.room import Attachment, RoomError
from src.skills.loader import _slugify
from src.skills.recorder import Recorder, RecorderError, draft_skill
from src.vault_settings import discovered_skills_dir

from . import chat_files, chat_turn
from .onboarding import ASSISTANT_ID

MAX_PICTURES = 4
TOO_MANY_PICTURES = "At most 4 pictures a message."


class DecisionIn(BaseModel):
    approved: bool


class RoomIn(BaseModel):
    name: str
    members: list[str]


class MembersIn(BaseModel):
    members: list[str]


class OrchestrateIn(BaseModel):
    text: str
    new_topic: bool = False
    uploads: list[str] = Field(default_factory=list, max_length=10)  # the message's files (POST /uploads), as for a task


class ArchivedIn(BaseModel):
    archived: bool


class PostIn(BaseModel):
    text: str
    reply_to: str | None = None
    author: str = "user"


class RecordStartIn(BaseModel):
    name: str


class RecordActionIn(BaseModel):
    kind: str
    target: str
    value: str | None = None
    intent: str = ""
    url: str = ""
    secret: bool = False  # the browser says the field is a password-type input


class DraftIn(BaseModel):
    name: str
    use: str


def _room_call(fn: Callable[..., Any], *args: Any) -> Any:
    try:
        return fn(*args)
    except RoomError as e:
        raise HTTPException(404 if str(e).startswith("no room") else 422, str(e)) from None


def _room_status(room: Any) -> dict[str, Any]:
    d, _ = exclusion.redact_obj(room.to_dict())
    return d


def room_router(
    h: Any,
    *,
    open_tokens: Any,
    serve_attachment: Callable[..., Response],
    attachment_thumbnail: Callable[[str, int], Awaitable[Response]],
) -> APIRouter:
    """`h` is the Harness; it is read only inside the routes."""
    r = APIRouter()

    # approvals

    @r.get("/approvals")
    async def list_approvals(state: str | None = None) -> list[dict[str, Any]]:
        return [req.to_dict() for req in h.approvals.list(state)]

    @r.post("/approvals/{approval_id}/decide")
    async def decide(approval_id: str, body: DecisionIn) -> dict[str, Any]:
        if h.approvals.get(approval_id) is None:
            raise HTTPException(404, "no such approval")
        try:
            req = h.approvals.decide(approval_id, body.approved)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        if req.tool == "learn_page" and h.learner is not None:  # a held discovery: write it or remember the denial
            await h.learner.decide(req, body.approved)
        return req.to_dict()

    # rooms: text only, tools stay in each bot's own session

    @r.get("/rooms")
    async def list_rooms() -> list[dict[str, Any]]:
        return [_room_status(rm) for rm in sorted(h.rooms.list(), key=lambda rm: rm.last_active, reverse=True)]

    @r.post("/orchestrate")
    async def orchestrate(body: OrchestrateIn) -> dict[str, Any]:
        if not body.text.strip():
            raise HTTPException(422, "text is empty")
        if not h.bound:
            raise HTTPException(503, UnboundProvider.MESSAGE)
        if h.orchestrator is None or ASSISTANT_ID not in h.bots:
            return {"outcome": "task"}
        # held from before the first await, as a task's are: DELETE and the sweep leave them while this routes. A
        # message routed to a room is recorded naming them, which keeps them; otherwise the page sends them with the
        # task it starts next, and the claim is released here
        sending = list(dict.fromkeys(body.uploads))
        h.claim_uploads(sending)
        try:
            return await _orchestrate(body, sending)
        finally:
            h.release_uploads(sending)

    async def _orchestrate(body: OrchestrateIn, sending: list[str]) -> dict[str, Any]:
        files: list[chat_files.Upload] = []
        for upload_id in sending:  # read and checked as a task's are, before anything is routed
            try:
                files.append((await asyncio.to_thread(chat_files.read, h.config.vault_root, upload_id))[0])
            except chat_files.FileRefused as e:
                raise HTTPException(422, str(e)) from None
        if sum(up.kind == "image" for up in files) > MAX_PICTURES:
            raise HTTPException(422, TOO_MANY_PICTURES)
        vault = h.config.vault_root
        sent = [{"id": up.id, "name": up.name, "kind": up.kind, "path": chat_turn.relative(vault, up)} for up in files]
        lines = [chat_turn.attached(f["name"], f["path"]) for f in sent]
        recent = [x for x in h.recent_files(ASSISTANT_ID) if x not in lines]
        try:
            out = await h.orchestrator.route(body.text, context=h.recent_exchange(ASSISTANT_ID),
                                             files=recent + lines, new_topic=body.new_topic)
        except (ProviderError, RoomError) as e:  # RoomError: a room refused the text; answer directly instead
            err = f"{type(e).__name__}: {e}"
            h.ledger.append("error", ASSISTANT_ID, "", where="orchestrate", error=err)
            return {"outcome": "task", "fallback": err}
        if out.outcome == "room":
            h._last_routed_at = datetime.now(timezone.utc)  # the direct chat before this is no longer "just now"
            room = h.rooms.get(out.room_id) if out.room_id else None
            try:
                h.conversations.record(ASSISTANT_ID, body.text, "routed", f"(Sent to the room {room.name if room else ''!r}.)",
                                       files=sent)
            except Exception as e:  # noqa: BLE001 - the room is open; a failed record must not turn the route into a 500
                h.ledger.append("error", ASSISTANT_ID, "", where="orchestrate_record", error=f"{type(e).__name__}: {e}")
        if out.outcome == "studio" and out.bot_id:
            h._last_routed_at = datetime.now(timezone.utc)
            bot = h.bots[out.bot_id]
            try:
                # a design starts in a conversation of its own; the GUI opens it and starts the task there
                conv = h.conversations.current(bot.id)
                if conv is None or conv.exchanges:
                    conv = h.conversations.start_new(bot.id)
                h.conversations.record(ASSISTANT_ID, body.text, "routed", f"(Sent to {bot.name}.)")
            except Exception as e:  # noqa: BLE001 - without a conversation to hand over to, ZenBot answers itself
                err = f"{type(e).__name__}: {e}"
                h.ledger.append("error", ASSISTANT_ID, "", where="orchestrate_record", error=err)
                return {"outcome": "task", "fallback": err}
            return {**out.to_dict(), "conversation_id": conv.id}
        return out.to_dict()

    @r.put("/rooms/{room_id}/archived")
    async def archive_room(room_id: str, body: ArchivedIn) -> dict[str, Any]:
        return _room_status(_room_call(h.rooms.archive, room_id, body.archived))

    @r.delete("/rooms/{room_id}", status_code=204)
    async def delete_room(room_id: str) -> Response:
        try:
            h.rooms.delete(room_id)
        except RoomError as e:
            raise HTTPException(404 if str(e).startswith("no room") else 409, str(e)) from None
        return Response(status_code=204)

    def _room_attachment(room_id: str, attachment_id: str) -> Attachment:
        room = _room_call(h.rooms.get, room_id)
        att = next((a for p in room.posts for a in p.attachments if a.id == attachment_id), None)
        if att is None:
            raise HTTPException(404, "no such attachment")
        return att

    @r.post("/rooms/{room_id}/attachments/{attachment_id}/open")
    async def open_room_attachment(room_id: str, attachment_id: str) -> dict[str, str]:
        _room_attachment(room_id, attachment_id)  # see open_conversation_attachment: a closed page cannot ask
        return {"token": open_tokens.issue(("room", room_id, attachment_id))}

    @r.get("/rooms/{room_id}/attachments/{attachment_id}")
    async def room_attachment(room_id: str, attachment_id: str, preview: str = "",
                              open_: str = Query("", alias="open"), w: int = 0) -> Response:
        att = _room_attachment(room_id, attachment_id)
        if w and not open_:
            return await attachment_thumbnail(att.path, w)
        opened = bool(open_) and open_tokens.redeem(open_, ("room", room_id, attachment_id))
        return serve_attachment(att.path, opened=opened, preview=preview == "1")

    @r.post("/rooms")
    async def create_room(body: RoomIn) -> dict[str, Any]:
        return _room_status(_room_call(h.rooms.create, body.name, body.members))

    @r.put("/rooms/{room_id}/members")
    async def set_room_members(room_id: str, body: MembersIn) -> dict[str, Any]:
        return _room_status(_room_call(h.rooms.set_members, room_id, body.members))

    @r.post("/rooms/{room_id}/posts")
    async def post_to_room(room_id: str, body: PostIn) -> dict[str, Any]:
        try:
            post = await h.rooms.post(room_id, body.author, body.text, reply_to=body.reply_to)
        except RoomError as e:
            raise HTTPException(404 if str(e).startswith("no room") else 422, str(e)) from None
        return post.to_dict()

    @r.post("/rooms/{room_id}/conversations")
    async def new_room_conversation(room_id: str) -> dict[str, Any]:
        _room_call(h.rooms.new_conversation, room_id)
        return _room_status(h.rooms.get(room_id))

    @r.post("/rooms/{room_id}/conversations/{conv_id}/current")
    async def resume_room_conversation(room_id: str, conv_id: str) -> dict[str, Any]:
        _room_call(h.rooms.select_conversation, room_id, conv_id)
        return _room_status(h.rooms.get(room_id))

    @r.get("/rooms/{room_id}/turn")
    async def room_turn(room_id: str) -> dict[str, Any]:
        room = _room_call(h.rooms.get, room_id)
        h.rooms.turns.expire_overdue(room)
        return _room_status(room)

    # recorder: a driven browser, actions by intent, secrets as handles

    def _rec() -> Recorder:
        if h.recorder is None:
            raise HTTPException(503, "no browser recorder: install playwright (uv pip install playwright && playwright install chromium)")
        return h.recorder

    @r.get("/recorder/status")
    async def recorder_status() -> dict[str, Any]:
        return h.recorder.status() if h.recorder else {"state": "unavailable", "driver": None}

    @r.post("/recorder/start")
    async def recorder_start(body: RecordStartIn) -> dict[str, Any]:
        rec = _rec()
        try:
            await rec.start(body.name)
        except RecorderError as e:
            raise HTTPException(409, str(e)) from None
        return rec.status()

    @r.post("/recorder/actions")
    async def recorder_action(body: RecordActionIn) -> dict[str, Any]:
        rec = _rec()
        try:
            action = rec.on_action(body.kind, body.target, body.value, body.intent, body.url, body.secret)
        except RecorderError as e:
            raise HTTPException(409, str(e)) from None
        return {"recorded": action is not None, "action": action.to_dict() if action else None, **rec.status()}

    @r.post("/recorder/stop")
    async def recorder_stop() -> dict[str, Any]:
        rec = _rec()
        try:
            recording = await rec.stop()
        except RecorderError as e:
            raise HTTPException(409, str(e)) from None
        d, _ = exclusion.redact_obj(recording.to_dict())
        return d

    @r.post("/recorder/draft")
    async def recorder_draft(body: DraftIn) -> dict[str, Any]:
        rec = _rec()
        if rec.last is None:
            raise HTTPException(409, "nothing recorded yet")
        # a draft never takes the slug of a shipped skill: the user folder loads first and would shadow it; nor a
        # discovered skill's slug or name: replacing it would leave the bots holding the old one
        mine = h.config.skills_write_dir.resolve()
        found = discovered_skills_dir(h.config.vault_root).resolve()

        def _in(s, folder: Path) -> bool:
            return bool(s.path) and Path(s.path).resolve().is_relative_to(folder)

        taken = {s.slug for s in h.catalog.skills() if not _in(s, mine) or _in(s, found)}
        taken |= {_slugify(s.name) for s in h.catalog.skills() if _in(s, found)}
        res = draft_skill(rec.last, name=body.name, use=body.use, skills_dir=h.config.skills_write_dir, catalog=h.catalog, config=h.skill_config, taken=taken)
        return {
            "state": str(res.state), "reason": str(res.reason) if res.reason else None, "detail": res.detail,
            "path": str(res.path) if res.path else None, "slug": res.skill.slug if res.skill else None,
            "skill": res.skill.to_dict() if res.skill else None, "recording": rec.last.id,
        }

    # ledger

    @r.get("/ledger")
    async def ledger(n: int = 50, kind: str | None = None, bot_id: str | None = None, session_id: str | None = None) -> list[dict[str, Any]]:
        return [e.to_dict() for e in h.ledger.tail(n, kind=kind, bot_id=bot_id, session_id=session_id)]

    return r
