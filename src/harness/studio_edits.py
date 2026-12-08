"""The user's own changes to a design, saved by the harness as one new site version: texts and pictures on any
of its pages and tweak values for the whole site, with no bot in between. Also the version taken of a site the
Designer changed without attaching it, the restore of an earlier site version, the list of what may be edited
on a page and the ZIP of the whole site. The routes record the exchange for each version made here.

Everything is checked before anything is written; every changed file (a page, `styles.css`) is written whole
and one site version taken (`design_sites.snapshot_site`), and a version that cannot be taken puts every file
written back. A user's text reaches a page only through `design_parts.check_text` and `design_parts.apply`, and
a tweak value only as `design_tweaks.fmt` formats it. Plain functions, no `await`: a route calls them between its
first check and its last write (`zip_bytes`, which writes nothing, runs in a thread after them)."""
from __future__ import annotations

import io
import os
import re
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import design_fonts, design_html, design_images, design_parts, design_sites, design_studio, design_tweaks
from .design_sites import SiteRefused, SiteVersion, read_plain
from .design_parts import Change, PartRefused, Slot
from .studio_helpers import _decode_uri, _replace, _too_large, design_dir

MAX_TEXTS = 50
MAX_IMAGES = 10
CHANGED = "The design has changed. Reload and try again."
SHOW_AGAIN = "Ask the Designer to show the design again."
TOO_LARGE = design_images.TOO_LARGE  # "the design would be too large"
NOT_SAVED = "The design could not be saved."
NOT_PUT_BACK = ("The design could not be saved, and some pages may still hold part of the change. Look at them before "
                "saving again.")
NOT_PICTURE = "A picture must be a PNG, JPEG, WebP or GIF file."
NOT_TEXT = "That is not a text of this design that can be edited."
NOT_IMAGE = "That is not a picture of this design that can be changed."
NOT_TWEAK = "That is not a tweak of this design."
NOT_RESTORABLE = "This version cannot be restored."
NOT_EARLIER = "That is not an earlier version of this design."
EXPORT_MAX_BYTES = 100_000_000  # every page, the shared files and the pictures together, before compression
EXPORT_TOO_LARGE = "This design is too large to export as a ZIP."


class EditRefused(Exception):
    """A change that was not saved: `status` 409 (the design or its state is not as expected) or 422 (the
    change itself is refused), and the sentence the user is shown (never a disk path or typed text)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class Picture:
    name: str  # the file name the user chose; only a stem is taken from it
    data: bytes
    alt: str | None  # None keeps the alt the picture has


@dataclass
class Made:
    site: SiteVersion  # the new site version, for the routes to attach
    page: str  # the page the new attachment opens on
    pages: dict[str, tuple[list[str], list[str]]]  # per changed page: the text and the picture slot ids changed
    tweaks: list[str]  # the tweak variables changed
    tweak_pages: list[str] = field(default_factory=list)  # the pages whose own tweak block took them; empty: styles.css

    @property
    def version(self) -> int:
        return self.site.version


@dataclass
class _Site:
    slug: str
    folder: Path
    site: SiteVersion  # the newest site version, which the working files are
    read: dict[str, tuple[bytes, str]] = field(default_factory=dict)  # page: (bytes, text), read once


def _design(vault_root: Path, conv: Any) -> tuple[str, Path, SiteVersion] | None:
    """(slug, folder, newest site version) of the design the conversation attached last."""
    found = design_sites.newest(vault_root, conv)
    if found is None:
        return None
    slug, v = found
    folder = design_dir(vault_root, slug)
    return (slug, folder, v) if folder is not None else None


def _current(vault_root: Path, conv: Any) -> _Site:
    """The newest site version when the working files are still exactly it; else EditRefused. A version holding
    a page under an old name (`Landing.HTML`) cannot be changed here."""
    found = _design(vault_root, conv)
    if found is None:
        raise EditRefused(409, SHOW_AGAIN)
    slug, folder, v = found
    if any(not design_sites.PAGE.fullmatch(p) for p in v.pages):
        raise EditRefused(409, SHOW_AGAIN)
    if not design_sites.is_current(vault_root, slug, v):
        raise EditRefused(409, CHANGED)
    return _Site(slug, folder, v)


def _page(d: _Site, page: str) -> tuple[bytes, str]:
    """A page of the newest version as it is now: its bytes and its text. A page that cannot be read now has
    changed since the check; one that is not UTF-8 cannot be changed here."""
    if page not in d.read:
        raw = read_plain(d.folder / page)
        if raw is None:
            raise EditRefused(409, CHANGED)
        try:
            d.read[page] = (raw, raw.decode("utf-8"))
        except UnicodeDecodeError:
            raise EditRefused(409, SHOW_AGAIN) from None
    return d.read[page]


def _in_version(d: _Site, page: str) -> None:
    if page not in d.site.pages:
        raise EditRefused(422, design_sites.NOT_IN_VERSION.format(n=d.site.version))


def _knobs(d: _Site) -> tuple[str, list[design_tweaks.Knob]]:
    try:
        return design_sites.live_knobs(d.folder, sorted(d.site.pages))
    except SiteRefused:
        raise EditRefused(409, SHOW_AGAIN) from None


def catch_up(vault_root: Path, conv: Any) -> SiteVersion | None:
    """When the working files are not the newest site version (the Designer changed or added a page and was
    stopped before attaching), take a site version of them as they are and return it; None when they are it.
    A site that cannot be versioned (a page or shared file that is a link or has a second hard link, a page
    under an old name only) is refused."""
    found = _design(vault_root, conv)
    if found is None:
        raise EditRefused(409, SHOW_AGAIN)
    slug, _folder, v = found
    if design_sites.is_current(vault_root, slug, v):
        return None
    try:
        return design_sites.snapshot_site(vault_root, slug, conv, design_sites.BY_CATCH_UP)
    except (SiteRefused, design_studio.SnapshotRefused, OSError):
        raise EditRefused(409, SHOW_AGAIN) from None


def slots_view(vault_root: Path, conv: Any, page: str | None = None) -> dict:
    """What the pane may offer to edit on `page` (absent: the entry) of the newest version, and the site's
    tweaks. Texts as the worksheet shows them (a newline for each `<br>`); a picture's `name` is its file under
    `images/`, empty while it is still embedded."""
    d = _current(vault_root, conv)
    page = d.site.entry if page is None else page
    _in_version(d, page)
    _raw, source = _page(d, page)
    found = design_parts.slots(source, d.folder)
    prefix = design_images.IMAGES + "/"
    return {
        "version": d.site.version,
        "page": page,
        "texts": [{"id": s.id, "text": s.text} for s in found.values() if s.kind == "text"],
        "images": [{"id": s.id, "name": s.src[len(prefix):] if s.src.startswith(prefix) else "", "alt": s.text}
                   for s in found.values() if s.kind == "images"],
        "tweaks": design_tweaks.view(_knobs(d)[1]),
    }


def _limits(pages: dict[str, tuple[dict[str, str], dict[str, Picture]]], tweaks: dict[str, object]) -> None:
    """The caps across every page of one save, before anything is read."""
    if sum(len(texts) for texts, _ in pages.values()) > MAX_TEXTS:
        raise EditRefused(422, f"At most {MAX_TEXTS} texts can be saved at once.")
    if sum(len(images) for _, images in pages.values()) > MAX_IMAGES:
        raise EditRefused(422, f"At most {MAX_IMAGES} pictures can be saved at once.")
    if len(tweaks) > design_tweaks.MAX_KNOBS:
        raise EditRefused(422, f"At most {design_tweaks.MAX_KNOBS} tweaks can be saved at once.")
    for _, images in pages.values():
        for pic in images.values():
            if not isinstance(pic.data, bytes) or len(pic.data) > design_images.PICTURE_MAX_BYTES:
                raise EditRefused(422, f"A picture can be at most {design_images.PICTURE_MAX_BYTES:,} bytes.")


def _flat(s: str) -> str:
    return " ".join(s.split())


def _stem(pic: Picture, sid: str) -> str:
    """The name a picture is saved under: the user's file name, or the slot's id when that has no letter or
    digit `design_images` would keep."""
    name = pic.name if isinstance(pic.name, str) else ""
    return name if re.search(r"[A-Za-z0-9]", Path(name).stem) else sid


def _now(knob: design_tweaks.Knob) -> str:
    """The knob's current value as `fmt` would write it."""
    return design_tweaks.fmt(knob, knob.value if knob.type == "color" else float(knob.value))


def _fmt(knob: design_tweaks.Knob, value: object) -> str:
    try:
        return design_tweaks.fmt(knob, value)
    except PartRefused as e:
        raise EditRefused(422, str(e)) from None


def _checked(d: _Site, page: str, texts: dict[str, str],
             images: dict[str, Picture]) -> tuple[dict[str, Slot], dict[str, Change]]:
    """One page's texts and pictures checked, before anything is written: its slots and its text changes."""
    _raw, source = _page(d, page)
    slots = design_parts.slots(source, d.folder)
    changes: dict[str, Change] = {}
    for sid, text in texts.items():
        slot = slots.get(sid)
        if slot is None or slot.kind != "text":
            raise EditRefused(422, NOT_TEXT)
        if not isinstance(text, str):
            raise EditRefused(422, "That text cannot be saved.")
        try:
            checked = design_parts.check_text(text)
        except PartRefused as e:
            raise EditRefused(422, f"That text cannot be saved: {e}.") from None
        if checked != slot.text:  # the same words as now are no change
            changes[sid] = Change(text=checked)
    for sid, pic in images.items():
        slot = slots.get(sid)
        if slot is None or slot.kind != "images":
            raise EditRefused(422, NOT_IMAGE)
        if design_images.sniff(pic.data) is None:
            raise EditRefused(422, NOT_PICTURE)
    if images:  # each alt, and the slots' src and alt spans, as the real apply will meet them
        try:
            design_parts.apply(source, slots, {sid: Change(src=f"{design_images.IMAGES}/check.png", alt=pic.alt)
                                               for sid, pic in images.items()})
        except PartRefused as e:
            raise EditRefused(422, f"That picture cannot be saved: {e}.") from None
    return slots, changes


def _inline_values(html: str, tweaks: dict[str, object]) -> tuple[list[design_tweaks.Knob], dict[str, object]]:
    """The knobs of a page's own inline block and the requested values that change it, each checked through the
    page's own knob."""
    found = design_tweaks.knobs(html)
    by_var = {k.var: k for k in found}
    values: dict[str, object] = {}
    for var, value in tweaks.items():
        k = by_var.get(var)
        if k is not None and _fmt(k, value) != _now(k):
            values[var] = value
    return found, values


def save(vault_root: Path, conv: Any, version: int, pages: dict[str, tuple[dict[str, str], dict[str, Picture]]],
         tweaks: dict[str, object]) -> Made | None:
    """Save the user's texts and pictures on each page of `pages` and the tweak values on `version`, the newest
    site version, as one new site version. None when nothing changed. Nothing is written unless every change on
    every page passes; a picture already written into `images/` may stay when a later step fails, as with the
    helpers. Tweaks go to `styles.css` when it holds the site's tweak block, else into every page whose own
    inline block declares the variable."""
    _limits(pages, tweaks)
    d = _current(vault_root, conv)
    if d.site.version != version:
        raise EditRefused(409, CHANGED)
    for page in pages:
        _in_version(d, page)

    # every check before any write
    checked: dict[str, tuple[dict[str, Slot], dict[str, Change]]] = {}
    for page, (texts, images) in pages.items():
        checked[page] = _checked(d, page, texts, images)
    source, knobs = _knobs(d)
    by_var = {k.var: k for k in knobs}
    sheet_values: dict[str, object] = {}
    for var, value in tweaks.items():
        knob = by_var.get(var)
        if knob is None:
            raise EditRefused(422, NOT_TWEAK)
        if _fmt(knob, value) != _now(knob) and source == "styles":
            sheet_values[var] = value  # the value it has now, however it is written, is no change
    inline = source == "inline" and bool(tweaks)
    if inline:  # every page that declares a variable gets it through its own knob: check them all first
        for page in sorted(d.site.pages):
            _inline_values(_page(d, page)[1], tweaks)
    # every page this save touches has been read: the version taken holds every page, so the folder must still be
    # what the user saw. Checked before the save's own pictures go into images/, which may fill a picture another
    # page shows (that is the save, never drift); `_write_site` checks each written file's bytes again.
    if not design_sites.is_current(vault_root, d.slug, d.site):
        raise EditRefused(409, CHANGED)

    for page, (_texts, images) in pages.items():
        slots, changes = checked[page]
        for sid, pic in images.items():
            try:
                ref = design_images.write_out(d.folder, pic.data, _stem(pic, sid))
            except design_images.ImageRefused as e:
                raise EditRefused(409, f"That picture cannot be saved: {e}.") from None
            slot = slots[sid]
            change = Change(src=ref if ref != slot.src else None,
                            alt=pic.alt if pic.alt is not None and _flat(pic.alt) != slot.text else None)
            if change.src is not None or change.alt is not None:
                changes[sid] = change

    files: dict[str, tuple[bytes, bytes]] = {}  # name: (as read, as it will be written)
    tweaked: list[str] = []
    tweak_pages: list[str] = []
    for page in sorted(set(pages) | (set(d.site.pages) if inline else set())):
        raw, html = _page(d, page)
        try:
            if page in checked and checked[page][1]:
                html = design_parts.apply(html, *checked[page])
            if inline:  # the text splice moved every offset after it: read the tweak spans again from its result
                found, values = _inline_values(html, tweaks)
                html = design_tweaks.apply(html, found, values)
                tweaked += [v for v in values if v not in tweaked]
                if values:
                    tweak_pages.append(page)
        except PartRefused as e:
            raise EditRefused(422, f"That change cannot be saved: {e}.") from None
        new = html.encode("utf-8")
        if new != raw:
            if _too_large(new, d.folder):
                raise EditRefused(422, TOO_LARGE)
            files[page] = (raw, new)
    if sheet_values:
        styles = read_plain(d.folder / design_sites.STYLES)
        manifest = read_plain(d.folder / design_sites.TWEAKS)
        if styles is None or manifest is None:
            raise EditRefused(409, CHANGED)
        try:  # the spans of the bytes written over, read again from them
            text = styles.decode("utf-8")
            css = design_tweaks.apply(text, design_tweaks.knobs_of(text, manifest.decode("utf-8", "replace"), sheet=True),
                                      sheet_values)
        except (UnicodeDecodeError, PartRefused):
            raise EditRefused(409, CHANGED) from None
        if len(css) > design_sites.STYLES_MAX:
            raise EditRefused(422, TOO_LARGE)
        files[design_sites.STYLES] = (styles, css.encode("utf-8"))
        tweaked = list(sheet_values)
    if not files:
        return None
    v = _write_site(vault_root, d, conv, files, design_sites.BY_YOU)
    if v is None:
        return None
    changed: dict[str, tuple[list[str], list[str]]] = {}
    for page, (slots, changes) in checked.items():
        texts = [i for i in changes if slots[i].kind == "text"]
        images = [i for i in changes if slots[i].kind == "images"]
        if texts or images:
            changed[page] = (texts, images)
    first = next(iter(pages), "")
    return Made(v, first if first in v.pages else v.entry, changed, [t for t in tweaks if t in tweaked],
                sorted(tweak_pages) if not sheet_values else [])


def _whole(n: object) -> bool:
    return isinstance(n, int) and not isinstance(n, bool)


def _read_copy(folder: Path, copy: str) -> bytes | None:
    """The bytes of the numbered copy `copy` (`<k>.<name>`): a regular file under one name only, opened without
    following a link, in a `.versions` that is a real folder. None otherwise."""
    vdir = folder / ".versions"
    try:
        if vdir.is_symlink() or not vdir.is_dir() or vdir.resolve() != vdir:
            return None
    except OSError:
        return None
    return read_plain(vdir / copy)


def _unembed(folder: Path, page: str) -> str:
    """The numbered copy's page with each embedded `data:` picture in an `<img>` written back out to
    `images/` (a file there with the same bytes is reused) and its `src` pointed at it. A `src` is changed
    only when embedding the new reference gives back exactly the text it had; otherwise it stays as written.
    A picture may be written out even when its `src` then stays (the file changed meanwhile)."""
    edits: list[tuple[int, int, str]] = []
    for el in design_html.scan(page):
        span = el.attr_span("src")
        src = el.attrs.get("src", "")
        if el.tag != "img" or span is None or not src[:5].lower() == "data:":
            continue
        raw = page[span[0]:span[1]]
        data = _decode_uri(src)
        if data is None or design_images.data_uri(design_images.sniff(data), data) != raw:
            continue  # embedding a file never writes this text: leave it, rather than write a file for nothing
        try:
            name = design_images.same_bytes(folder, data)
            ref = (f"{design_images.IMAGES}/{name}" if name is not None
                   else design_images.write_out(folder, data, el.attrs.get("data-zen-id") or "picture"))
        except (design_images.ImageRefused, OSError):
            continue
        again = design_images.embed(f'<img src="{ref}">'.encode("utf-8"), folder, design_studio.BRIDGE_MAX_BYTES)[0]
        if again == f'<img src="{raw}">'.encode("utf-8"):
            edits.append((span[0], span[1], ref))
    pieces: list[str] = []
    at = 0
    for a, b, ref in edits:  # in document order, as `scan` gives them
        pieces += (page[at:a], ref)
        at = b
    pieces.append(page[at:])
    return "".join(pieces)


def _absent(p: Path) -> bool:
    return not p.exists() and not p.is_symlink()


def _live_bytes(p: Path) -> bytes | None:
    """The bytes of a file that is to be written over, None when there is none; a link, or anything but a
    regular file under one name, is NOT_RESTORABLE."""
    if _absent(p):
        return None
    data = read_plain(p)
    if data is None:
        raise EditRefused(409, NOT_RESTORABLE)
    return data


def restore(vault_root: Path, conv: Any, version: int, newest: int) -> Made | None:
    """Make site version `version` the design again, as a new newest version: every page of it written back,
    each live page and shared file it lacks removed (their copies stay in history), its shared files written
    back. `newest` is the newest version the user saw (else 409 CHANGED); `version` an earlier one (else 422
    NOT_EARLIER). Every check comes before any write, and anything that cannot be put back exactly is 409
    NOT_RESTORABLE: a page under an old name (a record sits where a bot can write: such a name is never written
    to the folder), a page whose copy does not come back byte for byte once its pictures are written out to
    `images/` and embedded again, a live file to remove that is a link, not a regular file or has a second hard
    link. Pictures written out may stay when a later check fails. None when the folder already shows that
    version. No copy or record is rewritten or removed."""
    d = _current(vault_root, conv)
    if not _whole(newest) or newest != d.site.version:
        raise EditRefused(409, CHANGED)
    old = None
    if _whole(version) and 1 <= version < d.site.version:
        old = next((v for v in design_sites.history(vault_root, d.slug, conv) if v.version == version), None)
    if old is None:
        raise EditRefused(422, NOT_EARLIER)
    if any(not design_sites.PAGE.fullmatch(p) for p in old.pages):
        raise EditRefused(409, NOT_RESTORABLE)
    copies: dict[str, bytes] = {}  # the version's pages and shared files as it recorded them
    for name, copy in [*old.pages.items(), (design_sites.STYLES, old.styles), (design_sites.TWEAKS, old.tweaks)]:
        if copy is not None:
            data = _read_copy(d.folder, copy)
            if data is None:
                raise EditRefused(422, NOT_EARLIER)
            copies[name] = data

    files: dict[str, tuple[bytes | None, bytes | None]] = {}  # name: (as read, as it will be: None removes it)
    try:
        live = design_sites.pages_of(d.folder)
    except SiteRefused:
        raise EditRefused(409, NOT_RESTORABLE) from None
    for name in [*live, design_sites.STYLES, design_sites.TWEAKS]:
        if name in copies:
            continue
        now = _live_bytes(d.folder / name)  # only a regular file under one name, directly in the folder, is removed
        if now is not None:
            files[name] = (now, None)
    for name in (design_sites.STYLES, design_sites.TWEAKS):
        if name in copies and (now := _live_bytes(d.folder / name)) != copies[name]:
            files[name] = (now, copies[name])
    restored: dict[str, bytes] = {}  # each page of the version as it will be written
    for name in sorted(old.pages):  # last: writing a picture out is the only write before the files
        want = copies[name]
        try:
            page = want.decode("utf-8")  # strict; a BOM stays as the first character, as `embed` keeps it
        except UnicodeDecodeError:
            raise EditRefused(409, NOT_RESTORABLE) from None
        new = _unembed(d.folder, page).encode("utf-8")
        if design_images.embed(new, d.folder, design_studio.BRIDGE_MAX_BYTES)[0] != want:
            raise EditRefused(409, NOT_RESTORABLE)
        restored[name] = new
    # a picture one page wrote out can change how a page checked before it renders: every page again, against the
    # final `images/`, before any page is written
    for name, new in restored.items():
        if design_images.embed(new, d.folder, design_studio.BRIDGE_MAX_BYTES)[0] != copies[name]:
            raise EditRefused(409, NOT_RESTORABLE)
        if (now := _live_bytes(d.folder / name)) != new:
            files[name] = (now, new)
    if not files:
        return None
    v = _write_site(vault_root, d, conv, files, design_sites.BY_RESTORE, restored=version)
    if v is None:
        return None
    shown = d.site.page or d.site.entry
    return Made(v, shown if shown in v.pages else v.entry, {}, [])


def zip_bytes(vault_root: Path, conv: Any, fonts: Path | None = None) -> bytes:
    """A ZIP of the newest site version as the folder holds it: every page (its `<link>` to `styles.css` kept),
    `styles.css` and `tweaks.json` when the version has them, and each regular, single-link file directly in
    `images/` whose name a design picture may have (no picture over the picture limit). No link is followed, no
    subfolder read, nothing else taken. More than EXPORT_MAX_BYTES in all is refused, a file's size checked before
    it is read and every read bounded. With `fonts` (the font library), the fonts the styles refer to travel in
    `fonts/<family>/` with each family's `OFL.txt`, and those references are rewritten to point there. Reads only:
    the export route runs it in a thread."""
    found = _design(vault_root, conv)
    if found is None:
        raise EditRefused(409, SHOW_AGAIN)
    _slug, folder, v = found
    entries: list[tuple[str, bytes]] = []
    total = 0

    def add(name: str, data: bytes) -> None:
        nonlocal total
        total += len(data)
        if total > EXPORT_MAX_BYTES:
            raise EditRefused(409, EXPORT_TOO_LARGE)
        entries.append((name, data))

    def size(p: Path) -> int | None:
        try:
            return p.lstat().st_size
        except OSError:
            return None

    shared = [n for n, copy in ((design_sites.STYLES, v.styles), (design_sites.TWEAKS, v.tweaks)) if copy is not None]
    texts: dict[str, bytes] = {}
    for name in [*sorted(v.pages), *shared]:
        left = EXPORT_MAX_BYTES - total
        n = size(folder / name)
        if n is not None and n > left:  # past the budget: refused before a byte of it is read
            raise EditRefused(409, EXPORT_TOO_LARGE)
        data = read_plain(folder / name, left)
        if data is None:
            raise EditRefused(409, SHOW_AGAIN)
        texts[name] = data
        total += len(data)  # counted as read, so each later read is bounded by what is left
    if fonts is not None:
        raw = sum(len(b) for b in texts.values())
        carried = _carry_fonts(Path(fonts), texts)
        total -= raw - sum(len(b) for b in texts.values())  # a rewritten reference is shorter
        for name, data in carried:
            add(name, data)
    entries.extend(texts.items())
    d = folder / design_images.IMAGES
    try:
        names = sorted(p.name for p in design_images._images_dir(folder).iterdir()) if d.exists() else []
    except (design_images.ImageRefused, OSError):
        names = []  # a link or an unreadable folder: the site without its pictures
    for name in names:
        if not design_images.NAME.fullmatch(name):
            continue
        n = size(d / name)
        if n is not None and n <= design_images.PICTURE_MAX_BYTES and n > EXPORT_MAX_BYTES - total:
            raise EditRefused(409, EXPORT_TOO_LARGE)
        data = read_plain(d / name, design_images.PICTURE_MAX_BYTES)
        if data is not None:
            add(f"{design_images.IMAGES}/{name}", data)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    return out.getvalue()


def _carry_fonts(root: Path, texts: dict[str, bytes]) -> list[tuple[str, bytes]]:
    """Add the library fonts the site's styles refer to, within the family and file caps across the whole site,
    and rewrite their references in `texts` (the shared sheet, and each page's own `<style>` text, found as
    `page_html` finds it). Answers the files to add: each font, then each family's licence."""
    catalog = design_fonts.load_catalog(root)
    sheet: str | None = None
    pages: dict[str, tuple[str, list[tuple[int, int]]]] = {}
    for name, data in texts.items():
        if name == design_sites.STYLES or name.endswith(".html"):
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                continue  # a non-UTF-8 page is left unrewritten, as other studio routes refuse it
            if name == design_sites.STYLES:
                sheet = text
            else:
                spans = sorted(el.inner for el in design_html.scan(text) if el.tag == "style" and el.inner is not None)
                pages[name] = (text, spans)
    css_texts = ([sheet] if sheet is not None else []) + [t[i:j] for _n, (t, sp) in sorted(pages.items()) for i, j in sp]
    families: list[str] = []
    included: dict[str, bytes] = {}
    licences: dict[str, bytes | None] = {}
    for ref in design_fonts.refs("\n".join(css_texts)):
        family = ref.partition("/")[0]
        if (family not in families and len(families) >= design_fonts.MAX_FAMILIES) or len(included) >= design_fonts.MAX_FILES:
            continue
        if family not in licences:
            licences[family] = design_fonts.read_licence(root, catalog, family) or None  # empty is unreadable
        if licences[family] is None:
            continue
        data = design_fonts.read_font(root, catalog, ref)
        if data is None:
            continue
        if family not in families:
            families.append(family)
        included[ref] = data
    if not included:
        return []
    out = [(f"fonts/{ref}", data) for ref, data in included.items()]
    out += [(f"fonts/{family}/OFL.txt", licences[family]) for family in families]
    keys = set(included)
    if sheet is not None:
        new = design_fonts.rewrite_for_export(sheet, keys)
        if new != sheet:
            texts[design_sites.STYLES] = new.encode("utf-8")
    for name, (text, spans) in pages.items():
        new = text
        for i, j in reversed(spans):
            new = new[:i] + design_fonts.rewrite_for_export(new[i:j], keys) + new[j:]
        if new != text:
            texts[name] = new.encode("utf-8")
    return out


def _remove(p: Path) -> None:
    """Remove a regular file under one name only; a link (never followed) or anything else raises OSError."""
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        raise OSError("not a plain file")
    os.unlink(p)


def _write_site(vault_root: Path, d: _Site, conv: Any, files: dict[str, tuple[bytes | None, bytes | None]], by: str,
                restored: int | None = None) -> SiteVersion | None:
    """Make each file of `files` (name: (bytes as read or None when absent, new bytes or None to remove it)) as
    it will be, whole, and take one site version. Every file is checked unchanged before any is touched; removals
    go first. Any failure (a write or removal that fails, a version that cannot be taken, a bug) puts every file
    already touched back from the bytes read first, a page this made included; a refusal then answers 409 and
    anything else is raised again. None when the site renders as the newest version already does."""
    for name, (old, _new) in files.items():
        p = d.folder / name
        if (old is None and not _absent(p)) or (old is not None and read_plain(p) != old):
            raise EditRefused(409, CHANGED)
    gone = sorted(n for n, (_o, new) in files.items() if new is None)
    done: list[str] = []
    try:
        for name in gone + sorted(n for n in files if n not in gone):
            new = files[name][1]
            if new is None:
                _remove(d.folder / name)
            else:
                _replace(d.folder / name, new)
            done.append(name)
        return design_sites.snapshot_site(vault_root, d.slug, conv, by, restored)
    except Exception as e:  # noqa: BLE001 - any failure puts the files back; a bug is raised again after
        stuck = False
        for name in reversed(done):
            old = files[name][0]
            try:
                if old is None:
                    _remove(d.folder / name)
                else:
                    _replace(d.folder / name, old)
            except OSError:
                stuck = True  # that file keeps the change with no version: the next request catches it up as a version
        if not isinstance(e, (OSError, SiteRefused, design_studio.SnapshotRefused)):
            raise
        raise EditRefused(409, NOT_PUT_BACK if stuck else NOT_SAVED) from None
