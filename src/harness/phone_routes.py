"""The /phones routes: make a pairing code, pair a phone with it, list, revoke. No answer carries a stored hash.

Every handler is `async def`: revoking wakes open streams with `asyncio.Event.set()`, which must run on the event
loop. `POST /pair` is exempt from the sign-in (the code is its credential): `pairing.take` and `store.pair` run with
no `await` between them. The ledger gets ids and counts only, never a name, a code or a credential."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from src.events.routes import NothingIn
from src.harness.phones import PhoneError
from src.memory.ledger import Kind

NEEDS_SERVE = "Turn on Reach ZenBot from your phone first."
BAD_CODE = "That pairing code is not valid. Make a new one in Settings."
NO_STORE = {"Cache-Control": "no-store"}


class PairIn(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)


def phones_router(h) -> APIRouter:
    r = APIRouter(prefix="/phones")

    def log(event: str, **data) -> None:
        h.ledger.append(Kind.phones, "", "", event=event, **data)

    @r.get("")
    async def listing(request: Request, response: Response):
        response.headers.update(NO_STORE)
        who = h.auth.who(request.headers.get("authorization"))
        you = None if who in (None, "run") else who
        return {"phones": h.phones.listing(you), "pairing": h.pairing.status(), "error": h.phones.error}

    @r.post("/pairing")
    async def make_code(_: NothingIn, response: Response):
        response.headers.update(NO_STORE)
        address = h.tailscale_address()
        if address is None:
            raise HTTPException(409, NEEDS_SERVE, headers=NO_STORE)
        if h.phones.read_only:
            raise HTTPException(409, h.phones.error, headers=NO_STORE)
        made = h.pairing.make()
        log("code_made")
        return {**made, "address": address}

    @r.delete("/pairing", status_code=204)
    async def void_code():
        h.pairing.void()
        return Response(status_code=204, headers=NO_STORE)

    @r.post("/pair")
    async def pair(body: PairIn, response: Response):
        response.headers.update(NO_STORE)
        refused = HTTPException(401, BAD_CODE, headers=NO_STORE)
        if h.tailscale_address() is None:
            raise refused
        if not h.pairing.take(body.code):  # no await from here to the pair: one code pairs once
            st = h.pairing.status()
            log("pair_refused", reason="voided" if st["voided"] else "wrong")
            raise refused
        try:
            entry, credential = h.phones.pair(body.name)
        except PhoneError as e:
            raise HTTPException(e.status, str(e), headers=NO_STORE) from None
        log("paired", id=entry["id"])
        return {"id": entry["id"], "name": entry["name"], "credential": credential}

    @r.post("/revoke-all")
    async def revoke_all(_: NothingIn, response: Response):
        response.headers.update(NO_STORE)
        h.pairing.void()
        ids = h.phones.revoke_all()
        for i in ids:
            log("revoked", id=i)
        return {"revoked": len(ids)}

    @r.delete("/{phone_id}", status_code=204)
    async def revoke(phone_id: str):
        if not h.phones.revoke(phone_id):
            raise HTTPException(404, "No such phone.", headers=NO_STORE)
        log("revoked", id=phone_id)
        return Response(status_code=204, headers=NO_STORE)

    return r
