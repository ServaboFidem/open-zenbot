"""The harness refuses every request that carries neither the token nor a good signature."""
from __future__ import annotations

import base64
import io
import os
import re
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.routing import APIRoute
from PIL import Image

from src.harness import auth
from src.harness.api import Harness, create_app
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.harness.tools import scrubbed_env
from src.memory.ledger import Ledger
from src.providers.interface import ToolCall
from src.skills.catalog import Catalog

from .conftest import TEST_TOKEN, ScriptedProvider

BARE = {"zen_bare": True}


@pytest.fixture
def harness(vault: Path, tmp_path: Path, example_skill_dir: Path) -> Harness:
    cfg = HarnessConfig(vault_root=vault, skills_dir=example_skill_dir.parent, shell_cwd=tmp_path / "work")
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    h.add_bot(Bot(name="Research partner", role="Research things", id="bot1"))
    return h


@pytest.fixture
async def client(harness: Harness):
    app = create_app(harness)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        c.app = app
        yield c


def every_route(routes):
    """(methods, full path) of every API route, including those of included routers, whose prefix FastAPI
    keeps in an include context."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route.methods, route.path
        elif hasattr(route, "effective_candidates"):
            yield from every_route(route.effective_candidates())
        elif isinstance(getattr(route, "original_route", None), APIRoute):
            yield route.original_route.methods, route.path


async def test_every_route_needs_the_credential(client):
    answered: set[tuple[str, str]] = set()
    seen = 0
    for methods, route_path in every_route(client.app.routes):
        path = re.sub(r"\{[^}]+\}", "x", route_path)
        for method in methods - {"HEAD", "OPTIONS"}:
            seen += 1
            r = await client.request(method, path, extensions=BARE)
            if r.status_code != 401:
                answered.add((method, route_path))
            else:
                assert r.json() == {"detail": "Sign in required."}
    assert seen > 200  # the walk reached the included routers too
    assert answered == set(auth.EXEMPT)


async def test_health_says_only_ok_without_the_credential(client):
    assert (await client.get("/health", extensions=BARE)).json() == {"ok": True}
    full = (await client.get("/health")).json()
    assert "provider" in full and "bots" in full


async def test_unauthorized_answer_carries_cors(client):
    r = await client.get("/bots", headers={"Origin": "app://openzenbot"}, extensions=BARE)
    assert r.status_code == 401
    assert r.headers["access-control-allow-origin"] == "app://openzenbot"


async def test_preflight_needs_no_credential(client):
    r = await client.options("/bots/x", extensions=BARE, headers={
        "Origin": "app://openzenbot", "Access-Control-Request-Method": "DELETE",
        "Access-Control-Request-Headers": "authorization"})
    assert r.status_code == 200
    assert "authorization" in r.headers["access-control-allow-headers"].lower()


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (30, 20), "green").save(buf, "PNG")
    return buf.getvalue()


async def test_signed_upload_is_served(client, harness):
    data = base64.b64encode(_png()).decode()
    up = (await client.post("/uploads", json={"name": "pic.png", "data": data})).json()
    path = f"/uploads/{up['id']}"
    assert (await client.get(path, extensions=BARE)).status_code == 401
    q = harness.auth.sign(path, {}, time.time())
    r = await client.get(path, params=q, extensions=BARE)
    assert r.status_code == 200 and r.content[:4] == b"RIFF"


async def test_token_never_reaches_a_shell_or_the_ledger(harness):
    assert harness.auth.bearer_ok(f"Bearer {TEST_TOKEN}")
    assert TEST_TOKEN not in os.environ.values()
    assert TEST_TOKEN not in scrubbed_env().values()
    out = await harness.tools.run(ToolCall("c", "shell", {
        "command": f'"{sys.executable}" -c "import os; print(dict(os.environ))"'}))
    assert out.ok and TEST_TOKEN not in out.output
    entry = harness.ledger.append("note", "bot1", "s1", text=f"the token is {TEST_TOKEN}")
    assert TEST_TOKEN not in str(entry.data)


SIGNED_PATHS = [
    ("/media", {"url": "https://example.com/a b+c.png", "ok": "tok"}),
    ("/conversations/c1/attachments/a1", {}),
    ("/rooms/r1/attachments/a1", {}),
    ("/uploads/u1", {}),
    ("/discover/images/card1", {}),
    ("/discover/events/e1/image", {}),
    ("/music/covers/m1", {}),
    ("/conversations/c1/design/export.zip", {}),
]


@pytest.mark.parametrize("path,query", SIGNED_PATHS)
async def test_each_signed_route_accepts_its_signature(client, harness, path, query):
    assert (await client.get(path, params=query, extensions=BARE)).status_code == 401
    signed = {**query, **harness.auth.sign(path, query, time.time())}
    r = await client.get(path, params=signed, extensions=BARE)
    assert r.status_code != 401  # the resource itself may be missing


async def test_a_signature_for_another_route_is_refused(client, harness):
    q = harness.auth.sign("/bots", {}, time.time())
    assert (await client.get("/bots", params=q, extensions=BARE)).status_code == 401


async def test_a_rebind_keeps_the_token_and_the_signatures(vault: Path, tmp_path: Path, example_skill_dir: Path, monkeypatch):
    # a provider or model save rebinds the harness: the page and Electron hold the run's token, which must still open it
    made = iter(f"run-token-{n}-" + "y" * 32 for n in range(10))
    monkeypatch.setattr(auth, "new_token", lambda: next(made))
    cfg = HarnessConfig(vault_root=vault, skills_dir=example_skill_dir.parent, shell_cwd=tmp_path / "work")
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    before, phones = h.auth, h.phones
    assert phones is not None and before.phones is phones
    _, cred = phones.pair("Pixel")
    signed = before.sign("/uploads/x", {}, time.time())
    h.rebind(ScriptedProvider(), None)
    assert h.auth is before
    assert h.phones is phones and h.auth.phones is phones  # a paired phone stays signed in across a rebind
    app = create_app(h)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        assert (await c.get("/bots", headers={"Authorization": "Bearer run-token-0-" + "y" * 32})).status_code == 200
        assert (await c.get("/bots", headers={"Authorization": "Bearer " + cred})).status_code == 200
        r = await c.get("/uploads/x", params=signed, extensions=BARE)
        assert r.status_code != 401
