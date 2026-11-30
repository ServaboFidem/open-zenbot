"""The /tailscale routes: the state as ZenBot reads it, and the serve switch. No answer carries the program's output.

`GET /status` answers the last read (every 60 s), or a fresh one with `?fresh=1`. `PUT /serve` reads fresh, then
switches; a switch the state does not allow (serve already on, someone else's serve on the HTTPS port, Tailscale
stopped...) is 409 with the state's sentence and changes nothing. A switch the program refused or failed answers the
state that failure gives (`not_allowed`, `unknown`), not an error status."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictBool

from src.tailscale.service import ServeRefused, TailscaleService
from src.tailscale.state import State


class ServeIn(BaseModel):
    on: StrictBool


def view(st: State) -> dict:
    return {"state": st.state, "address": st.address, "sentence": st.sentence, "fix": st.fix, "name": st.name}


def tailscale_router(service: TailscaleService) -> APIRouter:
    r = APIRouter(prefix="/tailscale")

    @r.get("/status")
    async def status(fresh: bool = False):
        return view(await service.refresh() if fresh else service.state)

    @r.put("/serve")
    async def serve(body: ServeIn):
        try:
            return view(await service.set_serve(body.on))
        except ServeRefused as e:
            raise HTTPException(409, e.state.sentence) from None

    return r
