"""The signed page route of a site version, and a site attachment served through the attachment route."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from src.harness import design_sites
from src.harness.api import PREVIEW_CSP, Harness, create_app
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.memory.ledger import Ledger
from src.skills.catalog import Catalog

from .conftest import ScriptedProvider

CSS = "body { color: #111; }\n"


def _page(title: str) -> str:
    return ('<!doctype html><html><head><link rel="stylesheet" href="styles.css"></head>'
            f'<body><h1>{title}</h1></body></html>')


@pytest.fixture
def harness(vault: Path, tmp_path: Path, example_skill_dir: Path) -> Harness:
    cfg = HarnessConfig(vault_root=vault, skills_dir=example_skill_dir.parent, shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    h.add_bot(Bot(name="Designer", role="Designs", id="des", studio=True))
    return h


@pytest.fixture
async def client(harness: Harness):
    transport = httpx.ASGITransport(app=create_app(harness))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        yield c


def _make(h: Harness, slug: str, pages: dict[str, str], css: str = CSS) -> int:
    f = h.config.vault_root.resolve() / "designs" / slug
    f.mkdir(parents=True, exist_ok=True)
    for name, text in pages.items():
        (f / name).write_text(text, encoding="utf-8")
    (f / "styles.css").write_text(css, encoding="utf-8")
    v = design_sites.snapshot_site(h.config.vault_root.resolve(), slug, None, "designer")
    return v.version


def _conv(h: Harness, attachments: list[dict]) -> str:
    conv = h.conversations.start_new("des")
    h.conversations.begin("des", "make a site", session_id="s1", conv_id=conv.id)
    h.conversations.finish(conv.id, "s1", "done", "Here.", attachments=attachments)
    return conv.id


def _att(i: str, slug: str, n: int, page: str) -> dict:
    return {"id": i, "title": page, "site": True, "version": n, "design": slug, "page": page}


@pytest.fixture
def site(harness: Harness):
    """A conversation with one design `site` of versions 1 (index, about) and 2 (index changed)."""
    root = harness.config.vault_root.resolve()
    assert _make(harness, "site", {"index.html": _page("A1"), "about.html": _page("About")}) == 1
    assert _make(harness, "site", {"index.html": _page("A2"), "about.html": _page("About")}, css=CSS + "p{}\n") == 2
    cid = _conv(harness, [_att("a1", "site", 1, "index.html"), _att("a2", "site", 2, "index.html")])
    return cid, root


async def test_a_page_of_a_version_is_served_closed_with_its_style_sheet(client, site):
    cid, _ = site
    r = await client.get(f"/conversations/{cid}/design/site/v/1/about.html")
    assert r.status_code == 200 and r.headers["content-security-policy"] == PREVIEW_CSP
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-type"].startswith("text/html") and r.headers["content-disposition"] == "inline"
    assert "<style data-zen-site>" in r.text and CSS.strip() in r.text and "data-zen-bridge" not in r.text
    assert "data-zen-bridge" in (await client.get(f"/conversations/{cid}/design/site/v/1/about.html?studio=1")).text


async def test_a_page_not_in_the_version_is_404_with_its_sentence(client, site):
    cid, _ = site
    r = await client.get(f"/conversations/{cid}/design/site/v/1/biography.html")
    assert r.status_code == 404 and r.json()["detail"] == "This page is not in Version 1."


async def test_an_unknown_version_or_design_is_404(client, site):
    cid, _ = site
    assert (await client.get(f"/conversations/{cid}/design/site/v/9/index.html")).status_code == 404
    assert (await client.get(f"/conversations/{cid}/design/site/v/x/index.html")).status_code == 404
    assert (await client.get(f"/conversations/{cid}/design/other/v/1/index.html")).status_code == 404
    assert (await client.get("/conversations/nope/design/site/v/1/index.html")).status_code == 404


async def test_the_old_route_shape_with_the_design_in_the_query_is_gone(client, site):
    cid, _ = site
    assert (await client.get(f"/conversations/{cid}/design/v/1/index.html")).status_code == 404
    assert (await client.get(f"/conversations/{cid}/design/v/1/index.html?design=site")).status_code == 404


def _two_designs(harness: Harness) -> str:
    _make(harness, "a", {"index.html": _page("A1")})
    _make(harness, "a", {"index.html": _page("A2")})
    _make(harness, "b", {"index.html": _page("B1")})
    return _conv(harness, [_att("x1", "a", 1, "index.html"), _att("x2", "a", 2, "index.html"),
                           _att("y1", "b", 1, "index.html")])


async def test_the_path_names_one_of_two_old_designs(client, harness):
    cid = _two_designs(harness)
    assert "A2" in (await client.get(f"/conversations/{cid}/design/a/v/2/index.html")).text
    assert (await client.get(f"/conversations/{cid}/design/b/v/2/index.html")).status_code == 404
    assert "B1" in (await client.get(f"/conversations/{cid}/design/b/v/1/index.html")).text
    assert "A1" in (await client.get(f"/conversations/{cid}/design/a/v/1/index.html?design=b")).text  # no query picks


async def test_a_signed_url_for_one_design_does_not_open_another(client, harness):
    import time
    cid = _two_designs(harness)
    path = f"/conversations/{cid}/design/a/v/1/index.html"
    q = harness.auth.sign(path, {}, time.time())
    r = await client.get(path, params=q, extensions={"zen_bare": True})
    assert r.status_code == 200 and "A1" in r.text
    other = f"/conversations/{cid}/design/b/v/1/index.html"
    r = await client.get(other, params=q, extensions={"zen_bare": True})
    assert r.status_code == 401


async def test_the_page_route_serves_while_a_task_runs_and_writes_nothing(client, harness, site):
    cid, root = site
    harness.conversations.begin("des", "more", session_id="s2", conv_id=cid)  # a pending exchange
    versions = root / "designs" / "site" / ".versions"
    before = sorted(p.name for p in versions.iterdir())
    assert (await client.get(f"/conversations/{cid}/design/site/v/1/index.html")).status_code == 200
    assert sorted(p.name for p in versions.iterdir()) == before


async def test_the_page_route_needs_a_credential(client, site):
    cid, _ = site
    r = await client.get(f"/conversations/{cid}/design/site/v/1/index.html", extensions={"zen_bare": True})
    assert r.status_code == 401


async def test_a_styles_copy_with_a_closing_style_tag_is_refused_without_a_path(client, site):
    cid, root = site
    (root / "designs" / "site" / ".versions" / "1.styles.css").write_text("a{}</STYLE><script>x()</script>", encoding="utf-8")
    r = await client.get(f"/conversations/{cid}/design/site/v/1/index.html")
    assert r.status_code in (404, 409) and "script" not in r.text and str(root) not in r.text


async def test_a_site_attachment_serves_its_page_with_the_style_sheet(client, site):
    cid, _ = site
    r = await client.get(f"/conversations/{cid}/attachments/a1")
    assert r.status_code == 200 and r.headers["content-security-policy"] == PREVIEW_CSP
    assert "<style data-zen-site>" in r.text and "A1" in r.text and "data-zen-bridge" not in r.text
    assert "data-zen-bridge" in (await client.get(f"/conversations/{cid}/attachments/a2?studio=1")).text


async def test_a_site_attachment_opened_with_a_token_gets_the_open_policy_once(client, site):
    from src.harness.api import OPEN_POLICY
    cid, _ = site
    token = (await client.post(f"/conversations/{cid}/attachments/a1/open")).json()["token"]
    r = await client.get(f"/conversations/{cid}/attachments/a1?open={token}")
    assert r.status_code == 200 and r.headers["content-security-policy"] == OPEN_POLICY and "A1" in r.text
    r2 = await client.get(f"/conversations/{cid}/attachments/a1?open={token}")
    assert r2.headers["content-security-policy"] == PREVIEW_CSP


async def test_a_huge_version_number_is_404_not_500(client, site):
    cid, _ = site
    assert (await client.get(f"/conversations/{cid}/design/site/v/{'9' * 5000}/index.html")).status_code == 404


# ---- a task's one site version, and the conversation view ----------------------------------------------

from .conftest import completion  # noqa: E402


def _edits(h: Harness) -> list[dict]:
    return [e.data for e in h.ledger.iter() if e.kind == "design_edit"]


async def _task(client, harness: Harness, cid: str, attach: list[str]) -> None:
    calls = [(f"c{i}", "attach_file", {"path": f"designs/site/{p}", "title": "Karina Mott"}) for i, p in enumerate(attach)]
    harness.provider.script = [completion(calls=calls), completion("Done.")]
    sid = (await client.post("/bots/des/tasks", json={"task": "more", "conversation_id": cid})).json()["session_id"]
    for _ in range(200):
        if (await client.get(f"/sessions/{sid}")).json()["state"] == "done":
            break
        await asyncio.sleep(0.02)
    await harness.tasks[sid]


def _folder_conv(harness: Harness) -> tuple[str, Path]:
    conv = harness.conversations.start_new("des")
    harness.conversations.set_design_folder(conv.id, "site")
    folder = harness.config.vault_root.resolve() / "designs" / "site"
    folder.mkdir(parents=True)
    (folder / "styles.css").write_text(CSS, encoding="utf-8")
    return conv.id, folder


async def test_a_designer_task_that_attaches_two_pages_makes_one_version(client, harness):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    (folder / "about.html").write_text(_page("About"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html", "about.html"])
    (att,) = harness.conversations.get(cid).exchanges[-1].attachments
    assert (att["site"], att["version"], att["design"], att["page"]) == (True, 1, "site", "about.html")
    assert att["title"] == "Karina Mott" and Path(att["path"]).name == "1.about.html"
    assert [e for e in _edits(harness) if e["event"] == "version"] == [
        {"event": "version", "version": 1, "changed": 0, "added": 2, "removed": 0, "by": "designer"}]


async def test_a_page_changed_but_not_attached_is_in_the_version(client, harness):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    (folder / "about.html").write_text(_page("About"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html", "about.html"])
    (folder / "index.html").write_text(_page("Home 2"), encoding="utf-8")
    (folder / "about.html").write_text(_page("About 2"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html"])
    conv = harness.conversations.get(cid)
    v = design_sites.history(harness.config.vault_root.resolve(), "site", conv)[-1]
    assert v.version == 2 and sorted(v.changed) == ["about.html", "index.html"]
    assert len(conv.exchanges[-1].attachments) == 1 and conv.exchanges[-1].attachments[0]["page"] == "index.html"


async def test_attaching_without_a_change_makes_no_version_and_names_the_newest(client, harness):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html"])
    await _task(client, harness, cid, ["index.html"])
    ex = harness.conversations.get(cid).exchanges[-1]
    assert ex.attachments[0]["version"] == 1 and ex.attachments[0]["site"] is True
    assert not (folder / ".versions" / "site-2.json").exists()
    assert len([e for e in _edits(harness) if e["event"] == "version"]) == 1


async def test_a_room_attach_takes_a_version_at_once(harness):
    folder = harness.config.vault_root.resolve() / "designs" / "site"
    folder.mkdir(parents=True)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    target = harness.attach_target("des", "designs/site/index.html")  # site_now defaults to True
    assert isinstance(target, Path) and target.name == "1.index.html"
    assert (folder / ".versions" / "site-1.json").exists()
    assert [e["event"] for e in _edits(harness)] == ["version"]


async def test_a_page_of_a_site_of_21_pages_is_not_attached(harness):
    from src.harness.loop import Session
    folder = harness.config.vault_root.resolve() / "designs" / "site"
    folder.mkdir(parents=True)
    for i in range(21):
        (folder / f"p{i}.html").write_text(_page(str(i)), encoding="utf-8")
    chat = Session(bot_id="des", task="t")
    chat.conversation_id = "c1"
    harness.sessions[chat.id] = chat
    assert harness.attach(chat.id, "designs/site/p0.html", "").startswith("Not attached: ")
    assert not harness.task_attachments.get(chat.id)


async def test_the_conversation_view_carries_each_designs_site_versions(client, harness):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html"])
    (folder / "biography.html").write_text(_page("Bio"), encoding="utf-8")
    await _task(client, harness, cid, ["biography.html"])
    body = (await client.get(f"/conversations/{cid}")).json()
    d = body["designs"]
    assert [x["design"] for x in d] == ["site"] and d[0]["title"] == "Karina Mott"
    last = d[0]["versions"][-1]
    assert last["line"] == "added biography.html" and last["pages"] == ["index.html", "biography.html"]
    assert (last["version"], last["page"], last["entry"], last["by"]) == (2, "biography.html", "index.html", "designer")
    assert last["att_id"] == body["exchanges"][-1]["attachments"][0]["id"]
    assert "path" not in json.dumps(d) and str(folder) not in json.dumps(body)
    assert body["exchanges"][-1]["attachments"][0]["site"] is True


async def test_the_design_page_lists_the_newest_site_version_and_its_page_count(client, harness):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html"])
    (folder / "biography.html").write_text(_page("Bio"), encoding="utf-8")
    await _task(client, harness, cid, ["biography.html"])
    (folder / "index.html").write_text(_page("Home 2"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html"])
    (folder / "index.html").write_text(_page("Home 3"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html"])
    (card,) = (await client.get("/designs")).json()["designs"]
    assert (card["version"], card["versions"], card["pages"], card["entry"], card["name"]) == (4, 4, 2, "index.html", "index.html")
    assert card["conversation_id"] == cid and card["attachment_id"]


async def test_a_folder_of_only_old_named_pages_says_how_to_name_the_page_and_leaves_no_copy(harness):
    from src.harness.loop import Session
    folder = harness.config.vault_root.resolve() / "designs" / "site"
    folder.mkdir(parents=True)
    (folder / "Landing.HTML").write_text(_page("x"), encoding="utf-8")
    chat = Session(bot_id="des", task="t")
    chat.conversation_id = "c1"
    harness.sessions[chat.id] = chat
    assert harness.attach(chat.id, "designs/site/Landing.HTML", "") == (
        "Not attached: pages are named like index.html (lower case, ending .html). "
        "Save the page as designs/site/index.html and attach that.")
    assert not (folder / ".versions").exists()


async def test_a_site_that_cannot_be_versioned_keeps_the_attachments_and_ends_the_exchange(client, harness, monkeypatch):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")

    def refuse(*a, **k):
        raise design_sites.SiteRefused("the version could not be recorded")
    monkeypatch.setattr(design_sites, "snapshot_site", refuse)
    await _task(client, harness, cid, ["index.html"])
    ex = harness.conversations.get(cid).exchanges[-1]
    assert ex.outcome == "done" and [Path(a["path"]).name for a in ex.attachments] == ["1.index.html"]
    assert "site" not in ex.attachments[0]
    errs = [e.data for e in harness.ledger.iter() if e.kind == "error" and e.data.get("where") == "site_version"]
    assert errs == [{"where": "site_version", "error": "the version could not be recorded"}]


async def test_a_helpers_version_is_by_its_bot_id(harness):
    from src.harness.loop import Session
    _, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    copy = design_sites.design_studio.snapshot(harness.config.vault_root.resolve(), folder / "index.html")
    helper = Bot(name="Copywriter", role="Writes", id="copywriter", places=["text"])
    harness.add_bot(helper)
    conv = harness.conversations.start_new("des")
    harness.conversations.set_design_folder(conv.id, "site")
    session = Session(bot_id="copywriter", task="t")
    out = harness.take_site_version(helper, session, conv, [{"id": "h1", "title": "Home", "path": str(copy)}])
    assert out[0]["site"] is True and out[0]["version"] == 1
    assert design_sites.read_records(folder)[0].by == "copywriter"
    assert [e for e in _edits(harness) if e["event"] == "version"][0]["by"] == "copywriter"


async def test_an_unexpected_failure_taking_the_site_version_still_ends_the_exchange(client, harness, monkeypatch):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("secret detail /a/path")
    monkeypatch.setattr(design_sites, "snapshot_site", boom)
    await _task(client, harness, cid, ["index.html"])
    ex = harness.conversations.get(cid).exchanges[-1]
    assert ex.outcome == "done" and [Path(a["path"]).name for a in ex.attachments] == ["1.index.html"]
    assert "site" not in ex.attachments[0]
    errs = [e.data for e in harness.ledger.iter() if e.kind == "error" and e.data.get("where") == "site_version"]
    assert errs == [{"where": "site_version", "error": "RuntimeError"}]


async def test_a_page_whose_copy_cannot_be_read_safely_is_409_not_500(client, site, monkeypatch):
    cid, _ = site

    def refuse(*a, **k):
        raise design_sites.design_studio.SnapshotRefused("designs/site/.versions is a link")
    monkeypatch.setattr(design_sites, "page_html", refuse)
    r = await client.get(f"/conversations/{cid}/design/site/v/1/index.html")
    assert r.status_code == 409 and r.json()["detail"] == "This page cannot be shown."
    assert ".versions" not in r.text


async def test_a_design_copy_in_no_site_version_shows_with_no_version(client, harness):
    cid, folder = _folder_conv(harness)
    (folder / "index.html").write_text(_page("Home"), encoding="utf-8")
    await _task(client, harness, cid, ["index.html"])
    (folder / "index.html").write_text(_page("Home 2"), encoding="utf-8")
    copy = design_sites.design_studio.snapshot(harness.config.vault_root.resolve(), folder / "index.html")
    assert copy.name == "2.index.html"
    harness.conversations.begin("des", "punch it up", session_id="s9", conv_id=cid, bot="copywriter")
    harness.conversations.finish(cid, "s9", "done", "Rewrote.", attachments=[{"id": "h9", "title": "Home", "path": str(copy)}])
    body = (await client.get(f"/conversations/{cid}")).json()
    (att,) = body["exchanges"][-1]["attachments"]
    assert (att["id"], att["design"], att["page"]) == ("h9", "site", "index.html") and "version" not in att
    assert body["exchanges"][-2]["attachments"][0]["version"] == 1


async def test_the_page_route_embeds_the_designs_fonts(client, harness, tmp_path):
    lib = tmp_path / "design-fonts"
    (lib / "alpha").mkdir(parents=True)
    (lib / "alpha" / "regular.woff2").write_bytes(b"wOF2" + b"a" * 40)
    (lib / "catalog.json").write_text(json.dumps({"families": [{
        "family": "alpha", "name": "Alpha", "category": "sans", "character": "plain",
        "files": [{"file": "regular.woff2", "weight": "400", "style": "normal"}]}]}))
    harness.config.design_fonts_dir = lib
    _make(harness, "site", {"index.html": _page("A")}, css='@font-face{src:url("zen-font:alpha/regular.woff2")}')
    cid = _conv(harness, [_att("a1", "site", 1, "index.html")])
    r = await client.get(f"/conversations/{cid}/design/site/v/1/index.html")
    assert r.status_code == 200 and "data:font/woff2;base64," in r.text and "zen-font:" not in r.text
    assert r.headers["content-security-policy"] == PREVIEW_CSP
