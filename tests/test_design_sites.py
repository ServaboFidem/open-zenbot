"""Site versions: records of numbered page copies (`src/harness/design_sites.py`)."""
import json
import os
from pathlib import Path

import pytest

from src.harness import design_sites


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


def test_a_record_already_at_the_name_is_never_overwritten(vault, monkeypatch):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    before = (f / ".versions/site-1.json").read_bytes()
    (f / "index.html").write_text("b")
    monkeypatch.setattr(design_sites, "next_version", lambda folder: 1)
    with pytest.raises(design_sites.SiteRefused):
        design_sites.snapshot_site(vault, "site", None, "designer")
    assert (f / ".versions/site-1.json").read_bytes() == before


def test_records_failing_the_shape_check_are_left_out(vault):
    f = _site(vault, {"index.html": "a"})
    design_sites.snapshot_site(vault, "site", None, "designer")
    good = json.loads((f / ".versions/site-1.json").read_text())
    for n, edit in ((2, {"version": 9}), (3, {"pages": {"index.html": "1.other.html"}}), (4, {"entry": "nope.html"}),
                    (5, {"styles": "1.tweaks.json"}), (6, {"pages": {f"p{i}.html": f"1.p{i}.html" for i in range(21)}, "entry": "p0.html"})):
        (f / f".versions/site-{n}.json").write_text(json.dumps({**good, **edit}))
    assert [v.version for v in design_sites.read_records(f)] == [1]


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
