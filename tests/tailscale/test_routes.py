"""The /tailscale routes over a stand-in CLI. No program runs."""

import httpx
import pytest
from fastapi import FastAPI

from src.memory.ledger import Ledger
from src.tailscale.cli import TailscaleCli
from src.tailscale.routes import tailscale_router
from src.tailscale.service import TailscaleService
from src.tailscale.state import SENTENCES
from tests.tailscale.fake import FakeCli

NAME = "pc.tail1234.ts.net"


async def client_for(svc):
    app = FastAPI()
    app.include_router(tailscale_router(svc))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost")


@pytest.fixture
async def svc(vault):
    s = TailscaleService(FakeCli(), 8765, Ledger(vault))
    await s.refresh()
    return s


async def test_status_shape(svc):
    async with await client_for(svc) as c:
        r = await c.get("/tailscale/status")
    assert r.status_code == 200
    assert r.json() == {"state": "off", "address": "", "sentence": SENTENCES["off"], "fix": "", "name": NAME,
                        "port": 443}


async def test_status_fresh_reads_again(svc):
    svc.cli.serve_fx = "serve_ours.json"
    async with await client_for(svc) as c:
        assert (await c.get("/tailscale/status")).json()["state"] == "off"  # the last read
        r = await c.get("/tailscale/status", params={"fresh": "1"})
    assert r.json()["state"] == "on" and r.json()["address"] == f"https://{NAME}/"


async def test_put_serve_turns_on_and_off(svc):
    async with await client_for(svc) as c:
        r = await c.put("/tailscale/serve", json={"on": True})
        assert (r.status_code, r.json()["state"]) == (200, "on")
        r = await c.put("/tailscale/serve", json={"on": True})
        assert (r.status_code, r.json()) == (409, {"detail": SENTENCES["on"]})
        r = await c.put("/tailscale/serve", json={"on": False})
        assert (r.status_code, r.json()["state"]) == (200, "off")


async def test_put_serve_needs_strict_bool(svc):
    async with await client_for(svc) as c:
        for body in ({"on": "yes"}, {"on": 1}, {"on": "true"}, {}):
            assert (await c.put("/tailscale/serve", json=body)).status_code == 422
        assert (await c.put("/tailscale/serve")).status_code == 422
    assert not [x for x in svc.cli.calls if isinstance(x, tuple) or x == "serve_off"]


async def test_no_output_in_answers(vault):
    secret = "SECRET-OUTPUT pc.tail1234.ts.net 100.64.0.7"

    def run(argv):
        return 1, secret, secret

    svc = TailscaleService(TailscaleCli(lambda: "/bin/ts", run), 8765, Ledger(vault))
    async with await client_for(svc) as c:
        answers = [await c.get("/tailscale/status", params={"fresh": "1"}),
                   await c.put("/tailscale/serve", json={"on": True}),
                   await c.put("/tailscale/serve", json={"on": False})]
    for r in answers:
        assert "SECRET" not in r.text and "100.64" not in r.text
    assert "SECRET" not in svc.ledger.file.read_text(encoding="utf-8")


# PUT /tailscale/port

BAD_PORT = {"detail": "Pick a port from 1 to 65535."}


async def test_put_port_saves_and_answers_the_state(vault):
    from src.tailscale.settings import ServePort
    s = TailscaleService(FakeCli(), 8765, Ledger(vault), https=ServePort(None))
    async with await client_for(s) as c:
        assert (await c.get("/tailscale/status")).json()["port"] == 8443
        r = await c.put("/tailscale/port", json={"port": 9443})
    assert r.status_code == 200
    assert r.json()["port"] == 9443 and r.json()["state"] == "off"


@pytest.mark.parametrize("body", [{"port": "9443"}, {"port": 0}, {"port": 65536}, {}, [], {"port": True},
                                  {"port": 9443.0}, "9443", None])
async def test_put_port_refuses_a_bad_body_without_echoing_it(svc, body):
    async with await client_for(svc) as c:
        r = await c.put("/tailscale/port", json=body)
    assert r.status_code == 422
    assert r.json() == BAD_PORT


async def test_put_port_refuses_text_that_is_not_json(svc):
    async with await client_for(svc) as c:
        r = await c.put("/tailscale/port", content=b"port=9443", headers={"content-type": "text/plain"})
    assert r.status_code == 422 and r.json() == BAD_PORT


async def test_put_port_while_on_is_409(vault):
    s = TailscaleService(FakeCli(serve="serve_ours.json"), 8765, Ledger(vault))
    async with await client_for(s) as c:
        r = await c.put("/tailscale/port", json={"port": 9443})
    assert r.status_code == 409
    assert r.json() == {"detail": "Turn off Reach ZenBot from your phone first."}


async def test_put_port_that_cannot_be_saved_is_500(vault, tmp_path):
    from src.tailscale.settings import ServePort
    blocker = tmp_path / "blocker"
    blocker.write_text("a file", encoding="utf-8")
    s = TailscaleService(FakeCli(), 8765, Ledger(vault), https=ServePort(blocker / "tailscale.json"))
    async with await client_for(s) as c:
        r = await c.put("/tailscale/port", json={"port": 9443})
    assert r.status_code == 500
    assert r.json() == {"detail": "The port could not be saved."}
