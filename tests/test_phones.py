import asyncio
import hashlib
import json
import os
import stat

import pytest

from src.harness import phones
from src.harness.phones import Pairing, PhoneError, PhoneStore
from src.vault_settings import settings_dir

DAY = 86400


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    return PhoneStore(tmp_path / "vault", clock)


def path(tmp_path):
    return settings_dir(tmp_path / "vault") / phones.FILE


def test_pair_then_match(store, tmp_path):
    entry, cred = store.pair("Pixel")
    assert cred.startswith("ozp_")
    assert store.match(cred) == entry["id"]
    assert store.match(cred + "x") is None
    text = path(tmp_path).read_text()
    assert cred not in text and "ozp_" not in text
    assert json.loads(text)["phones"][0]["hash"] == hashlib.sha256(cred.encode()).hexdigest()
    assert "hash" not in entry


@pytest.mark.skipif(os.name == "nt", reason="POSIX modes")
def test_file_is_owner_only(store, tmp_path):
    store.pair("Pixel")
    assert stat.S_IMODE(path(tmp_path).stat().st_mode) == 0o600


def test_eleventh_phone_is_refused(store):
    for i in range(10):
        store.pair(f"p{i}")
    with pytest.raises(PhoneError) as e:
        store.pair("one more")
    assert e.value.status == 409
    assert str(e.value) == "At most 10 phones. Revoke one first."


def test_names_are_cleaned(store):
    assert store.pair("  Pixel  8\x07 ")[0]["name"] == "Pixel 8"
    for bad in ("", "​", "x" * 61):
        with pytest.raises(PhoneError) as e:
            store.pair(bad)
        assert e.value.status == 422


def test_revoke_takes_effect_at_once(store, tmp_path, clock):
    entry, cred = store.pair("Pixel")
    assert store.revoke(entry["id"]) is True
    assert store.match(cred) is None
    assert store.active(entry["id"]) is False
    assert PhoneStore(tmp_path / "vault", clock).listing(None) == []
    assert store.revoke("nope") is False


def test_revoke_all(store):
    ids = {store.pair(n)[0]["id"] for n in "abc"}
    assert set(store.revoke_all()) == ids
    assert store.listing(None) == []


def test_expiry_after_90_days_unused(store, tmp_path, clock):
    entry, cred = store.pair("Pixel")
    clock.t += 89 * DAY
    assert store.match(cred) == entry["id"]
    clock.t += 90 * DAY + 1
    assert store.match(cred) is None
    assert store.expire() == [entry["id"]]
    assert entry["id"] not in path(tmp_path).read_text()
    e2, c2 = store.pair("Never seen")
    clock.t += 90 * DAY
    assert store.active(e2["id"])
    clock.t += 1
    assert store.match(c2) is None


def test_seen_is_written_at_most_every_10_minutes(store, clock, monkeypatch):
    _, cred = store.pair("Pixel")
    writes = []
    real = store._write
    monkeypatch.setattr(store, "_write", lambda: (writes.append(1), real())[1])
    store.match(cred)
    clock.t += 60
    store.match(cred)
    store.flush()
    assert len(writes) == 1
    clock.t += 600
    store.match(cred)
    store.flush()
    assert len(writes) == 2
    clock.t += 5
    store.match(cred)
    store.flush()
    assert len(writes) == 2
    store.flush(force=True)
    assert len(writes) == 3


def test_watch_fires_on_revoke_and_expiry(store, clock):
    async def go():
        a, _ = store.pair("a")
        b, _ = store.pair("b")
        ea, eb = store.watch(a["id"]), store.watch(b["id"])
        assert not ea.is_set()
        store.revoke(a["id"])
        assert ea.is_set() and not eb.is_set()
        clock.t += 91 * DAY
        store.expire()
        assert eb.is_set()
        ec = store.watch("zz")
        store.unwatch("zz", ec)

    asyncio.run(go())


def test_damaged_file_fails_closed(tmp_path, clock):
    p = path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_bytes(b"{not json")
    s = PhoneStore(tmp_path / "vault", clock)
    assert s.read_only is True and s.error == phones.DAMAGED
    assert list(p.parent.glob("phones.json.bad-*"))
    assert s.match("anything") is None
    with pytest.raises(PhoneError) as e:
        s.pair("x")
    assert e.value.status == 409
    s.revoke_all()
    assert p.read_bytes() == b"{not json"


def test_bad_entry_is_refused_and_kept(tmp_path, clock):
    p = path(tmp_path)
    p.parent.mkdir(parents=True)
    good = {"id": "0" * 16, "name": "a", "paired_at": "2026-01-01T00:00:00Z", "last_seen_at": None, "hash": "a" * 64}
    bad = dict(good, id="1" * 16, hash="zz")
    p.write_text(json.dumps({"phones": [good, bad]}))
    s = PhoneStore(tmp_path / "vault", clock)
    assert s.read_only is True


def test_pairing_code_is_single_use(clock):
    p = Pairing(clock)
    code = p.make()["code"]
    assert p.take(code) is True
    assert p.take(code) is False


def test_pairing_code_expires(clock):
    p = Pairing(clock)
    code = p.make()["code"]
    clock.t += 601
    assert p.take(code) is False


def test_five_wrong_tries_void_the_code(clock):
    p = Pairing(clock)
    code = p.make()["code"]
    for _ in range(5):
        assert p.take("x" + code) is False
    assert p.take(code) is False
    assert p.status()["voided"] is True


def test_new_code_voids_the_old(clock):
    p = Pairing(clock)
    old = p.make()["code"]
    new = p.make()["code"]
    assert old != new
    assert p.take(old) is False
    assert p.take(new) is True


def test_damaged_sentence_is_verbatim():
    assert phones.DAMAGED == "The list of paired phones could not be read. No phone can sign in until it is fixed."


def test_pairing_code_is_long_and_random(clock):
    p = Pairing(clock)
    assert len(p.make()["code"]) >= 43


def test_revoke_holds_when_the_write_fails(store, monkeypatch):
    async def go():
        entry, cred = store.pair("Pixel")
        ev = store.watch(entry["id"])

        def boom():
            raise OSError("disk full")

        monkeypatch.setattr(store, "_write", boom)
        assert store.revoke(entry["id"]) is True
        assert store.match(cred) is None
        assert ev.is_set()

    asyncio.run(go())


def test_revoke_all_and_expire_hold_when_the_write_fails(store, clock, monkeypatch):
    async def go():
        a, ca = store.pair("a")
        b, cb = store.pair("b")
        ea, eb = store.watch(a["id"]), store.watch(b["id"])

        def boom():
            raise OSError("disk full")

        monkeypatch.setattr(store, "_write", boom)
        clock.t += 91 * DAY
        assert store.expire() == [a["id"], b["id"]]
        assert ea.is_set() and eb.is_set() and store.match(ca) is None

    asyncio.run(go())
