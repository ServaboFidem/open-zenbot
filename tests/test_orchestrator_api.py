"""Harness wiring and API for the orchestrator: /orchestrate, persistent rooms, archive/delete, attachments."""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest

from src.decider.interface import NoulAnswer
from src.harness.api import PREVIEW_CSP, Harness, create_app
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.memory.ledger import Ledger
from src.providers.interface import ProviderUnavailable
from src.rooms.room import Attachment
from src.skills.catalog import Catalog

from .conftest import MockScorer, ScriptedProvider, completion


def scores(**by_id: float):
    return lambda req: {k: NoulAnswer(by_id.get(k, 0.0)) for k in req.questions}


def build(vault: Path, tmp_path: Path, scorer, provider=None) -> Harness:
    cfg = HarnessConfig(vault_root=vault, shell_cwd=tmp_path)
    cfg.validate()
    provider = provider or ScriptedProvider([completion("ok") for _ in range(20)])
    h = Harness(config=cfg, provider=provider, ledger=Ledger(vault), catalog=Catalog(), scorer=scorer)
    h.add_bot(Bot(name="ZenBot", role="Assistant", id="personal-assistant"))
    h.add_bot(Bot(name="Research partner", role="Research", id="research-partner"))
    return h


def topic_provider() -> ScriptedProvider:
    return ScriptedProvider([completion('{"name": "Ohio beekeeping", "topic": "Becoming a beekeeper in Ohio"}')]
                            + [completion("ok") for _ in range(20)])


@pytest.fixture
def harness(vault: Path, tmp_path: Path) -> Harness:
    return build(vault, tmp_path, MockScorer(scores(**{"bot:research-partner": 0.9})), topic_provider())


@pytest.fixture
async def client(harness: Harness):
    transport = httpx.ASGITransport(app=create_app(harness))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        yield c


async def test_orchestrate_opens_a_room_and_rooms_survive_a_restart(client, harness: Harness, vault: Path, tmp_path: Path):
    r = await client.post("/orchestrate", json={"text": "How do I become a beekeeper in Ohio?"})
    assert r.status_code == 200
    assert r.json()["outcome"] == "room" and r.json()["created"] is True
    await harness.rooms.settle(r.json()["room_id"])
    h2 = build(vault, tmp_path, None)
    assert [x.id for x in h2.rooms.list()] == [r.json()["room_id"]]
    assert "invite_to_room" in h2.tools.names()


async def test_orchestrate_direct_returns_task(vault: Path, tmp_path: Path):
    h = build(vault, tmp_path, MockScorer(scores()))
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        r = await c.post("/orchestrate", json={"text": "what is 2+2"})
    assert r.json()["outcome"] == "task" and not h.sessions and not h.rooms.list()


async def test_orchestrate_provider_error_falls_back_to_task(vault: Path, tmp_path: Path):
    h = build(vault, tmp_path, MockScorer(scores(**{"bot:research-partner": 0.9})),
              ScriptedProvider([ProviderUnavailable("topic model down")]))
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        r = await c.post("/orchestrate", json={"text": "bees?"})
    assert r.status_code == 200 and r.json()["outcome"] == "task" and "topic model down" in r.json()["fallback"]
    assert any(e.data.get("where") == "orchestrate" for e in h.ledger.tail(kind="error"))


async def test_orchestrate_validates(client, vault: Path, tmp_path: Path):
    assert (await client.post("/orchestrate", json={"text": ""})).status_code == 422
    h = Harness(config=HarnessConfig(vault_root=vault, shell_cwd=tmp_path), provider=None, ledger=Ledger(vault), catalog=Catalog())
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        assert (await c.post("/orchestrate", json={"text": "hi"})).status_code == 503


async def test_archive_delete_and_busy(client, harness: Harness):
    room = harness.rooms.create("r", ["personal-assistant", "research-partner"], lead="personal-assistant")
    r = await client.put(f"/rooms/{room.id}/archived", json={"archived": True})
    assert r.status_code == 200 and r.json()["archived"] is True
    assert (await client.put("/rooms/nope/archived", json={"archived": True})).status_code == 404
    room.waiters.append("research-partner")  # a turn is waiting
    r = await client.delete(f"/rooms/{room.id}")
    assert r.status_code == 409 and "busy" in r.json()["detail"]
    room.waiters.clear()
    assert (await client.delete(f"/rooms/{room.id}")).status_code == 204
    assert (await client.delete(f"/rooms/{room.id}")).status_code == 404


async def test_rooms_list_newest_activity_first(client, harness: Harness):
    a = harness.rooms.create("a", ["personal-assistant", "research-partner"])
    b = harness.rooms.create("b", ["personal-assistant", "research-partner"])
    a.last_active, b.last_active = "2026-01-02T00:00:00+00:00", "2026-01-01T00:00:00+00:00"
    assert [x["id"] for x in (await client.get("/rooms")).json()] == [a.id, b.id]


async def test_attachment_is_served_by_id(client, harness: Harness, tmp_path: Path):
    room = harness.rooms.create("r", ["personal-assistant", "research-partner"])
    f = tmp_path / "diagram.txt"
    f.write_bytes(b"hello bytes")
    outside = tmp_path.parent / f"{tmp_path.name}-outside.txt"
    outside.write_bytes(b"secret")
    post = room.add_post(author="research-partner", text="here", nonce=1)
    post.attachments = [Attachment("a1", "Diagram", str(f)), Attachment("a2", "Gone", str(tmp_path / "gone.txt")),
                        Attachment("a3", "Outside", str(outside))]
    r = await client.get(f"/rooms/{room.id}/attachments/a1")
    assert r.status_code == 200 and r.content == b"hello bytes"
    assert (await client.get(f"/rooms/{room.id}/attachments/a2")).status_code == 404
    assert (await client.get(f"/rooms/{room.id}/attachments/a3")).status_code == 404
    assert (await client.get(f"/rooms/{room.id}/attachments/zzz")).status_code == 404
    assert (await client.get("/rooms/nope/attachments/a1")).status_code == 404
    assert str(f) not in (await client.get("/rooms")).text


async def test_attachment_replaced_by_symlink_is_refused(client, harness: Harness, tmp_path: Path):
    room = harness.rooms.create("r", ["personal-assistant", "research-partner"])
    f = tmp_path / "doc.txt"
    f.write_bytes(b"ok")
    outside = tmp_path.parent / f"{tmp_path.name}-secret.txt"
    outside.write_bytes(b"secret")
    room.add_post(author="research-partner", text="x", nonce=1).attachments = [Attachment("a1", "Doc", str(f))]
    f.unlink()
    try:
        os.symlink(outside, f)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert (await client.get(f"/rooms/{room.id}/attachments/a1")).status_code == 404


async def test_recent_exchange_reads_zenbots_conversation(harness: Harness):
    assert harness.recent_exchange("personal-assistant") == ""
    harness.conversations.record("personal-assistant", "direct q", "done", "direct a")
    assert harness.recent_exchange("personal-assistant") == "User: direct q\nZenBot: direct a"
    harness.conversations.record("personal-assistant", "later q", "failed", "boom")  # only a done exchange counts
    assert harness.recent_exchange("personal-assistant") == "User: direct q\nZenBot: direct a"


def upload(name: str, char: str) -> dict[str, str]:
    return {"id": char * 32, "name": name, "kind": "image", "path": f"uploads/chat/{char * 32}/{name}"}


def line(name: str, char: str) -> str:
    return f"Attached: {name} (uploads/chat/{char * 32}/{name})"


async def test_recent_files_lists_every_file_of_the_last_half_hour(harness: Harness, vault: Path, tmp_path: Path):
    assert harness.recent_files("personal-assistant") == []
    old = direct_exchange(harness, "old photo", "seen", age_minutes=31)
    old.files = [upload("old.webp", "a")]
    first = direct_exchange(harness, "what is this?", "a cat", age_minutes=20)
    first.files = [upload("cat.webp", "b")]
    # a file the bot attached: one in the vault is named by its vault path, one elsewhere by its full path
    first.attachments = [{"id": "x1", "title": "Cat, cropped", "path": str(vault / "workspace" / "crop.png")},
                         {"id": "x2", "title": "Notes", "path": str(tmp_path / "notes.txt")}]
    harness.conversations.record("personal-assistant", "bees?", "routed", "(Sent to the room 'Bees'.)")
    later = direct_exchange(harness, "and this one?", "a dog", age_minutes=5)
    later.files = [upload("dog.webp", "c"), upload("cat.webp", "b")]  # the same file twice is named once
    assert harness.recent_files("personal-assistant") == [
        line("cat.webp", "b"),
        "Attached: Cat, cropped (workspace/crop.png)",
        f"Attached: Notes ({tmp_path / 'notes.txt'})",
        line("dog.webp", "c"),
    ]


async def test_recent_files_follows_the_route_context_minutes(harness: Harness, monkeypatch):
    ex = direct_exchange(harness, "photo", "seen", age_minutes=10)
    ex.files = [upload("cat.webp", "a")]
    assert harness.recent_files("personal-assistant") == [line("cat.webp", "a")]
    monkeypatch.setenv("ZEN_ROUTE_CONTEXT_MINUTES", "5")
    assert harness.recent_files("personal-assistant") == []


async def test_a_routed_message_takes_the_conversations_files_into_the_room(client, harness: Harness):
    ex = direct_exchange(harness, "what is in this photo?", "A cat on a sofa.")
    ex.files = [upload("cat.webp", "a")]
    r = await client.post("/orchestrate", json={"text": "Make it black and white"})
    assert r.json()["outcome"] == "room"
    room = harness.rooms.get(r.json()["room_id"])
    assert line("cat.webp", "a") in room.posts[0].text
    await harness.rooms.settle(room.id)


def _png() -> str:
    import base64
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (30, 20), "green").save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


async def _upload(client, name: str = "me.png") -> dict:
    r = await client.post("/uploads", json={"name": name, "data": _png()})
    assert r.status_code == 200, r.text
    return r.json()


async def test_a_message_with_a_photo_goes_to_the_room_with_the_photo(client, harness: Harness):
    """ "Make professional headshots from this" with a photo attached: the room gets the photo, ZenBot's record names
    it, so it is never swept, and the user can no longer delete it from under the room."""
    up = await _upload(client)
    r = await client.post("/orchestrate", json={"text": "Make professional headshots from this", "uploads": [up["id"]]})
    assert r.status_code == 200 and r.json()["outcome"] == "room"
    room = harness.rooms.get(r.json()["room_id"])
    attached = f"Attached: me.webp (uploads/chat/{up['id']}/me.webp)"
    assert any(attached in p.text for p in room.posts)
    scored = harness.scorer.requests[-1].state
    assert attached in scored["files"]  # the scorer sees the photo too
    ex = harness.conversations.current("personal-assistant").exchanges[-1]
    assert ex.outcome == "routed" and [f["id"] for f in ex.files] == [up["id"]]
    assert up["id"] in harness.sent_uploads() and not harness.sending_uploads
    assert (await client.delete(f"/uploads/{up['id']}")).status_code == 409
    await harness.rooms.settle(room.id)


async def test_routed_upload_is_served_from_the_room(client, harness: Harness, vault: Path):
    up = await _upload(client, "me.webp")
    r = await client.post("/orchestrate", json={"text": "Make professional headshots from this", "uploads": [up["id"]]})
    assert r.status_code == 200 and r.json()["outcome"] == "room"
    room_id = r.json()["room_id"]
    posts = (await client.get(f"/rooms/{room_id}/turn")).json()["posts"]
    files_post = next(p for p in posts if "Files from our chat:" in p["text"])
    assert [a["title"] for a in files_post["attachments"]] == ["me.webp"]
    got = await client.get(f"/rooms/{room_id}/attachments/{files_post['attachments'][0]['id']}")
    assert got.status_code == 200
    assert got.content == (vault / "uploads" / "chat" / up["id"] / "me.webp").read_bytes()
    await harness.rooms.settle(room_id)


def test_routed_file_reads_the_vault_then_the_working_folder(harness: Harness, vault: Path, tmp_path: Path):
    (vault / "both.txt").write_text("vault", encoding="utf-8")
    (tmp_path / "both.txt").write_text("cwd", encoding="utf-8")
    (tmp_path / "here.txt").write_text("cwd", encoding="utf-8")
    assert harness.routed_file("both.txt") == (vault / "both.txt").resolve()
    assert harness.routed_file("here.txt") == (tmp_path / "here.txt").resolve()
    assert harness.routed_file(str(tmp_path / "here.txt")) == (tmp_path / "here.txt").resolve()
    refused = harness.routed_file("gone.txt")
    assert isinstance(refused, str) and refused == harness.attachable(str(harness.tools.cwd / "gone.txt"))


def test_routed_file_refuses_a_path_the_filesystem_cannot_read(harness: Harness, vault: Path, tmp_path: Path, monkeypatch):
    (tmp_path / "locked.txt").write_text("cwd", encoding="utf-8")
    real = harness.attachable

    def attachable(path: str):
        if path == str(vault / "locked.txt"):
            raise PermissionError("access denied")
        return real(path)

    monkeypatch.setattr(harness, "attachable", attachable)
    assert harness.routed_file("locked.txt") == (tmp_path / "locked.txt").resolve()  # the next candidate still counts
    refused = harness.routed_file(str(vault / "locked.txt"))
    assert isinstance(refused, str) and "access denied" in refused


async def test_a_photo_zenbot_keeps_is_left_for_its_own_task(vault: Path, tmp_path: Path):
    h = build(vault, tmp_path, MockScorer(scores()), topic_provider())  # no specialist fits: ZenBot answers itself
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        up = await _upload(c)
        r = await c.post("/orchestrate", json={"text": "what is in this photo?", "uploads": [up["id"]]})
        assert r.json()["outcome"] == "task"
        assert up["id"] not in h.sent_uploads() and not h.sending_uploads  # the task the page starts next names it
        assert h.conversations.current("personal-assistant") is None or not h.conversations.current("personal-assistant").exchanges


async def test_a_bad_upload_is_refused_before_anything_is_routed(client, harness: Harness):
    r = await client.post("/orchestrate", json={"text": "headshots please", "uploads": ["f" * 32]})
    assert r.status_code == 422 and harness.rooms.list() == [] and not harness.sending_uploads
    many = await client.post("/orchestrate", json={"text": "x", "uploads": [f"{i:032x}" for i in range(11)]})
    assert many.status_code == 422


async def test_rebind_keeps_rooms_and_reregisters_tools(harness: Harness):
    room = harness.rooms.create("r", ["personal-assistant", "research-partner"])
    harness.rebind(ScriptedProvider(), MockScorer(scores()))
    assert [r.id for r in harness.rooms.list()] == [room.id]
    assert harness.rooms.store is not None and "attach_file" in harness.tools.names()
    assert harness.orchestrator is not None and harness.orchestrator.rooms is harness.rooms
    assert harness.rooms.on_lead_post == harness.orchestrator.refresh_topic


def direct_exchange(harness: Harness, task: str, result: str, age_minutes: float = 0.0):
    from datetime import datetime, timedelta, timezone

    ex = harness.conversations.record("personal-assistant", task, "done", result)
    ex.at = (datetime.now(timezone.utc) - timedelta(minutes=age_minutes)).isoformat(timespec="seconds")
    return ex


async def test_recent_exchange_only_while_the_chat_is_recent(harness: Harness, monkeypatch):
    direct_exchange(harness, "old q", "old a", age_minutes=31)
    assert harness.recent_exchange("personal-assistant") == ""
    direct_exchange(harness, "new q", "new a", age_minutes=29)
    assert harness.recent_exchange("personal-assistant") == "User: new q\nZenBot: new a"
    monkeypatch.setenv("ZEN_ROUTE_CONTEXT_MINUTES", "5")
    direct_exchange(harness, "ten q", "ten a", age_minutes=10)
    assert harness.recent_exchange("personal-assistant") == ""


async def test_recent_exchange_is_dropped_after_a_routed_message(client, harness: Harness):
    direct_exchange(harness, "direct q", "direct a")
    assert harness.recent_exchange("personal-assistant") == "User: direct q\nZenBot: direct a"
    r = await client.post("/orchestrate", json={"text": "How do I become a beekeeper in Ohio?"})
    assert r.json()["outcome"] == "room"
    await harness.rooms.settle(r.json()["room_id"])
    assert harness.recent_exchange("personal-assistant") == ""


async def test_recent_exchange_ignores_one_before_a_saved_routed_exchange(harness: Harness):
    # after a restart the in-memory routed time is gone; the saved routed exchange still counts
    direct_exchange(harness, "direct q", "direct a")
    harness.conversations.record("personal-assistant", "beekeeping?", "routed", "(Sent to the room 'Bees'.)")
    harness._last_routed_at = None
    assert harness.recent_exchange("personal-assistant") == ""
    direct_exchange(harness, "after q", "after a")  # a direct exchange after the routed one counts again
    assert harness.recent_exchange("personal-assistant") == "User: after q\nZenBot: after a"


async def test_routed_message_is_recorded_for_zenbot(client, harness: Harness):
    r = await client.post("/orchestrate", json={"text": "How do I become a beekeeper in Ohio?"})
    assert r.json()["outcome"] == "room"
    await harness.rooms.settle(r.json()["room_id"])
    name = harness.rooms.get(r.json()["room_id"]).name
    ex = harness.conversations.current("personal-assistant").exchanges[-1]
    assert (ex.user, ex.outcome, ex.reply) == ("How do I become a beekeeper in Ohio?", "routed", f"(Sent to the room {name!r}.)")


async def test_orchestrate_refused_text_falls_back_to_task(client, harness: Harness):
    r = await client.post("/orchestrate", json={"text": "my wifi password: hunter2222"})
    assert r.status_code == 200 and r.json()["outcome"] == "task" and "refused" in r.json()["fallback"]
    assert harness.rooms.list() == []


async def test_orchestrate_room_error_falls_back_to_task(client, harness: Harness, monkeypatch):
    from src.rooms.room import RoomError

    async def boom(*a, **k):
        raise RoomError("a room carries text only; refused: credential-assignment")

    monkeypatch.setattr(harness.orchestrator, "route", boom)
    r = await client.post("/orchestrate", json={"text": "and the hive?"})
    assert r.status_code == 200 and r.json()["outcome"] == "task" and "refused" in r.json()["fallback"]
    errs = [e.data for e in harness.ledger.tail(kind="error") if e.data.get("where") == "orchestrate"]
    assert errs and "refused" in errs[-1]["error"]


async def test_delete_refused_while_a_turn_holds_the_floor(client, harness: Harness):
    room = harness.rooms.create("r", ["personal-assistant", "research-partner"], lead="personal-assistant")
    turn = harness.rooms.turns.request(room, "research-partner")
    r = await client.delete(f"/rooms/{room.id}")
    assert r.status_code == 409 and "busy" in r.json()["detail"] and room.open_turn is not None
    harness.rooms.turns.release(room, turn.nonce, reason="test")
    assert (await client.delete(f"/rooms/{room.id}")).status_code == 204


async def test_attachment_is_served_inline_in_a_sandbox(client, harness: Harness, tmp_path: Path):
    room = harness.rooms.create("r", ["personal-assistant", "research-partner"])
    f = tmp_path / "diagram.html"
    f.write_text("<script>alert(1)</script>", encoding="utf-8")
    room.add_post(author="research-partner", text="here", nonce=1).attachments = [Attachment("a1", "Diagram", str(f))]
    r = await client.get(f"/rooms/{room.id}/attachments/a1")
    assert r.status_code == 200
    assert r.headers["content-disposition"].startswith("inline")
    assert r.headers["content-security-policy"] == PREVIEW_CSP  # a bot-made page is network-closed until opened
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_a_failed_routed_record_still_returns_the_route(client, harness: Harness, monkeypatch):
    def broken(c):
        raise OSError("disk full")

    monkeypatch.setattr(harness.conversations.store, "save", broken)
    r = await client.post("/orchestrate", json={"text": "How do I become a beekeeper in Ohio?"})
    assert r.status_code == 200 and r.json()["outcome"] == "room"
    monkeypatch.undo()
    await harness.rooms.settle(r.json()["room_id"])
    errs = [e.data for e in harness.ledger.tail(kind="error") if e.data.get("where") == "orchestrate_record"]
    assert errs and errs[0]["error"] == "OSError: disk full"


def studio_harness(vault: Path, tmp_path: Path) -> Harness:
    h = build(vault, tmp_path, MockScorer(scores(**{"bot:designer": 0.9})))
    h.add_bot(Bot(name="Designer", role="Design pages", id="designer", studio=True))
    return h


async def test_orchestrate_hands_a_design_to_the_studio_bots_own_conversation(vault: Path, tmp_path: Path):
    h = studio_harness(vault, tmp_path)
    old = h.conversations.start_new("designer")
    h.conversations.record("designer", "an older design", "done", "made")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        r = await c.post("/orchestrate", json={"text": "Design a page for my honey shop"})
    out = r.json()
    assert (out["outcome"], out["bot_id"], out["room_id"]) == ("studio", "designer", None)
    assert h.rooms.list() == []
    new = h.conversations.current("designer")
    assert out["conversation_id"] == new.id != old.id and new.exchanges == []  # the GUI starts the task there
    ex = h.conversations.current("personal-assistant").exchanges[-1]
    assert (ex.user, ex.outcome, ex.reply) == ("Design a page for my honey shop", "routed", "(Sent to Designer.)")


async def test_orchestrate_reuses_the_studio_bots_empty_conversation(vault: Path, tmp_path: Path):
    h = studio_harness(vault, tmp_path)
    empty = h.conversations.start_new("designer")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        r = await c.post("/orchestrate", json={"text": "Design a page for my honey shop"})
    assert r.json()["conversation_id"] == empty.id


async def test_a_studio_bots_room_attachment_resolves_in_the_vault_and_is_a_numbered_copy(vault: Path, tmp_path: Path):
    h = studio_harness(vault, tmp_path)
    design = vault / "designs" / "honey" / "index.html"
    design.parent.mkdir(parents=True)
    design.write_text("<!doctype html><title>x</title>")
    h.rooms.turn_of["s1"] = ("r1", "p1")
    said = h.rooms._attach(tmp_path, "s1", "designs/honey/index.html", "", bot_id="designer")
    assert said.startswith("Attached 'index.html'")
    att = h.rooms._attachments["s1"][0]
    assert Path(att.path) == vault / "designs" / "honey" / ".versions" / "1.index.html"
    # another bot's relative path is still its working folder's
    assert "no file" in h.rooms._attach(tmp_path, "s1", "designs/honey/index.html", "", bot_id="research-partner")


async def test_designs_lists_each_studio_conversations_designs_newest_first(vault: Path, tmp_path: Path):
    h = studio_harness(vault, tmp_path)

    def attach(conv_id: str, slug: str, n: int, att_id: str, title: str) -> None:
        copy = vault / "designs" / slug / ".versions" / f"{n}.index.html"
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text("<!doctype html>")
        _, ex = h.conversations.begin("designer", f"design {slug}", conv_id=conv_id)
        ex.attachments = [{"id": att_id, "title": title, "path": str(copy)}]
        ex.outcome = "done"

    first = h.conversations.start_new("designer")
    attach(first.id, "honey", 1, "a1", "Honey shop")
    attach(first.id, "honey", 2, "a2", "Honey shop")
    first.updated_at = "2026-11-01T00:00:00+00:00"
    second = h.conversations.start_new("designer")
    attach(second.id, "tea", 1, "b1", "Tea room")
    second.updated_at = "2026-11-02T00:00:00+00:00"
    plain = tmp_path / "notes.txt"
    plain.write_text("x")
    h.conversations.record("research-partner", "notes", "done", "ok").attachments = [{"id": "c1", "title": "Notes", "path": str(plain)}]
    h.conversations.start_new("designer")  # no design yet: not listed
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        r = await c.get("/designs")
    assert r.status_code == 200
    assert r.json()["designs"] == [
        {"conversation_id": second.id, "bot_id": "designer", "design": "tea", "title": "Tea room", "name": "index.html",
         "entry": "index.html", "version": 1, "versions": 1, "pages": 1, "attachment_id": "b1", "updated_at": "2026-11-02T00:00:00+00:00"},
        {"conversation_id": first.id, "bot_id": "designer", "design": "honey", "title": "Honey shop", "name": "index.html",
         "entry": "index.html", "version": 2, "versions": 2, "pages": 1, "attachment_id": "a2", "updated_at": "2026-11-01T00:00:00+00:00"},
    ]
    assert str(vault) not in r.text


async def test_a_studio_conversation_gets_its_own_design_folder(vault: Path, tmp_path: Path):
    h = studio_harness(vault, tmp_path)
    old = vault / "designs" / "honey-shop" / "index.html"
    old.parent.mkdir(parents=True)
    old.write_text("an older design")
    designer = h.bots["designer"]
    s1 = h.start_task(designer, "Honey shop")
    await h.tasks[s1.id]
    conv = h.conversations.current("designer")
    assert conv.design_folder == "honey-shop-2" and (vault / "designs" / "honey-shop-2").is_dir()
    assert "Design folder for this conversation: designs/honey-shop-2/" in s1.design
    s2 = h.start_task(designer, "Make the hero bigger")  # the same conversation keeps its folder
    assert "designs/honey-shop-2/" in s2.design and h.conversations.current("designer").design_folder == "honey-shop-2"
    # its own folder attaches; another design's folder does not
    mine = vault / "designs" / "honey-shop-2" / "index.html"
    mine.write_text("<!doctype html>")
    assert h.attach(s2.id, "designs/honey-shop-2/index.html", "").startswith("Attached")
    said = h.attach(s2.id, "designs/honey-shop/index.html", "")
    assert said.startswith("Not attached") and "designs/honey-shop-2/index.html" in said
    await h.tasks[s2.id]
    h.conversations.start_new("designer")
    s3 = h.start_task(designer, "Honey shop")
    assert h.conversations.current("designer").design_folder == "honey-shop-3"
    await h.tasks[s3.id]
    assert old.read_text() == "an older design"


async def test_an_older_studio_conversation_keeps_the_folder_of_its_design(vault: Path, tmp_path: Path):
    h = studio_harness(vault, tmp_path)
    copy = vault / "designs" / "tea" / ".versions" / "1.index.html"
    copy.parent.mkdir(parents=True)
    copy.write_text("<!doctype html>")
    conv = h.conversations.start_new("designer")
    _, ex = h.conversations.begin("designer", "a tea room page", conv_id=conv.id)
    ex.attachments, ex.outcome = [{"id": "a1", "title": "Tea", "path": str(copy)}], "done"
    s = h.start_task(h.bots["designer"], "Warmer colours")
    assert conv.design_folder == "tea" and sorted(p.name for p in (vault / "designs").iterdir()) == ["tea"]
    await h.tasks[s.id]
