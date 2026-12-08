"""The shipped font library in `design-fonts/`, checked as it is on disk."""
from pathlib import Path

from src.harness import design_fonts as df

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO / "design-fonts"
OVERUSED = ("fraunces", "playfair display", "cormorant", "lora", "crimson", "newsreader", "syne", "space grotesk",
            "space mono", "ibm plex", "inter", "dm sans", "dm serif", "outfit", "plus jakarta sans", "instrument sans")


def _catalog():
    cat = df.load_catalog(ROOT)
    assert cat, "design-fonts/catalog.json is missing or unreadable"
    return cat


def test_every_listed_file_is_a_usable_font():
    for fam, face in _catalog().items():
        assert face.files, fam
        for f in face.files:
            assert df.read_font(ROOT, _catalog(), f"{fam}/{f.file}") is not None, f"{fam}/{f.file}"


def test_every_family_carries_its_licence():
    cat = _catalog()
    for fam in cat:
        text = df.read_licence(ROOT, cat, fam)
        assert text is not None and b"SIL OPEN FONT LICENSE" in text.upper(), fam


def test_no_overused_face_ships():
    for face in _catalog().values():
        name = face.name.casefold()
        assert not any(name.startswith(o) for o in OVERUSED), face.name


def test_every_file_is_within_the_size_limit():
    for p in ROOT.rglob("*.woff2"):
        assert p.stat().st_size <= df.FONT_MAX_BYTES, p.name


def test_the_library_is_under_4_mb():
    total = sum(p.stat().st_size for p in ROOT.rglob("*.woff2"))
    assert 0 < total < 4_000_000, total


def test_every_category_has_a_face():
    cats = [f.category for f in _catalog().values()]
    for c in df.CATEGORIES:
        assert cats.count(c) >= 2, c
    assert set(cats) <= set(df.CATEGORIES)


def test_every_family_has_a_character_line():
    for face in _catalog().values():
        assert face.character and "\n" not in face.character, face.family


def test_packaging_ships_the_library():
    text = (REPO / "electron-builder.yml").read_text(encoding="utf-8")
    assert "from: design-fonts" in text and "to: harness/design-fonts" in text


# Old designs reference faces by family and file name, so the library only grows: nothing here may go.
PINNED = [
    ("bricolage-grotesque", "bricolage-grotesque.woff2"),
    ("schibsted-grotesk", "schibsted-grotesk.woff2"),
    ("hanken-grotesk", "hanken-grotesk.woff2"),
    ("hanken-grotesk", "hanken-grotesk-italic.woff2"),
    ("familjen-grotesk", "familjen-grotesk.woff2"),
    ("figtree", "figtree.woff2"),
    ("figtree", "figtree-italic.woff2"),
    ("onest", "onest.woff2"),
    ("manrope", "manrope.woff2"),
    ("red-hat-text", "red-hat-text.woff2"),
    ("red-hat-text", "red-hat-text-italic.woff2"),
    ("big-shoulders", "big-shoulders.woff2"),
    ("anybody", "anybody.woff2"),
    ("barlow-condensed", "barlow-condensed-regular.woff2"),
    ("barlow-condensed", "barlow-condensed-bold.woff2"),
    ("barlow-condensed", "barlow-condensed-black.woff2"),
    ("unbounded", "unbounded.woff2"),
    ("gloock", "gloock-regular.woff2"),
    ("young-serif", "young-serif-regular.woff2"),
    ("bodoni-moda", "bodoni-moda.woff2"),
    ("bodoni-moda", "bodoni-moda-italic.woff2"),
    ("libre-caslon-text", "libre-caslon-text.woff2"),
    ("libre-caslon-text", "libre-caslon-text-italic.woff2"),
    ("spectral", "spectral-light.woff2"),
    ("spectral", "spectral-regular.woff2"),
    ("spectral", "spectral-italic.woff2"),
    ("spectral", "spectral-semibold.woff2"),
    ("alegreya", "alegreya.woff2"),
    ("alegreya", "alegreya-italic.woff2"),
    ("zilla-slab", "zilla-slab-regular.woff2"),
    ("zilla-slab", "zilla-slab-italic.woff2"),
    ("zilla-slab", "zilla-slab-bold.woff2"),
    ("bitter", "bitter.woff2"),
    ("aleo", "aleo.woff2"),
    ("josefin-slab", "josefin-slab.woff2"),
    ("jetbrains-mono", "jetbrains-mono.woff2"),
    ("jetbrains-mono", "jetbrains-mono-italic.woff2"),
    ("martian-mono", "martian-mono.woff2"),
    ("red-hat-mono", "red-hat-mono.woff2"),
    ("fira-code", "fira-code.woff2"),
]


def test_every_pinned_family_and_file_is_still_shipped():
    cat = _catalog()
    for fam, file in PINNED:
        assert fam in cat, fam
        assert any(f.file == file for f in cat[fam].files), f"{fam}/{file}"
        assert (ROOT / fam / file).is_file(), f"{fam}/{file}"
