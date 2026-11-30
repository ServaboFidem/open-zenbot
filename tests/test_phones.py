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


def boom():
    raise OSError("disk full")


def ids_on_disk(tmp_path, clock):
    return [p["id"] for p in PhoneStore(tmp_path / "vault", clock).listing(None)]


def test_a_revoke_whose_write_fails_holds_and_a_later_flush_saves_it(store, tmp_path, clock, monkeypatch):
    async def go():
        entry, cred = store.pair("Pixel")
        keep, _ = store.pair("Keep")
        ev = store.watch(entry["id"])
        with monkeypatch.context() as m:
            m.setattr(store, "_write", boom)
            with pytest.raises(phones.Unsaved) as e:
                store.revoke(entry["id"])
            assert (e.value.status, str(e.value), e.value.ids) == (500, phones.REVOKE_UNSAVED, [entry["id"]])
            assert store.match(cred) is None and ev.is_set()  # in force at once, in memory
            assert entry["id"] in ids_on_disk(tmp_path, clock)
            with pytest.raises(OSError):
                store.flush()  # still failing: still dirty
        writes = []
        real = store._write
        monkeypatch.setattr(store, "_write", lambda: (writes.append(1), real())[1])
        store.flush()  # nothing seen since: written only because the store is dirty
        assert writes == [1] and ids_on_disk(tmp_path, clock) == [keep["id"]]
        store.flush()
        assert writes == [1]  # clean again

    asyncio.run(go())


def test_a_revoke_all_whose_write_fails_holds_and_a_later_flush_saves_it(store, tmp_path, clock, monkeypatch):
    async def go():
        a, ca = store.pair("a")
        b, cb = store.pair("b")
        ea, eb = store.watch(a["id"]), store.watch(b["id"])
        with monkeypatch.context() as m:
            m.setattr(store, "_write", boom)
            with pytest.raises(phones.Unsaved) as e:
                store.revoke_all()
            assert (e.value.status, str(e.value), e.value.ids) == (500, phones.REVOKE_UNSAVED, [a["id"], b["id"]])
            assert ea.is_set() and eb.is_set() and store.match(ca) is None and store.match(cb) is None
        store.flush()
        assert ids_on_disk(tmp_path, clock) == []

    asyncio.run(go())


def test_an_expiry_whose_write_fails_is_saved_by_a_later_flush(store, tmp_path, clock, monkeypatch):
    async def go():
        a, ca = store.pair("a")
        ea = store.watch(a["id"])
        clock.t += 91 * DAY
        with monkeypatch.context() as m:
            m.setattr(store, "_write", boom)
            assert store.expire() == [a["id"]]  # no error: the store is left dirty
            assert ea.is_set() and store.match(ca) is None
        store.flush()
        assert ids_on_disk(tmp_path, clock) == []

    asyncio.run(go())


def test_revoke_unsaved_sentence_is_verbatim():
    assert phones.REVOKE_UNSAVED == ("The phone is signed out, but the list of phones could not be saved. "
                                     "ZenBot will keep trying to save it.")


def test_a_try_counts_only_against_a_live_code(clock):
    p = Pairing(clock)
    assert p.try_code("x") == ""  # no live code
    code = p.make()["code"]
    assert [p.try_code("x" + code) for _ in range(4)] == ["wrong"] * 4
    assert p.try_code("x" + code) == "voided"
    assert p.try_code("x" + code) == "" and p.try_code(code) == ""  # void: nothing counts
    code = p.make()["code"]
    assert p.try_code(code) == "paired"
    assert p.try_code(code) == ""  # spent
    code = p.make()["code"]
    clock.t += 601
    assert p.try_code(code) == "" and p.status()["wrong"] == 0  # expired


def test_the_pair_checks_come_before_the_code(store):
    assert store.ready_to_pair("  Pixel ") == "Pixel"
    with pytest.raises(PhoneError) as e:
        store.ready_to_pair("")
    assert e.value.status == 422
    for i in range(10):
        store.pair(f"p{i}")
    with pytest.raises(PhoneError) as e:
        store.ready_to_pair("one more")
    assert (e.value.status, str(e.value)) == (409, phones.FULL)
    store.read_only, store.error = True, phones.DAMAGED
    with pytest.raises(PhoneError) as e:
        store.ready_to_pair("x")
    assert (e.value.status, str(e.value)) == (409, phones.DAMAGED)


def test_a_missing_file_is_an_empty_store(tmp_path, clock):
    s = PhoneStore(tmp_path / "vault", clock)
    assert s.read_only is False and s.error == "" and s.listing(None) == []
    assert not path(tmp_path).parent.exists() or not list(path(tmp_path).parent.glob("phones.json.bad-*"))


def test_a_file_that_cannot_be_read_fails_closed_and_never_raises(tmp_path, clock, monkeypatch):
    p = path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"phones": []}))
    target = str(p)
    real_stat, real_read = type(p).stat, type(p).read_text

    def denied(*_a, **_k):
        raise PermissionError("denied")

    monkeypatch.setattr(type(p), "exists", lambda self, *a, **k: denied() if str(self) == target else True)
    monkeypatch.setattr(type(p), "is_file", lambda self, *a, **k: denied() if str(self) == target else True)
    monkeypatch.setattr(type(p), "stat", lambda self, *a, **k: denied() if str(self) == target else real_stat(self, *a, **k))
    monkeypatch.setattr(type(p), "read_text",
                        lambda self, *a, **k: denied() if str(self) == target else real_read(self, *a, **k))
    s = PhoneStore(tmp_path / "vault", clock)
    assert s.read_only is True and s.error == phones.DAMAGED
    assert s.match("anything") is None


def test_the_damaged_copy_is_made_new_and_owner_only(tmp_path, clock):
    p = path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_bytes(b"{not json")
    bad = p.with_name(f"{phones.FILE}.bad-{int(clock())}")
    bad.write_bytes(b"older copy")  # a copy of that second already there is never written over
    PhoneStore(tmp_path / "vault", clock)
    assert bad.read_bytes() == b"older copy"
    assert p.read_bytes() == b"{not json"
    clock.t += 1
    PhoneStore(tmp_path / "vault", clock)
    fresh = p.with_name(f"{phones.FILE}.bad-{int(clock())}")
    assert fresh.read_bytes() == b"{not json"
    assert p.read_bytes() == b"{not json"


@pytest.mark.skipif(os.name == "nt", reason="POSIX modes")
def test_the_damaged_copy_is_owner_only_even_under_a_loose_umask(tmp_path, clock):
    p = path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_bytes(b"{not json")
    old = os.umask(0)
    try:
        PhoneStore(tmp_path / "vault", clock)
    finally:
        os.umask(old)
    (bad,) = p.parent.glob("phones.json.bad-*")
    assert stat.S_IMODE(bad.stat().st_mode) == 0o600
