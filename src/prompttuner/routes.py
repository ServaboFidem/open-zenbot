"""HTTP routes for PromptTuner under `/prompttuner`.

Every POST route takes a required JSON body so a cross-site page cannot submit one without a preflight.
No bot prompt is ever modified until the owner explicitly calls `POST /prompttuner/suggestions/{id}/approve`.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictBool

from src.memory.dream import DreamSettings
from src.memory.ledger import Kind

from .store import (
    ADDITION_MAX,
    PromptTunerSettings,
    _clean_multiline,
    append_addition,
    fingerprint,
)


class NothingIn(BaseModel):
    """Required JSON body (`{}`) for action POSTs."""


class PromptTunerSettingsIn(BaseModel):
    enabled: StrictBool


class ApprovePromptSuggestionIn(BaseModel):
    addition: str | None = None  # optional owner edit to the proposed addition before applying


def prompttuner_router(h: Any, *, persist_bot: Any) -> APIRouter:
    r = APIRouter(prefix="/prompttuner")
    approve_lock = asyncio.Lock()

    def status_out() -> dict[str, Any]:
        pt = h.prompt_tuner
        dream_on = DreamSettings.load(h.config.vault_root).enabled
        dream_ready = bool(h.dreamer.ready())
        st = pt.settings()
        why_not = pt.why_not(dreaming_enabled=dream_on)
        if not why_not and not dream_ready:
            why_not = "Dreaming is not ready (check your dreaming model and profile owner)."
        return {
            "enabled": st.enabled,
            "ready": bool(pt.ready() and dream_ready),
            "why_not": why_not,
            "last_pass_at": pt.state.last_pass_at,
            "error": pt.state.error,
            "pending": pt.store.count(),
            "pending_servers": pt.store.count("server"),
            "waiting": pt.waiting(),
            "waiting_servers": pt.evidence_waiting(),
        }

    @r.get("/status")
    async def get_status() -> dict[str, Any]:
        return await asyncio.to_thread(status_out)  # `waiting()` can scan the whole ledger: keep it off the loop

    @r.put("/settings")
    async def put_settings(body: PromptTunerSettingsIn) -> dict[str, Any]:
        dream_on = DreamSettings.load(h.config.vault_root).enabled
        if body.enabled and not dream_on:
            raise HTTPException(409, "Switch on dreaming first.")
        try:
            PromptTunerSettings(enabled=body.enabled).save(h.config.vault_root)
        except OSError:
            raise HTTPException(500, "The setting could not be saved.") from None
        h.ledger.append(Kind.settings, "", "", event="prompttuner", enabled=body.enabled)
        return await asyncio.to_thread(status_out)

    @r.post("/run")
    async def run_now(_: NothingIn) -> dict[str, Any]:
        dream_on = DreamSettings.load(h.config.vault_root).enabled
        dream_ready = bool(h.dreamer.ready())
        pt = h.prompt_tuner
        if not dream_ready or not pt.ready():
            msg = pt.why_not(dreaming_enabled=dream_on)
            if not msg and not dream_ready:
                msg = "Dreaming is not ready (check your dreaming model and profile owner)."
            raise HTTPException(409, msg or "PromptTuner is not enabled.")
        if h.busy():
            raise HTTPException(409, "ZenBot is busy. Try again when it is idle.")
        if h.dreamer.running():
            raise HTTPException(409, "A dreaming pass is already running.")
        if not h.dreamer.start_prompt_tuner():
            raise HTTPException(409, "A dreaming pass is already running.")
        return await asyncio.to_thread(status_out)

    @r.get("/suggestions")
    async def list_suggestions() -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in h.prompt_tuner.store.list():
            bot = h.bots.get(item.bot_id)
            cur_instructions = bot.instructions if bot is not None else item.current_instructions
            out.append({
                "id": item.id,
                "bot_id": item.bot_id,
                "bot_name": bot.name if bot is not None else item.bot_name,
                "bot_exists": bot is not None and not bot.asked_directly and not (item.is_server and bot.closed),
                "mcp": item.mcp,
                "source": item.source,
                "title": item.title,
                "reason": item.reason,
                "addition": item.addition,
                "current_instructions": cur_instructions,
                "proposed_instructions": append_addition(cur_instructions, item.addition),
                "created_at": item.created_at,
            })
        return out

    @r.post("/suggestions/{suggestion_id}/approve")
    async def approve_suggestion(suggestion_id: str, body: ApprovePromptSuggestionIn) -> dict[str, Any]:
        async with approve_lock:
            pt = h.prompt_tuner
            item = pt.store.get(suggestion_id)
            if item is None:
                raise HTTPException(404, "No such suggestion.")
            bot = h.bots.get(item.bot_id)
            if bot is None or bot.asked_directly or (item.is_server and bot.closed):
                raise HTTPException(409, f"Bot {item.bot_name!r} is no longer available to update.")
            if item.is_server:
                entry = next((e for e in h.catalog.mcps() if e.ref == item.mcp), None)
                if entry is None or entry.own_only:
                    raise HTTPException(409, f"Server {item.mcp!r} is no longer connected.")
            addition = item.addition
            if body.addition is not None:
                cleaned = _clean_multiline(body.addition, ADDITION_MAX)
                # Only a server card may be approved blank (add the server, no instruction); any other edit that
                # does not validate is refused, so the owner's text is never dropped silently.
                if not cleaned and not (item.is_server and not body.addition.strip()):
                    raise HTTPException(422, f"Proposed addition must be 1 to {ADDITION_MAX} characters of plain text.")
                addition = cleaned or ""
            previous = bot.instructions
            previous_mcps = list(bot.mcps)
            bot.instructions = append_addition(previous, addition)
            if item.is_server and item.mcp not in bot.mcps:
                bot.mcps = [*bot.mcps, item.mcp]
            try:
                persist_bot(h, bot)
            except Exception:
                bot.instructions = previous
                bot.mcps = previous_mcps
                raise
            pt.store.delete(suggestion_id)
            pt.state.mark_known(item.fingerprint, "approved")
            if addition and addition != item.addition:
                pt.state.mark_known(fingerprint(bot.id, addition), "approved")
            h.ledger.append(Kind.prompttuner, bot.id, "", event="approved", suggestion_id=suggestion_id,
                        **({"server": item.mcp} if item.is_server else {}))
            return {"suggestion_id": suggestion_id, "bot": bot.to_dict()}

    @r.post("/suggestions/{suggestion_id}/reject")
    async def reject_suggestion(suggestion_id: str, _: NothingIn) -> dict[str, Any]:
        async with approve_lock:
            pt = h.prompt_tuner
            item = pt.store.get(suggestion_id)
            if item is None:
                raise HTTPException(404, "No such suggestion.")
            pt.store.delete(suggestion_id)
            pt.state.mark_known(item.fingerprint, "rejected")
            h.ledger.append(Kind.prompttuner, item.bot_id, "", event="rejected", suggestion_id=suggestion_id)
            return {"suggestion_id": suggestion_id, "rejected": True}

    return r
