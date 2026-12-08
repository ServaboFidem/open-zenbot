"""Site versions: records of numbered page copies (`src/harness/design_sites.py`)."""
import json
import os
from pathlib import Path

import pytest

from src.harness import design_sites, design_studio
from src.harness.conversations import Conversation, Exchange


def _site(vault: Path, pages: dict[str, str], styles: str | None = None, tweaks: str | None = None, slug="site") -> Path:
    f = vault / "designs" / slug
    f.mkdir(parents=True, exist_ok=True)
    for name, text in pages.items():
        (f / name).write_text(text, encoding="utf-8")
    if styles is not None:
        (f / "styles.css").write_text(styles, encoding="utf-8")
    if tweaks is not None:
        (f / "tweaks.json").write_text(tweaks, encoding="utf-8")
    return f


def _can_link(tmp_path: Path) -> bool:
    try:
        (tmp_path / "probe-target").write_text("x")
        (tmp_path / "probe-link").symlink_to(tmp_path / "probe-target")
        return True
    except (OSError, NotImplementedError):
        return False


def test_pages_are_lower_case_html_files_directly_in_the_folder(vault):
    f = _site(vault, {"index.html": "<p>a</p>", "about.html": "<p>b</p>"})
    (f / "Notes.HTML").write_text("x")
    (f / "readme.txt").write_text("x")
    (f / "sub").mkdir()
    (f / "sub" / "deep.html").write_text("x")
    assert design_sites.pages_of(f) == ["about.html", "index.html"]


def test_entry_is_index_else_the_first_by_name():
    assert design_sites.entry_of(["about.html", "index.html"]) == "index.html"
    assert design_sites.entry_of(["work.html", "about.html"]) == "about.html"


def test_twenty_one_pages_are_refused(vault):
    f = _site(vault, {f"p{i:02}.html": "x" for i in range(21)})
    with pytest.raises(design_sites.SiteRefused, match="20 pages"):
        design_sites.pages_of(f)


def test_a_hard_linked_page_is_refused(vault):
    f = _site(vault, {"index.html": "x"})
    os.link(f / "index.html", f / "copy.html")
    with pytest.raises(design_sites.SiteRefused):
        design_sites.pages_of(f)


def test_a_first_version_copies_every_page_and_the_shared_files(vault):
    _site(vault, {"index.html": "<p>a</p>", "about.html": "<p>b</p>"}, styles=":root {\n  --a: 1px;\n}\n", tweaks='{"tweaks": []}')
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    assert v.version == 1 and v.pages == {"about.html": "1.about.html", "index.html": "1.index.html"}
    assert v.styles == "1.styles.css" and v.tweaks == "1.tweaks.json" and v.entry == "index.html" and v.by == "designer"
    rec = json.loads((vault / "designs/site/.versions/site-1.json").read_text())
    assert rec == {"version": 1, "pages": v.pages, "styles": "1.styles.css", "tweaks": "1.tweaks.json",
                   "changed": [], "added": ["about.html", "index.html"], "removed": [], "entry": "index.html", "by": "designer"}
    assert (vault / "designs/site/.versions/1.styles.css").read_text() == ":root {\n  --a: 1px;\n}\n"


def test_one_changed_page_makes_one_copy_and_the_others_are_reused(vault):
    f = _site(vault, {"index.html": "a", "about.html": "b"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    (f / "about.html").write_text("b2")
    v = design_sites.snapshot_site(vault, "site", None, "you")
    assert v.version == 2 and v.pages == {"about.html": "2.about.html", "index.html": "1.index.html"}
    assert v.changed == ("about.html",) and v.added == () and v.removed == ()


def test_nothing_changed_makes_no_version(vault):
    _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    assert design_sites.snapshot_site(vault, "site", None, "designer") is None
    assert not (vault / "designs/site/.versions/site-2.json").exists()


def test_a_removed_page_and_an_added_page(vault):
    f = _site(vault, {"index.html": "a", "old.html": "b"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    (f / "old.html").unlink()
    (f / "new.html").write_text("c")
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    assert v.added == ("new.html",) and v.removed == ("old.html",) and "old.html" not in v.pages


def test_a_changed_shared_file_is_named_in_changed(vault):
    f = _site(vault, {"index.html": "a"}, styles="x{}")
    design_sites.snapshot_site(vault, "site", None, "designer")
    (f / "styles.css").write_text("y{}")
    v = design_sites.snapshot_site(vault, "site", None, "you")
    assert v.styles == "2.styles.css" and v.changed == ("styles.css",)


def test_numbers_never_go_back_past_a_broken_record(vault):
    _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    (vault / "designs/site/.versions/site-7.json").write_text("not json")
    (vault / "designs/site/index.html").write_text("b")
    assert design_sites.snapshot_site(vault, "site", None, "designer").version == 8
    assert [v.version for v in design_sites.read_records(vault / "designs/site")] == [1, 8]


def test_a_record_name_with_a_leading_zero_is_not_a_record(vault):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    good = json.loads((f / ".versions/site-1.json").read_text())
    (f / ".versions/site-01.json").write_text(json.dumps(good))  # a second file for number 1
    (f / ".versions/site-0.json").write_text(json.dumps({**good, "version": 0}))
    (f / ".versions/site-09.json").write_text(json.dumps({**good, "version": 9}))
    assert [v.version for v in design_sites.read_records(f)] == [1]
    assert design_sites.next_version(f) == 2


def test_a_record_already_at_the_name_is_never_overwritten(vault, monkeypatch):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    before = (f / ".versions/site-1.json").read_bytes()
    (f / "index.html").write_text("b")
    monkeypatch.setattr(design_sites, "next_version", lambda folder: 1)
    with pytest.raises(design_sites.SiteRefused):
        design_sites.snapshot_site(vault, "site", None, "designer")
    assert (f / ".versions/site-1.json").read_bytes() == before


@pytest.mark.parametrize("edit", [
    {"version": 9},  # a version that is not the file's number
    {"version": 2, "pages": {"index.html": "1.other.html"}},  # a page copy named for another page
    {"version": 2, "entry": "nope.html"},  # an entry that is no page of the record
    {"version": 2, "styles": "1.tweaks.json"},  # a styles copy named for another shared file
], ids=["version", "page-copy", "entry", "styles-copy"])
def test_records_failing_the_shape_check_are_left_out(vault, edit):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    good = json.loads((f / ".versions/site-1.json").read_text())
    (f / ".versions/site-2.json").write_text(json.dumps({**good, **edit}))  # every other field as good
    assert [v.version for v in design_sites.read_records(f)] == [1]


def test_is_current_tells_a_resized_file_without_reading_it_whole(vault, monkeypatch):
    f = _site(vault, {"index.html": "<p>a</p>"}, styles="p{}")
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    assert design_sites.is_current(vault, "site", v)
    real = design_sites.read_plain
    seen: list[tuple[str, int | None]] = []

    def watched(p, limit=None):
        seen.append((p.parent.name, limit))
        if p.parent == f and limit is None:
            raise AssertionError(f"read {p.name} whole")
        return real(p, limit)

    monkeypatch.setattr(design_sites, "read_plain", watched)
    (f / "styles.css").write_text("p{}" * 1000)  # a shared file of another size: not read at all
    assert not design_sites.is_current(vault, "site", v)
    assert ("site", None) not in seen
    (f / "styles.css").write_text("p{}")
    monkeypatch.setattr(design_sites, "BRIDGE_MAX_BYTES", 10)
    (f / "index.html").write_text("<p>" + "a" * 1000 + "</p>")  # past its copy and the budget: a bounded read only
    assert not design_sites.is_current(vault, "site", v)


def test_styles_over_200000_characters_or_holding_a_style_close_tag_are_refused(vault):
    _site(vault, {"index.html": "a"}, styles="a" * 200_001)
    with pytest.raises(design_sites.SiteRefused, match="200,000"):
        design_sites.snapshot_site(vault, "site", None, "designer")
    _site(vault, {"index.html": "a"}, styles="p{} </STYLE><script>x</script>", slug="s2")
    with pytest.raises(design_sites.SiteRefused):
        design_sites.snapshot_site(vault, "s2", None, "designer")


def test_a_linked_shared_file_or_versions_folder_is_refused(vault, tmp_path):
    if not _can_link(tmp_path):
        pytest.skip("symlinks are not allowed here")
    f = _site(vault, {"index.html": "a"})
    (tmp_path / "x.css").write_text("p{}")
    (f / "styles.css").symlink_to(tmp_path / "x.css")
    with pytest.raises(design_sites.SiteRefused):
        design_sites.snapshot_site(vault, "site", None, "designer")
    g = _site(vault, {"index.html": "a"}, slug="s2")
    (tmp_path / "v").mkdir()
    (g / ".versions").symlink_to(tmp_path / "v", target_is_directory=True)
    with pytest.raises(design_sites.SiteRefused):
        design_sites.snapshot_site(vault, "s2", None, "designer")
    assert not list((tmp_path / "v").iterdir())


def test_is_current_follows_every_page_and_shared_file(vault):
    f = _site(vault, {"index.html": "a", "about.html": "b"}, styles="x{}")
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    assert design_sites.is_current(vault, "site", v)
    (f / "styles.css").write_text("y{}")
    assert not design_sites.is_current(vault, "site", v)
    (f / "styles.css").write_text("x{}")
    (f / "extra.html").write_text("c")
    assert not design_sites.is_current(vault, "site", v)


def test_change_lines():
    def mk(**kw):
        base = {"version": 2, "pages": {}, "styles": None, "tweaks": None, "changed": (), "added": (), "removed": (),
                "entry": "index.html", "by": "you"}
        return design_sites.SiteVersion(**{**base, **kw})
    assert design_sites.change_line(mk(version=1, added=("index.html",))) == "new site"
    assert design_sites.change_line(mk(added=("biography.html",))) == "added biography.html"
    assert design_sites.change_line(mk(changed=("index.html",))) == "changed index.html"
    assert design_sites.change_line(mk(changed=("a.html", "b.html", "c.html"))) == "changed 3 pages"
    assert design_sites.change_line(mk(changed=("a.html", "styles.css"))) == "changed 2 files"
    assert design_sites.change_line(mk(changed=("index.html",), added=("x.html",))) == "changed index.html, added x.html"
    assert design_sites.change_line(mk(by="restore", restored=2)) == "restored Version 2"


def test_record_omits_att_ids_and_page_and_restored_only_when_set():
    v = design_sites.SiteVersion(3, {"index.html": "1.index.html"}, None, None, (), (), (), "index.html", "restore",
                                 restored=1, att_ids=("a",), page="index.html")
    assert v.att_id == "a" and v.record()["restored"] == 1 and "att_ids" not in v.record() and "page" not in v.record()
    plain = design_sites.SiteVersion(1, {}, None, None, (), (), (), "index.html", "you")
    assert plain.att_id == "" and "restored" not in plain.record()


def test_a_shared_file_added_or_removed_is_named(vault):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    (f / "styles.css").write_text("x{}")
    v = design_sites.snapshot_site(vault, "site", None, "you")
    assert v.added == ("styles.css",) and design_sites.change_line(v) == "added styles.css"
    (f / "styles.css").unlink()
    v = design_sites.snapshot_site(vault, "site", None, "you")
    assert v.removed == ("styles.css",) and design_sites.change_line(v) == "removed styles.css"


def test_a_record_with_an_unhashable_entry_is_left_out(vault):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    good = json.loads((f / ".versions/site-1.json").read_text())
    for n, entry in ((2, []), (3, {})):
        (f / f".versions/site-{n}.json").write_text(json.dumps({**good, "version": n, "entry": entry}))
    assert [v.version for v in design_sites.read_records(f)] == [1]
    (f / "index.html").write_text("b")
    assert design_sites.snapshot_site(vault, "site", None, "you").version == 4


def test_odd_record_names_are_ignored(vault):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    (f / f".versions/site-{'9' * 200}.json").write_text("{}")
    (f / ".versions/site-\u0663.json").write_text("{}")
    assert design_sites.next_version(f) == 2
    (f / "index.html").write_text("b")
    assert design_sites.snapshot_site(vault, "site", None, "you").version == 2


# ---- history: old per-file attachments become site versions -------------------------------------------


def _att(vault: Path, slug: str, name: str, text: str, att_id: str) -> dict:
    """Write designs/<slug>/<name> and attach it as the old per-file way did: a numbered copy."""
    f = vault / "designs" / slug
    f.mkdir(parents=True, exist_ok=True)
    (f / name).write_text(text, encoding="utf-8")
    copy = design_studio.snapshot(vault, f / name)
    assert copy is not None
    return {"id": att_id, "title": name, "path": str(copy)}


def _ex(*atts: dict, bot: str = "", outcome: str = "done", reply: str = "") -> Exchange:
    return Exchange(user="", outcome=outcome, bot=bot, reply=reply, attachments=list(atts))


def _conv(*exchanges: Exchange) -> Conversation:
    return Conversation(owner="designer", exchanges=list(exchanges))


def _owners_example(vault: Path) -> Conversation:
    return _conv(_ex(_att(vault, "site", "index.html", "one", "a1")),
                 _ex(_att(vault, "site", "index.html", "two", "a2")),
                 _ex(_att(vault, "site", "index.html", "three", "a3")),
                 _ex(_att(vault, "site", "biography.html", "bio", "a4")))


def test_the_owners_example_becomes_four_site_versions_and_the_next_change_is_five(vault):
    conv = _owners_example(vault)
    hist = design_sites.history(vault, "site", conv)
    assert [v.version for v in hist] == [1, 2, 3, 4]
    assert hist[3].pages == {"index.html": "3.index.html", "biography.html": "1.biography.html"}
    assert design_sites.change_line(hist[3]) == "added biography.html" and hist[3].page == "biography.html"
    assert design_sites.change_line(hist[1]) == "changed index.html"
    assert [v.att_id for v in hist] == ["a1", "a2", "a3", "a4"]
    assert not list((vault / "designs/site/.versions").glob("site-*.json"))  # reading wrote nothing
    (vault / "designs/site/index.html").write_text("changed")
    v = design_sites.snapshot_site(vault, "site", conv, "you")
    assert v.version == 5 and len(design_sites.read_records(vault / "designs/site")) == 5


def test_the_numbers_history_answers_are_the_same_before_and_after_the_records_are_built(vault):
    conv = _owners_example(vault)
    before = design_sites.history(vault, "site", conv)
    (vault / "designs/site/index.html").write_text("changed")
    design_sites.snapshot_site(vault, "site", conv, "you")
    after = design_sites.history(vault, "site", conv)
    assert [v.version for v in after] == [1, 2, 3, 4, 5]
    for b, a in zip(before, after):
        assert (b.version, b.pages, b.changed, b.added, b.entry, b.by, b.att_ids, b.page) == \
               (a.version, a.pages, a.changed, a.added, a.entry, a.by, a.att_ids, a.page)


def test_a_first_attachment_of_biography_alone_is_a_version_with_only_it(vault):
    f = vault / "designs/site"
    f.mkdir(parents=True)
    (f / "index.html").write_text("never attached")
    conv = _conv(_ex(_att(vault, "site", "biography.html", "bio", "a1")))
    assert design_sites.history(vault, "site", conv)[0].pages == {"biography.html": "1.biography.html"}


def test_a_page_never_attached_first_shows_as_added_in_the_next_version_taken(vault):
    f = vault / "designs/site"
    f.mkdir(parents=True)
    (f / "index.html").write_text("never attached")
    conv = _conv(_ex(_att(vault, "site", "biography.html", "bio", "a1")))
    v = design_sites.snapshot_site(vault, "site", conv, "catch_up")
    assert v.version == 2 and "index.html" in v.added and "biography.html" not in v.added


def test_the_same_copy_attached_again_is_the_same_version_under_its_latest_attachment(vault):
    a1 = _att(vault, "site", "index.html", "one", "a1")
    a2 = _att(vault, "site", "index.html", "one", "a2")
    assert a1["path"] == a2["path"]
    hist = design_sites.history(vault, "site", _conv(_ex(a1), _ex(a2)))
    assert len(hist) == 1 and hist[0].att_ids == ("a1", "a2") and hist[0].att_id == "a2"


def test_a_redo_that_goes_back_to_an_earlier_copy_is_a_new_version(vault):
    conv = _conv(_ex(_att(vault, "site", "index.html", "one", "a1")),
                 _ex(_att(vault, "site", "index.html", "two", "a2"), bot="copywriter"),
                 _ex(_att(vault, "site", "index.html", "one", "a3")))
    hist = design_sites.history(vault, "site", conv)
    assert [v.by for v in hist] == ["designer", "copywriter", "designer"]
    assert [v.pages["index.html"] for v in hist] == ["1.index.html", "2.index.html", "3.index.html"]


def test_who_made_each_old_version(vault):
    conv = _conv(_ex(_att(vault, "site", "index.html", "1", "a1")),
                 _ex(_att(vault, "site", "index.html", "2", "a2"), bot="copywriter"),
                 _ex(_att(vault, "site", "index.html", "3", "a3"), outcome="edit", reply="You changed 1 text."),
                 _ex(_att(vault, "site", "index.html", "4", "a4"), outcome="edit",
                     reply="Changes the Designer had not shown are now Version 4."),
                 _ex(_att(vault, "site", "index.html", "5", "a5"), outcome="edit", reply="You restored Version 1 as Version 5."))
    assert [v.by for v in design_sites.history(vault, "site", conv)] == ["designer", "copywriter", "you", "catch_up", "restore"]


def test_an_old_upper_case_page_still_has_its_history(vault):
    conv = _conv(_ex(_att(vault, "site", "Landing.HTML", "1", "a1")), _ex(_att(vault, "site", "Landing.HTML", "2", "a2")))
    hist = design_sites.history(vault, "site", conv)
    assert [v.pages for v in hist] == [{"Landing.HTML": "1.Landing.HTML"}, {"Landing.HTML": "2.Landing.HTML"}]


def test_two_designs_in_one_old_conversation_keep_their_own_numbers(vault):
    conv = _conv(_ex(_att(vault, "a", "index.html", "1", "a1")), _ex(_att(vault, "a", "index.html", "2", "a2")),
                 _ex(_att(vault, "b", "index.html", "1", "b1")))
    assert design_sites.designs_of(vault, conv) == ["a", "b"]
    assert [v.version for v in design_sites.history(vault, "a", conv)] == [1, 2]
    slug, v = design_sites.newest(vault, conv)
    assert (slug, v.version) == ("b", 1)
    conv.exchanges.append(_ex(_att(vault, "a", "index.html", "3", "a3")))  # attaching a again moves it last
    assert design_sites.designs_of(vault, conv) == ["b", "a"]
    assert design_sites.newest(vault, conv)[0] == "a"


def test_records_win_once_written_and_site_attachments_name_their_version(vault):
    conv = _conv(_ex(_att(vault, "site", "index.html", "one", "a1")))
    (vault / "designs/site/about.html").write_text("about")
    v = design_sites.snapshot_site(vault, "site", conv, "designer")
    assert v.version == 2
    copy = vault / "designs/site/.versions" / v.pages["about.html"]
    conv.exchanges.append(_ex({"id": "s2", "title": "about.html", "path": str(copy),
                               "site": True, "version": 2, "design": "site", "page": "about.html"}))
    hist = design_sites.history(vault, "site", conv)
    assert [x.version for x in hist] == [1, 2]
    assert hist[0].att_ids == ("a1",)
    assert hist[1].att_id == "s2" and hist[1].page == "about.html"
    assert design_sites.designs_of(vault, conv) == ["site"]
    assert design_sites.newest(vault, conv)[1].version == 2


def test_a_site_attachment_of_another_design_or_an_unknown_version_names_nothing(vault):
    conv = _conv(_ex(_att(vault, "site", "index.html", "one", "a1")))
    conv.exchanges.append(_ex({"id": "x", "title": "t", "path": "p", "site": True, "version": 9, "design": "site", "page": "index.html"},
                              {"id": "y", "title": "t", "path": "p", "site": True, "version": 1, "design": "other", "page": "index.html"}))
    hist = design_sites.history(vault, "site", conv)
    assert [v.att_ids for v in hist] == [("a1",)]


def test_a_history_with_no_conversation_or_no_attachments_is_empty(vault):
    assert design_sites.derive(vault, "site", None) == []
    assert design_sites.designs_of(vault, _conv(_ex())) == []
    assert design_sites.newest(vault, _conv(_ex())) is None


def test_a_mixed_old_design_keeps_its_numbers_and_the_legacy_page_is_removed_from_the_next_version(vault):
    conv = _conv(_ex(_att(vault, "site", "Landing.HTML", "1", "a1")), _ex(_att(vault, "site", "Landing.HTML", "2", "a2")),
                 _ex(_att(vault, "site", "index.html", "idx", "a3")))
    before = design_sites.history(vault, "site", conv)
    assert [v.version for v in before] == [1, 2, 3]
    (vault / "designs/site/index.html").write_text("changed")
    v = design_sites.snapshot_site(vault, "site", conv, "you")
    assert v.version == 4 and v.pages == {"index.html": "2.index.html"} and "Landing.HTML" in v.removed
    after = design_sites.history(vault, "site", conv)
    assert [x.version for x in after] == [1, 2, 3, 4]
    for b, a in zip(before, after):
        assert (b.version, b.pages, b.by, b.att_ids, b.page) == (a.version, a.pages, a.by, a.att_ids, a.page)
    assert (vault / "designs/site/Landing.HTML").read_text() == "2"  # the legacy file is never touched


def test_a_derived_map_of_twenty_one_pages_is_still_written(vault):
    conv = _conv(*[_ex(_att(vault, "site", f"p{i:02}.html", "x", f"a{i}")) for i in range(21)])
    for p in (vault / "designs/site").glob("p*.html"):
        if p.name == "p20.html":
            p.unlink()
    (vault / "designs/site/p00.html").write_text("changed")
    v = design_sites.snapshot_site(vault, "site", conv, "you")
    assert v.version == 22
    assert [r.version for r in design_sites.read_records(vault / "designs/site")] == list(range(1, 23))
    assert len(design_sites.read_records(vault / "designs/site")[20].pages) == 21


_BAD_NAMES = ["a:b.html", "C:x.html", "a\nb.html", "a\rb.html", "CON.html", "com1.htm", "NUL.html", ".x.html", "x .html",
              "a|b.html", 'a"b.html', "a/b.html", "a\b.html", "a\x7fb.html", ("x" * 250) + ".html"]


@pytest.mark.parametrize("name", _BAD_NAMES)
def test_a_record_with_an_unsafe_page_name_fails_the_shape_check(name):
    copy = f"1.{name}"
    rec = {"version": 1, "pages": {name: copy}, "styles": None, "tweaks": None, "changed": [], "added": [name],
           "removed": [], "entry": name, "by": "designer"}
    assert not design_sites.page_name_ok(name)
    assert design_sites._shape_ok(1, rec) is None


@pytest.mark.parametrize("name", ["Landing.HTML", "index.htm", "My Page.html", "con-x.html", "a.b.html"])
def test_legacy_names_that_are_real_file_names_pass(name):
    assert design_sites.page_name_ok(name)


def test_an_attachment_whose_name_no_record_could_hold_is_no_page_and_leaves_no_gap(vault, monkeypatch):
    conv = _conv(_ex(_att(vault, "site", "index.html", "one", "a1")),
                 _ex(_att(vault, "site", "about.html", "bad", "a2")),
                 _ex(_att(vault, "site", "index.html", "two", "a3")))
    real = design_studio.revision_of

    def fake(root, path):
        rev = real(root, path)
        return (rev[0], rev[1], "CON.html") if rev and rev[2] == "about.html" else rev
    monkeypatch.setattr(design_studio, "revision_of", fake)
    before = design_sites.history(vault, "site", conv)
    assert [v.version for v in before] == [1, 2]
    (vault / "designs/site/index.html").write_text("changed")
    v = design_sites.snapshot_site(vault, "site", conv, "you")
    assert v.version == 3
    after = design_sites.history(vault, "site", conv)
    assert [x.version for x in after] == [1, 2, 3]
    assert [(b.pages, b.att_ids) for b in before] == [(a.pages, a.att_ids) for a in after[:2]]


# ---- the served page and the site's tweaks -------------------------------------------------------------

_MANIFEST = json.dumps({"tweaks": [{"var": "--b", "label": "B", "type": "color"}]})


def test_a_style_sheet_closing_a_style_tag_is_refused_when_a_version_is_taken(vault):
    _site(vault, {"index.html": "<p>a</p>"}, styles="p{} </STYLE><script>x</script>")
    with pytest.raises(design_sites.SiteRefused, match="closing style tag"):
        design_sites.snapshot_site(vault, "site", None, design_sites.BY_DESIGNER)


def test_the_served_page_inlines_only_the_exact_style_sheet_link(vault):
    page = ('<head><link rel="stylesheet" href="styles.css"><link rel="stylesheet" href="./styles.css">'
            '<link rel="icon" href="styles.css"></head><body></body>')
    _site(vault, {"index.html": page}, styles="p{color:red}")
    v = design_sites.snapshot_site(vault, "site", None, design_sites.BY_DESIGNER)
    out = design_sites.page_html(vault, "site", v, "index.html", bridge=False).decode()
    assert out.count("<style data-zen-site>p{color:red}</style>") == 1
    assert 'href="./styles.css"' in out and 'rel="icon"' in out and "data-zen-bridge" not in out


def test_a_link_stays_when_the_version_has_no_style_sheet(vault):
    page = '<head><link rel="stylesheet" href="styles.css"></head><body></body>'
    _site(vault, {"index.html": page})
    v = design_sites.snapshot_site(vault, "site", None, design_sites.BY_DESIGNER)
    out = design_sites.page_html(vault, "site", v, "index.html", bridge=True).decode()
    assert '<link rel="stylesheet" href="styles.css">' in out and "data-zen-site" not in out


def test_the_bridge_goes_in_only_below_the_cap_after_inlining(vault):
    styles = "a" * 199_000
    link = '<link rel="stylesheet" href="styles.css">'
    cap = design_studio.BRIDGE_MAX_BYTES
    small = _site(vault, {"index.html": link + "x" * (4_000_000 - len(link))}, styles=styles, slug="small")
    big = _site(vault, {"index.html": link + "x" * (cap - 1_000 - len(link))}, styles=styles, slug="big")
    vs = design_sites.snapshot_site(vault, "small", None, design_sites.BY_DESIGNER)
    vb = design_sites.snapshot_site(vault, "big", None, design_sites.BY_DESIGNER)
    assert b"data-zen-bridge" in design_sites.page_html(vault, "small", vs, "index.html", bridge=True)
    out = design_sites.page_html(vault, "big", vb, "index.html", bridge=True)
    assert len(out) > cap and b"data-zen-bridge" not in out
    assert small.is_dir() and big.is_dir()


def test_a_page_not_in_the_version_is_a_key_error(vault):
    _site(vault, {"index.html": "<p>a</p>"})
    v = design_sites.snapshot_site(vault, "site", None, design_sites.BY_DESIGNER)
    with pytest.raises(KeyError):
        design_sites.page_html(vault, "site", v, "missing.html", bridge=True)


def test_a_copy_that_cannot_be_read_is_refused(vault):
    f = _site(vault, {"index.html": "<p>a</p>"})
    v = design_sites.snapshot_site(vault, "site", None, design_sites.BY_DESIGNER)
    (f / ".versions" / v.pages["index.html"]).unlink()
    with pytest.raises(design_sites.SiteRefused):
        design_sites.page_html(vault, "site", v, "index.html", bridge=False)


_INLINE = ('<html><head><style data-zen-tweaks>\n:root {\n  --a: #111111;\n}\n</style>'
           '<script type="application/json" data-zen-tweaks>'
           '{"tweaks": [{"var": "--a", "label": "A", "type": "color"}]}</script></head><body></body></html>')


def test_live_knobs_prefer_the_style_sheet_once_it_holds_a_block(vault):
    f = _site(vault, {"index.html": _INLINE}, styles=":root {\n  --b: #222222;\n}\n", tweaks=_MANIFEST)
    where, found = design_sites.live_knobs(f, ["index.html"])
    assert where == "styles" and [k.var for k in found] == ["--b"]


def test_an_old_page_keeps_its_inline_knobs_without_a_style_sheet(vault):
    f = _site(vault, {"index.html": _INLINE, "about.html": "<p>b</p>"})
    where, found = design_sites.live_knobs(f, ["about.html", "index.html"])
    assert where == "inline" and [k.var for k in found] == ["--a"]
    f2 = _site(vault, {"about.html": "<p>b</p>"}, styles="p{}", tweaks=_MANIFEST, slug="other")
    assert design_sites.live_knobs(f2, ["about.html"]) == ("inline", [])


def test_a_plain_attachment_made_after_records_exist_is_in_no_version(vault):
    conv = _owners_example(vault)
    design_sites.snapshot_site(vault, "site", conv, "you")  # builds the records from the old attachments
    before = design_sites.history(vault, "site", conv)
    late = _att(vault, "site", "index.html", "a copy no record holds", "late")  # a plain copy made afterwards
    conv.exchanges.append(_ex(late))
    after = design_sites.history(vault, "site", conv)
    assert [(v.version, v.att_ids, v.page) for v in after] == [(v.version, v.att_ids, v.page) for v in before]
    assert "late" not in {i for v in after for i in v.att_ids}


def test_a_record_name_over_the_version_cap_does_not_count(vault):
    f = _site(vault, {"index.html": "<p>a</p>"})
    assert design_sites.snapshot_site(vault, "site", None, "designer").version == 1
    (f / ".versions" / "site-999999999.json").write_text("{}", encoding="utf-8")
    assert design_sites.next_version(f) == 2
    (f / "index.html").write_text("<p>b</p>", encoding="utf-8")
    assert design_sites.snapshot_site(vault, "site", None, "designer").version == 2
    assert [v.version for v in design_sites.read_records(f)] == [1, 2]


def test_a_version_number_over_the_cap_is_refused(vault):
    f = _site(vault, {"index.html": "<p>a</p>"})
    assert design_sites.snapshot_site(vault, "site", None, "designer").version == 1
    (f / ".versions" / "site-999999.json").write_text("{}", encoding="utf-8")  # the cap itself still counts
    (f / "index.html").write_text("<p>b</p>", encoding="utf-8")
    with pytest.raises(design_sites.SiteRefused) as e:
        design_sites.snapshot_site(vault, "site", None, "designer")
    assert str(e.value) == "This design has too many versions"
    assert not (f / ".versions" / "site-1000000.json").exists()


# ---- fonts in a served page -----------------------------------------------------------------------------


def _font_lib(tmp_path: Path) -> Path:
    root = tmp_path / "design-fonts"
    (root / "alpha").mkdir(parents=True)
    (root / "alpha" / "OFL.txt").write_text("licence")
    (root / "alpha" / "regular.woff2").write_bytes(b"wOF2" + b"a" * 40)
    (root / "catalog.json").write_text(json.dumps({"families": [{
        "family": "alpha", "name": "Alpha", "category": "sans", "character": "plain",
        "files": [{"file": "regular.woff2", "weight": "400", "style": "normal"}]}]}))
    return root


FACE = '@font-face{font-family:A;src:url("zen-font:alpha/regular.woff2")}'
LINKED = '<html><head><link rel="stylesheet" href="styles.css"></head><body>hi</body></html>'


def test_a_served_page_carries_its_fonts_and_the_copy_does_not(vault, tmp_path):
    _site(vault, {"index.html": LINKED}, styles=FACE)
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    out = design_sites.page_html(vault, "site", v, "index.html", bridge=False, fonts=_font_lib(tmp_path))
    assert b"data:font/woff2;base64," in out and b"zen-font:" not in out
    held = (vault / "designs" / "site" / ".versions" / v.styles).read_text()
    assert "zen-font:" in held and "base64" not in held
    assert b"zen-font:" in design_sites.page_html(vault, "site", v, "index.html", bridge=False)


def test_an_old_page_with_its_own_style_gets_its_fonts(vault, tmp_path):
    page = f"<html><head><style>{FACE}</style></head><body>hi</body></html>"
    _site(vault, {"index.html": page})
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    out = design_sites.page_html(vault, "site", v, "index.html", bridge=False, fonts=_font_lib(tmp_path))
    assert b"data:font/woff2;base64," in out and b"zen-font:" not in out


def test_fonts_never_cost_the_bridge(vault, tmp_path):
    filler = "x" * (design_studio.BRIDGE_MAX_BYTES - len(LINKED) - len(FACE) - 30)
    _site(vault, {"index.html": LINKED.replace("hi", filler)}, styles=FACE)
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    out = design_sites.page_html(vault, "site", v, "index.html", bridge=True, fonts=_font_lib(tmp_path))
    assert b"data-zen-bridge" in out and len(out) > design_studio.BRIDGE_MAX_BYTES - 10_000
    assert b"data:font/woff2" not in out


def test_a_font_gone_from_the_library_still_serves_the_page(vault, tmp_path):
    _site(vault, {"index.html": LINKED}, styles=FACE)
    v = design_sites.snapshot_site(vault, "site", None, "designer")
    out = design_sites.page_html(vault, "site", v, "index.html", bridge=False, fonts=tmp_path / "missing")
    assert b"zen-font:alpha/regular.woff2" in out
