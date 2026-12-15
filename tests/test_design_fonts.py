import base64
import json
import os
from pathlib import Path

import pytest

from src.harness import design_fonts as df

BODY = {"regular.woff2": b"wOF2" + b"a" * 40, "bold.woff2": b"wOF2" + b"b" * 60}


def _lib(tmp_path: Path, families=("alpha", "beta", "gamma", "delta"), files=("regular.woff2", "bold.woff2", "italic.woff2")) -> Path:
    root = tmp_path / "design-fonts"
    cat = []
    for i, fam in enumerate(families):
        (root / fam).mkdir(parents=True)
        (root / fam / "OFL.txt").write_text("licence")
        listed = []
        for f in files:
            (root / fam / f).write_bytes(BODY.get(f, b"wOF2" + f.encode() + fam.encode()))
            listed.append({"file": f, "weight": "700" if "bold" in f else "400", "style": "italic" if "italic" in f else "normal"})
        cat.append({"family": fam, "name": fam.title(), "category": ["sans", "serif"][i % 2], "character": f"the {fam} face", "files": listed})
    (root / "catalog.json").write_text(json.dumps({"families": cat}))
    return root


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _growth(root: Path, *refs: str) -> int:
    css = _css(*refs)
    return len(df.embed(css, root, 10**9)[0]) - len(css)


def _css(*refs: str) -> str:
    return "".join('@font-face{src:url("zen-font:%s")}' % r for r in refs)


def test_a_reference_becomes_a_data_url(tmp_path):
    root = _lib(tmp_path)
    out, notes = df.embed(_css("alpha/regular.woff2"), root, 10**6)
    assert 'url("data:font/woff2;base64,' + _b64(BODY["regular.woff2"]) + '")' in out
    assert "zen-font" not in out and notes == []


def test_unquoted_and_single_quoted_references_are_read(tmp_path):
    root = _lib(tmp_path)
    css = "a{src:url(zen-font:alpha/regular.woff2)} b{src:url( 'zen-font:alpha/bold.woff2' )}"
    out, notes = df.embed(css, root, 10**6)
    assert "zen-font" not in out and out.count("data:font/woff2;base64,") == 2 and notes == []
    assert df.refs(css) == ["alpha/regular.woff2", "alpha/bold.woff2"]


@pytest.mark.parametrize("ref", ["nope/a.woff2", "../x/a.woff2", "Alpha/regular.woff2", "alpha/regular.ttf"])
def test_an_unknown_or_escaping_reference_is_left_as_written(tmp_path, ref):
    root = _lib(tmp_path)
    css = _css(ref)
    out, notes = df.embed(css, root, 10**6)
    assert out == css
    assert notes in ([], [(ref, "not in the font library")])
    assert df.read_font(root, df.load_catalog(root), ref) is None


def test_a_linked_or_hard_linked_or_non_woff2_or_oversized_file_is_refused(tmp_path):
    root = _lib(tmp_path)
    cat = df.load_catalog(root)
    fam = root / "alpha"
    (fam / "regular.woff2").unlink()
    (fam / "bold.woff2").unlink()
    (fam / "italic.woff2").unlink()
    (root / "outside.woff2").write_bytes(b"wOF2xx")
    try:
        os.symlink(root / "outside.woff2", fam / "regular.woff2")
        os.link(root / "outside.woff2", fam / "bold.woff2")
        linked = True
    except (OSError, NotImplementedError):
        linked = False
    refs = ["alpha/regular.woff2", "alpha/bold.woff2"] if linked else []
    (fam / "italic.woff2").write_bytes(b"OTTO" + b"x" * 10)
    refs.append("alpha/italic.woff2")
    for ref in refs:
        assert df.read_font(root, cat, ref) is None
    css = _css(*refs)
    out, notes = df.embed(css, root, 10**6)
    assert out == css and notes == [(r, "not in the font library") for r in refs]
    (fam / "italic.woff2").write_bytes(b"wOF2" + b"x" * df.FONT_MAX_BYTES)
    assert df.read_font(root, cat, "alpha/italic.woff2") is None
    # a file on disk the catalogue does not list is not usable
    (fam / "extra.woff2").write_bytes(b"wOF2zz")
    assert df.read_font(root, cat, "alpha/extra.woff2") is None


def test_a_file_used_twice_is_embedded_twice_and_counted_once(tmp_path):
    root = _lib(tmp_path)
    css = _css("alpha/regular.woff2", "alpha/regular.woff2")
    out, notes = df.embed(css, root, 10**6)
    assert out.count(_b64(BODY["regular.woff2"])) == 2 and notes == []
    assert df.refs(css) == ["alpha/regular.woff2"]
    # six distinct files plus repeats of the first still fit
    six = ["alpha/regular.woff2", "alpha/bold.woff2", "alpha/italic.woff2", "beta/regular.woff2", "beta/bold.woff2", "beta/italic.woff2"]
    out, notes = df.embed(_css(*six, "alpha/regular.woff2"), root, 10**6)
    assert notes == [] and "zen-font" not in out


def test_a_fourth_family_and_a_seventh_file_are_left_out(tmp_path):
    root = _lib(tmp_path)
    css = _css("alpha/regular.woff2", "beta/regular.woff2", "gamma/regular.woff2", "delta/regular.woff2")
    out, notes = df.embed(css, root, 10**6)
    assert notes == [("delta/regular.woff2", "more than 3 families")]
    assert out.count("data:font/woff2") == 3 and "zen-font:delta/regular.woff2" in out
    css = _css("alpha/regular.woff2", "alpha/bold.woff2", "alpha/italic.woff2", "beta/regular.woff2", "beta/bold.woff2", "beta/italic.woff2", "gamma/regular.woff2")
    out, notes = df.embed(css, root, 10**6)
    assert notes == [("gamma/regular.woff2", "more than 6 font files")]


def test_fonts_past_the_budget_are_left_out(tmp_path):
    root = _lib(tmp_path)
    first, second = _b64(BODY["regular.woff2"]), _b64(BODY["bold.woff2"])
    out, notes = df.embed(_css("alpha/regular.woff2", "alpha/bold.woff2"), root, _growth(root, "alpha/regular.woff2", "alpha/bold.woff2") - 1)
    assert first in out and second not in out
    assert notes == [("alpha/bold.woff2", "the design would be too large")]


def test_a_missing_library_or_catalogue_embeds_nothing(tmp_path):
    css = _css("alpha/regular.woff2")
    out, notes = df.embed(css, tmp_path / "absent", 10**6)
    assert out == css and notes == [("alpha/regular.woff2", "not in the font library")]
    root = tmp_path / "bad"
    root.mkdir()
    (root / "catalog.json").write_text("{not json")
    assert df.load_catalog(root) == {}
    assert df.embed(css, root, 10**6)[0] == css


def test_the_catalogue_loads_faces(tmp_path):
    cat = df.load_catalog(_lib(tmp_path, families=("alpha",)))
    face = cat["alpha"]
    assert (face.name, face.category) == ("Alpha", "sans")
    assert face.files[1] == df.FontFile("bold.woff2", "700", "normal")


def test_rewrite_for_export_points_at_the_fonts_folder():
    css = 'src:url("zen-font:alpha/regular.woff2")'
    assert df.rewrite_for_export(css, {"alpha/regular.woff2"}) == 'src:url("fonts/alpha/regular.woff2")'


def test_rewrite_for_export_leaves_malformed_and_excluded_references_alone():
    css = 'a{src:url("zen-font:../x")} b{src:url("zen-font:beta/bold.woff2")} c{src:url("zen-font:alpha/regular.woff2")}'
    out = df.rewrite_for_export(css, {"alpha/regular.woff2"})
    assert 'url("zen-font:../x")' in out and 'url("zen-font:beta/bold.woff2")' in out
    assert 'url("fonts/alpha/regular.woff2")' in out


def test_the_catalogue_renders_as_markdown(tmp_path):
    root = _lib(tmp_path, families=("alpha", "beta"), files=("regular.woff2", "bold.woff2"))
    assert df.catalog_markdown(root) == (
        "# Font library\n\n"
        'Declare each file you use in `styles.css` as `@font-face { font-family: "<Name>"; '
        'src: url("zen-font:<family>/<file>") format("woff2"); font-weight: <weight>; font-style: <style>; }`, '
        "with the weight and style the table gives for that file.\n\n"
        "The limits count the whole `styles.css`, which every page shares: at most 3 families and 6 font files in "
        "it, whatever each page uses. A face past them is not embedded.\n\n"
        "## Sans\n\n"
        "| Name | Family | Files | Character |\n| --- | --- | --- | --- |\n"
        "| Alpha | alpha | regular.woff2 (400, normal), bold.woff2 (700, normal) | the alpha face |\n\n"
        "## Serif\n\n"
        "| Name | Family | Files | Character |\n| --- | --- | --- | --- |\n"
        "| Beta | beta | regular.woff2 (400, normal), bold.woff2 (700, normal) | the beta face |\n"
    )


def test_embed_all_counts_caps_across_texts(tmp_path):
    root = _lib(tmp_path)
    one = _css("alpha/regular.woff2", "beta/regular.woff2")
    two = _css("gamma/regular.woff2", "delta/regular.woff2")
    outs, notes = df.embed_all([one, two], root, 10**6)
    assert notes == [("delta/regular.woff2", "more than 3 families")]
    assert sum(o.count("data:font/woff2") for o in outs) == 3 and "zen-font:delta/regular.woff2" in outs[1]


def test_embed_all_shares_the_budget_and_notes_a_ref_once(tmp_path):
    root = _lib(tmp_path)
    first, second = _b64(BODY["regular.woff2"]), _b64(BODY["bold.woff2"])
    outs, notes = df.embed_all([_css("alpha/regular.woff2"), _css("alpha/bold.woff2"), _css("alpha/bold.woff2")], root, _growth(root, "alpha/regular.woff2", "alpha/bold.woff2") - 1)
    assert first in outs[0] and second not in outs[1] and second not in outs[2]
    assert notes == [("alpha/bold.woff2", "the design would be too large")]


def test_the_budget_counts_the_real_growth_of_an_embed(tmp_path):
    root = _lib(tmp_path)
    css = _css("alpha/regular.woff2")
    grown = len(df.embed(css, root, 10**6)[0]) - len(css)
    out, notes = df.embed(css, root, grown)
    assert "zen-font" not in out and notes == []
    out, notes = df.embed(css, root, grown - 1)
    assert "zen-font" in out and notes == [("alpha/regular.woff2", "the design would be too large")]


def _closed(fd: int) -> bool:
    try:
        os.fstat(fd)
    except OSError:
        return True
    return False


def test_a_descriptor_that_cannot_be_wrapped_is_closed(tmp_path, monkeypatch):
    """os.fdopen leaves a descriptor it refuses open (on Linux it refuses a folder), so the read must close it."""
    p = tmp_path / "f.woff2"
    p.write_bytes(b"wOF2" + b"x" * 10)
    opened: list[int] = []
    real_open = os.open

    def spy_open(*a, **k):
        opened.append(real_open(*a, **k))
        return opened[-1]

    def refuse(*a, **k):
        raise IsADirectoryError("Is a directory")

    monkeypatch.setattr(df.os, "open", spy_open)
    monkeypatch.setattr(df.os, "fdopen", refuse)
    assert df._read_regular(p, 100) is None
    monkeypatch.undo()
    assert len(opened) == 1 and _closed(opened[0])


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="os.open refuses a folder on Windows")
def test_a_folder_at_a_font_path_is_refused(tmp_path):
    (tmp_path / "f.woff2").mkdir()
    assert df._read_regular(tmp_path / "f.woff2", 100) is None
