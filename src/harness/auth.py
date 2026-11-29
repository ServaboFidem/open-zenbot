"""The harness API's token, signed URLs and the check that every request passes.

One random token per run. A request carries it as `Authorization: Bearer <token>`;
a page that a browser loads by address (a picture, a download) carries a short-lived
signature instead, made from a key derived from the token, never the token itself.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs

WINDOW_S = 21600
MAX_AHEAD_S = 2 * WINDOW_S + 60

EXEMPT: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/calendar/google/callback"),
        ("POST", "/intake/facebook"),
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
    )
)

UNAUTHORIZED = b'{"detail":"Sign in required."}'


def new_token() -> str:
    return secrets.token_urlsafe(32)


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

    def __repr__(self) -> str:
        return "ApiAuth()"

    def bearer_ok(self, header: str | None) -> bool:
        if not header or not header.startswith("Bearer "):
            return False
        given = header[len("Bearer "):].encode("utf-8")
        return hmac.compare_digest(given, self._token)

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


def _authorization(scope) -> str | None:
    for name, value in scope.get("headers", ()):
        if name == b"authorization":
            return value.decode("latin-1")
    return None


class AuthMiddleware:
    """Pure ASGI: refuses an http request that has neither the bearer nor a good signature, and closes a
    websocket that has no bearer before the app sees it. Only lifespan passes unchecked; any other scope type
    is not served."""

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
            if self.auth().bearer_ok(_authorization(scope)):
                await self.app(scope, receive, send)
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
        if auth.bearer_ok(_authorization(scope)):
            await self.app(scope, receive, send)
            return
        raw = parse_qs(scope.get("query_string", b"").decode("latin-1"), keep_blank_values=True)
        # A repeated key is read differently by different parsers: never sign for one.
        repeated = any(len(v) > 1 for v in raw.values())
        query = {k: v[0] for k, v in raw.items() if v}
        now = self.clock() if self.clock else time.time()
        if not repeated and auth.signature_ok(method, path, query, now):
            await self.app(scope, receive, send)
            return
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
