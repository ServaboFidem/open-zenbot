"""The shipped font library: a catalogue of faces, `zen-font:` references in a design's CSS, and embedding
the font files into a served copy as `data:` URLs (the preview loads nothing from anywhere else).
Only a file `catalog.json` lists, a regular single-link `wOF2` file directly in its family folder, is used."""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

FONT_MAX_BYTES = 600_000
MAX_FAMILIES = 3
MAX_FILES = 6
CATALOG = "catalog.json"
CATEGORIES = ("sans", "serif", "slab", "display", "mono")
NOT_IN_LIBRARY = "not in the font library"
TOO_MANY_FAMILIES = "more than 3 families"
TOO_MANY_FILES = "more than 6 font files"
TOO_LARGE = "the design would be too large"

_SLUG = r"[a-z0-9][a-z0-9-]{0,63}"
REF = re.compile(r"""url\(\s*(?P<q>["']?)zen-font:(?P<ref>""" + _SLUG + "/" + _SLUG + r"""\.woff2)(?P=q)\s*\)""")
_FILE = re.compile(_SLUG + r"\.woff2")
_FAMILY = re.compile(_SLUG)


@dataclass(frozen=True)
class FontFile:
    file: str
    weight: str
    style: str


@dataclass(frozen=True)
class Face:
    family: str
    name: str
    category: str
    character: str
    files: tuple[FontFile, ...]


def load_catalog(root: Path) -> dict[str, Face]:
    """The faces `root/catalog.json` lists, by family slug; `{}` for a missing or malformed catalogue."""
    try:
        raw = json.loads((Path(root) / CATALOG).read_text(encoding="utf-8"))
        out: dict[str, Face] = {}
        for item in raw["families"]:
            fam = item["family"]
            if not isinstance(fam, str) or not _FAMILY.fullmatch(fam):
                continue
            files = tuple(
                FontFile(f["file"], str(f.get("weight", "400")), str(f.get("style", "normal")))
                for f in item["files"]
                if isinstance(f.get("file"), str) and _FILE.fullmatch(f["file"])
            )
            out[fam] = Face(fam, str(item.get("name") or fam), str(item.get("category", "")), str(item.get("character", "")), files)
        return out
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        if not isinstance(e, FileNotFoundError):
            log.warning("font catalogue unreadable: %s", type(e).__name__)
        return {}


def refs(css: str) -> list[str]:
    """Distinct `<family>/<file>` references in order of first use."""
    seen: dict[str, None] = {}
    for m in REF.finditer(css):
        seen.setdefault(m["ref"])
    return list(seen)


def _read_regular(p: Path, limit: int) -> bytes | None:
    """The bytes of a regular, single-link file read without following a link, or None (also over `limit`)."""
    try:
        if not hasattr(os, "O_NOFOLLOW") and p.is_symlink():  # Windows: no O_NOFOLLOW, so look first
            return None
        fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    except OSError:
        return None
    try:  # every check is on the file that was opened, before it is wrapped: os.fdopen leaves a descriptor it
        st = os.fstat(fd)  # refuses open (on Linux it refuses a folder), so each refusal closes it here
        plain = stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= limit
    except OSError:
        plain = False
    if not plain:
        os.close(fd)
        return None
    try:
        f = os.fdopen(fd, "rb")
    except OSError:
        os.close(fd)
        return None
    try:
        with f:
            data = f.read(limit + 1)
    except OSError:
        return None
    return None if len(data) > limit else data


def read_font(root: Path, catalog: dict[str, Face], ref: str) -> bytes | None:
    """The bytes of a listed font file, or None when anything about it is off."""
    family, _, file = ref.partition("/")
    face = catalog.get(family)
    if face is None or not _FILE.fullmatch(file) or not any(f.file == file for f in face.files):
        return None
    data = _read_regular(Path(root) / family / file, FONT_MAX_BYTES)
    return data if data is not None and data[:4] == b"wOF2" else None


LICENCE_MAX_BYTES = 100_000


def read_licence(root: Path, catalog: dict[str, Face], family: str) -> bytes | None:
    """The `OFL.txt` beside a listed family's files, under the same file checks, or None."""
    if family not in catalog:
        return None
    return _read_regular(Path(root) / family / "OFL.txt", LICENCE_MAX_BYTES)


def embed(css: str, root: Path, budget: int) -> tuple[str, list[tuple[str, str]]]:
    """`css` with each usable reference replaced by a `data:` URL, and `(ref, reason)` for each left as written.
    `budget` counts the bytes the page grows by."""
    outs, notes = embed_all([css], root, budget)
    return outs[0], notes


def embed_all(texts: list[str], root: Path, budget: int) -> tuple[list[str], list[tuple[str, str]]]:
    """`embed` over every text as one page: the family and file caps and the budget are counted once across
    all of them, in order; a ref is noted once."""
    catalog = load_catalog(root)
    notes: list[tuple[str, str]] = []
    noted: set[str] = set()
    loaded: dict[str, str | None] = {}  # ref -> base64, None when unusable
    families: list[str] = []
    files: set[str] = set()
    spent = 0

    def skip(m: re.Match, ref: str, why: str) -> str:
        if ref not in noted:
            noted.add(ref)
            notes.append((ref, why))
        return m[0]

    def one(m: re.Match) -> str:
        nonlocal spent
        ref = m["ref"]
        if ref not in loaded:
            data = read_font(root, catalog, ref)
            loaded[ref] = None if data is None else base64.b64encode(data).decode("ascii")
        b64 = loaded[ref]
        if b64 is None:
            return skip(m, ref, NOT_IN_LIBRARY)
        family = ref.partition("/")[0]
        if family not in families and len(families) >= MAX_FAMILIES:
            return skip(m, ref, TOO_MANY_FAMILIES)
        if ref not in files and len(files) >= MAX_FILES:
            return skip(m, ref, TOO_MANY_FILES)
        replacement = f'url("data:font/woff2;base64,{b64}")'
        growth = len(replacement) - len(m[0])
        if spent + growth > budget:
            return skip(m, ref, TOO_LARGE)
        spent += growth
        if family not in families:
            families.append(family)
        files.add(ref)
        return replacement

    return [REF.sub(one, t) for t in texts], notes


def rewrite_for_export(css: str, included: set[str]) -> str:
    """Each well-formed `zen-font:<ref>` whose ref is in `included` becomes `fonts/<ref>`, for a ZIP that carries
    the files in a `fonts/` folder; any other text is left as written."""
    return REF.sub(lambda m: m[0].replace("zen-font:", "fonts/", 1) if m["ref"] in included else m[0], css)


def catalog_markdown(root: Path) -> str:
    """The catalogue as Markdown, for the Designer's skill."""
    faces = load_catalog(root).values()
    out = [
        "# Font library\n",
        'Declare each file you use in `styles.css` as `@font-face { font-family: "<Name>"; '
        'src: url("zen-font:<family>/<file>") format("woff2"); font-weight: <weight>; font-style: <style>; }`, '
        "with the weight and style the table gives for that file.\n",
        "The limits count the whole `styles.css`, which every page shares: at most 3 families and 6 font files in "
        "it, whatever each page uses. A face past them is not embedded.\n",
    ]
    for cat in CATEGORIES:
        rows = [f for f in faces if f.category == cat]
        if not rows:
            continue
        out.append(f"## {cat.title()}\n")
        lines = ["| Name | Family | Files | Character |", "| --- | --- | --- | --- |"]
        for f in rows:
            files = ", ".join(f"{x.file} ({x.weight}, {x.style})" for x in f.files)
            lines.append(f"| {f.name} | {f.family} | {files} | {f.character} |")
        out.append("\n".join(lines) + "\n")
    return "\n".join(out)
