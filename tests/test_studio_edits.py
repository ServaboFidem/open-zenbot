"""A user's direct changes to a design (texts, pictures, tweaks) saved as one new numbered version."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.harness import design_sites, design_studio, studio_edits
from src.harness.design_images import PICTURE_MAX_BYTES, data_uri, embed
from src.harness.studio_edits import (CHANGED, NOT_RESTORABLE, EditRefused, Made, Picture, catch_up, restore, save,
                                      slots_view)

PNG = (bytes.fromhex("89504e470d0a1a0a") + b"\0\0\0\rIHDR" + (800).to_bytes(4, "big") + (600).to_bytes(4, "big")
       + b"\x08\x06\0\0\0" + b"\0" * 8)
PNG2 = PNG[:-1] + b"\x01"
MANIFEST = json.dumps({"tweaks": [
    {"var": "--accent", "label": "Accent", "type": "color"},
    {"var": "--radius", "label": "Corner radius", "type": "range", "min": 0, "max": 24, "step": 1, "unit": "px"}]})
PAGE = ('<!doctype html><html><head>\n'
        '<style data-zen-tweaks>\n:root {\n  --accent: #2f6feb;\n  --radius: 8px;\n}\n</style>\n'
        f'<script type="application/json" data-zen-tweaks>{MANIFEST}</script>\n'
        '</head><body>\n'
        '<h1 data-zen-id="title">Hello</h1>\n'
        '<p data-zen-id="lede">First line<br>second line</p>\n'
        '<img data-zen-id="photo" src="images/a.png" alt="A photo">\n'
        '</body></html>\n')


@pytest.fixture
def studio(tmp_path: Path) -> SimpleNamespace:
    """A vault with design `site/index.html` attached once (version 1) in a stand-in conversation."""
    vault = tmp_path / "vault"
    folder = vault.resolve() / "designs" / "site"
    (folder / "images").mkdir(parents=True)
    (folder / "images" / "a.png").write_bytes(PNG)
    live = folder / "index.html"
    live.write_bytes(PAGE.encode("utf-8"))
    copy = design_studio.snapshot(vault, live)
    conv = SimpleNamespace(exchanges=[])
    s = SimpleNamespace(vault=vault, folder=folder, live=live, conv=conv, copy1=copy, copy1_bytes=copy.read_bytes())
    _record(s, copy)
    return s


def _record(s: SimpleNamespace, made) -> None:
    """What the routes do with a new copy or site version: attach it in a finished exchange (a plain copy, as an
    old Designer task did; a site version as the routes attach it)."""
    i = f"a{len(s.conv.exchanges)}"
    if isinstance(made, Path):
        att = {"id": i, "title": "index.html", "path": str(made)}
    else:
        v = made.site if isinstance(made, Made) else made
        page = made.page if isinstance(made, Made) else v.entry
        att = {"id": i, "title": "index.html", "path": str(s.folder / ".versions" / v.pages[page]),
               "version": v.version, "design": "site", "page": page, "site": True}
    s.conv.exchanges.append(SimpleNamespace(attachments=[att], outcome="edit" if s.conv.exchanges else "done",
                                            bot="", reply="Here."))


def _versions(s: SimpleNamespace) -> dict[str, bytes]:
    """The numbered copies (site records left out: `_records`)."""
    return {p.name: p.read_bytes() for p in (s.folder / ".versions").iterdir() if not p.name.startswith("site-")}


def _records(s: SimpleNamespace) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in (s.folder / ".versions").iterdir() if p.name.startswith("site-")}


def _page_copy(s: SimpleNamespace, made) -> Path:
    """The page copy a save or catch-up's site version holds for index.html."""
    v = made.site if isinstance(made, Made) else made
    return s.folder / ".versions" / v.pages["index.html"]


def _made(made, n: int, texts=(), images=(), tweaks=()) -> bool:
    """A save or restore on index.html made site version `n` with copy n, changing those ids."""
    changed = {"index.html": (list(texts), list(images))} if texts or images else {}
    return (made.version == n and made.page == "index.html" and made.site.pages == {"index.html": f"{n}.index.html"}
            and made.pages == changed and made.tweaks == list(tweaks))


def _images(s: SimpleNamespace) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in (s.folder / "images").iterdir()}


def _copy(s: SimpleNamespace, n: int) -> Path:
    return s.folder / ".versions" / f"{n}.index.html"


def _save(s: SimpleNamespace, version: int = 1, texts=None, images=None, tweaks=None):
    return save(s.vault, s.conv, version, {"index.html": (texts or {}, images or {})}, tweaks or {})


def _refused(s: SimpleNamespace, status: int, **kw) -> EditRefused:
    """The save is refused with `status` and writes nothing: the working file, the copies and the pictures
    are as they were."""
    live, versions, records, images = s.live.read_bytes(), _versions(s), _records(s), _images(s)
    with pytest.raises(EditRefused) as e:
        _save(s, **kw)
    assert e.value.status == status
    assert s.live.read_bytes() == live and _versions(s) == versions and _images(s) == images
    assert _records(s) == records
    return e.value


def test_a_text_edit_makes_the_next_version(studio):
    made = _save(studio, texts={"title": "Ship faster"})
    assert _made(made, 2, texts=["title"]) and made.site.by == "you" and made.site.changed == ("index.html",)
    want = PAGE.replace(">Hello<", ">Ship faster<").encode("utf-8")
    assert studio.live.read_bytes() == want
    assert _copy(studio, 2).read_bytes() == embed(want, studio.folder)[0]
    assert studio.copy1.read_bytes() == studio.copy1_bytes
    assert set(_versions(studio)) == {"1.index.html", "2.index.html"}
    assert set(_records(studio)) == {"site-1.json", "site-2.json"}  # Version 1 built from the old attachment


def test_markup_typed_by_the_user_shows_literally(studio):
    made = _save(studio, texts={"title": "<b>Hi</b> & co"})
    assert '<h1 data-zen-id="title">&lt;b&gt;Hi&lt;/b&gt; &amp; co</h1>' in studio.live.read_text("utf-8")
    _record(studio, made)
    made = _save(studio, version=2, texts={"lede": "a\nb"})
    assert made.version == 3
    assert studio.live.read_bytes() == PAGE.replace(">Hello<", ">&lt;b&gt;Hi&lt;/b&gt; &amp; co<").replace(
        "First line<br>second line", "a<br>b").encode("utf-8")


def test_a_stale_version_writes_nothing(studio):
    _record(studio, _save(studio, texts={"title": "Ship faster"}))
    e = _refused(studio, 409, version=1, texts={"lede": "Later"})
    assert e.message == CHANGED


def test_a_drifted_working_file_writes_nothing(studio):
    studio.live.write_bytes(PAGE.replace("Hello", "Drafted").encode("utf-8"))
    e = _refused(studio, 409, texts={"lede": "Later"})
    assert e.message == CHANGED


def test_a_picture_is_added_and_placed(studio):
    made = _save(studio, images={"photo": Picture(name="Team Photo.png", data=PNG2, alt="The team")})
    assert _made(made, 2, images=["photo"])
    assert _images(studio) == {"a.png": PNG, "team-photo.png": PNG2}
    assert studio.live.read_bytes() == PAGE.replace(
        'src="images/a.png" alt="A photo"', 'src="images/team-photo.png" alt="The team"').encode("utf-8")
    assert data_uri("png", PNG2) in _page_copy(studio, made).read_text("utf-8")


def test_a_picture_without_a_usable_name_is_named_after_its_slot(studio):
    _save(studio, images={"photo": Picture(name="фото.png", data=PNG2, alt=None)})
    assert _images(studio) == {"a.png": PNG, "photo.png": PNG2}
    assert 'src="images/photo.png" alt="A photo"' in studio.live.read_text("utf-8")


def test_a_file_that_is_no_picture_is_refused(studio):
    for data in (b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', b"MZ\x90\x00" + b"\0" * 60):
        _refused(studio, 422, images={"photo": Picture(name="x.png", data=data, alt=None)})
    assert not _copy(studio, 2).exists()


def test_tweaks_are_saved_with_the_rest(studio):
    made = _save(studio, texts={"title": "Ship faster"}, tweaks={"--accent": "#C2410C", "--radius": 12})
    assert _made(made, 2, texts=["title"], tweaks=["--accent", "--radius"])
    assert studio.live.read_bytes() == PAGE.replace(">Hello<", ">Ship faster<").replace(
        "--accent: #2f6feb;", "--accent: #c2410c;").replace("--radius: 8px;", "--radius: 12px;").encode("utf-8")
    assert set(_versions(studio)) == {"1.index.html", "2.index.html"}


def test_a_text_before_the_tweaks_moves_them_and_both_land(studio):
    block = ('<style data-zen-tweaks>\n:root {\n  --accent: #2f6feb;\n  --radius: 8px;\n}\n</style>\n'
             f'<script type="application/json" data-zen-tweaks>{MANIFEST}</script>\n')
    late = PAGE.replace(block, "").replace("</body>", block + "</body>")
    assert late != PAGE and late.index("data-zen-tweaks") > late.index('data-zen-id="title"')
    studio.live.write_bytes(late.encode("utf-8"))
    _record(studio, catch_up(studio.vault, studio.conv))
    made = _save(studio, version=2, texts={"title": "A much longer title than before"},
                 tweaks={"--accent": "#c2410c", "--radius": 12})
    assert _made(made, 3, texts=["title"], tweaks=["--accent", "--radius"])
    assert studio.live.read_bytes() == late.replace(">Hello<", ">A much longer title than before<").replace(
        "--accent: #2f6feb;", "--accent: #c2410c;").replace("--radius: 8px;", "--radius: 12px;").encode("utf-8")


def test_a_bad_tweak_value_refuses_the_whole_save(studio):
    _refused(studio, 422, texts={"title": "Ship faster"}, tweaks={"--radius": "12px; color: red"})
    _refused(studio, 422, texts={"title": "Ship faster"}, tweaks={"--radius": 25})
    _refused(studio, 422, texts={"title": "Ship faster"}, tweaks={"--accent": "red"})
    _refused(studio, 422, texts={"title": "Ship faster"}, tweaks={"--accent": "#c2410c; x"})


def test_a_bad_text_or_alt_refuses_the_whole_save(studio):
    pic = {"photo": Picture(name="b.png", data=PNG2, alt=None)}
    _refused(studio, 422, texts={"title": "   "}, images=pic)
    _refused(studio, 422, texts={"title": "tab\there"})
    _refused(studio, 422, texts={"title": "x" * 2001})
    _refused(studio, 422, texts={"title": "Fine"}, images={"photo": Picture(name="b.png", data=PNG2, alt="bad\x00")})


def test_an_unknown_slot_or_wrong_kind_is_refused(studio):
    _refused(studio, 422, texts={"photo": "Words"})
    _refused(studio, 422, images={"title": Picture(name="b.png", data=PNG2, alt=None)})
    _refused(studio, 422, texts={"nope": "Words"})
    _refused(studio, 422, images={"nope": Picture(name="b.png", data=PNG2, alt=None)})
    _refused(studio, 422, tweaks={"--nope": 3})


def test_over_the_limits_is_refused(studio):
    e = _refused(studio, 422, texts={f"t{i}": "x" for i in range(studio_edits.MAX_TEXTS + 1)})
    assert e.message == "At most 50 texts can be saved at once."
    e = _refused(studio, 422, images={f"i{i}": Picture(name="b.png", data=PNG2, alt=None)
                                      for i in range(studio_edits.MAX_IMAGES + 1)})
    assert e.message == "At most 10 pictures can be saved at once."
    e = _refused(studio, 422, tweaks={f"--k{i}": 1 for i in range(9)})
    assert e.message == "At most 8 tweaks can be saved at once."
    big = PNG + b"\0" * (PICTURE_MAX_BYTES + 1 - len(PNG))
    e = _refused(studio, 422, images={"photo": Picture(name="big.png", data=big, alt=None)})
    assert e.message == "A picture can be at most 1,500,000 bytes."


def test_nothing_changed_makes_no_version(studio):
    assert _save(studio, texts={"title": "Hello", "lede": "First line\nsecond line"}) is None
    assert _save(studio, tweaks={"--accent": "#2F6FEB", "--radius": 8}) is None
    assert _save(studio, images={"photo": Picture(name="a.png", data=PNG, alt="A photo")}) is None
    assert studio.live.read_bytes() == PAGE.encode("utf-8")
    assert set(_versions(studio)) == {"1.index.html"} and _images(studio) == {"a.png": PNG}
    assert _records(studio) == {}  # nothing written: not even the records of the old attachments


def test_a_copy_that_cannot_be_taken_puts_the_file_back(studio, monkeypatch):
    def refuse(*_a, **_k):
        raise design_studio.SnapshotRefused("designs/site/.versions/2.index.html is already there")

    monkeypatch.setattr(studio_edits.design_studio, "snapshot", refuse)
    with pytest.raises(EditRefused) as e:
        _save(studio, texts={"title": "Ship faster"})
    assert e.value.status == 409 and ".versions" not in e.value.message
    assert studio.live.read_bytes() == PAGE.encode("utf-8")
    assert set(_versions(studio)) == {"1.index.html"} and _records(studio) == {}


def test_a_design_that_would_be_too_large_writes_nothing(studio, monkeypatch):
    monkeypatch.setattr(studio_edits, "_too_large", lambda html, folder: True)
    e = _refused(studio, 422, texts={"title": "Ship faster"})
    assert e.message == "the design would be too large"


def test_catch_up_copies_a_file_the_designer_did_not_show(studio):
    drafted = PAGE.replace("Hello", "Drafted").encode("utf-8")
    studio.live.write_bytes(drafted)
    v = catch_up(studio.vault, studio.conv)
    assert (v.version, v.by, v.changed, _page_copy(studio, v)) == (2, "catch_up", ("index.html",), _copy(studio, 2))
    assert _copy(studio, 2).read_bytes() == embed(drafted, studio.folder)[0]
    assert studio.live.read_bytes() == drafted and studio.copy1.read_bytes() == studio.copy1_bytes
    _record(studio, v)
    assert catch_up(studio.vault, studio.conv) is None
    assert set(_versions(studio)) == {"1.index.html", "2.index.html"}
    assert set(_records(studio)) == {"site-1.json", "site-2.json"}


def test_catch_up_without_a_design_or_a_copy_is_refused(studio, monkeypatch):
    with pytest.raises(EditRefused) as e:
        catch_up(studio.vault, SimpleNamespace(exchanges=[]))
    assert (e.value.status, e.value.message) == (409, "Ask the Designer to show the design again.")
    studio.live.write_bytes(b"<p>drafted</p>")

    def refuse(*_a, **_k):
        raise design_studio.SnapshotRefused("no")

    monkeypatch.setattr(studio_edits.design_studio, "snapshot", refuse)
    with pytest.raises(EditRefused) as e:
        catch_up(studio.vault, studio.conv)
    assert (e.value.status, e.value.message) == (409, "Ask the Designer to show the design again.")


def test_slots_view_lists_what_can_be_edited(studio):
    view = slots_view(studio.vault, studio.conv)
    assert view == {
        "version": 1,
        "page": "index.html",
        "texts": [{"id": "title", "text": "Hello"}, {"id": "lede", "text": "First line\nsecond line"}],
        "images": [{"id": "photo", "name": "a.png", "alt": "A photo"}],
        "tweaks": [
            {"var": "--accent", "label": "Accent", "type": "color", "min": 0, "max": 0, "step": 0, "unit": "",
             "value": "#2f6feb"},
            {"var": "--radius", "label": "Corner radius", "type": "range", "min": 0, "max": 24, "step": 1,
             "unit": "px", "value": 8}],
    }
    assert str(studio.vault) not in json.dumps(view) and "designs" not in json.dumps(view)


def test_slots_view_names_no_file_for_an_embedded_picture(studio):
    page = PAGE.replace('src="images/a.png"', f'src="{data_uri("png", PNG)}"').replace("Hello", "Embedded")
    studio.live.write_bytes(page.encode("utf-8"))
    _record(studio, catch_up(studio.vault, studio.conv))
    assert slots_view(studio.vault, studio.conv)["images"] == [{"id": "photo", "name": "", "alt": "A photo"}]


def test_slots_view_of_a_drifted_file_is_refused(studio):
    studio.live.write_bytes(PAGE.replace("Hello", "Drafted").encode("utf-8"))
    with pytest.raises(EditRefused) as e:
        slots_view(studio.vault, studio.conv)
    assert (e.value.status, e.value.message) == (409, CHANGED)


def _drafted(s: SimpleNamespace, page: str) -> Path:
    """The working file rewritten and caught up as the next version, recorded."""
    s.live.write_bytes(page.encode("utf-8"))
    v = catch_up(s.vault, s.conv)
    _record(s, v)
    return _page_copy(s, v)


def _restore_refused(s: SimpleNamespace, status: int, version: int, newest: int) -> EditRefused:
    """The restore is refused with `status` and writes nothing."""
    live, versions, records, images = s.live.read_bytes(), _versions(s), _records(s), _images(s)
    with pytest.raises(EditRefused) as e:
        restore(s.vault, s.conv, version, newest)
    assert e.value.status == status
    assert s.live.read_bytes() == live and _versions(s) == versions and _images(s) == images
    assert _records(s) == records
    return e.value


def test_restore_makes_a_new_newest_version_equal_to_the_old_one(studio):
    _record(studio, _save(studio, texts={"title": "Ship faster"}))
    history = _versions(studio)
    made = restore(studio.vault, studio.conv, 1, 2)
    assert _made(made, 3) and (made.site.by, made.site.restored) == ("restore", 1)
    assert _page_copy(studio, made).read_bytes() == studio.copy1_bytes
    assert {k: v for k, v in _versions(studio).items() if k != "3.index.html"} == history  # history only moves forward
    assert b"data:image" not in studio.live.read_bytes()
    assert studio.live.read_bytes() == PAGE.encode("utf-8")  # images/a.png again: the same file, no duplicate
    assert _images(studio) == {"a.png": PNG}
    _record(studio, made)
    assert _save(studio, version=3, texts={"lede": "Editable again"}).version == 4


def test_restore_after_a_picture_was_overwritten_in_place(studio):
    (studio.folder / "images" / "a.png").write_bytes(PNG2)  # the same name, other bytes
    _drafted(studio, PAGE.replace("Hello", "Later"))
    assert data_uri("png", PNG2) in _copy(studio, 2).read_text("utf-8")
    history = _versions(studio)
    made = restore(studio.vault, studio.conv, 1, 2)
    assert made.version == 3 and _page_copy(studio, made).read_bytes() == studio.copy1_bytes
    assert data_uri("png", PNG2) not in _page_copy(studio, made).read_text("utf-8")  # the old picture, never the new one
    assert _images(studio) == {"a.png": PNG2, "photo.png": PNG}  # the old bytes written out under a new name
    assert studio.live.read_bytes() == PAGE.replace("images/a.png", "images/photo.png").encode("utf-8")
    assert {k: v for k, v in _versions(studio).items() if k != "3.index.html"} == history


def test_restoring_the_newest_version_or_an_unknown_one_is_refused(studio):
    _restore_refused(studio, 422, 1, 1)
    _record(studio, _save(studio, texts={"title": "Ship faster"}))
    for version in (2, 3, 0, -1):
        e = _restore_refused(studio, 422, version, 2)
        assert ".versions" not in e.message and str(studio.vault) not in e.message
    _copy(studio, 1).unlink()  # a copy gone from the disk (as a test only: history is never removed)
    _restore_refused(studio, 422, 1, 2)
    outside = studio.vault.parent / "outside.html"
    outside.write_bytes(studio.copy1_bytes)
    _copy(studio, 1).symlink_to(outside)  # a link at the copy's name is never read
    _restore_refused(studio, 422, 1, 2)


def test_restore_with_a_stale_newest_is_refused(studio):
    _record(studio, _save(studio, texts={"title": "Ship faster"}))
    assert _restore_refused(studio, 409, 1, 1).message == CHANGED
    studio.live.write_bytes(PAGE.replace("Hello", "Drafted").encode("utf-8"))  # the working file ahead of its copy
    assert _restore_refused(studio, 409, 1, 2).message == CHANGED


def test_a_version_that_cannot_round_trip_is_refused(studio):
    # version 2 shows a picture that was missing then; it is there now, so the page would no longer render as it did
    _drafted(studio, PAGE.replace("images/a.png", "images/later.png"))
    _drafted(studio, PAGE.replace("Hello", "Third"))
    (studio.folder / "images" / "later.png").write_bytes(PNG2)
    assert _restore_refused(studio, 409, 2, 3).message == NOT_RESTORABLE == "This version cannot be restored."


def test_a_version_whose_rebuilt_page_differs_is_refused(studio, monkeypatch):
    _record(studio, _save(studio, texts={"title": "Ship faster"}))
    real = studio_edits.design_images.embed

    def drifted(html, folder, budget=studio_edits.design_images.PAGE_MAX_BYTES):
        out = real(html, folder, budget)
        return (out[0] + b"<!-- drift -->", out[1]) if b">Hello<" in html else out

    monkeypatch.setattr(studio_edits.design_images, "embed", drifted)
    assert _restore_refused(studio, 409, 1, 2).message == NOT_RESTORABLE


def test_an_embedded_picture_that_would_not_embed_the_same_is_left_as_written(studio):
    import base64

    odd = f'data:image/png;base64, {base64.b64encode(PNG).decode("ascii")}'  # a space: embed would not write it so
    page = PAGE.replace('src="images/a.png"', f'src="{odd}"')
    _drafted(studio, page)
    _drafted(studio, PAGE.replace("Hello", "Third"))
    made = restore(studio.vault, studio.conv, 2, 3)
    assert _page_copy(studio, made).read_bytes() == _copy(studio, 2).read_bytes()
    assert studio.live.read_bytes() == page.encode("utf-8") and _images(studio) == {"a.png": PNG}


def test_restoring_a_version_the_newest_already_shows_makes_none(studio):
    _record(studio, _save(studio, texts={"title": "Ship faster"}))
    _record(studio, restore(studio.vault, studio.conv, 1, 2))
    versions, live = _versions(studio), studio.live.read_bytes()
    assert restore(studio.vault, studio.conv, 1, 3) is None
    assert _versions(studio) == versions and studio.live.read_bytes() == live


def test_a_restore_whose_copy_cannot_be_taken_puts_the_file_back(studio, monkeypatch):
    _record(studio, _save(studio, texts={"title": "Ship faster"}))
    live = studio.live.read_bytes()

    def refuse(*_a, **_k):
        raise design_studio.SnapshotRefused("designs/site/.versions/3.index.html is already there")

    monkeypatch.setattr(studio_edits.design_studio, "snapshot", refuse)
    e = _restore_refused(studio, 409, 1, 2)
    assert ".versions" not in e.message and studio.live.read_bytes() == live


def _zipped(s: SimpleNamespace) -> dict[str, bytes]:
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(studio_edits.zip_bytes(s.vault, s.conv))) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_zip_bytes_holds_the_working_file_and_its_pictures_only(studio):
    (studio.folder / "images" / "b.gif").write_bytes(b"GIF89a" + b"\0" * 8)
    (studio.folder / "images" / "sub").mkdir()
    (studio.folder / "images" / "sub" / "c.png").write_bytes(PNG)
    (studio.folder / "notes.txt").write_text("not the page", encoding="utf-8")
    assert _zipped(studio) == {"index.html": PAGE.encode("utf-8"), "images/a.png": PNG,
                               "images/b.gif": b"GIF89a" + b"\0" * 8}


def test_zip_bytes_leaves_out_a_file_whose_name_no_picture_may_have(studio):
    for name in ("Upper.png", ".hidden.png", "has space.png", "-dash.png"):
        (studio.folder / "images" / name).write_bytes(PNG2)
    assert set(_zipped(studio)) == {"index.html", "images/a.png"}


def test_zip_bytes_follows_no_link(studio, tmp_path):
    outside = tmp_path / "secret.png"
    outside.write_bytes(PNG2)
    try:
        (studio.folder / "images" / "linked.png").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks cannot be created here")
    hard = studio.folder / "images" / "hard.png"
    try:
        hard.hardlink_to(outside)
    except OSError:
        pass
    assert set(_zipped(studio)) == {"index.html", "images/a.png"}


def test_zip_bytes_with_images_as_a_link_holds_the_page_alone(studio, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    (studio.folder / "images").rename(elsewhere)
    try:
        (studio.folder / "images").symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks cannot be created here")
    assert set(_zipped(studio)) == {"index.html"}


def test_zip_bytes_over_the_size_cap_in_all_is_refused(studio, monkeypatch):
    page = len(PAGE.encode("utf-8"))
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", page + len(PNG))
    assert set(_zipped(studio)) == {"index.html", "images/a.png"}  # exactly at the cap
    (studio.folder / "images" / "b.gif").write_bytes(b"GIF89a" + b"\0" * 8)
    with pytest.raises(EditRefused) as e:
        studio_edits.zip_bytes(studio.vault, studio.conv)
    assert (e.value.status, e.value.message) == (409, "This design is too large to export as a ZIP.")
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", page - 1)  # the page alone over it
    with pytest.raises(EditRefused):
        studio_edits.zip_bytes(studio.vault, studio.conv)


def test_zip_bytes_without_a_design_is_refused(studio):
    studio.conv.exchanges.clear()
    with pytest.raises(EditRefused) as e:
        studio_edits.zip_bytes(studio.vault, studio.conv)
    assert e.value.status == 409


# ---- a site of several pages ---------------------------------------------------------------------------

SITE_CSS = ":root {\n  --accent: #2f6feb;\n}\n"
SITE_MANIFEST = json.dumps({"tweaks": [{"var": "--accent", "label": "Accent", "type": "color"}]})


def _inline_page(sid: str, block: str = ":root {\n  --accent: #2f6feb;\n}\n", manifest: str = SITE_MANIFEST) -> str:
    return (f'<html><head><style data-zen-tweaks>\n{block}</style>\n'
            f'<script type="application/json" data-zen-tweaks>{manifest}</script></head>'
            f'<body><h1 data-zen-id="{sid}">Old</h1></body></html>')


def _site(tmp_path: Path, pages: dict[str, str], css: str | None = None, manifest: str | None = None) -> SimpleNamespace:
    """A vault with site `site` of `pages` taken as Version 1 and attached as a site version."""
    vault = tmp_path / "vault"
    folder = vault.resolve() / "designs" / "site"
    folder.mkdir(parents=True)
    for name, text in pages.items():
        (folder / name).write_text(text, encoding="utf-8")
    if css is not None:
        (folder / "styles.css").write_text(css, encoding="utf-8")
    if manifest is not None:
        (folder / "tweaks.json").write_text(manifest, encoding="utf-8")
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    conv = SimpleNamespace(exchanges=[SimpleNamespace(outcome="done", bot="", reply="Here.", attachments=[
        {"id": "a1", "title": "Site", "path": str(folder / ".versions" / v.pages[v.entry]), "version": v.version,
         "design": "site", "page": v.entry, "site": True}])])
    return SimpleNamespace(vault=vault, folder=folder, conv=conv)


def _all(s: SimpleNamespace) -> dict[str, bytes]:
    return {p.relative_to(s.folder).as_posix(): p.read_bytes() for p in s.folder.rglob("*") if p.is_file()}


LINKED = '<html><head><link rel="stylesheet" href="styles.css"></head><body><h1 data-zen-id="{i}">{t}</h1></body></html>'


def test_a_save_across_pages_is_one_site_version_opening_on_the_first_page(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")},
              SITE_CSS, SITE_MANIFEST)
    made = save(s.vault, s.conv, 1, {"index.html": ({"home": "Welcome"}, {}), "about.html": ({"ab": "Us"}, {})},
                {"--accent": "#c2410c"})
    assert (made.version, made.page, made.tweaks) == (2, "index.html", ["--accent"])
    assert made.pages == {"index.html": (["home"], []), "about.html": (["ab"], [])}
    assert sorted(made.site.changed) == ["about.html", "index.html", "styles.css"] and made.site.by == "you"
    assert (s.folder / "styles.css").read_text(encoding="utf-8") == SITE_CSS.replace("#2f6feb", "#c2410c")
    assert sorted(p.name for p in (s.folder / ".versions").glob("site-*.json")) == ["site-1.json", "site-2.json"]


def test_a_style_sheet_with_a_dark_mode_root_keeps_its_knobs_and_saves_into_the_first_rule(tmp_path):
    dark = "@media (prefers-color-scheme: dark) {\n  :root {\n    --accent: #93c5fd;\n  }\n}\n"
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, SITE_CSS + dark, SITE_MANIFEST)
    assert [t["var"] for t in slots_view(s.vault, s.conv, "index.html")["tweaks"]] == ["--accent"]
    made = save(s.vault, s.conv, 1, {}, {"--accent": "#c2410c"})
    assert (made.version, made.tweaks) == (2, ["--accent"])
    assert (s.folder / "styles.css").read_text(encoding="utf-8") == SITE_CSS.replace("#2f6feb", "#c2410c") + dark


def test_slots_view_of_a_page_and_a_page_not_in_the_version(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")},
              SITE_CSS, SITE_MANIFEST)
    view = slots_view(s.vault, s.conv, "about.html")
    assert (view["version"], view["page"], view["texts"]) == (1, "about.html", [{"id": "ab", "text": "About"}])
    assert [k["var"] for k in view["tweaks"]] == ["--accent"]
    assert slots_view(s.vault, s.conv)["page"] == "index.html"
    with pytest.raises(EditRefused) as e:
        slots_view(s.vault, s.conv, "work.html")
    assert (e.value.status, e.value.message) == (422, "This page is not in Version 1.")


def test_a_refusal_on_any_page_writes_nothing(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")},
              SITE_CSS, SITE_MANIFEST)
    before = _all(s)
    for pages, tweaks, status in (
            ({"index.html": ({"home": "Fine"}, {}), "about.html": ({"ab": "tab\there"}, {})}, {}, 422),
            ({"index.html": ({"home": "Fine"}, {}), "about.html": ({}, {"ab": Picture("x.png", PNG, None)})}, {}, 422),
            ({"index.html": ({"home": "Fine"}, {}), "gone.html": ({"x": "y"}, {})}, {}, 422),
            ({"index.html": ({"home": "Fine"}, {})}, {"--accent": "red"}, 422),
            ({"index.html": ({"home": "Fine"}, {})}, {"--nope": "#c2410c"}, 422)):
        with pytest.raises(EditRefused) as e:
            save(s.vault, s.conv, 1, pages, tweaks)
        assert e.value.status == status
        assert _all(s) == before


def test_a_page_changed_while_the_save_reads_refuses_it(tmp_path, monkeypatch):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")})
    real = studio_edits.read_plain

    def drifting(p, limit=None):
        out = real(p, limit)
        if p.name == "index.html":  # another working file changes between the check and the write
            (s.folder / "about.html").write_text(LINKED.format(i="ab", t="Drifted"), encoding="utf-8")
        return out

    monkeypatch.setattr(studio_edits, "read_plain", drifting)
    with pytest.raises(EditRefused) as e:
        save(s.vault, s.conv, 1, {"index.html": ({"home": "New"}, {})}, {})
    assert (e.value.status, e.value.message) == (409, CHANGED)
    assert (s.folder / "index.html").read_text(encoding="utf-8") == LINKED.format(i="home", t="Home")
    assert sorted(p.name for p in (s.folder / ".versions").iterdir()) == ["1.about.html", "1.index.html", "site-1.json"]


def test_a_new_picture_that_fills_a_missing_reference_on_another_page_saves(tmp_path):
    # about.html shows images/hero.png, missing; the user puts a picture named hero.png on index.html's slot.
    # The save's own write-out fills about.html's picture: that is the save, never drift that refuses it.
    vault = tmp_path / "vault"
    folder = vault.resolve() / "designs" / "site"
    (folder / "images").mkdir(parents=True)
    (folder / "images" / "x.png").write_bytes(PNG)
    (folder / "about.html").write_text('<html><body><img src="images/hero.png" alt="Hero"></body></html>', encoding="utf-8")
    (folder / "index.html").write_text('<html><body><img data-zen-id="photo" src="images/x.png" alt="X"></body></html>',
                                       encoding="utf-8")
    v1 = design_sites.snapshot_site(vault, "site", None, "designer")
    s = SimpleNamespace(vault=vault, folder=folder, conv=SimpleNamespace(exchanges=[]))
    _attach(s, v1, "index.html")
    made = save(vault, s.conv, 1, {"index.html": ({}, {"photo": Picture("hero.png", PNG2, None)})}, {})
    assert made is not None and made.site.version == 2
    assert (folder / "images" / "hero.png").read_bytes() == PNG2
    assert 'src="images/hero.png"' in (folder / "index.html").read_text("utf-8")


def test_the_limits_count_every_page(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")})
    texts = {f"t{i}": "x" for i in range(30)}
    with pytest.raises(EditRefused) as e:
        save(s.vault, s.conv, 1, {"index.html": (texts, {}), "about.html": (dict(texts), {})}, {})
    assert e.value.message == "At most 50 texts can be saved at once."
    pics = {f"p{i}": Picture("x.png", PNG, None) for i in range(6)}
    with pytest.raises(EditRefused) as e:
        save(s.vault, s.conv, 1, {"index.html": ({}, pics), "about.html": ({}, dict(pics))}, {})
    assert e.value.message == "At most 10 pictures can be saved at once."


def test_an_inline_tweak_is_checked_through_each_pages_own_knob(tmp_path):
    narrow = json.dumps({"tweaks": [{"var": "--gap", "label": "Gap", "type": "range", "min": 0, "max": 10, "unit": "px"}]})
    wide = json.dumps({"tweaks": [{"var": "--gap", "label": "Gap", "type": "range", "min": 0, "max": 40, "unit": "px"}]})
    s = _site(tmp_path, {"index.html": _inline_page("home", ":root {\n  --gap: 4px;\n}\n", wide),
                         "about.html": _inline_page("ab", ":root {\n  --gap: 4px;\n}\n", narrow)})
    before = _all(s)
    with pytest.raises(EditRefused) as e:  # 20 is a value the entry page takes, but about.html's knob refuses it
        save(s.vault, s.conv, 1, {}, {"--gap": 20})
    assert e.value.status == 422 and _all(s) == before
    made = save(s.vault, s.conv, 1, {}, {"--gap": 8})
    assert made.tweaks == ["--gap"] and made.pages == {} and made.page == "index.html"
    assert "--gap: 8px;" in (s.folder / "index.html").read_text() and "--gap: 8px;" in (s.folder / "about.html").read_text()


def test_a_page_under_an_old_name_cannot_be_changed(tmp_path):
    vault = tmp_path / "vault"
    folder = vault.resolve() / "designs" / "site"
    folder.mkdir(parents=True)
    (folder / "Landing.HTML").write_text('<h1 data-zen-id="t">Old</h1>', encoding="utf-8")
    copy = design_studio.snapshot(vault, folder / "Landing.HTML")
    conv = SimpleNamespace(exchanges=[SimpleNamespace(outcome="done", bot="", reply="Here.", attachments=[
        {"id": "a1", "title": "Landing", "path": str(copy)}])])
    for call in (lambda: slots_view(vault, conv), lambda: save(vault, conv, 1, {"Landing.HTML": ({"t": "x"}, {})}, {}),
                 lambda: catch_up(vault, conv)):
        with pytest.raises(EditRefused) as e:
            call()
        assert (e.value.status, e.value.message) == (409, "Ask the Designer to show the design again.")
    assert not list((folder / ".versions").glob("site-*.json"))


def test_catch_up_of_a_hard_linked_page_is_refused(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")})
    try:
        (s.folder / "about.html").hardlink_to(s.folder / "index.html")
    except OSError:
        pytest.skip("hard links cannot be made here")
    with pytest.raises(EditRefused) as e:
        catch_up(s.vault, s.conv)
    assert (e.value.status, e.value.message) == (409, "Ask the Designer to show the design again.")
    assert sorted(p.name for p in (s.folder / ".versions").glob("site-*.json")) == ["site-1.json"]


# ---- restore and ZIP of the whole site -----------------------------------------------------------------

def _two(tmp_path: Path) -> SimpleNamespace:
    """Version 1: index.html and styles.css "p{}"; Version 2 (a catch-up, recorded): index.html changed,
    biography.html added and styles.css "a{}"."""
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, "p{}")
    (s.folder / "index.html").write_text(LINKED.format(i="home", t="Changed"), encoding="utf-8")
    (s.folder / "biography.html").write_text(LINKED.format(i="bio", t="Bio"), encoding="utf-8")
    (s.folder / "styles.css").write_text("a{}", encoding="utf-8")
    v = catch_up(s.vault, s.conv)
    _attach(s, v, v.entry)
    return s


def _attach(s: SimpleNamespace, v, page: str) -> None:
    """Attach site version `v` opening on `page`, as the routes do."""
    s.conv.exchanges.append(SimpleNamespace(outcome="edit", bot="", reply="Changes.", attachments=[
        {"id": f"a{len(s.conv.exchanges) + 1}", "title": "Site", "path": str(s.folder / ".versions" / v.pages[page]),
         "version": v.version, "design": "site", "page": page, "site": True}]))


def _rec(s: SimpleNamespace, n: int) -> dict:
    return json.loads((s.folder / ".versions" / f"site-{n}.json").read_text(encoding="utf-8"))


def test_a_site_restore_writes_every_page_back_and_removes_the_newer_ones(tmp_path):
    s = _two(tmp_path)
    made = restore(s.vault, s.conv, 1, 2)
    assert made.version == 3 and made.page == "index.html" and (made.site.by, made.site.restored) == ("restore", 1)
    assert sorted(p.name for p in s.folder.glob("*.html")) == ["index.html"]
    assert (s.folder / "index.html").read_text(encoding="utf-8") == LINKED.format(i="home", t="Home")
    assert (s.folder / "styles.css").read_text(encoding="utf-8") == "p{}"
    assert (s.folder / ".versions" / "1.biography.html").exists()  # history keeps the copy
    rec = _rec(s, 3)
    assert (rec["by"], rec["restored"], rec["removed"]) == ("restore", 1, ["biography.html"])
    assert sorted(rec["changed"]) == ["index.html", "styles.css"] and sorted(rec["pages"]) == ["index.html"]
    vdir = s.folder / ".versions"
    assert (vdir / rec["styles"]).read_bytes() == (vdir / _rec(s, 1)["styles"]).read_bytes() == b"p{}"
    assert (vdir / rec["pages"]["index.html"]).read_bytes() == (vdir / _rec(s, 1)["pages"]["index.html"]).read_bytes()
    assert sorted(p.name for p in vdir.glob("site-*.json")) == ["site-1.json", "site-2.json", "site-3.json"]


def test_a_site_restore_brings_back_a_page_the_newest_lacks(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")})
    (s.folder / "about.html").unlink()
    v = catch_up(s.vault, s.conv)
    assert v.removed == ("about.html",)
    _attach(s, v, "index.html")
    made = restore(s.vault, s.conv, 1, 2)
    assert made.version == 3 and _rec(s, 3)["added"] == ["about.html"]
    assert (s.folder / "about.html").read_text(encoding="utf-8") == LINKED.format(i="ab", t="About")


def test_a_site_restore_opens_on_the_page_shown_when_the_old_version_has_it(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")})
    (s.folder / "about.html").write_text(LINKED.format(i="ab", t="Us"), encoding="utf-8")
    (s.folder / "biography.html").write_text(LINKED.format(i="bio", t="Bio"), encoding="utf-8")
    v = catch_up(s.vault, s.conv)
    _attach(s, v, "about.html")  # Version 2 shown on about.html, which Version 1 has
    assert restore(s.vault, s.conv, 1, 2).page == "about.html"
    s2 = _two(tmp_path / "again")
    v2 = design_sites.history(s2.vault, "site", s2.conv)[-1]
    _attach(s2, v2, "biography.html")  # Version 2 shown on biography.html, which Version 1 lacks: its entry
    assert restore(s2.vault, s2.conv, 1, 2).page == "index.html"


def test_a_site_restore_takes_out_a_style_sheet_the_old_version_lacks(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")})
    (s.folder / "styles.css").write_text("a{}", encoding="utf-8")
    v = catch_up(s.vault, s.conv)
    _attach(s, v, "index.html")
    made = restore(s.vault, s.conv, 1, 2)
    assert made.version == 3 and not (s.folder / "styles.css").exists()
    assert _rec(s, 3)["styles"] is None and _rec(s, 3)["removed"] == ["styles.css"]
    assert (s.folder / ".versions" / "1.styles.css").read_bytes() == b"a{}"  # its copy stays in history


def test_a_newer_page_with_a_second_link_is_never_removed(tmp_path, monkeypatch):
    s = _two(tmp_path)
    try:
        (tmp_path / "elsewhere.html").hardlink_to(s.folder / "biography.html")
    except OSError:
        pytest.skip("hard links cannot be made here")
    before = _all(s)
    monkeypatch.setattr(studio_edits.design_sites, "is_current", lambda *a, **k: True)  # past the stale check
    with pytest.raises(EditRefused) as e:
        restore(s.vault, s.conv, 1, 2)
    assert (e.value.status, e.value.message) == (409, NOT_RESTORABLE)
    assert _all(s) == before and (tmp_path / "elsewhere.html").exists()


def test_a_newer_style_sheet_that_is_a_link_is_never_removed(tmp_path, monkeypatch):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")})
    (tmp_path / "outside.css").write_text("a{}", encoding="utf-8")
    try:
        (s.folder / "styles.css").symlink_to(tmp_path / "outside.css")
    except OSError:
        pytest.skip("symlinks cannot be created here")
    s.conv.exchanges.append(SimpleNamespace(outcome="edit", bot="", reply="Changes.", attachments=[
        {"id": "a2", "title": "Site", "path": str(s.folder / ".versions" / "1.index.html"), "version": 2,
         "design": "site", "page": "index.html", "site": True}]))
    (s.folder / ".versions" / "site-2.json").write_text(json.dumps({
        "version": 2, "pages": {"index.html": "1.index.html"}, "styles": "1.styles.css", "tweaks": None,
        "changed": [], "added": ["styles.css"], "removed": [], "entry": "index.html", "by": "catch_up"}), encoding="utf-8")
    (s.folder / ".versions" / "1.styles.css").write_text("a{}", encoding="utf-8")
    monkeypatch.setattr(studio_edits.design_sites, "is_current", lambda *a, **k: True)
    with pytest.raises(EditRefused) as e:
        restore(s.vault, s.conv, 1, 2)
    assert (e.value.status, e.value.message) == (409, NOT_RESTORABLE)
    assert (s.folder / "styles.css").is_symlink() and (tmp_path / "outside.css").read_text() == "a{}"


def test_a_version_holding_a_page_under_an_old_name_is_not_restored(tmp_path):
    vault = tmp_path / "vault"
    folder = vault.resolve() / "designs" / "site"
    (folder / ".versions").mkdir(parents=True)
    (folder / ".versions" / "1.Landing.HTML").write_text("<h1>Old</h1>", encoding="utf-8")
    (folder / ".versions" / "site-1.json").write_text(json.dumps({
        "version": 1, "pages": {"Landing.HTML": "1.Landing.HTML"}, "styles": None, "tweaks": None, "changed": [],
        "added": [], "removed": [], "entry": "Landing.HTML", "by": "designer"}), encoding="utf-8")
    (folder / "index.html").write_text(LINKED.format(i="home", t="Home"), encoding="utf-8")
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    assert v.version == 2 and v.removed == ("Landing.HTML",)
    conv = SimpleNamespace(exchanges=[SimpleNamespace(outcome="done", bot="", reply="Here.", attachments=[
        {"id": "a1", "title": "Site", "path": str(folder / ".versions" / v.pages["index.html"]), "version": 2,
         "design": "site", "page": "index.html", "site": True}])])
    s = SimpleNamespace(folder=folder)
    before = _all(s)
    with pytest.raises(EditRefused) as e:
        restore(vault, conv, 1, 2)
    assert (e.value.status, e.value.message) == (409, NOT_RESTORABLE)
    assert _all(s) == before and not (folder / "Landing.HTML").exists()


def test_a_picture_one_page_writes_out_that_changes_another_page_refuses_the_restore(tmp_path):
    # Version 1: about.html shows images/photo.png, missing then; index.html embeds a picture whose slot is "photo".
    # Restoring writes that picture out as images/photo.png, so about.html would no longer render as it did.
    vault = tmp_path / "vault"
    folder = vault.resolve() / "designs" / "site"
    (folder / "images").mkdir(parents=True)
    (folder / "images" / "x.png").write_bytes(PNG)
    (folder / "about.html").write_text('<html><body><img src="images/photo.png" alt="Gone"></body></html>', encoding="utf-8")
    (folder / "index.html").write_text('<html><body><img data-zen-id="photo" src="images/x.png" alt="X"></body></html>',
                                       encoding="utf-8")
    v1 = design_sites.snapshot_site(vault, "site", None, "designer")
    assert data_uri("png", PNG) in (folder / ".versions" / v1.pages["index.html"]).read_text("utf-8")
    s = SimpleNamespace(vault=vault, folder=folder, conv=SimpleNamespace(exchanges=[]))
    _attach(s, v1, "index.html")
    (folder / "images" / "x.png").unlink()
    (folder / "index.html").write_text("<html><body><p>Later</p></body></html>", encoding="utf-8")
    _attach(s, catch_up(vault, s.conv), "index.html")
    pages = {n: (folder / n).read_bytes() for n in ("about.html", "index.html")}
    records = sorted(p.name for p in (folder / ".versions").glob("site-*.json"))
    with pytest.raises(EditRefused) as e:
        restore(vault, s.conv, 1, 2)
    assert (e.value.status, e.value.message) == (409, NOT_RESTORABLE)
    assert {n: (folder / n).read_bytes() for n in ("about.html", "index.html")} == pages  # no page written
    assert sorted(p.name for p in (folder / ".versions").glob("site-*.json")) == records


def test_a_failed_write_part_way_puts_every_file_back_and_records_nothing(tmp_path, monkeypatch):
    s = _two(tmp_path)
    before = _all(s)
    calls: list[Path] = []
    real = studio_edits._replace

    def failing(live, data):
        calls.append(live)
        if len(calls) == 2:
            raise OSError("disk full")
        real(live, data)

    monkeypatch.setattr(studio_edits, "_replace", failing)
    with pytest.raises(EditRefused) as e:
        restore(s.vault, s.conv, 1, 2)
    assert (e.value.status, e.value.message) == (409, studio_edits.NOT_SAVED)
    assert _all(s) == before  # biography.html written back, index.html put back, no copy or record
    assert len(calls) > 2


def test_a_put_back_that_fails_too_has_its_own_sentence(tmp_path, monkeypatch):
    s = _two(tmp_path)
    calls: list[Path] = []
    real = studio_edits._replace

    def failing(live, data):
        calls.append(live)
        if len(calls) >= 2:  # the second write fails, and so does putting the first back
            raise OSError("disk full")
        real(live, data)

    monkeypatch.setattr(studio_edits, "_replace", failing)
    with pytest.raises(EditRefused) as e:
        restore(s.vault, s.conv, 1, 2)
    assert (e.value.status, e.value.message) == (409, studio_edits.NOT_PUT_BACK)
    assert studio_edits.NOT_PUT_BACK == ("The design could not be saved, and some pages may still hold part of the "
                                         "change. Look at them before saving again.")
    assert sorted(p.name for p in (s.folder / ".versions").glob("site-*.json")) == ["site-1.json", "site-2.json"]


def test_a_site_restore_whose_version_cannot_be_taken_puts_every_file_back(tmp_path, monkeypatch):
    s = _two(tmp_path)
    before = _all(s)

    def refuse(*_a, **_k):
        raise design_sites.SiteRefused("no")

    monkeypatch.setattr(studio_edits.design_sites, "snapshot_site", refuse)
    with pytest.raises(EditRefused) as e:
        restore(s.vault, s.conv, 1, 2)
    assert (e.value.status, e.value.message) == (409, studio_edits.NOT_SAVED) and _all(s) == before


def test_zip_bytes_of_a_site_holds_every_page_and_the_shared_files(tmp_path):
    import io
    import zipfile

    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")},
              SITE_CSS, SITE_MANIFEST)
    (s.folder / "images").mkdir()
    (s.folder / "images" / "a.png").write_bytes(PNG)
    (s.folder / "notes.txt").write_text("not the site", encoding="utf-8")
    with zipfile.ZipFile(io.BytesIO(studio_edits.zip_bytes(s.vault, s.conv))) as z:
        got = {n: z.read(n) for n in z.namelist()}
    assert got == {n: (s.folder / n).read_bytes() for n in ("index.html", "about.html", "styles.css", "tweaks.json",
                                                            "images/a.png")}
    assert b'<link rel="stylesheet" href="styles.css">' in got["about.html"] and got["images/a.png"] == PNG


def test_zip_bytes_counts_the_shared_files_in_the_cap(tmp_path, monkeypatch):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, SITE_CSS)
    page, css = (len((s.folder / n).read_bytes()) for n in ("index.html", "styles.css"))
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", page + css - 1)
    with pytest.raises(EditRefused) as e:
        studio_edits.zip_bytes(s.vault, s.conv)
    assert (e.value.status, e.value.message) == (409, "This design is too large to export as a ZIP.")
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", page + css)  # exactly at the cap
    import io
    import zipfile
    assert sorted(zipfile.ZipFile(io.BytesIO(studio_edits.zip_bytes(s.vault, s.conv))).namelist()) == [
        "index.html", "styles.css"]


def test_zip_bytes_refuses_a_page_past_the_budget_before_reading_it(tmp_path, monkeypatch):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, SITE_CSS)
    page, css = (len((s.folder / n).read_bytes()) for n in ("index.html", "styles.css"))
    real = studio_edits.read_plain
    limits: dict[str, int | None] = {}

    def watched(p, limit=None):
        limits[p.name] = limit
        if p.name == "index.html" and studio_edits.EXPORT_MAX_BYTES < page:
            raise AssertionError("read a page past the budget")
        return real(p, limit)

    monkeypatch.setattr(studio_edits, "read_plain", watched)
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", page - 1)
    with pytest.raises(EditRefused) as e:
        studio_edits.zip_bytes(s.vault, s.conv)
    assert (e.value.status, e.value.message) == (409, "This design is too large to export as a ZIP.")
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", page + css)  # exactly at the budget: every read bounded
    assert studio_edits.zip_bytes(s.vault, s.conv)
    assert limits == {"index.html": page + css, "styles.css": css}


def test_zip_bytes_of_a_page_gone_from_the_folder_is_refused(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")})
    (s.folder / "about.html").unlink()
    with pytest.raises(EditRefused) as e:
        studio_edits.zip_bytes(s.vault, s.conv)
    assert (e.value.status, e.value.message) == (409, "Ask the Designer to show the design again.")


def _without_about(tmp_path: Path) -> SimpleNamespace:
    """Version 1: index.html and about.html; Version 2 (a catch-up): about.html removed."""
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home"), "about.html": LINKED.format(i="ab", t="About")})
    (s.folder / "about.html").unlink()
    v = catch_up(s.vault, s.conv)
    _attach(s, v, "index.html")
    return s


@pytest.mark.parametrize("error", [design_sites.SiteRefused("no"), RuntimeError("a bug")])
def test_a_restore_that_made_a_page_and_then_failed_takes_the_page_out_again(tmp_path, monkeypatch, error):
    s = _without_about(tmp_path)
    before = _all(s)
    assert not (s.folder / "about.html").exists()

    def fail(*_a, **_k):
        assert (s.folder / "about.html").exists()  # written back before the version is taken
        raise error

    monkeypatch.setattr(studio_edits.design_sites, "snapshot_site", fail)
    with pytest.raises((EditRefused, RuntimeError)) as e:
        restore(s.vault, s.conv, 1, 2)
    if isinstance(error, RuntimeError):
        assert e.value is error  # not a refusal: raised again once the files are back
    else:
        assert (e.value.status, e.value.message) == (409, studio_edits.NOT_SAVED)
    assert not (s.folder / "about.html").exists() and _all(s) == before


def _font_lib(tmp_path: Path, families=("alpha",), files=("regular.woff2",)) -> Path:
    root = tmp_path / "design-fonts"
    cat = []
    for fam in families:
        (root / fam).mkdir(parents=True)
        (root / fam / "OFL.txt").write_text("licence " + fam)
        for f in files:
            (root / fam / f).write_bytes(b"wOF2" + f.encode() + fam.encode())
        cat.append({"family": fam, "name": fam, "category": "sans", "character": "x",
                    "files": [{"file": f, "weight": "400", "style": "normal"} for f in files]})
    (root / "catalog.json").write_text(json.dumps({"families": cat}))
    return root


def _zipped_fonts(s, fonts) -> dict[str, bytes]:
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(studio_edits.zip_bytes(s.vault, s.conv, fonts))) as z:
        return {n: z.read(n) for n in z.namelist()}


def _face(ref: str) -> str:
    return '@font-face{font-family:X;src:url("zen-font:%s") format("woff2")}\n' % ref


def test_zip_bytes_carries_the_fonts_their_licences_and_rewritten_references(tmp_path):
    fonts = _font_lib(tmp_path)
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, _face("alpha/regular.woff2") + SITE_CSS, SITE_MANIFEST)
    z = _zipped_fonts(s, fonts)
    assert z["fonts/alpha/regular.woff2"] == b"wOF2regular.woff2alpha"
    assert z["fonts/alpha/OFL.txt"] == b"licence alpha"
    css = z["styles.css"].decode()
    assert 'url("fonts/alpha/regular.woff2")' in css and "zen-font:" not in css
    assert 'href="styles.css"' in z["index.html"].decode()


def test_zip_bytes_rewrites_a_page_whose_own_style_holds_a_font(tmp_path):
    fonts = _font_lib(tmp_path)
    page = '<html><head><style>' + _face("alpha/regular.woff2") + '</style></head><body>x</body></html>'
    s = _site(tmp_path, {"index.html": page})
    z = _zipped_fonts(s, fonts)
    assert 'url("fonts/alpha/regular.woff2")' in z["index.html"].decode() and "fonts/alpha/OFL.txt" in z


def test_zip_bytes_leaves_unusable_and_past_the_cap_references_as_written(tmp_path):
    fonts = _font_lib(tmp_path, families=("a1", "a2", "a3", "a4"))
    css = _face("a1/regular.woff2") + _face("../x") + _face("nope/regular.woff2") + _face("a2/regular.woff2") \
        + _face("a3/regular.woff2") + _face("a4/regular.woff2")
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, css)
    z = _zipped_fonts(s, fonts)
    out = z["styles.css"].decode()
    assert {n for n in z if n.startswith("fonts/") and n.endswith(".woff2")} == {f"fonts/a{i}/regular.woff2" for i in (1, 2, 3)}
    assert 'zen-font:a4/regular.woff2' in out and 'zen-font:nope/regular.woff2' in out and 'zen-font:../x' in out
    assert 'fonts/a3/regular.woff2' in out


def test_zip_bytes_leaves_a_family_out_when_its_licence_cannot_be_read(tmp_path):
    fonts = _font_lib(tmp_path)
    (fonts / "alpha" / "OFL.txt").unlink()
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, _face("alpha/regular.woff2"))
    z = _zipped_fonts(s, fonts)
    assert not [n for n in z if n.startswith("fonts/")] and "zen-font:alpha/regular.woff2" in z["styles.css"].decode()


def test_zip_bytes_counts_fonts_toward_the_size_cap(tmp_path, monkeypatch):
    fonts = _font_lib(tmp_path)
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, _face("alpha/regular.woff2"))
    total = sum(len(b) for b in _zipped_fonts(s, fonts).values())
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", total)
    assert "fonts/alpha/OFL.txt" in _zipped_fonts(s, fonts)  # exactly at the cap
    monkeypatch.setattr(studio_edits, "EXPORT_MAX_BYTES", total - 1)
    with pytest.raises(EditRefused):
        studio_edits.zip_bytes(s.vault, s.conv, fonts)


def test_zip_bytes_without_a_font_library_is_unchanged(tmp_path):
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, _face("alpha/regular.woff2"))
    assert "zen-font:alpha/regular.woff2" in _zipped_fonts(s, None)["styles.css"].decode()


def test_zip_bytes_ignores_a_commented_out_style_and_rewrites_the_real_one(tmp_path):
    fonts = _font_lib(tmp_path, families=("alpha", "beta"))
    page = ('<html><head><!-- <style>' + _face("beta/regular.woff2") + '</style> -->'
            '<style>' + _face("alpha/regular.woff2") + '</style></head><body>x</body></html>')
    s = _site(tmp_path, {"index.html": page})
    z = _zipped_fonts(s, fonts)
    out = z["index.html"].decode()
    assert "fonts/alpha/regular.woff2" in z and "fonts/beta/regular.woff2" not in z
    assert 'url("fonts/alpha/regular.woff2")' in out and 'url("zen-font:beta/regular.woff2")' in out


def test_zip_bytes_leaves_a_family_out_when_its_licence_is_empty(tmp_path):
    fonts = _font_lib(tmp_path)
    (fonts / "alpha" / "OFL.txt").write_text("")
    s = _site(tmp_path, {"index.html": LINKED.format(i="home", t="Home")}, _face("alpha/regular.woff2"))
    z = _zipped_fonts(s, fonts)
    assert not [n for n in z if n.startswith("fonts/")]
