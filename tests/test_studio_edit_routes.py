"""The routes for a user's direct changes to a design: save, restore, the slots answer and the ZIP export.
Each new version is recorded in the conversation as an `edit` exchange."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest

from src.harness import design_sites, design_studio, studio_edits
from src.harness.api import Harness, create_app
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.memory.ledger import Ledger
from src.skills.catalog import Catalog

from .conftest import ScriptedProvider

PNG = (bytes.fromhex("89504e470d0a1a0a") + b"\0\0\0\rIHDR" + (800).to_bytes(4, "big") + (600).to_bytes(4, "big")
       + b"\x08\x06\0\0\0" + b"\0" * 8)
PNG2 = PNG[:-1] + b"\x01"
MANIFEST = json.dumps({"tweaks": [
    {"var": "--accent", "label": "Accent", "type": "color"},
    {"var": "--radius", "label": "Corner radius", "type": "range", "min": 0, "max": 24, "step": 1, "unit": "px"},
    {"var": "--gap", "label": "Gap", "type": "range", "min": 0, "max": 48, "step": 1, "unit": "px"}]})
PAGE = ('<!doctype html><html><head>\n'
        '<style data-zen-tweaks>\n:root {\n  --accent: #2f6feb;\n  --radius: 8px;\n  --gap: 16px;\n}\n</style>\n'
        f'<script type="application/json" data-zen-tweaks>{MANIFEST}</script>\n'
        '</head><body>\n'
        '<h1 data-zen-id="title">Hello</h1>\n'
        '<p data-zen-id="lede">First line<br>second line</p>\n'
        '<img data-zen-id="photo" src="images/a.png" alt="A photo">\n'
        '</body></html>\n')
POSTS = ("changes", "restore")


@pytest.fixture
def harness(vault: Path, tmp_path: Path, example_skill_dir: Path) -> Harness:
    cfg = HarnessConfig(vault_root=vault, skills_dir=example_skill_dir.parent, shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    h.add_bot(Bot(name="Research partner", role="Research things", id="bot1"))
    h.add_bot(Bot(name="Designer", role="Designs", id="des", studio=True))
    return h


@pytest.fixture
async def client(harness: Harness):
    transport = httpx.ASGITransport(app=create_app(harness))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        yield c


def _designed(h: Harness, owner: str = "des", page: str = PAGE, title: str = "index.html") -> str:
    """A conversation of `owner` whose Designer attached `designs/site/index.html` once (version 1), as `title`."""
    folder = h.config.vault_root.resolve() / "designs" / "site"
    (folder / "images").mkdir(parents=True, exist_ok=True)
    (folder / "images" / "a.png").write_bytes(PNG)
    live = folder / "index.html"
    live.write_bytes(page.encode("utf-8"))
    copy = design_studio.snapshot(h.config.vault_root, live)
    conv = h.conversations.start_new(owner)
    h.conversations.begin(owner, "make a site", session_id="s1", conv_id=conv.id)
    h.conversations.finish(conv.id, "s1", "done", "Here it is.",
                           attachments=[{"id": "a1", "title": title, "path": str(copy)}])
    return conv.id


def _live(h: Harness) -> Path:
    return h.config.vault_root.resolve() / "designs" / "site" / "index.html"


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


async def _designs(client) -> list[dict]:
    return (await client.get("/designs")).json()["designs"]


def _edits(h: Harness) -> list[dict]:
    return [e.data for e in h.ledger.iter() if e.kind == "design_edit"]


async def test_a_save_attaches_the_new_version_in_an_edit_exchange(client, harness: Harness):
    cid = _designed(harness)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {"index.html": {"texts": {"title": "Ship faster"}}}})
    assert r.status_code == 200
    assert r.json()["version"] == 2
    last = r.json()["conversation"]["exchanges"][-1]
    assert (last["outcome"], last["user"], last["reply"]) == ("edit", "", "You changed 1 text on index.html.")
    assert [(a["name"], a["version"], a["design"]) for a in last["attachments"]] == [("index.html", 2, "site")]
    assert harness.conversations.get(cid).exchanges[-1].session_id.startswith("edit-")
    assert ">Ship faster<" in _live(harness).read_text(encoding="utf-8")
    [d] = await _designs(client)
    assert (d["conversation_id"], d["version"], d["versions"]) == (cid, 2, 2)
    slots = (await client.get(f"/conversations/{cid}/design/slots")).json()
    assert slots["version"] == 2 and {"id": "title", "text": "Ship faster"} in slots["texts"]


async def test_a_save_that_changes_nothing_makes_no_version(client, harness: Harness):
    cid = _designed(harness)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {"index.html": {"texts": {"title": "Hello"}}}})
    assert r.status_code == 200 and r.json()["version"] is None
    assert len(r.json()["conversation"]["exchanges"]) == 1
    assert _edits(harness) == []


async def test_the_reply_counts_each_kind(client, harness: Harness):
    cid = _designed(harness)
    body = {"version": 1, "pages": {"index.html": {
                "texts": {"title": "Ship faster", "lede": "One\ntwo"},
                "images": {"photo": {"name": "team.png", "data": _b64(PNG2), "alt": "The team"}}}},
            "tweaks": {"--accent": "#c2410c", "--radius": 12, "--gap": 20}}
    r = await client.post(f"/conversations/{cid}/design/changes", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["conversation"]["exchanges"][-1]["reply"] == "You changed 2 texts and 1 picture on index.html and 3 tweaks (on index.html)."
    assert r.json()["version"] == 2
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 2})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 3
    last = r.json()["conversation"]["exchanges"][-1]
    assert (last["outcome"], last["user"], last["reply"]) == ("edit", "", "You restored Version 1 as Version 3.")
    assert [a["version"] for a in last["attachments"]] == [3]
    assert _edits(harness)[-1] == {"event": "restore", "from": 1, "to": 3}


async def test_one_kind_of_change_alone_is_named_alone(client, harness: Harness):
    cid = _designed(harness)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "tweaks": {"--gap": 4}})
    assert r.json()["conversation"]["exchanges"][-1]["reply"] == "You changed 1 tweak (on index.html)."  # its own block
    r = await client.post(f"/conversations/{cid}/design/changes",
                          json={"version": 2, "pages": {"index.html": {"images": {"photo": {"name": "b.png", "data": _b64(PNG2), "alt": None}}}}})
    assert r.json()["conversation"]["exchanges"][-1]["reply"] == "You changed 1 picture on index.html."


async def test_a_running_task_refuses_every_write(client, harness: Harness):
    cid = _designed(harness)
    harness.conversations.begin("des", "running", session_id="s-pending", conv_id=cid)
    before = _live(harness).read_bytes()
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {"index.html": {"texts": {"title": "X"}}}})
    assert r.status_code == 409 and r.json() == {"detail": "Wait for the task to finish."}
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 1})
    assert r.status_code == 409 and r.json() == {"detail": "Wait for the task to finish."}
    assert (await client.get(f"/conversations/{cid}/design/slots")).status_code == 409
    assert (await client.get(f"/conversations/{cid}/design/export.zip")).status_code == 409
    assert _live(harness).read_bytes() == before
    assert len(harness.conversations.get(cid).exchanges) == 2


async def test_only_a_studio_bots_own_conversation_with_a_design(client, harness: Harness):
    other = _designed(harness, owner="bot1")  # a design attached in a conversation of a bot that is not a studio bot
    empty = harness.conversations.start_new("des").id
    for cid in (other, empty, "nope"):
        for path in ("slots", "export.zip"):
            assert (await client.get(f"/conversations/{cid}/design/{path}")).status_code == 404
        r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {"index.html": {"texts": {"title": "X"}}}})
        assert r.status_code == 404
        r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 1})
        assert r.status_code == 404


async def test_a_drifted_file_is_caught_up_first(client, harness: Harness):
    cid = _designed(harness)
    live = _live(harness)
    live.write_text(PAGE.replace(">Hello<", ">Hi there<"), encoding="utf-8")  # the Designer was stopped before attaching
    r = await client.get(f"/conversations/{cid}/design/slots")
    assert r.status_code == 200
    assert r.json()["version"] == 2 and {"id": "title", "text": "Hi there"} in r.json()["texts"]
    last = harness.conversations.get(cid).exchanges[-1]
    assert (last.outcome, last.user, last.reply) == ("edit", "", "Changes the Designer had not shown are now Version 2.")
    assert _edits(harness) == [{"event": "version", "version": 2, "changed": 1, "added": 0, "removed": 0, "by": "catch_up"},
                              {"event": "catch_up", "version": 2, "site_version": 2}]
    # a save on the version the user saw before the catch-up is refused, and the caught-up version stays
    live.write_text(PAGE.replace(">Hello<", ">Again<"), encoding="utf-8")
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 2, "pages": {"index.html": {"texts": {"title": "X"}}}})
    assert r.status_code == 409 and r.json() == {"detail": "The design has changed. Reload and try again."}
    assert harness.conversations.get(cid).exchanges[-1].reply == "Changes the Designer had not shown are now Version 3."
    assert _edits(harness)[-1] == {"event": "refused", "action": "changes", "reason": 409, "site_version": 3}


async def test_a_version_the_user_makes_keeps_the_designs_title(client, harness: Harness):
    cid = _designed(harness, title="Landing page")
    _live(harness).write_text(PAGE.replace(">Hello<", ">Hi there<"), encoding="utf-8")
    assert (await client.get(f"/conversations/{cid}/design/slots")).json()["version"] == 2  # a catch-up
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 2, "pages": {"index.html": {"texts": {"title": "Ship"}}}})
    assert r.json()["version"] == 3
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 3})
    assert r.json()["version"] == 4
    titles = [(a["version"], a["title"]) for ex in r.json()["conversation"]["exchanges"] for a in ex["attachments"]]
    assert titles == [(1, "Landing page"), (2, "Landing page"), (3, "Landing page"), (4, "Landing page")]
    assert [d["title"] for d in await _designs(client)] == ["Landing page"]


async def test_a_file_that_cannot_be_caught_up_is_refused(client, harness: Harness, monkeypatch):
    cid = _designed(harness)
    _live(harness).write_text(PAGE.replace(">Hello<", ">Hi<"), encoding="utf-8")
    monkeypatch.setattr(design_studio, "snapshot", lambda *a, **k: None)
    r = await client.get(f"/conversations/{cid}/design/slots")
    assert r.status_code == 409 and r.json() == {"detail": "Ask the Designer to show the design again."}
    assert len(harness.conversations.get(cid).exchanges) == 1


@pytest.mark.parametrize("path", POSTS)
async def test_every_post_needs_a_json_body(client, harness: Harness, path: str):
    cid = _designed(harness)
    url = f"/conversations/{cid}/design/{path}"
    assert (await client.post(url)).status_code == 422
    assert (await client.post(url, data={"version": "1", "newest": "1"})).status_code == 422
    assert (await client.post(url, content=b'{"version": 1, "newest": 1}',
                              headers={"content-type": "text/plain"})).status_code == 422
    assert _live(harness).read_bytes() == PAGE.encode("utf-8")


async def test_bad_base64_or_a_huge_body_is_422(client, harness: Harness):
    cid = _designed(harness)
    url = f"/conversations/{cid}/design/changes"
    bad = {"version": 1, "pages": {"index.html": {"images": {"photo": {"name": "x.png", "data": "not base64!", "alt": None}}}}}
    r = await client.post(url, json=bad)
    assert r.status_code == 422 and r.json() == {"detail": "That picture could not be read."}
    huge = {"version": 1, "pages": {"index.html": {"images": {"photo": {"name": "x.png", "data": "A" * 2_000_004, "alt": None}}}}}
    r = await client.post(url, json=huge)
    assert r.status_code == 422 and r.json() == {"detail": "A picture can be at most 1,500,000 bytes."}
    many = {"version": 1, "pages": {"index.html": {"images": {f"p{i}": {"name": "x.png", "data": _b64(PNG), "alt": None}
                                                        for i in range(11)}}}}
    r = await client.post(url, json=many)
    assert r.status_code == 422 and r.json() == {"detail": "At most 10 pictures can be saved at once."}
    r = await client.post(url, json={"version": True, "pages": {}})
    assert r.status_code == 422
    r = await client.post(url, json={"version": 1, "tweaks": {"--gap": True}})
    assert r.status_code == 422
    assert _live(harness).read_bytes() == PAGE.encode("utf-8")
    assert sorted(p.name for p in (_live(harness).parent / "images").iterdir()) == ["a.png"]


async def test_a_refusal_answers_its_sentence(client, harness: Harness, monkeypatch):
    cid = _designed(harness)
    url = f"/conversations/{cid}/design/changes"
    r = await client.post(url, json={"version": 1, "pages": {"index.html": {"texts": {"nope": "X"}}}})
    assert r.status_code == 422 and r.json() == {"detail": studio_edits.NOT_TEXT}
    monkeypatch.setattr(studio_edits, "_too_large", lambda *a, **k: True)
    r = await client.post(url, json={"version": 1, "pages": {"index.html": {"texts": {"title": "X"}}}})
    assert r.status_code == 422 and r.json() == {"detail": "The design would be too large."}
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 1})
    assert r.status_code == 422 and r.json() == {"detail": studio_edits.NOT_EARLIER}
    assert [e["reason"] for e in _edits(harness)] == [422, 422, 422]
    assert [e["action"] for e in _edits(harness)] == ["changes", "changes", "restore"]


async def test_the_zip_holds_the_page_and_its_pictures_only(client, harness: Harness):
    cid = _designed(harness)
    folder = _live(harness).parent
    (folder / "images" / "sub").mkdir()
    (folder / "images" / "sub" / "x.png").write_bytes(PNG)
    (folder / "notes.txt").write_text("not part of the page", encoding="utf-8")
    r = await client.get(f"/conversations/{cid}/design/export.zip")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert r.headers["content-disposition"].startswith("attachment")
    assert r.headers["x-content-type-options"] == "nosniff"
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert set(z.namelist()) == {"index.html", "images/a.png"}
        assert z.read("index.html") == PAGE.encode("utf-8") and z.read("images/a.png") == PNG
    assert _edits(harness) == [{"event": "export", "format": "zip", "version": 1, "site_version": 1}]


async def test_a_design_over_the_export_cap_answers_409_with_its_sentence(client, harness: Harness, monkeypatch):
    cid = _designed(harness)
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", 10)
    r = await client.get(f"/conversations/{cid}/design/export.zip")
    assert (r.status_code, r.json()["detail"]) == (409, "This design is too large to export as a ZIP.")


async def test_the_zip_of_a_drifted_file_is_caught_up_first(client, harness: Harness):
    cid = _designed(harness)
    _live(harness).write_text(PAGE.replace(">Hello<", ">Hi<"), encoding="utf-8")
    r = await client.get(f"/conversations/{cid}/design/export.zip")
    assert r.status_code == 200
    assert harness.conversations.get(cid).exchanges[-1].reply == "Changes the Designer had not shown are now Version 2."
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert b">Hi<" in z.read("index.html")


async def test_the_ledger_carries_no_text(client, harness: Harness):
    cid = _designed(harness)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {"index.html": {"texts": {"title": "Zebra quokka words"}}}})
    assert r.status_code == 200
    assert _edits(harness) == [{"event": "version", "version": 2, "changed": 1, "added": 0, "removed": 0, "by": "you"},
                              {"event": "save", "version": 2, "site_version": 2, "pages": ["index.html"], "texts": 1,
                               "pictures": 0, "tweaks": 0, "ids": ["title"]}]
    assert "Zebra quokka" not in harness.ledger.file.read_text(encoding="utf-8")


async def test_no_answer_holds_a_disk_path(client, harness: Harness, tmp_path: Path):
    cid = _designed(harness)
    base = f"/conversations/{cid}/design"
    _live(harness).write_text(PAGE.replace(">Hello<", ">Hi<"), encoding="utf-8")
    answers = [await client.get(f"{base}/slots"),
               await client.post(f"{base}/changes", json={"version": 2, "pages": {"index.html": {
                   "texts": {"title": "Ship"}, "images": {"photo": {"name": "t.png", "data": _b64(PNG2), "alt": "x"}}}}}),
               await client.post(f"{base}/restore", json={"version": 1, "newest": 3}),
               await client.post(f"{base}/restore", json={"version": 9, "newest": 4}),
               await client.post(f"{base}/changes", json={"version": 1, "pages": {"index.html": {"texts": {"title": "X"}}}})]
    assert [a.status_code for a in answers] == [200, 200, 200, 422, 409]
    for spelled in {str(tmp_path), tmp_path.as_posix(), json.dumps(str(tmp_path))[1:-1], str(tmp_path.resolve()),
                    tmp_path.resolve().as_posix(), json.dumps(str(tmp_path.resolve()))[1:-1]}:
        for a in answers:
            assert spelled not in a.text


# ---- a site of several pages ---------------------------------------------------------------------------

SITE_CSS = ":root {\n  --accent: #2f6feb;\n  --radius: 8px;\n}\nbody { color: #111; }\n"
SITE_TWEAKS = json.dumps({"tweaks": [
    {"var": "--accent", "label": "Accent", "type": "color"},
    {"var": "--radius", "label": "Corner radius", "type": "range", "min": 0, "max": 24, "step": 1, "unit": "px"}]})
LINK = '<link rel="stylesheet" href="styles.css">'
INDEX = (f'<!doctype html><html><head>{LINK}</head><body>\n<h1 data-zen-id="title">Welcome</h1>\n'
         '<img data-zen-id="hero" src="images/a.png" alt="Hero">\n</body></html>\n')
BIO = (f'<!doctype html><html><head>{LINK}</head><body>\n<h1 data-zen-id="bio-title">Biography</h1>\n'
       '<p data-zen-id="bio-lead">Born somewhere</p>\n</body></html>\n')
ABOUT = f'<!doctype html><html><head>{LINK}</head><body>\n<h1 data-zen-id="about-title">About</h1>\n</body></html>\n'
INLINE_MANIFEST = json.dumps({"tweaks": [{"var": "--accent", "label": "Accent", "type": "color"}]})


def _inline(title: str, sid: str) -> str:
    """An old page with its own inline tweak block declaring --accent."""
    return ('<!doctype html><html><head>\n<style data-zen-tweaks>\n:root {\n  --accent: #2f6feb;\n}\n</style>\n'
            f'<script type="application/json" data-zen-tweaks>{INLINE_MANIFEST}</script>\n'
            f'</head><body>\n<h1 data-zen-id="{sid}">{title}</h1>\n</body></html>\n')


def _site_conv(h: Harness, pages: dict[str, str], styles: str | None = None,
               tweaks: str | None = None) -> tuple[str, Path]:
    """A conversation whose Designer made site `site` (Version 1) of `pages`, with one site attachment."""
    root = h.config.vault_root.resolve()
    folder = root / "designs" / "site"
    (folder / "images").mkdir(parents=True, exist_ok=True)
    (folder / "images" / "a.png").write_bytes(PNG)
    for name, text in pages.items():
        (folder / name).write_text(text, encoding="utf-8")
    if styles is not None:
        (folder / "styles.css").write_text(styles, encoding="utf-8")
    if tweaks is not None:
        (folder / "tweaks.json").write_text(tweaks, encoding="utf-8")
    v = design_sites.snapshot_site(root, "site", None, "designer")
    conv = h.conversations.start_new("des")
    h.conversations.begin("des", "make a site", session_id="s1", conv_id=conv.id)
    h.conversations.finish(conv.id, "s1", "done", "Here it is.", attachments=[
        {"id": "a1", "title": "My site", "path": str(folder / ".versions" / v.pages[v.entry]), "version": v.version,
         "design": "site", "page": v.entry, "site": True}])
    return conv.id, folder


def _record_of(folder: Path, n: int) -> dict:
    return json.loads((folder / ".versions" / f"site-{n}.json").read_text(encoding="utf-8"))


def _tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def _three(h: Harness) -> tuple[str, Path]:
    return _site_conv(h, {"index.html": INDEX, "biography.html": BIO, "about.html": ABOUT}, SITE_CSS, SITE_TWEAKS)


async def test_the_slots_are_those_of_the_page_asked_for(client, harness: Harness):
    cid, _ = _three(harness)
    s = (await client.get(f"/conversations/{cid}/design/slots?page=about.html")).json()
    assert s["version"] == 1 and s["page"] == "about.html" and [t["id"] for t in s["texts"]] == ["about-title"]
    assert s["images"] == [] and [k["var"] for k in s["tweaks"]] == ["--accent", "--radius"]
    s = (await client.get(f"/conversations/{cid}/design/slots")).json()
    assert s["page"] == "index.html" and [t["id"] for t in s["texts"]] == ["title"]
    assert s["images"] == [{"id": "hero", "name": "a.png", "alt": "Hero"}]


async def test_slots_of_a_page_not_in_the_newest_version_are_422(client, harness: Harness):
    cid, _ = _three(harness)
    r = await client.get(f"/conversations/{cid}/design/slots?page=gone.html")
    assert r.status_code == 422 and r.json()["detail"] == "This page is not in Version 1."
    r = await client.get(f"/conversations/{cid}/design/slots", params={"page": "../index.html"})
    assert r.status_code == 422 and r.json()["detail"] == "This page is not in Version 1."


async def test_a_text_on_one_page_makes_the_next_site_version(client, harness: Harness):
    cid, folder = _three(harness)
    r = await client.post(f"/conversations/{cid}/design/changes",
                          json={"version": 1, "pages": {"biography.html": {"texts": {"bio-title": "Hi"}}}})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2
    conv = harness.conversations.get(cid)
    assert conv.exchanges[-1].reply == "You changed 1 text on biography.html."
    att = conv.exchanges[-1].attachments[0]
    assert (att["page"], att["version"], att["design"], att["site"], att["title"]) == ("biography.html", 2, "site",
                                                                                       True, "My site")
    assert Path(att["path"]) == folder / ".versions" / _record_of(folder, 2)["pages"]["biography.html"]
    assert _record_of(folder, 2)["changed"] == ["biography.html"] and _record_of(folder, 2)["by"] == "you"
    assert ">Hi<" in (folder / "biography.html").read_text(encoding="utf-8")
    assert (folder / "index.html").read_text(encoding="utf-8") == INDEX
    s = (await client.get(f"/conversations/{cid}/design/slots?page=biography.html")).json()
    assert s["version"] == 2 and {"id": "bio-title", "text": "Hi"} in s["texts"]


async def test_changes_on_two_pages_are_one_site_version(client, harness: Harness):
    cid, folder = _three(harness)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {
        "biography.html": {"texts": {"bio-title": "Hi", "bio-lead": "There"}},
        "index.html": {"images": {"hero": {"name": "a.png", "data": _b64(PNG2), "alt": None}}}}})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2 and sorted(_record_of(folder, 2)["changed"]) == ["biography.html", "index.html"]
    conv = harness.conversations.get(cid)
    assert conv.exchanges[-1].reply == "You changed 2 texts on biography.html and 1 picture on index.html."
    assert conv.exchanges[-1].attachments[0]["page"] == "biography.html"  # the first page of the request
    assert not (folder / ".versions/site-3.json").exists()
    assert len(conv.exchanges) == 2


async def test_a_refusal_on_the_second_page_writes_nothing(client, harness: Harness):
    cid, folder = _three(harness)
    before = _tree(folder)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {
        "biography.html": {"texts": {"bio-title": "Hi"}}, "index.html": {"texts": {"no-such-slot": "x"}}}})
    assert r.status_code == 422 and r.json()["detail"] == studio_edits.NOT_TEXT and _tree(folder) == before
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {
        "biography.html": {"texts": {"bio-title": "Hi"}},
        "index.html": {"images": {"hero": {"name": "x.png", "data": _b64(b"not a picture"), "alt": None}}}}})
    assert r.status_code == 422 and r.json()["detail"] == studio_edits.NOT_PICTURE and _tree(folder) == before
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": {
        "biography.html": {"texts": {"bio-title": "Hi"}}, "gone.html": {"texts": {"t": "x"}}}})
    assert r.status_code == 422 and r.json()["detail"] == "This page is not in Version 1." and _tree(folder) == before
    assert len(harness.conversations.get(cid).exchanges) == 1


async def test_the_limits_count_across_pages(client, harness: Harness):
    cid, folder = _three(harness)
    before = _tree(folder)
    pages = {p: {"texts": {f"t{i}": "x" for i in range(26)}} for p in ("biography.html", "index.html")}
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": pages})
    assert r.status_code == 422 and r.json()["detail"] == "At most 50 texts can be saved at once."  # 52 texts
    pics = {p: {"images": {f"p{i}": {"name": "x.png", "data": _b64(PNG), "alt": None} for i in range(6)}}
            for p in ("biography.html", "index.html")}
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "pages": pics})
    assert r.status_code == 422 and r.json()["detail"] == "At most 10 pictures can be saved at once."  # 12 pictures
    assert _tree(folder) == before


async def test_an_old_body_with_texts_at_the_top_is_422(client, harness: Harness):
    cid, folder = _three(harness)
    before = _tree(folder)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "texts": {"title": "X"}})
    assert r.status_code == 422 and _tree(folder) == before


async def test_a_tweak_writes_styles_css_and_changes_every_page(client, harness: Harness):
    cid, folder = _three(harness)
    pages = {n: (folder / n).read_bytes() for n in ("index.html", "biography.html", "about.html")}
    r = await client.post(f"/conversations/{cid}/design/changes",
                          json={"version": 1, "tweaks": {"--accent": "#c2410c", "--radius": 12}})
    assert r.status_code == 200, r.text
    css = (folder / "styles.css").read_text(encoding="utf-8")
    assert "--accent: #c2410c;" in css and "--radius: 12px;" in css
    assert css == SITE_CSS.replace("#2f6feb", "#c2410c").replace("8px", "12px")
    assert {n: (folder / n).read_bytes() for n in pages} == pages  # the pages link the sheet: none is rewritten
    conv = harness.conversations.get(cid)
    assert conv.exchanges[-1].reply == "You changed 2 tweaks (every page)."
    assert conv.exchanges[-1].attachments[0]["page"] == "index.html"  # no page in the request: the entry
    assert _record_of(folder, 2)["changed"] == ["styles.css"]
    s = (await client.get(f"/conversations/{cid}/design/slots?page=about.html")).json()
    assert [(k["var"], k["value"]) for k in s["tweaks"]] == [("--accent", "#c2410c"), ("--radius", 12)]


async def test_an_old_multi_page_site_writes_a_tweak_into_every_page_that_declares_it(client, harness: Harness):
    work_page = '<!doctype html><html><body><h1 data-zen-id="work">Work</h1></body></html>\n'
    cid, folder = _site_conv(harness, {"index.html": _inline("Home", "home"), "about.html": _inline("About", "about"),
                                       "work.html": work_page})
    work_before = (folder / "work.html").read_bytes()
    s = (await client.get(f"/conversations/{cid}/design/slots")).json()
    assert [k["var"] for k in s["tweaks"]] == ["--accent"]
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "tweaks": {"--accent": "#c2410c"}})
    assert r.status_code == 200, r.text
    index = (folder / "index.html").read_text(encoding="utf-8")
    about = (folder / "about.html").read_text(encoding="utf-8")
    assert "--accent: #c2410c;" in index and "--accent: #c2410c;" in about and "#2f6feb" not in index + about
    assert (folder / "work.html").read_bytes() == work_before
    assert sorted(_record_of(folder, 2)["changed"]) == ["about.html", "index.html"]
    assert harness.conversations.get(cid).exchanges[-1].reply == "You changed 1 tweak (on about.html and index.html)."


async def test_a_failed_write_puts_every_page_back(client, harness: Harness, monkeypatch):
    cid, folder = _site_conv(harness, {"index.html": _inline("Home", "home"), "about.html": _inline("About", "about")})
    index_before, about_before = (folder / "index.html").read_bytes(), (folder / "about.html").read_bytes()
    calls = []

    def failing(live, data):
        calls.append(live)
        if len(calls) == 2:
            raise OSError("disk full")
        live.write_bytes(data)

    monkeypatch.setattr(studio_edits, "_replace", failing)
    r = await client.post(f"/conversations/{cid}/design/changes", json={"version": 1, "tweaks": {"--accent": "#c2410c"}})
    assert r.status_code == 409 and r.json()["detail"] == studio_edits.NOT_SAVED
    assert len(calls) == 3  # two writes, the second failing, then the first put back
    assert (folder / "index.html").read_bytes() == index_before
    assert (folder / "about.html").read_bytes() == about_before and not (folder / ".versions/site-2.json").exists()
    assert len(harness.conversations.get(cid).exchanges) == 1


async def test_a_page_added_behind_the_pane_is_caught_up_as_a_version(client, harness: Harness):
    cid, folder = _three(harness)
    (folder / "visit.html").write_text("<p>x</p>", encoding="utf-8")
    r = await client.get(f"/conversations/{cid}/design/slots")
    assert r.status_code == 200 and r.json()["version"] == 2
    conv = harness.conversations.get(cid)
    assert conv.exchanges[-1].reply == "Changes the Designer had not shown are now Version 2."
    assert "visit.html" in _record_of(folder, 2)["added"] and _record_of(folder, 2)["by"] == "catch_up"
    assert conv.exchanges[-1].attachments[0]["version"] == 2 and conv.exchanges[-1].attachments[0]["site"] is True
    assert [e for e in _edits(harness) if e["event"] == "catch_up"] == [{"event": "catch_up", "version": 2,
                                                                       "site_version": 2}]
    # a save on Version 1 after the catch-up is refused: the pane must read Version 2 first
    r = await client.post(f"/conversations/{cid}/design/changes",
                          json={"version": 1, "pages": {"index.html": {"texts": {"title": "X"}}}})
    assert r.status_code == 409 and r.json()["detail"] == studio_edits.CHANGED


async def test_an_old_upper_case_page_answers_show_again_not_500(client, harness: Harness):
    folder = harness.config.vault_root.resolve() / "designs" / "site"
    folder.mkdir(parents=True)
    live = folder / "Landing.HTML"
    live.write_text('<h1 data-zen-id="t">Old</h1>', encoding="utf-8")
    copy = design_studio.snapshot(harness.config.vault_root, live)
    conv = harness.conversations.start_new("des")
    harness.conversations.begin("des", "make it", session_id="s1", conv_id=conv.id)
    harness.conversations.finish(conv.id, "s1", "done", "Here.",
                                 attachments=[{"id": "a1", "title": "Landing", "path": str(copy)}])
    before = _tree(folder)
    r = await client.get(f"/conversations/{conv.id}/design/slots")
    assert r.status_code == 409 and r.json()["detail"] == "Ask the Designer to show the design again."
    r = await client.post(f"/conversations/{conv.id}/design/changes",
                          json={"version": 1, "pages": {"Landing.HTML": {"texts": {"t": "New"}}}})
    assert r.status_code == 409 and r.json()["detail"] == "Ask the Designer to show the design again."
    assert _tree(folder) == before and len(harness.conversations.get(conv.id).exchanges) == 1


async def test_the_save_ledger_entry_names_the_page_and_site_version(client, harness: Harness):
    cid, _ = _three(harness)
    r = await client.post(f"/conversations/{cid}/design/changes",
                          json={"version": 1, "pages": {"biography.html": {"texts": {"bio-title": "Quokka words"}}}})
    assert r.status_code == 200
    [save_entry] = [e for e in _edits(harness) if e["event"] == "save"]
    assert {"pages": ["biography.html"], "site_version": 2, "texts": 1, "pictures": 0, "tweaks": 0,
            "ids": ["bio-title"]}.items() <= save_entry.items()
    assert [e for e in _edits(harness) if e["event"] == "version"] == [
        {"event": "version", "version": 2, "changed": 1, "added": 0, "removed": 0, "by": "you"}]
    assert "Quokka" not in harness.ledger.file.read_text(encoding="utf-8")


# ---- restore and ZIP of the whole site -----------------------------------------------------------------

async def _two_versions(client, h: Harness) -> tuple[str, Path]:
    """Version 1: index.html and styles.css "p{}"; Version 2 (a catch-up): index.html changed, biography.html
    added, styles.css "a{}"."""
    cid, folder = _site_conv(h, {"index.html": INDEX}, "p{}")
    (folder / "index.html").write_text(INDEX.replace("Welcome", "Changed"), encoding="utf-8")
    (folder / "biography.html").write_text(BIO, encoding="utf-8")
    (folder / "styles.css").write_text("a{}", encoding="utf-8")
    assert (await client.get(f"/conversations/{cid}/design/slots")).json()["version"] == 2
    return cid, folder


async def test_restore_brings_back_every_page_and_removes_the_newer_ones(client, harness: Harness):
    cid, folder = await _two_versions(client, harness)
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 2})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 3 and not (folder / "biography.html").exists()
    assert (folder / "index.html").read_text(encoding="utf-8") == INDEX
    assert (folder / ".versions" / "1.biography.html").exists()  # history keeps the copy
    conv = harness.conversations.get(cid)
    assert conv.exchanges[-1].reply == "You restored Version 1 as Version 3."
    att = conv.exchanges[-1].attachments[0]
    assert (att["version"], att["page"], att["site"], att["title"]) == (3, "index.html", True, "My site")
    rec = _record_of(folder, 3)
    assert (rec["by"], rec["restored"], rec["removed"]) == ("restore", 1, ["biography.html"])
    assert _edits(harness)[-1] == {"event": "restore", "from": 1, "to": 3}
    view = r.json()["conversation"]["exchanges"][-1]
    assert view["reply"] == "You restored Version 1 as Version 3."


async def test_restore_puts_back_the_style_sheet(client, harness: Harness):
    cid, folder = await _two_versions(client, harness)
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 2})
    assert r.status_code == 200, r.text
    assert (folder / "styles.css").read_text(encoding="utf-8") == "p{}"
    vdir = folder / ".versions"
    assert (vdir / _record_of(folder, 3)["styles"]).read_bytes() == (vdir / _record_of(folder, 1)["styles"]).read_bytes()
    assert "styles.css" in _record_of(folder, 3)["changed"]


async def test_a_newer_page_that_is_a_hard_link_refuses_the_restore_and_changes_nothing(client, harness: Harness,
                                                                                       tmp_path: Path):
    cid, folder = await _two_versions(client, harness)
    try:
        (tmp_path / "elsewhere.html").hardlink_to(folder / "biography.html")
    except OSError:
        pytest.skip("hard links cannot be made here")
    before = _tree(folder)
    exchanges = len(harness.conversations.get(cid).exchanges)
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 2})
    assert r.status_code == 409 and r.json()["detail"] == "This version cannot be restored."
    assert _tree(folder) == before and (tmp_path / "elsewhere.html").exists()
    assert len(harness.conversations.get(cid).exchanges) == exchanges
    assert _edits(harness)[-1] == {"event": "refused", "action": "restore", "reason": 409, "site_version": 2}


async def test_a_newer_page_that_is_a_link_refuses_the_restore_and_changes_nothing(client, harness: Harness,
                                                                                  tmp_path: Path):
    cid, folder = await _two_versions(client, harness)
    outside = tmp_path / "outside.html"
    outside.write_text(BIO, encoding="utf-8")
    (folder / "biography.html").unlink()
    try:
        (folder / "biography.html").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks cannot be created here")
    before = _tree(folder)
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 2})
    assert r.status_code == 409 and r.json()["detail"] == "This version cannot be restored."
    assert _tree(folder) == before and (folder / "biography.html").is_symlink() and outside.read_text() == BIO


async def test_a_failed_write_part_way_puts_every_page_back(client, harness: Harness, monkeypatch):
    cid, folder = await _two_versions(client, harness)
    before = _tree(folder)
    calls = []
    real = studio_edits._replace

    def failing(live, data):
        calls.append(live)
        if len(calls) == 2:
            raise OSError("disk full")
        real(live, data)

    monkeypatch.setattr(studio_edits, "_replace", failing)
    r = await client.post(f"/conversations/{cid}/design/restore", json={"version": 1, "newest": 2})
    assert r.status_code == 409 and r.json()["detail"] == studio_edits.NOT_SAVED
    assert _tree(folder) == before
    assert len(harness.conversations.get(cid).exchanges) == 2


async def test_the_zip_holds_every_page_the_style_sheet_the_manifest_and_the_pictures(client, harness: Harness):
    cid, folder = _site_conv(harness, {"index.html": INDEX, "about.html": ABOUT}, SITE_CSS, SITE_TWEAKS)
    (folder / "notes.txt").write_text("not part of the site", encoding="utf-8")
    r = await client.get(f"/conversations/{cid}/design/export.zip")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert sorted(z.namelist()) == ["about.html", "images/a.png", "index.html", "styles.css", "tweaks.json"]
        assert '<link rel="stylesheet" href="styles.css">' in z.read("about.html").decode()
        for name in ("index.html", "about.html", "styles.css", "tweaks.json", "images/a.png"):
            assert z.read(name) == (folder / name).read_bytes()
    assert _edits(harness) == [{"event": "export", "format": "zip", "version": 1, "site_version": 1}]


async def test_the_zip_after_a_catch_up_names_the_new_site_version(client, harness: Harness):
    cid, folder = _site_conv(harness, {"index.html": INDEX}, SITE_CSS, SITE_TWEAKS)
    (folder / "visit.html").write_text(ABOUT, encoding="utf-8")
    r = await client.get(f"/conversations/{cid}/design/export.zip")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert "visit.html" in z.namelist()
    assert _edits(harness)[-1] == {"event": "export", "format": "zip", "version": 2, "site_version": 2}
