"""A design as a site: pages (`*.html`) and two shared files (`styles.css`, `tweaks.json`) directly in
`<vault>/designs/<slug>/`. A site version is the record `.versions/site-<n>.json` naming one numbered copy
for each page and shared file. Copies stay `.versions/<k>.<name>`; a record is created exclusively and never
rewritten, and nothing is read or written through a link. Plain functions, no `await`."""
from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import design_images, design_studio, design_tweaks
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

_RECORD = re.compile(r"site-([0-9]{1,9})\.json")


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
    if not isinstance(pages, dict) or not pages or len(pages) > MAX_PAGES:
        return None
    for page, copy in pages.items():
        if not (isinstance(page, str) and PAGE.fullmatch(page) and _copy_named(copy, page)):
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
    return SiteVersion(n, dict(pages), styles, tweaks, lists[0], lists[1], lists[2], entry, by, restored)


def _record_files(folder: Path) -> list[Path]:
    try:
        vdir = design_studio.versions_dir(folder)
        return [p for p in vdir.iterdir() if _RECORD.fullmatch(p.name)] if vdir.is_dir() else []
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
    """One above the highest `site-<n>.json` file number present, valid or not."""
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
    v = SiteVersion(next_version(folder), page_copies, s_copy, t_copy, tuple(sorted(changed)), tuple(sorted(added)),
                    tuple(sorted(removed)), entry_of(names), by, restored)
    try:
        with open(vdir / f"site-{v.version}.json", "xb") as out:  # exclusive: never overwrites or follows
            out.write(json.dumps(v.record(), indent=1).encode("utf-8"))
    except FileExistsError:
        raise SiteRefused(f"Version {v.version} is already there; try again") from None
    except OSError:
        raise SiteRefused("the version could not be recorded") from None
    return v


def is_current(vault_root: Path, slug: str, v: SiteVersion) -> bool:
    """True when the working files are exactly what `v` recorded: the same page set, each page (its pictures
    embedded) equal to its copy, and each shared file equal to its copy (absent on both counts as equal)."""
    try:
        folder = _folder(vault_root, slug)
        vdir = design_studio.versions_dir(folder)
        if pages_of(folder) != sorted(v.pages):
            return False
        for name, copy in v.pages.items():
            live = read_plain(folder / name)
            kept = read_plain(vdir / copy)
            if live is None or kept is None:
                return False
            if design_images.embed(live, folder, BRIDGE_MAX_BYTES)[0] != kept:
                return False
        for shared, copy in ((STYLES, v.styles), (TWEAKS, v.tweaks)):
            p = folder / shared
            live = read_plain(p) if (p.exists() or p.is_symlink()) else None
            if (live is None) != (copy is None):
                return False
            if copy is not None and read_plain(vdir / copy) != live:
                return False
    except (SiteRefused, SnapshotRefused, OSError):
        return False
    return True
