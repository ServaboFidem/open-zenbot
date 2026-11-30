"""The harness API's token, URL signatures and the pure-ASGI check."""

from __future__ import annotations

import asyncio
import json
import types
from urllib.parse import quote, quote_plus, urlencode
import time
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse, StreamingResponse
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
from src.harness.phones import PhoneStore

from .conftest import TEST_TOKEN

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

    paths = ["/protected", "/uploads/x", "/health", "/calendar/google/callback", "/intake/facebook", "/phones/pair"]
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


def test_new_token_never_starts_with_the_phone_prefix(monkeypatch):
    # a run token that looked like a phone's credential would only ever be checked as one
    drawn = iter(["ozp_" + "a" * 39, "ozp_" + "b" * 39, "c" * 43])
    monkeypatch.setattr(auth, "secrets", types.SimpleNamespace(token_urlsafe=lambda n: next(drawn)))
    assert new_token() == "c" * 43
    from src.harness import phones

    assert auth.PHONE_PREFIX == phones.PREFIX  # kept twice so auth.py imports nothing of the store


def test_exempt_is_four_routes():
    assert auth.EXEMPT == {
        ("GET", "/health"),
        ("GET", "/calendar/google/callback"),
        ("POST", "/intake/facebook"),
        ("POST", "/phones/pair"),
    }


def _paired(tmp_path: Path, *names: str) -> tuple[PhoneStore, list[tuple[str, str]]]:
    store = PhoneStore(tmp_path / "vault")
    phones = []
    for name in names or ("Pixel",):
        entry, cred = store.pair(name)
        phones.append((entry["id"], cred))
    return store, phones


def _with_phones(store: PhoneStore, token: str = TOKEN) -> ApiAuth:
    a = ApiAuth(token)
    a.phones = store
    return a


def test_who_tells_run_from_phone(tmp_path):
    store, [(pid, cred)] = _paired(tmp_path)
    a = _with_phones(store, TEST_TOKEN)
    assert a.who("Bearer " + TEST_TOKEN) == "run"
    assert a.who("Bearer " + cred) == pid
    assert a.who("Bearer ozp_nope") is None
    assert a.who(None) is None
    assert a.who("") is None
    assert a.who(cred) is None  # no "Bearer "
    assert a.bearer_ok("Bearer " + cred) is True
    assert ApiAuth(TEST_TOKEN).who("Bearer " + cred) is None  # no phone store: no phone signs in
    store.revoke(pid)
    assert a.who("Bearer " + cred) is None
    assert a.bearer_ok("Bearer " + cred) is False


def test_a_phone_prefixed_run_token_still_signs_in_as_run(tmp_path):
    # the run token is compared first whatever it starts with; only a bearer that is not it goes to the phone store
    store, [(pid, cred)] = _paired(tmp_path)
    odd = "ozp_" + "z" * 39
    assert _with_phones(store, odd).who("Bearer " + odd) == "run"
    assert ApiAuth(odd).who("Bearer " + odd) == "run"
    assert _with_phones(store, odd).who("Bearer " + cred) == pid
    assert _with_phones(store, odd).who("Bearer ozp_" + "y" * 39) is None


async def test_a_paired_phone_passes(tmp_path):
    store, [(pid, cred)] = _paired(tmp_path)
    a = _with_phones(store)
    app = Starlette(routes=[Route("/x", _ok, methods=["GET"])])
    wrapped = AuthMiddleware(app, lambda: a)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=wrapped), base_url="http://t") as c:
        r = await c.get("/x", headers={"Authorization": "Bearer " + cred})
        assert r.status_code == 200
        assert store.revoke(pid)
        r = await c.get("/x", headers={"Authorization": "Bearer " + cred})
        assert r.status_code == 401
        assert r.json() == {"detail": "Sign in required."}
        assert (await c.get("/x", headers={"Authorization": "Bearer " + TOKEN})).status_code == 200


async def test_phone_websocket_passes_and_revoked_does_not(tmp_path):
    store, [(pid, cred)] = _paired(tmp_path)
    seen, sent = [], []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    async def send(message):
        sent.append(message)

    mw = AuthMiddleware(app, lambda: _with_phones(store))
    scope = {"type": "websocket", "path": "/ws", "headers": [(b"authorization", f"Bearer {cred}".encode())],
             "query_string": b""}
    await mw(scope, None, send)
    assert seen == ["websocket"] and sent == []
    store.revoke(pid)
    await mw(scope, None, send)
    assert seen == ["websocket"]
    assert sent == [{"type": "websocket.close", "code": 1008}]


async def test_a_revoke_closes_an_open_phone_websocket(tmp_path):
    store, [(pid, cred)] = _paired(tmp_path)
    got, sent = [], []
    accepted = asyncio.Event()

    async def app(scope, receive, send):
        await send({"type": "websocket.accept"})
        accepted.set()
        got.append(await receive())

    async def receive():
        await asyncio.Event().wait()

    async def send(message):
        sent.append(message)

    mw = AuthMiddleware(app, lambda: _with_phones(store))
    scope = {"type": "websocket", "path": "/ws", "headers": [(b"authorization", f"Bearer {cred}".encode())],
             "query_string": b""}
    task = asyncio.create_task(mw(scope, receive, send))
    await asyncio.wait_for(accepted.wait(), 1)
    store.revoke(pid)
    await asyncio.wait_for(task, 1)
    assert got == [{"type": "websocket.disconnect", "code": 1008}]
    assert sent == [{"type": "websocket.accept"}, {"type": "websocket.close", "code": 1008}]


def _stream_scope(header: str) -> dict:
    return {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
        "method": "GET", "scheme": "http", "path": "/s", "raw_path": b"/s", "query_string": b"", "root_path": "",
        "headers": [(b"host", b"t"), (b"authorization", header.encode("latin-1"))],
        "client": ("127.0.0.1", 50000), "server": ("t", 80),
    }


async def _open_stream(a: ApiAuth, header: str):
    """Drive a streaming response as a server would, with a client that stays connected until `leave` is set."""
    ended: list[bool] = []

    async def gen():
        try:
            while True:
                yield b"tick\n"
                await asyncio.sleep(0.02)
        finally:
            ended.append(True)

    async def stream(request):
        return StreamingResponse(gen(), media_type="text/plain")

    app = Starlette(routes=[Route("/s", stream)])
    mw = AuthMiddleware(app, lambda: a)
    sent: list[dict] = []
    two = asyncio.Event()
    leave = asyncio.Event()
    asked = 0

    async def receive():
        nonlocal asked
        asked += 1
        if asked == 1:
            return {"type": "http.request", "body": b"", "more_body": False}
        await leave.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)
        if sum(1 for m in sent if m["type"] == "http.response.body" and m.get("body")) >= 2:
            two.set()

    task = asyncio.create_task(mw(_stream_scope(header), receive, send))
    await asyncio.wait_for(two.wait(), 1)
    return task, sent, ended, leave


async def test_revoke_ends_an_open_stream(tmp_path):
    store, [(pid, cred), (other, _)] = _paired(tmp_path, "Pixel", "Tablet")
    a = _with_phones(store)

    task, sent, ended, leave = await _open_stream(a, "Bearer " + cred)
    assert sent[0]["type"] == "http.response.start" and sent[0]["status"] == 200
    assert store.revoke(pid)
    await asyncio.wait_for(task, 1)
    assert ended == [True]  # the generator's finally ran: Starlette cancelled the body
    assert sent[-1] == {"type": "http.response.body", "body": b"", "more_body": False}
    assert sum(1 for m in sent if m["type"] == "http.response.body" and not m.get("more_body", False)) == 1
    assert pid not in store._watch

    # the same stream under the run token is not ended by revoking a phone
    task, sent, ended, leave = await _open_stream(a, "Bearer " + TOKEN)
    assert store.revoke(other)
    before = len(sent)
    await asyncio.sleep(0.15)
    assert not task.done() and ended == []
    assert len(sent) > before
    leave.set()
    await asyncio.wait_for(task, 1)
    assert ended == [True]


async def test_a_revoke_before_the_response_starts_answers_sign_in_required(tmp_path):
    store, [(pid, cred)] = _paired(tmp_path)
    started = asyncio.Event()
    go = asyncio.Event()

    async def slow(request):
        started.set()
        await go.wait()
        return PlainTextResponse("secret")

    app = Starlette(routes=[Route("/slow", slow)])
    mw = AuthMiddleware(app, lambda: _with_phones(store))
    sent: list[dict] = []

    async def receive():
        await asyncio.Event().wait()

    async def send(message):
        sent.append(message)

    scope = {**_stream_scope("Bearer " + cred), "path": "/slow", "raw_path": b"/slow"}
    task = asyncio.create_task(mw(scope, receive, send))
    await asyncio.wait_for(started.wait(), 1)
    store.revoke(pid)
    go.set()
    await asyncio.wait_for(task, 1)
    assert sent[0]["type"] == "http.response.start" and sent[0]["status"] == 401
    assert b"".join(m.get("body", b"") for m in sent[1:]) == auth.UNAUTHORIZED
    assert all(b"secret" not in m.get("body", b"") for m in sent)
