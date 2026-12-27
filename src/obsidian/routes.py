"""HTTP routes for Settings > Memory > Knowledgebase (`/obsidian/...`)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.events.routes import NothingIn


class ObsidianSettingsIn(BaseModel):
    enabled: bool | None = None
    vault: str | None = None


def obsidian_router(h: Any) -> APIRouter:
    r = APIRouter(prefix="/obsidian")

    def svc():
        if getattr(h, "obsidian", None) is None:
            raise HTTPException(503, "Obsidian service is not available.")
        return h.obsidian

    @r.get("/status")
    def get_status() -> dict[str, Any]:
        return svc().status()

    @r.put("/settings")
    def put_settings(body: ObsidianSettingsIn) -> dict[str, Any]:
        try:
            return svc().update(enabled=body.enabled, vault=body.vault)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None

    @r.post("/refresh")
    def post_refresh(_: NothingIn) -> dict[str, Any]:
        return svc().refresh()

    return r
