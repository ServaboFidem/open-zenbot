"""The /phones routes through the real app. No network."""

import asyncio

import httpx
import pytest

from src.harness.api import Harness, create_app
from src.harness.config import HarnessConfig
from src.memory.ledger import Ledger
from src.skills.catalog import Catalog
from tests.conftest import ScriptedProvider

BARE = {"zen_bare": True}
BAD = {"detail": "That pairing code is not valid. Make a new one in Settings."}


@pytest.fixture
async def harness(vault, tmp_path):
    c = HarnessConfig(vault_root=vault, skills_dir=tmp_path, shell_cwd=tmp_path)
    c.validate()
    h = Harness(config=c, provider=ScriptedProvider(), ledger=Ledger(c.vault_root), catalog=Catalog())
    h.tailscale_address = lambda: "https://pc.tail1234.ts.net/"
    yield h
    await h.discover.close()
    await h.mail.close()
    await h.telnyx.close()


@pytest.fixture
async def client(harness):
    app = create_app(harness)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def code(client) -> str:
    r = await client.post("/phones/pairing", json={})
    assert r.status_code == 200
    return r.json()["code"]


async def pair(client, c, name="Pixel"):
    return await client.post("/phones/pair", json={"code": c, "name": name}, extensions=BARE)


def bearer(cred):
    return {"Authorization": f"Bearer {cred}"}


async def test_pair_by_code_end_to_end(client):
    r = await pair(client, await code(client))
    assert r.status_code == 200
    cred = r.json()["credential"]
    assert (await client.get("/bots", headers=bearer(cred), extensions=BARE)).status_code == 200
    got = await client.get("/phones", headers=bearer(cred), extensions=BARE)
    assert got.status_code == 200
    assert [p["you"] for p in got.json()["phones"]] == [True]
    assert got.headers["cache-control"] == "no-store"


async def test_pair_refusals_share_one_sentence(client, harness):
    now = [1000.0]
    harness.pairing.clock = lambda: now[0]
    r = await pair(client, "nothing-live")
    assert (r.status_code, r.json()) == (401, BAD)
    c = await code(client)
    r = await pair(client, "wrong")
    assert (r.status_code, r.json()) == (401, BAD)
    assert (await pair(client, c)).status_code == 200
    r = await pair(client, c)
    assert (r.status_code, r.json()) == (401, BAD)
    c2 = await code(client)
    now[0] += 601
    r = await pair(client, c2)
    assert (r.status_code, r.json()) == (401, BAD)


async def test_pairing_needs_serve_on(client, harness):
    c = await code(client)
    harness.tailscale_address = lambda: None
    r = await client.post("/phones/pairing", json={})
    assert r.status_code == 409
    assert r.json()["detail"] == "Turn on Reach ZenBot from your phone first."
    r = await pair(client, c)
    assert (r.status_code, r.json()) == (401, BAD)


async def test_one_code_pairs_once_under_concurrency(client):
    c = await code(client)
    rs = await asyncio.gather(*[pair(client, c, f"P{i}") for i in range(5)])
    assert sorted(r.status_code for r in rs) == [200, 401, 401, 401, 401]


async def test_revoke_and_revoke_all(client):
    a = (await pair(client, await code(client), "A")).json()
    b = (await pair(client, await code(client), "B")).json()
    assert (await client.delete(f"/phones/{a['id']}")).status_code == 204
    assert (await client.get("/bots", headers=bearer(a["credential"]), extensions=BARE)).status_code == 401
    r = await client.delete("/phones/ffffffffffffffff")
    assert (r.status_code, r.json()["detail"]) == (404, "No such phone.")
    c = (await pair(client, await code(client), "C")).json()
    await code(client)
    r = await client.post("/phones/revoke-all", json={})
    assert r.json() == {"revoked": 2}
    for p in (b, c):
        assert (await client.get("/bots", headers=bearer(p["credential"]), extensions=BARE)).status_code == 401
    assert (await client.get("/phones")).json()["pairing"]["live"] is False


async def test_a_phone_revoking_itself_is_signed_out(client):
    p = (await pair(client, await code(client))).json()
    r = await client.delete(f"/phones/{p['id']}", headers=bearer(p["credential"]), extensions=BARE)
    assert r.status_code == 401
    assert (await client.get("/phones")).json()["phones"] == []


async def test_nothing_secret_in_the_ledger(client, harness):
    c = await code(client)
    cred = (await pair(client, c)).json()["credential"]
    await pair(client, "bad-code-xyz")
    text = "".join(f.read_text(encoding="utf-8") for f in harness.ledger.dir.rglob("*") if f.is_file())
    assert '"phones"' in text
    for secret in (c, cred, "Pixel", "bad-code-xyz"):
        assert secret not in text


async def test_phone_posts_need_a_json_body(client):
    assert (await client.post("/phones/pairing")).status_code == 422
    assert (await client.post("/phones/revoke-all")).status_code == 422
