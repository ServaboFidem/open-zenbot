"""The Host check: the DNS-rebinding wall in front of the whole app."""

import httpx
import pytest

from src.harness.hosts import HostCheck

ALLOWED = {"127.0.0.1", "localhost", "pc.tail1234.ts.net:8443"}  # ZenBot on 8443
ALLOWED_443 = {"127.0.0.1", "localhost", "pc.tail1234.ts.net", "pc.tail1234.ts.net:443"}  # on 443


async def ok_app(scope, receive, send):
    if scope["type"] == "websocket":
        await send({"type": "websocket.accept"})
        return
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": b"ok"})


def raw(host: bytes | None):
    """One request with exactly this Host header (or none), straight into the ASGI app."""
    headers = [] if host is None else [(b"host", host)]
    return {"type": "http", "method": "GET", "path": "/", "raw_path": b"/", "query_string": b"",
            "headers": headers, "scheme": "http", "http_version": "1.1", "server": ("127.0.0.1", 8765),
            "client": ("127.0.0.1", 5000), "root_path": "", "asgi": {"version": "3.0"}}


async def call(app, scope):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(m):
        sent.append(m)

    await app(scope, receive, send)
    return sent


def status(sent):
    return next(m["status"] for m in sent if m["type"] == "http.response.start")


def body(sent):
    return b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")


@pytest.mark.parametrize("host,want", [
    (b"pc.tail1234.ts.net:8443", 200),
    (b"PC.TAIL1234.TS.NET:8443", 200),
    (b"pc.tail1234.ts.net", 400),  # another server's port 443
    (b"pc.tail1234.ts.net:443", 400),
    (b"pc.tail1234.ts.net:80", 400),
    (b"pc.tail1234.ts.net:08443", 400),
    (b"localhost:8765", 200),
    (b"127.0.0.1:8765", 200),
    (b"evil.ts.net", 400),
    (b"evil.ts.net:8443", 400),
    (b"pc.tail1234.ts.net.evil.com", 400),
    (b"pc.tail1234.ts.net:8443.evil.com", 400),
    (b"localhost:abc", 400),
    (b"localhost:443", 200),
    (b"127.0.0.1:9", 200),
    (b"", 400),
    (None, 400),
])
async def test_host_check_matches_the_name_exactly(host, want):
    app = HostCheck(ok_app, allowed=lambda: ALLOWED)
    sent = await call(app, raw(host))
    assert status(sent) == want
    if want == 400:
        assert body(sent) == b"Invalid host header"


@pytest.mark.parametrize("host,want", [
    (b"PC.TAIL1234.TS.NET:443", 200),
    (b"pc.tail1234.ts.net", 200),
    (b"pc.tail1234.ts.net:8443", 400),
    (b"pc.tail1234.ts.net:443.evil.com", 400),
])
async def test_host_check_on_443_takes_the_bare_name_too(host, want):
    sent = await call(HostCheck(ok_app, allowed=lambda: ALLOWED_443), raw(host))
    assert status(sent) == want


async def test_allowed_is_read_on_every_request():
    names = {"localhost"}
    app = HostCheck(ok_app, allowed=lambda: names)
    assert status(await call(app, raw(b"pc.tail1234.ts.net"))) == 400
    names.add("pc.tail1234.ts.net")
    assert status(await call(app, raw(b"pc.tail1234.ts.net"))) == 200


async def test_through_httpx():
    app = HostCheck(ok_app, allowed=lambda: ALLOWED)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        assert (await c.get("/")).status_code == 200
        r = await c.get("/", headers={"host": "evil.ts.net"})
        assert (r.status_code, r.text) == (400, "Invalid host header")


async def test_websocket_with_a_bad_host_is_closed():
    app = HostCheck(ok_app, allowed=lambda: ALLOWED)
    scope = {**raw(b"evil.ts.net"), "type": "websocket", "scheme": "ws"}
    sent = await call(app, scope)
    assert sent == [{"type": "websocket.close", "code": 1008}]
    scope = {**raw(b"localhost:8765"), "type": "websocket", "scheme": "ws"}
    assert (await call(app, scope))[0]["type"] == "websocket.accept"


async def test_lifespan_passes():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    await HostCheck(app, allowed=lambda: set())({"type": "lifespan"}, None, None)
    assert seen == ["lifespan"]


async def test_other_scope_types_are_not_served():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    await HostCheck(app, allowed=lambda: ALLOWED)({"type": "other"}, None, None)
    assert seen == []
