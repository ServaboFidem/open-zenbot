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


UNSAVED = "The phone is signed out, but the list of phones could not be saved. ZenBot will keep trying to save it."


def boom():
    raise OSError("disk full")


def ledgered(harness, event):
    return [e.data for e in harness.ledger.iter() if e.kind == "phones" and e.data.get("event") == event]


def on_disk(harness):
    from src.harness.phones import PhoneStore

    return [p["id"] for p in PhoneStore(harness.config.vault_root).listing(None)]


async def test_a_revoke_whose_write_fails_is_500_holds_and_is_saved_later(client, harness, monkeypatch):
    a = (await pair(client, await code(client), "A")).json()
    b = (await pair(client, await code(client), "B")).json()
    with monkeypatch.context() as m:
        m.setattr(harness.phones, "_write", boom)
        r = await client.delete(f"/phones/{a['id']}")
        assert (r.status_code, r.json()["detail"]) == (500, UNSAVED)
        assert r.headers["cache-control"] == "no-store"
        assert (await client.get("/bots", headers=bearer(a["credential"]), extensions=BARE)).status_code == 401
        assert (await client.get("/bots", headers=bearer(b["credential"]), extensions=BARE)).status_code == 200
        assert a["id"] in on_disk(harness)
    assert [e["id"] for e in ledgered(harness, "revoked")] == [a["id"]]
    harness.phones.flush()  # the minute's upkeep, the disk working again
    assert on_disk(harness) == [b["id"]]


async def test_a_revoke_all_whose_write_fails_is_500_holds_and_is_saved_later(client, harness, monkeypatch):
    a = (await pair(client, await code(client), "A")).json()
    b = (await pair(client, await code(client), "B")).json()
    with monkeypatch.context() as m:
        m.setattr(harness.phones, "_write", boom)
        r = await client.post("/phones/revoke-all", json={})
        assert (r.status_code, r.json()["detail"]) == (500, UNSAVED)
        assert r.headers["cache-control"] == "no-store"
        for p in (a, b):
            assert (await client.get("/bots", headers=bearer(p["credential"]), extensions=BARE)).status_code == 401
    assert sorted(e["id"] for e in ledgered(harness, "revoked")) == sorted([a["id"], b["id"]])
    harness.phones.flush()
    assert on_disk(harness) == []


async def test_refused_pairs_are_ledgered_only_against_a_live_code(client, harness):
    now = [1000.0]
    harness.pairing.clock = lambda: now[0]
    for _ in range(20):
        assert (await pair(client, "nothing-live")).status_code == 401
    assert ledgered(harness, "pair_refused") == []
    await code(client)
    for _ in range(8):
        assert (await pair(client, "wrong")).status_code == 401
    assert [e["reason"] for e in ledgered(harness, "pair_refused")] == ["wrong"] * 4 + ["voided"]
    c = await code(client)
    assert (await pair(client, c)).status_code == 200
    assert (await pair(client, c)).status_code == 401  # spent
    c = await code(client)
    now[0] += 601
    assert (await pair(client, c)).status_code == 401  # expired
    assert len(ledgered(harness, "pair_refused")) == 5
    for e in ledgered(harness, "pair_refused"):
        assert set(e) == {"event", "reason"}


async def test_a_refused_name_capacity_or_store_leaves_the_code_live(client, harness):
    c = await code(client)
    for name in ("\x07", "x" * 61):
        r = await pair(client, c, name)
        assert (r.status_code, r.json()["detail"]) == (422, "A phone's name must be 1 to 60 characters.")
    st = (await client.get("/phones")).json()["pairing"]
    assert st["live"] is True and st["wrong"] == 0
    for i in range(9):
        assert (await pair(client, await code(client), f"P{i}")).status_code == 200
    assert (await pair(client, c := await code(client), "P9")).status_code == 200
    c = await code(client)
    r = await pair(client, c, "eleventh")
    assert (r.status_code, r.json()["detail"]) == (409, "At most 10 phones. Revoke one first.")
    assert (await client.get("/phones")).json()["pairing"]["live"] is True
    harness.phones.read_only, harness.phones.error = True, "The list of paired phones could not be read. No phone can sign in until it is fixed."
    r = await pair(client, c, "any")
    assert (r.status_code, r.json()["detail"]) == (409, harness.phones.error)
    assert (await client.get("/phones")).json()["pairing"]["live"] is True
    assert ledgered(harness, "pair_refused") == []


async def test_the_upkeep_expires_and_flushes(harness):
    p, cred = harness.phones.pair("Old")
    q, cred_q = harness.phones.pair("Fresh")
    real, ahead = harness.phones.clock, [89 * 86400]
    harness.phones.clock = lambda: real() + ahead[0]
    assert harness.phones.match(cred_q) == q["id"]  # seen at day 89: written by the upkeep's flush
    ahead[0] = 91 * 86400
    harness.phone_upkeep()
    assert [e["id"] for e in ledgered(harness, "expired")] == [p["id"]]
    from src.harness.phones import PhoneStore

    fresh = PhoneStore(harness.config.vault_root, harness.phones.clock)
    assert [e["id"] for e in fresh.listing(None)] == [q["id"]]
    assert fresh.listing(None)[0]["last_seen_at"] is not None


async def test_a_damaged_phones_file_is_ledgered_at_start(vault, tmp_path):
    import json

    from src.vault_settings import settings_dir

    f = settings_dir(vault) / "phones.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("{not json", encoding="utf-8")
    (tmp_path / "mcp.json").write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")
    c = HarnessConfig(vault_root=vault, skills_dir=tmp_path, shell_cwd=tmp_path, mcp_config=tmp_path / "mcp.json")
    c.validate()
    h = Harness(config=c, provider=ScriptedProvider(), ledger=Ledger(c.vault_root), catalog=Catalog())
    assert h.phones.read_only
    app = create_app(h)
    async with app.router.lifespan_context(app):
        assert ledgered(h, "read_only") == [{"event": "read_only"}]
    assert f.read_text(encoding="utf-8") == "{not json"


SECRET_CODE = "SECRETCODE-1234-abcd"


async def test_a_malformed_pair_body_never_echoes_the_code(client):
    bodies = [
        {"code": SECRET_CODE},  # no name
        {"code": 12345678, "name": "Pixel"},  # a code that is not a string
        {"code": SECRET_CODE, "name": ["Pixel"]},
        {"code": "x" * 201, "name": "Pixel"},
        {"code": "", "name": "Pixel"},
    ]
    for b in bodies:
        r = await client.post("/phones/pair", json=b, extensions=BARE)
        assert r.status_code == 422, b
        assert r.headers["cache-control"] == "no-store"
        assert SECRET_CODE not in r.text and "12345678" not in r.text and "x" * 50 not in r.text
        assert r.json() == {"detail": "Send a pairing code and a name."}
    for raw in (b"not json " + SECRET_CODE.encode(), b'["' + SECRET_CODE.encode() + b'"]', b'"' + SECRET_CODE.encode() + b'"'):
        r = await client.post("/phones/pair", content=raw, headers={"content-type": "application/json"},
                              extensions=BARE)
        assert r.status_code == 422
        assert SECRET_CODE not in r.text
    r = await client.post("/phones/pair", extensions=BARE)  # no body at all
    assert r.status_code == 422


async def test_a_ledger_failure_after_pairing_still_returns_the_credential(client, harness, monkeypatch):
    c = await code(client)
    real = harness.ledger.append

    def append(kind, *a, **kw):
        if kw.get("event") == "paired":
            raise OSError("disk full")
        return real(kind, *a, **kw)

    monkeypatch.setattr(harness.ledger, "append", append)
    r = await pair(client, c)
    assert r.status_code == 200
    cred = r.json()["credential"]
    assert (await client.get("/bots", headers=bearer(cred), extensions=BARE)).status_code == 200


async def test_the_upkeep_flushes_with_nothing_to_expire(harness):
    _, cred = harness.phones.pair("Phone")
    real, ahead = harness.phones.clock, [86400]
    harness.phones.clock = lambda: real() + ahead[0]
    assert harness.phones.match(cred)  # a last-seen time the file does not hold yet
    harness.phone_upkeep()
    assert ledgered(harness, "expired") == []
    from src.harness.phones import PhoneStore

    fresh = PhoneStore(harness.config.vault_root, harness.phones.clock)
    assert fresh.listing(None)[0]["last_seen_at"] is not None


async def test_the_upkeep_writes_a_dirty_store_with_nothing_to_expire(harness, monkeypatch):
    a, _ = harness.phones.pair("A")
    b, _ = harness.phones.pair("B")
    with monkeypatch.context() as m:
        m.setattr(harness.phones, "_write", boom)
        with pytest.raises(Exception):
            harness.phones.revoke(a["id"])
    assert a["id"] in on_disk(harness)
    harness.phone_upkeep()
    assert ledgered(harness, "expired") == []
    assert on_disk(harness) == [b["id"]]
