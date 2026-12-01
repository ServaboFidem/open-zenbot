"""The Host check in front of the whole app: the wall against DNS rebinding.

A page that rebinds its name to 127.0.0.1 is same-origin to the browser, so CORS never applies; the Host header still
names the attacker. Only the hosts `allowed()` gives (read on every request, so a tailnet name learned at run time
counts at once) are served; a tailnet name only on the port ZenBot is served on there. Pure ASGI: an http request with another Host gets Starlette's 400, a websocket is closed
with 1008 before it is accepted, lifespan passes, and any other scope type is not served."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from starlette.responses import PlainTextResponse

PORT = re.compile(r":([0-9]+)\Z")
TAILNET = ".ts.net"


def host_of(scope) -> str | None:
    """The Host header, lower-cased; None when there is none.

    A local name loses a trailing `:<digits>` (the harness's own port). A tailnet name (ending `.ts.net`) keeps its
    port as sent: the allowed hosts name the one port ZenBot is served on there (`<name>:<port>`, and the bare name
    too on 443), so the same name on another port (another server's, Funnel's) matches nothing."""
    for k, v in scope.get("headers") or ():
        if k == b"host":
            host = v.decode("latin-1").lower()
            m = PORT.search(host)
            if m is None:
                return host
            bare = host[:m.start()]
            return host if bare.endswith(TAILNET) else bare
    return None


class HostCheck:
    def __init__(self, app, allowed: Callable[[], Iterable[str]]) -> None:
        self.app = app
        self.allowed = allowed

    def ok(self, scope) -> bool:
        host = host_of(scope)
        return bool(host) and host in {a.lower() for a in self.allowed()}

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind == "lifespan":
            await self.app(scope, receive, send)
            return
        if kind not in ("http", "websocket"):
            return
        if self.ok(scope):
            await self.app(scope, receive, send)
        elif kind == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            await PlainTextResponse("Invalid host header", status_code=400)(scope, receive, send)
