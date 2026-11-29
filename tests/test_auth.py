"""The harness API's token, URL signatures and the pure-ASGI check."""

from __future__ import annotations

import json
from urllib.parse import quote, quote_plus, urlencode
import time
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from src.harness import auth
from src.harness.auth import (
    EXEMPT,
    MAX_AHEAD_S,
    WINDOW_S,
    ApiAuth,
    AuthMiddleware,
    new_token,
)

TOKEN = "t" * 43
NOW = 1_800_000_000
VECTORS = Path(__file__).parent / "fixtures" / "url_sign_vectors.json"


def test_new_token_is_long_and_fresh():
    a, b = new_token(), new_token()
    assert a != b
    assert len(a) == 43


def test_bearer_ok_only_for_the_exact_token():
    a = ApiAuth(TOKEN)
    assert a.bearer_ok("Bearer " + TOKEN) is True
    for bad in (None, "", "Bearer ", "bearer " + TOKEN, "Bearer " + TOKEN + "x", "Basic " + TOKEN):
        assert a.bearer_ok(bad) is False


def test_repr_hides_the_token():
    a = ApiAuth(TOKEN)
    assert TOKEN not in repr(a)
    assert TOKEN not in str(a)


def test_signed_url_round_trip():
    a = ApiAuth(TOKEN)
    q = a.sign("/uploads/abc", {}, NOW)
    assert a.signature_ok("GET", "/uploads/abc", q, NOW)
    assert a.signature_ok("HEAD", "/uploads/abc", q, NOW)


def test_signature_refused():
    a = ApiAuth(TOKEN)
    q = a.sign("/uploads/abc", {}, NOW)
    exp = int(q["exp"])
    assert not a.signature_ok("GET", "/uploads/other", q, NOW)
    assert not a.signature_ok("POST", "/uploads/abc", q, NOW)
    assert not a.signature_ok("GET", "/uploads/abc", q, exp + 1)
    assert not a.signature_ok("GET", "/uploads/abc", {**q, "exp": str(exp + 1)}, NOW)
    flipped = ("A" if q["sig"][0] != "A" else "B") + q["sig"][1:]
    assert not a.signature_ok("GET", "/uploads/abc", {**q, "sig": flipped}, NOW)
    cal = a.sign("/calendar/events", {}, NOW)
    assert not a.signature_ok("GET", "/calendar/events", cal, NOW)
    far = a.sign("/uploads/abc", {}, NOW + 10 * WINDOW_S)
    assert int(far["exp"]) > NOW + MAX_AHEAD_S
    assert not a.signature_ok("GET", "/uploads/abc", far, NOW)
    assert not a.signature_ok("GET", "/uploads/abc", {"exp": q["exp"]}, NOW)
    assert not a.signature_ok("GET", "/uploads/abc", {**q, "exp": "x"}, NOW)


def test_media_signs_url_and_ok():
    a = ApiAuth(TOKEN)
    base = {"url": "https://x/a.png", "ok": "k"}
    q = a.sign("/media", base, NOW)
    full = {**base, **q}
    assert a.signature_ok("GET", "/media", full, NOW)
    assert not a.signature_ok("GET", "/media", {**full, "url": "https://x/b.png"}, NOW)
    assert not a.signature_ok("GET", "/media", {**full, "ok": "z"}, NOW)
    assert not a.signature_ok("GET", "/media", {k: v for k, v in full.items() if k != "ok"}, NOW)
    extra = {**full, "w": "960", "preview": "1", "studio": "1", "open": "z"}
    assert a.signature_ok("GET", "/media", extra, NOW)


def test_window():
    a = ApiAuth(TOKEN)
    last = 5 * WINDOW_S - 1
    assert int(a.sign("/uploads/a", {}, last)["exp"]) - last >= WINDOW_S
    start = 5 * WINDOW_S
    assert int(a.sign("/uploads/a", {}, start)["exp"]) - start == 2 * WINDOW_S


def test_vectors():
    entries = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert len(entries) >= 6
    for e in entries:
        got = ApiAuth(e["token"]).sign(e["path"], e["query"], e["now"])
        assert got == {"exp": e["exp"], "sig": e["sig"]}, e["path"]


def _client(token: str = TOKEN) -> httpx.AsyncClient:
    async def ok(request):
        return PlainTextResponse("ok")

    paths = ["/protected", "/uploads/x", "/health", "/calendar/google/callback", "/intake/facebook"]
    app = Starlette(routes=[Route(p, ok, methods=["GET", "POST", "HEAD"]) for p in paths])
    wrapped = AuthMiddleware(app, lambda: ApiAuth(token))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=wrapped), base_url="http://t")


async def test_protected_route_needs_the_bearer():
    async with _client() as c:
        r = await c.get("/protected")
        assert r.status_code == 401
        assert r.json() == {"detail": "Sign in required."}
        r = await c.get("/protected", headers={"Authorization": "Bearer " + TOKEN})
        assert r.status_code == 200


async def test_exempt_pairs_need_no_credential():
    async with _client() as c:
        for method, path in EXEMPT:
            r = await c.request(method, path)
            assert r.status_code == 200, (method, path)
        r = await c.post("/health")
        assert r.status_code == 401


async def test_signed_get_passes_with_a_range_header():
    a = ApiAuth(TOKEN)
    q = a.sign("/uploads/x", {}, time.time())
    async with _client() as c:
        r = await c.get("/uploads/x", params=q, headers={"Range": "bytes=0-1"})
        assert r.status_code == 200
        r = await c.head("/uploads/x", params=q)
        assert r.status_code == 200
        r = await c.get("/uploads/x", params={**q, "sig": "bad"})
        assert r.status_code == 401
        r = await c.post("/uploads/x", params=q)
        assert r.status_code == 401


async def test_only_lifespan_passes_through():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    mw = AuthMiddleware(app, lambda: ApiAuth(TOKEN))
    await mw({"type": "lifespan"}, None, None)
    assert seen == ["lifespan"]
    assert auth.WINDOW_S == 21600 and auth.MAX_AHEAD_S == 43260


async def test_a_websocket_without_the_bearer_is_closed_before_the_app():
    seen, sent = [], []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    async def send(message):
        sent.append(message)

    mw = AuthMiddleware(app, lambda: ApiAuth(TOKEN))
    for headers in ([], [(b"authorization", b"Bearer wrong")]):
        await mw({"type": "websocket", "path": "/ws", "headers": headers, "query_string": b""}, None, send)
    assert seen == []
    assert sent == [{"type": "websocket.close", "code": 1008}] * 2


async def test_a_websocket_with_the_bearer_reaches_the_app():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    mw = AuthMiddleware(app, lambda: ApiAuth(TOKEN))
    scope = {"type": "websocket", "path": "/ws", "headers": [(b"authorization", f"Bearer {TOKEN}".encode())]}
    await mw(scope, None, None)
    assert seen == ["websocket"]


async def test_another_scope_type_is_not_served():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    mw = AuthMiddleware(app, lambda: ApiAuth(TOKEN))
    await mw({"type": "webtransport", "path": "/x", "headers": [(b"authorization", f"Bearer {TOKEN}".encode())]},
             None, None)
    assert seen == []


async def test_repeated_query_keys_refuse_a_signature():
    a = ApiAuth(TOKEN)
    base = {"url": "https://x/a.png", "ok": "k"}
    q = a.sign("/media", base, time.time())
    good = urlencode({**base, **q})
    sq = a.sign("/uploads/x", {}, time.time())
    async with _client_all() as c:
        assert (await c.get("/media?" + good)).status_code == 200
        assert (await c.get("/media?" + good + "&url=https://other")).status_code == 401
        assert (await c.get("/media?" + good + "&url=https://x/a.png")).status_code == 401
        up = urlencode(sq)
        assert (await c.get("/uploads/x?" + up)).status_code == 200
        assert (await c.get("/uploads/x?" + up + "&sig=" + sq["sig"])).status_code == 401
        assert (await c.get("/uploads/x?" + up + "&exp=" + sq["exp"])).status_code == 401
        h = {"Authorization": "Bearer " + TOKEN}
        assert (await c.get("/media?" + good + "&url=https://other", headers=h)).status_code == 200


def _client_all(now=None) -> httpx.AsyncClient:
    async def ok(request):
        return PlainTextResponse("ok")

    app = Starlette(routes=[Route("/{p:path}", ok, methods=["GET", "HEAD"])])
    clock = (lambda: now) if now is not None else None
    wrapped = AuthMiddleware(app, lambda: ApiAuth(TOKEN), clock)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=wrapped), base_url="http://t")


async def test_vectors_pass_the_middleware_as_a_browser_builds_them():
    for e in json.loads(VECTORS.read_text(encoding="utf-8")):
        segs = e["path"].split("/")[1:]
        path = "/" + "/".join(quote(sg, safe="") for sg in segs)
        qs = urlencode({**e["query"], "exp": e["exp"], "sig": e["sig"]}, quote_via=quote_plus)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(
                app=AuthMiddleware(
                    Starlette(routes=[Route("/{p:path}", _ok, methods=["GET"])]),
                    lambda t=e["token"]: ApiAuth(t),
                    lambda n=e["now"]: n,
                )
            ),
            base_url="http://t",
        ) as c:
            for tail in ("", "&w=960"):
                r = await c.get(path + "?" + qs + tail)
                assert r.status_code == 200, (e["path"], tail)


async def _ok(request):
    return PlainTextResponse("ok")


def test_ready_proof_is_the_shared_vector():
    # the same literal is in tests/gui/harness-process.test.mjs: the app checks the harness's ready line with it
    assert auth.ready_proof("abc_DEF-123", 8765) == "foVfogfhId8L3xKKr-kDQA6ICy74GDPXfwc1ZP1smkk"
    assert "abc_DEF-123" not in auth.ready_proof("abc_DEF-123", 8765)
    assert auth.ready_proof("abc_DEF-123", 8766) != auth.ready_proof("abc_DEF-123", 8765)
