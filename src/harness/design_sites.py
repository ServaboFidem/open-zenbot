"""A design as a site: pages (`*.html`) and two shared files (`styles.css`, `tweaks.json`) directly in
`<vault>/designs/<slug>/`. A site version is the record `.versions/site-<n>.json` naming one numbered copy
for each page and shared file. Copies stay `.versions/<k>.<name>`; a record is created exclusively and never
rewritten, and nothing is read or written through a link. Plain functions, no `await`."""
from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from . import design_fonts, design_html, design_images, design_studio, design_tweaks
from .design_studio import BRIDGE_MAX_BYTES, SnapshotRefused

PAGE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\.html")
MAX_PAGES = 20
STYLES = "styles.css"
TWEAKS = "tweaks.json"
STYLES_MAX = 200_000
BY_DESIGNER = "designer"
BY_YOU = "you"
BY_CATCH_UP = "catch_up"
BY_RESTORE = "restore"
NOT_IN_VERSION = "This page is not in Version {n}."

# a page name an old per-file copy could have: a real file name on every system (no control character and none of
# `: * ? " < > | / \`, no leading dot, no space or dot before the suffix, no Windows device name for a stem)
_LEGACY_PAGE = re.compile(r'[^\x00-\x1f\x7f:*?"<>|/\\.][^\x00-\x1f\x7f:*?"<>|/\\]{0,248}\.html?', re.IGNORECASE)
_RESERVED = re.compile(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])", re.IGNORECASE)


def page_name_ok(name: Any) -> bool:
    """A page name a record may hold: the new page rule, or a legacy name (`Landing.HTML`, `index.htm`)."""
    if not isinstance(name, str):
        return False
    if PAGE.fullmatch(name):
        return True
    if not _LEGACY_PAGE.fullmatch(name):
        return False
    stem = name[: name.rindex(".")]
    return not stem.endswith((" ", ".")) and not _RESERVED.fullmatch(stem.split(".")[0].rstrip(" "))
_RECORD = re.compile(r"site-([1-9][0-9]{0,8})\.json")  # one name per number: no leading zero, no 0
MAX_VERSION = 999_999  # a record named over it is not counted, and no version is taken above it
TOO_MANY = "This design has too many versions"


class SiteRefused(Exception):
    """A site that cannot be versioned. The message names no disk path."""


@dataclass(frozen=True)
class SiteVersion:
    version: int
    pages: dict[str, str]
    styles: str | None
    tweaks: str | None
    changed: tuple[str, ...]
    added: tuple[str, ...]
    removed: tuple[str, ...]
    entry: str
    by: str
    restored: int | None = None
    att_ids: tuple[str, ...] = ()
    page: str = ""

    @property
    def att_id(self) -> str:
        return self.att_ids[-1] if self.att_ids else ""

    def record(self) -> dict:
        rec: dict[str, Any] = {"version": self.version, "pages": dict(self.pages), "styles": self.styles,
                               "tweaks": self.tweaks, "changed": list(self.changed), "added": list(self.added),
                               "removed": list(self.removed), "entry": self.entry, "by": self.by}
        if self.restored is not None:
            rec["restored"] = self.restored
        if self.att_ids:  # a backfilled version names the old attachments it stands for
            rec["atts"] = list(self.att_ids)
        return rec


def read_plain(p: Path, limit: int | None = None) -> bytes | None:
    """The bytes of `p` when it is a regular file under one name only, opened without following a link (and,
    with `limit`, no larger than it). None otherwise."""
    try:
        if not hasattr(os, "O_NOFOLLOW") and p.is_symlink():  # Windows: no O_NOFOLLOW, so look first
            return None
        fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_BINARY", 0))
    except OSError:
        return None
    try:  # every check is on the file that was opened, before it is wrapped: on Linux a folder opens, and
        st = os.fstat(fd)  # os.fdopen of it raises IsADirectoryError
        plain = stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and (limit is None or st.st_size <= limit)
    except OSError:
        plain = False
    if not plain:
        os.close(fd)
        return None
    with os.fdopen(fd, "rb") as f:
        try:
            data = f.read() if limit is None else f.read(limit + 1)
        except OSError:
            return None
    return data if limit is None or len(data) <= limit else None


def pages_of(folder: Path) -> list[str]:
    """The page names directly in `folder`, sorted. SiteRefused for more than MAX_PAGES, or for a page-named
    entry that is a link, not a regular file or has a second hard link."""
    names: list[str] = []
    try:
        entries = list(folder.iterdir())
    except OSError:
        raise SiteRefused("the design folder cannot be read") from None
    for p in entries:
        if not PAGE.fullmatch(p.name):
            continue
        try:
            st = p.lstat()
        except OSError:
            raise SiteRefused(f"{p.name} cannot be read") from None
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise SiteRefused(f"{p.name} is a link or not a plain file")
        names.append(p.name)
    if len(names) > MAX_PAGES:
        raise SiteRefused(f"a design holds at most {MAX_PAGES} pages")
    return sorted(names)


def entry_of(pages: list[str]) -> str:
    return "index.html" if "index.html" in pages else min(pages)


def _copy_named(copy: Any, name: str) -> bool:
    if not isinstance(copy, str):
        return False
    k, _, rest = copy.partition(".")
    return k.isascii() and k.isdigit() and rest == name


def _shape_ok(n: int, rec: Any) -> SiteVersion | None:
    if not isinstance(rec, dict) or rec.get("version") != n or isinstance(rec.get("version"), bool):
        return None
    pages, styles, tweaks = rec.get("pages"), rec.get("styles"), rec.get("tweaks")
    if not isinstance(pages, dict) or not pages:
        return None
    for page, copy in pages.items():
        if not (page_name_ok(page) and _copy_named(copy, page)):
            return None
    for val, shared in ((styles, STYLES), (tweaks, TWEAKS)):
        if val is not None and not _copy_named(val, shared):
            return None
    lists = []
    for key in ("changed", "added", "removed"):
        v = rec.get(key)
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            return None
        lists.append(tuple(v))
    entry, by = rec.get("entry"), rec.get("by")
    if not isinstance(entry, str) or entry not in pages or not isinstance(by, str) or not by:
        return None
    restored = rec.get("restored")
    if restored is not None and (isinstance(restored, bool) or not isinstance(restored, int)):
        return None
    atts = rec.get("atts", [])
    if not isinstance(atts, list) or not all(isinstance(x, str) for x in atts):
        return None
    return SiteVersion(n, dict(pages), styles, tweaks, lists[0], lists[1], lists[2], entry, by, restored, tuple(atts))


def _record_files(folder: Path) -> list[Path]:
    try:
        vdir = design_studio.versions_dir(folder)
        return [p for p in vdir.iterdir()
                if (m := _RECORD.fullmatch(p.name)) and int(m.group(1)) <= MAX_VERSION] if vdir.is_dir() else []
    except (SnapshotRefused, OSError):
        return []


def read_records(folder: Path) -> list[SiteVersion]:
    """The valid site versions of a design, oldest first. A record that is a link, has a second hard link,
    cannot be read or fails the shape check is left out."""
    out: list[SiteVersion] = []
    for p in _record_files(folder):
        raw = read_plain(p, 1_000_000)
        if raw is None:
            continue
        try:
            v = _shape_ok(int(p.name[5:-5]), json.loads(raw.decode("utf-8")))
        except (ValueError, TypeError, UnicodeDecodeError):
            continue
        if v is not None:
            out.append(v)
    return sorted(out, key=lambda v: v.version)


def next_version(folder: Path) -> int:
    """One above the highest `site-<n>.json` file number present, valid or not; a name over `MAX_VERSION` is not
    counted, so a planted `site-999999999.json` cannot stop the numbers."""
    return max((int(p.name[5:-5]) for p in _record_files(folder)), default=0) + 1


def _join(verb: str, names: tuple[str, ...]) -> str:
    if len(names) == 1:
        return f"{verb} {names[0]}"
    kind = "pages" if all(n.endswith(".html") for n in names) else "files"
    return f"{verb} {len(names)} {kind}"


def change_line(v: SiteVersion) -> str:
    if v.by == BY_RESTORE:
        return f"restored Version {v.restored}"
    if v.version == 1:
        return "new site"
    return ", ".join(_join(verb, names) for verb, names in
                     (("changed", v.changed), ("added", v.added), ("removed", v.removed)) if names)


def _folder(vault_root: Path, slug: str) -> Path:
    designs = vault_root.resolve() / "designs"
    folder = designs / slug
    try:
        ok = (not designs.is_symlink() and not folder.is_symlink() and folder.is_dir()
              and folder.resolve() == folder and folder.parent == designs)
    except OSError:
        ok = False
    if not ok:
        raise SiteRefused("the design folder is not a plain folder")
    return folder


def _shared(folder: Path) -> tuple[bytes | None, bytes | None]:
    """The bytes of styles.css and tweaks.json (None when absent), checked."""
    out: list[bytes | None] = []
    for name in (STYLES, TWEAKS):
        p = folder / name
        if not p.exists() and not p.is_symlink():
            out.append(None)
            continue
        data = read_plain(p)
        if data is None:
            raise SiteRefused(f"{name} is a link or not a plain file")
        out.append(data)
    styles, tweaks = out
    if styles is not None:
        try:
            text = styles.decode("utf-8")
        except UnicodeDecodeError:
            raise SiteRefused(f"{STYLES} is not UTF-8 text") from None
        if len(text) > STYLES_MAX:
            raise SiteRefused(f"{STYLES} is over {STYLES_MAX:,} characters")
        if "</style" in text.lower():
            raise SiteRefused(f"{STYLES} holds a closing style tag")
    if tweaks is not None and len(tweaks.decode("utf-8", "replace")) > design_tweaks.MANIFEST_MAX:
        raise SiteRefused(f"{TWEAKS} is over {design_tweaks.MANIFEST_MAX:,} characters")
    return styles, tweaks


def check_site(vault_root: Path, slug: str) -> None:
    """Raise SiteRefused when the design's site could not be versioned now (a folder that is not plain, too many
    pages, a linked page, a bad shared file). Reads only."""
    folder = _folder(vault_root, slug)
    if not pages_of(folder):
        raise SiteRefused(f"pages are named like index.html (lower case, ending .html). Save the page as designs/{slug}/index.html and attach that")
    _shared(folder)


def snapshot_site(vault_root: Path, slug: str, conv: Any | None, by: str, restored: int | None = None) -> SiteVersion | None:
    """Copy every page and shared file of the design (the newest identical copy reused) and record a new site
    version, or None when nothing differs from the newest record. SiteRefused names no disk path."""
    folder = _folder(vault_root, slug)
    try:
        vdir = design_studio.versions_dir(folder)
    except SnapshotRefused as e:
        raise SiteRefused(str(e)) from None
    names = pages_of(folder)
    if not names:
        raise SiteRefused("the design folder has no pages")
    styles, tweaks = _shared(folder)
    try:
        page_copies: dict[str, str] = {}
        for n in names:
            copy = design_studio.snapshot(vault_root, folder / n)
            if copy is None:
                raise SiteRefused("a page cannot be copied")
            page_copies[n] = copy.name
        s_copy = design_studio.copy_bytes(vdir, STYLES, styles).name if styles is not None else None
        t_copy = design_studio.copy_bytes(vdir, TWEAKS, tweaks).name if tweaks is not None else None
    except SnapshotRefused as e:
        raise SiteRefused(str(e)) from None
    except OSError:
        raise SiteRefused("the design could not be copied") from None
    _build_records(vault_root, slug, folder, vdir, conv)
    old = read_records(folder)
    prev = old[-1] if old else None
    if prev and (prev.pages, prev.styles, prev.tweaks) == (page_copies, s_copy, t_copy):
        return None
    before = prev.pages if prev else {}
    changed = [n for n in page_copies if n in before and before[n] != page_copies[n]]
    added = [n for n in page_copies if n not in before]
    removed = [n for n in before if n not in page_copies]
    for shared, new, was in ((STYLES, s_copy, prev.styles if prev else None),
                             (TWEAKS, t_copy, prev.tweaks if prev else None)):
        if new is not None and was is None and prev is not None:
            added.append(shared)
        elif new is None and was is not None:
            removed.append(shared)
        elif new is not None and was is not None and new != was:
            changed.append(shared)
    n = next_version(folder)
    if n > MAX_VERSION:
        raise SiteRefused(TOO_MANY)
    v = SiteVersion(n, page_copies, s_copy, t_copy, tuple(sorted(changed)), tuple(sorted(added)),
                    tuple(sorted(removed)), entry_of(names), by, restored)
    _write_record(vdir, v)
    return v


def _write_record(vdir: Path, v: SiteVersion) -> None:
    try:
        with open(vdir / f"site-{v.version}.json", "xb") as out:  # exclusive: never overwrites or follows
            out.write(json.dumps(v.record(), indent=1).encode("utf-8"))
    except FileExistsError:
        raise SiteRefused(f"Version {v.version} is already there; try again") from None
    except OSError:
        raise SiteRefused("the version could not be recorded") from None


def _build_records(vault_root: Path, slug: str, folder: Path, vdir: Path, conv: Any | None) -> None:
    """Once, when the folder has no `site-*.json` at all: write the versions old attachments make as records, so
    the numbers `history` already answered stay. Every derived version is written under its own number; records
    accept an old page name (`Landing.HTML`) and any page count."""
    if conv is None or _record_files(folder):
        return
    versions = derive(vault_root, slug, conv)
    for v in versions:
        _write_record(vdir, v)


# ---- history of a conversation's design ---------------------------------------------------------------


def site_ref(a: Any) -> tuple[str, int, str] | None:
    """(design, version, page) of an attachment a site version made (`{"site": true, "version": n, "design": slug,
    "page": p}`; an older shape has the number in `site`), else None."""
    if not isinstance(a, dict) or not a.get("site"):
        return None
    n = a.get("version")
    if isinstance(n, bool) or not isinstance(n, int):
        n = a.get("site")
    design, page = a.get("design"), a.get("page")
    if isinstance(n, bool) or not isinstance(n, int) or not isinstance(design, str) or not isinstance(page, str):
        return None
    return design, n, page


def _old_rev(vault_root: Path, a: Any) -> tuple[str, int, str] | None:
    if not isinstance(a, dict) or a.get("site") or not isinstance(a.get("path"), str):
        return None
    return design_studio.revision_of(vault_root, Path(a["path"]))


def _attachments(conv: Any | None):
    for ei, ex in enumerate(getattr(conv, "exchanges", None) or []):
        for ai, a in enumerate(ex.attachments):
            yield ei, ai, ex, a


def designs_of(vault_root: Path, conv: Any) -> list[str]:
    """The design slugs the conversation's design attachments name, the one attached last coming last."""
    last: dict[str, None] = {}
    for _ei, _ai, _ex, a in _attachments(conv):
        ref = site_ref(a)
        slug = ref[0] if ref else (rev[0] if (rev := _old_rev(vault_root, a)) else "")
        if slug and not slug.startswith(".") and "/" not in slug and "\\" not in slug:
            last.pop(slug, None)
            last[slug] = None
    return list(last)


def _by(ex: Any) -> str:
    if ex.bot:
        return ex.bot
    if ex.outcome == "edit":
        if ex.reply.startswith("Changes the Designer had not shown"):
            return BY_CATCH_UP
        return BY_RESTORE if ex.reply.startswith("You restored") else BY_YOU
    return BY_DESIGNER


def _derive(vault_root: Path, slug: str, conv: Any | None) -> tuple[list[SiteVersion], dict[tuple[int, int], tuple[int, str]]]:
    """The versions old per-file attachments make, and where each attachment landed: (exchange, attachment)
    to (version, page)."""
    rows: list[dict[str, Any]] = []
    placed: dict[tuple[int, int], tuple[int, str]] = {}
    for ei, ai, ex, a in _attachments(conv):
        rev = _old_rev(vault_root, a)
        if rev is None or rev[0] != slug or not page_name_ok(rev[2]):  # a name no record could hold is no page
            continue
        name, copy = rev[2], f"{rev[1]}.{rev[2]}"
        cur = rows[-1]["pages"] if rows else {}
        att_id = str(a.get("id", ""))
        if cur.get(name) == copy:  # the copy the newest version already holds
            rows[-1]["atts"].append(att_id)
            rows[-1]["page"] = name
        else:
            rows.append({"pages": {**cur, name: copy}, "changed": [name] if name in cur else [],
                         "added": [] if name in cur else [name], "by": _by(ex), "atts": [att_id], "page": name})
        placed[(ei, ai)] = (len(rows), name)
    out = [SiteVersion(i, r["pages"], None, None, tuple(r["changed"]), tuple(r["added"]), (), entry_of(list(r["pages"])),
                       r["by"], None, tuple(r["atts"]), r["page"]) for i, r in enumerate(rows, 1)]
    return out, placed


def derive(vault_root: Path, slug: str, conv: Any | None) -> list[SiteVersion]:
    """The site versions old per-file attachments of design `slug` make, in conversation order."""
    return _derive(vault_root, slug, conv)[0]


def history(vault_root: Path, slug: str, conv: Any | None) -> list[SiteVersion]:
    """The design's site versions: its records when any exist, else what `derive` makes. Each version names the
    attachments of this conversation that show it. Reads only."""
    try:
        records = read_records(_folder(vault_root, slug))
    except SiteRefused:
        records = []
    derived, _placed = _derive(vault_root, slug, conv)
    if not records:
        return derived
    known = {i: v.version for v in records for i in v.att_ids}  # what the backfill placed; nothing else is guessed
    atts: dict[int, list[tuple[str, str]]] = {v.version: [] for v in records}
    for _ei, _ai, _ex, a in _attachments(conv):
        ref = site_ref(a)
        if ref is not None:
            where = (ref[1], ref[2]) if ref[0] == slug else None
        else:
            rev = _old_rev(vault_root, a)
            n = known.get(str(a.get("id", "")))
            where = (n, rev[2]) if rev is not None and rev[0] == slug and n is not None else None
        if where is not None and where[0] in atts:
            atts[where[0]].append((str(a.get("id", "")), where[1]))
    return [replace(v, att_ids=tuple(i for i, _ in atts[v.version]), page=atts[v.version][-1][1] if atts[v.version] else "")
            for v in records]


def newest(vault_root: Path, conv: Any) -> tuple[str, SiteVersion] | None:
    """The design attached last and its newest version."""
    slugs = designs_of(vault_root, conv)
    if not slugs:
        return None
    hist = history(vault_root, slugs[-1], conv)
    return (slugs[-1], hist[-1]) if hist else None


def is_current(vault_root: Path, slug: str, v: SiteVersion, skip: str = "") -> bool:
    """True when the working files are exactly what `v` recorded: the same page set, each page (its pictures
    embedded) equal to its copy, and each shared file equal to its copy (absent on both counts as equal). With
    `skip`, that one page is left to the caller (a helper's page, which it checks itself). A file
    that cannot match its copy for its size is not read whole: a shared file of another size than its copy is not
    read at all, and a page is read no further than its copy's size or BRIDGE_MAX_BYTES, whichever is larger
    (`embed` leaves a page past that budget as written, so it cannot match a smaller copy)."""
    try:
        folder = _folder(vault_root, slug)
        vdir = design_studio.versions_dir(folder)
        if pages_of(folder) != sorted(v.pages):
            return False
        for name, copy in v.pages.items():
            if name == skip:
                continue
            kept = read_plain(vdir / copy)
            if kept is None:
                return False
            live = read_plain(folder / name, max(len(kept), BRIDGE_MAX_BYTES))
            if live is None:
                return False
            if design_images.embed(live, folder, BRIDGE_MAX_BYTES)[0] != kept:
                return False
        for shared, copy in ((STYLES, v.styles), (TWEAKS, v.tweaks)):
            p = folder / shared
            here = p.exists() or p.is_symlink()
            if here != (copy is not None):
                return False
            if copy is None:
                continue
            if p.lstat().st_size != (vdir / copy).lstat().st_size:  # byte for byte, so the sizes must agree first
                return False
            live = read_plain(p)
            if live is None or read_plain(vdir / copy) != live:
                return False
    except (SiteRefused, SnapshotRefused, OSError):
        return False
    return True


# ---- the served page and the site's tweaks --------------------------------------------------------------


_FONT_DATA = re.compile(r"data:font/woff2;base64,([A-Za-z0-9+/=]*)")


def _embed_shared(css: str, fonts: Path, budget: list[int]) -> str:
    """`css` with its library fonts embedded, taking from the one `budget` the page shares."""
    out, _ = design_fonts.embed(css, fonts, budget[0])
    if out != css:
        budget[0] -= sum(len(m[1]) for m in _FONT_DATA.finditer(out)) - sum(len(m[1]) for m in _FONT_DATA.finditer(css))
    return out


def page_html(vault_root: Path, slug: str, v: SiteVersion, page: str, *, bridge: bool, fonts: Path | None = None) -> bytes:
    """The page copy as it is served: a `<link rel="stylesheet" href="styles.css">` start tag (the href exactly
    that) becomes `<style data-zen-site>` + the version's styles copy + `</style>`; pictures stay as the copy has
    them; with `bridge`, the bridge goes in only when the result is within BRIDGE_MAX_BYTES. With `fonts` (the
    library folder), each `zen-font:` reference in the styles copy (or, with no styles copy, in the page's own
    `<style>` elements) becomes a data URL, within what BRIDGE_MAX_BYTES leaves after the page. KeyError for a page
    the version does not hold; SiteRefused when a copy cannot be read."""
    copy = v.pages[page]
    vdir = design_studio.versions_dir(_folder(vault_root, slug))
    data = read_plain(vdir / copy)
    if data is None:
        raise SiteRefused("a page copy cannot be read")
    css_text: str | None = None
    if v.styles is not None:
        css = read_plain(vdir / v.styles)
        if css is None:
            raise SiteRefused("the styles copy cannot be read")
        if b"</style" in css.lower():  # the copy sits where a bot can write: it must not close the style element
            raise SiteRefused("the styles copy holds a closing style tag")
        css_text = css.decode("utf-8", "replace")

    def inline(sheet_css: str) -> bytes:
        html = data.decode("utf-8", "replace")
        sheet = "<style data-zen-site>" + sheet_css + "</style>"
        for el in sorted(design_html.scan(html), key=lambda e: e.start[0], reverse=True):
            rel = el.attrs.get("rel", "").lower().split()
            if el.tag == "link" and "stylesheet" in rel and el.attrs.get("href") == STYLES:
                html = html[:el.start[0]] + sheet + html[el.start[1]:]
        return html.encode("utf-8")

    if css_text is not None:
        plain = inline(css_text)
        if fonts is not None and "zen-font:" in css_text:
            budget = [max(0, BRIDGE_MAX_BYTES - len(plain))]
            data = inline(_embed_shared(css_text, fonts, budget))
        else:
            data = plain
    elif fonts is not None and b"zen-font:" in data:
        html = data.decode("utf-8", "replace")
        budget = [max(0, BRIDGE_MAX_BYTES - len(data))]
        for el in sorted(design_html.scan(html), key=lambda e: e.start[0], reverse=True):
            if el.tag == "style" and el.inner is not None:
                i, j = el.inner
                html = html[:i] + _embed_shared(html[i:j], fonts, budget) + html[j:]
        data = html.encode("utf-8")
    if bridge and len(data) <= BRIDGE_MAX_BYTES:
        data = design_studio.with_bridge(data)
    return data


def live_knobs(folder: Path, pages: list[str]) -> tuple[str, list[design_tweaks.Knob]]:
    """The tweaks of the working files: ("styles", knobs) when styles.css and tweaks.json give any, else
    ("inline", knobs) read from the entry page's own tweaks blocks."""
    styles, tweaks = _shared(folder)
    if styles is not None and tweaks is not None:
        found = design_tweaks.knobs_of(styles.decode("utf-8"), tweaks.decode("utf-8", "replace"), sheet=True)
        if found:
            return "styles", found
    if not pages:
        return "inline", []
    page = read_plain(folder / entry_of(pages))
    return "inline", design_tweaks.knobs(page.decode("utf-8", "replace")) if page is not None else []
