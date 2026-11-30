"""The harness API's token, signed URLs and the check that every request passes.

One random token per run. A request carries it as `Authorization: Bearer <token>`;
a page that a browser loads by address (a picture, a download) carries a short-lived
signature instead, made from a key derived from the token, never the token itself.
A paired phone carries its own long-lived credential (`ozp_...`, see src/harness/phones.py).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import re
import secrets
import time
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING
from urllib.parse import parse_qs

if TYPE_CHECKING:
    from src.harness.phones import PhoneStore

WINDOW_S = 21600
MAX_AHEAD_S = 2 * WINDOW_S + 60
PHONE_PREFIX = "ozp_"  # src.harness.phones.PREFIX: a bearer that starts so and is not the run token is asked of the phone store

EXEMPT: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/calendar/google/callback"),
        ("POST", "/intake/facebook"),
        ("POST", "/phones/pair"),
    }
)

# Also in src/gui/url-sign.js and src/electron/harness-auth.cjs: tests/fixtures/signed_routes.json checks all three.
SIGNED_ROUTES: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"/media",
        r"/conversations/[^/]+/attachments/[^/]+",
        r"/rooms/[^/]+/attachments/[^/]+",
        r"/uploads/[^/]+",
        r"/discover/images/[^/]+",
        r"/discover/events/[^/]+/image",
        r"/music/covers/[^/]+",
        r"/conversations/[^/]+/design/export\.zip",
        r"/conversations/[^/]+/design/[^/]+/v/[^/]+/[^/]+",
    )
)

UNAUTHORIZED = b'{"detail":"Sign in required."}'


def new_token() -> str:
    while True:  # a run token that looked like a phone's credential would only ever be checked as one
        token = secrets.token_urlsafe(32)
        if not token.startswith(PHONE_PREFIX):
            return token


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def ready_proof(token: str, port: int) -> str:
    """What the harness prints, once it is listening on `port`, to show the app that started it that the listener is
    this process: only the holder of the run's token can make it, and it reveals nothing of the token. Must agree
    with src/electron/harness-auth.cjs readyProof."""
    msg = f"openzenbot-ready-v1\n{port}".encode("utf-8")
    return _b64(hmac.new(token.encode("utf-8"), msg, hashlib.sha256).digest())


class ApiAuth:
    def __init__(self, token: str) -> None:
        self._token = token.encode("utf-8")
        self._key = hmac.new(self._token, b"openzenbot-url-v1", hashlib.sha256).digest()
        self.phones: PhoneStore | None = None  # the paired phones; set by the harness after construction

    def __repr__(self) -> str:
        return "ApiAuth()"

    def who(self, header: str | None) -> str | None:
        """`"run"` for the run's token, a paired phone's id for its credential, else None. The run token is compared
        first (in constant time) whatever the bearer starts with; only a bearer that is not it and starts `ozp_` goes
        to the phone store."""
        if not header or not header.startswith("Bearer "):
            return None
        given = header[len("Bearer "):]
        if hmac.compare_digest(given.encode("utf-8"), self._token):
            return "run"
        if given.startswith(PHONE_PREFIX) and self.phones is not None:
            return self.phones.match(given)
        return None

    def bearer_ok(self, header: str | None) -> bool:
        return self.who(header) is not None

    def _mac(self, path: str, query: Mapping[str, str], exp: int) -> str:
        resource = ""
        if path == "/media":
            resource = "url=" + query.get("url", "") + "&ok=" + query.get("ok", "")
        msg = "GET\n" + path + "\n" + resource + "\n" + str(exp)
        return _b64(hmac.new(self._key, msg.encode("utf-8"), hashlib.sha256).digest())

    def sign(self, path: str, query: Mapping[str, str], now: float) -> dict[str, str]:
        exp = (int(now // WINDOW_S) + 2) * WINDOW_S
        return {"exp": str(exp), "sig": self._mac(path, query, exp)}

    def signature_ok(self, method: str, path: str, query: Mapping[str, str], now: float) -> bool:
        if method not in ("GET", "HEAD"):
            return False
        if not any(p.fullmatch(path) for p in SIGNED_ROUTES):
            return False
        exp_s, sig = query.get("exp"), query.get("sig")
        if not exp_s or not sig:
            return False
        try:
            exp = int(exp_s)
        except ValueError:
            return False
        if exp < now or exp > now + MAX_AHEAD_S:
            return False
        return hmac.compare_digest(
            sig.encode("utf-8"), self._mac(path, query, exp).encode("utf-8")
        )


async def _refuse(send) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(UNAUTHORIZED)).encode()),
                (b"cache-control", b"no-store"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": UNAUTHORIZED})


class _UntilRevoked:
    """The receive and send a paired phone's request is served with. Once the phone is revoked (its watch event
    set), receive answers a disconnect, so Starlette cancels a streaming body; send drops what the app sends from
    then on, except that a response under way is ended with one empty last body, one not yet started is answered
    with the 401, and a websocket is closed with 1008."""

    def __init__(self, kind: str, revoked: asyncio.Event, receive, send) -> None:
        self.kind = kind
        self.revoked = revoked
        self._receive = receive
        self._send = send
        self.started = False  # http: the response's start went out
        self.done = False  # http: its last body went out; websocket: closed

    def _gone(self) -> dict:
        if self.kind == "websocket":
            return {"type": "websocket.disconnect", "code": 1008}
        return {"type": "http.disconnect"}

    async def receive(self):
        if self.revoked.is_set():
            return self._gone()
        got = asyncio.ensure_future(self._receive())
        stop = asyncio.ensure_future(self.revoked.wait())
        try:
            await asyncio.wait({got, stop}, return_when=asyncio.FIRST_COMPLETED)
        finally:  # also when the caller is cancelled, as Starlette's disconnect listener is
            for t in (got, stop):
                if not t.done():
                    t.cancel()
        if got.done() and not got.cancelled():
            if not self.revoked.is_set():
                return got.result()
            got.exception()  # retrieved, so a receive that failed after the revoke is not reported as unhandled
        return self._gone()

    async def send(self, message) -> None:
        if not self.revoked.is_set():
            t = message["type"]
            if t == "http.response.start":
                self.started = True
            elif (t == "http.response.body" and not message.get("more_body", False)) or t == "websocket.close":
                self.done = True
            await self._send(message)
            return
        await self.finish(message["type"])

    async def finish(self, tried: str | None = None) -> None:
        """After the revoke, end what is open, once. `tried` is the message type the app tried to send (None once
        the app has returned)."""
        if self.done:
            return
        if self.kind == "websocket":
            self.done = True
            await self._send({"type": "websocket.close", "code": 1008})
        elif not self.started:
            self.started = self.done = True
            await _refuse(self._send)
        elif tried in (None, "http.response.body"):
            # ASGI has no abort: a response that declared a Content-Length ends short, and uvicorn logs that as an
            # exception (see AGENTS.md, Known limits under Reaching ZenBot from a phone). Kept on purpose.
            self.done = True
            await self._send({"type": "http.response.body", "body": b"", "more_body": False})


def _authorization(scope) -> str | None:
    for name, value in scope.get("headers", ()):
        if name == b"authorization":
            return value.decode("latin-1")
    return None


class AuthMiddleware:
    """Pure ASGI: refuses an http request that has neither the bearer nor a good signature, and closes a
    websocket that has no bearer before the app sees it. Only lifespan passes unchecked; any other scope type
    is not served. A paired phone's request is served until the phone is revoked, then ended (`_UntilRevoked`)."""

    def __init__(self, app, auth: Callable[[], ApiAuth], clock: Callable[[], float] | None = None):
        self.app = app
        self.auth = auth
        self.clock = clock

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind == "lifespan":
            await self.app(scope, receive, send)
            return
        if kind == "websocket":
            auth = self.auth()
            who = auth.who(_authorization(scope))
            if who is not None:
                await self._serve(auth, who, scope, receive, send)
            else:  # before accept: the server answers the handshake with 403
                await send({"type": "websocket.close", "code": 1008})
            return
        if kind != "http":
            return
        method, path = scope["method"], scope["path"]
        if (method, path) in EXEMPT:
            await self.app(scope, receive, send)
            return
        auth = self.auth()
        who = auth.who(_authorization(scope))
        if who is not None:
            await self._serve(auth, who, scope, receive, send)
            return
        raw = parse_qs(scope.get("query_string", b"").decode("latin-1"), keep_blank_values=True)
        # A repeated key is read differently by different parsers: never sign for one.
        repeated = any(len(v) > 1 for v in raw.values())
        query = {k: v[0] for k, v in raw.items() if v}
        now = self.clock() if self.clock else time.time()
        if not repeated and auth.signature_ok(method, path, query, now):
            await self.app(scope, receive, send)
            return
        await _refuse(send)

    async def _serve(self, auth: ApiAuth, who: str, scope, receive, send) -> None:
        if who == "run":
            await self.app(scope, receive, send)
            return
        phones = auth.phones  # who() gave a phone id, so there is a store
        revoked = phones.watch(who)  # no await since match(): a revoke in between cannot be missed
        io = _UntilRevoked(scope["type"], revoked, receive, send)
        try:
            await self.app(scope, io.receive, io.send)
            if revoked.is_set():  # a cancelled stream sends no last body: end what the app left open
                await io.finish()
        finally:
            phones.unwatch(who, revoked)
