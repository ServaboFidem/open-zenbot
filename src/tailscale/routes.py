"""The /tailscale routes: the state as ZenBot reads it, and the serve switch. No answer carries the program's output.

`GET /status` answers the last read (every 60 s), or a fresh one with `?fresh=1`. `PUT /serve` reads fresh, then
switches; a switch the state does not allow (serve already on, someone else's serve on the HTTPS port, Tailscale
stopped...) is 409 with the state's sentence and changes nothing. A switch the program refused or failed answers the
state that failure gives (`not_allowed`, `unknown`), not an error status."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StrictBool

from src.tailscale.service import PortBusy, PortNotSaved, ServeRefused, TailscaleService
from src.tailscale.settings import check_port
from src.tailscale.state import State

BAD_PORT = "Pick a port from 1 to 65535."
NOT_SAVED = "The port could not be saved."


class ServeIn(BaseModel):
    on: StrictBool


def view(st: State, https_port: int) -> dict:
    return {"state": st.state, "address": st.address, "sentence": st.sentence, "fix": st.fix, "name": st.name,
            "port": https_port}


async def port_body(request: Request) -> int:
    """`{"port": n}` read by hand, so a refusal never echoes the body (FastAPI's own 422 would)."""
    try:
        data = json.loads(await request.body())
        return check_port(data["port"]) if isinstance(data, dict) else check_port(None)
    except (ValueError, KeyError, TypeError):
        raise HTTPException(422, BAD_PORT) from None


def tailscale_router(service: TailscaleService) -> APIRouter:
    r = APIRouter(prefix="/tailscale")

    @r.get("/status")
    async def status(fresh: bool = False):
        st = await service.refresh() if fresh else service.state
        return view(st, service.https_port)

    @r.put("/serve")
    async def serve(body: ServeIn):
        try:
            return view(await service.set_serve(body.on), service.https_port)
        except ServeRefused as e:
            raise HTTPException(409, e.state.sentence) from None

    @r.put("/port")
    async def port(request: Request):
        n = await port_body(request)
        try:
            return view(await service.set_port(n), service.https_port)
        except PortBusy as e:
            raise HTTPException(409, e.sentence) from None
        except PortNotSaved:
            raise HTTPException(500, NOT_SAVED) from None

    return r
