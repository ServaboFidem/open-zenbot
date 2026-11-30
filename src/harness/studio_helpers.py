"""A helper bot's turn on a design another bot owns: the worksheet it reads, and applying the changes it
placed to the design's working file. The harness wires these into a task (`Harness.start_helper`)."""
from __future__ import annotations

import base64
import binascii
import dataclasses
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from . import design_images, design_parts, design_sites, design_studio
from .design_parts import Change, PartRefused, Slot

RULES = ("You are helping on a design another bot owns. Change only what the list above names, through the tools. "
         "Say in your reply what you changed.")
CHANGED = "The design changed while I was working, so my changes were not applied."
TOO_LARGE = "The design would be too large to comment on, so my changes were not applied."
NO_COPY_KEPT = ("My changes are in the design file, but no numbered copy could be made, so they do not show as "
                "a new version. The earlier source was kept.")
ATTACH_REFUSED = ("Not attached: the design is attached for you when you finish. "
                  "Place your changes with the design tools.")


@dataclass
class PartTurn:
    kind: str  # "text" | "images"
    slug: str
    name: str  # the page's file name (the same as `page`)
    version: int  # the site version the user was looking at
    source: str  # the working page's text when the worksheet was read
    slots: dict[str, Slot]
    sheet: list[str]  # ids on the worksheet
    page: str  # the one page of the site the turn works on
    copy: str  # the page copy (`.versions/<copy>`) the worksheet was read from
    changes: dict[str, Change] = field(default_factory=dict)
    site: design_sites.SiteVersion | None = None  # the site version the worksheet was read from: every other file must still be it


@dataclass
class Applied:
    copy: Path | None  # the new numbered copy, or None when no new copy was made
    refused: str = ""  # for the ledger: why nothing was written
    sentence: str = ""  # for the reply: what the user is told when nothing was written
    kept_before: bool = False  # a refused copy whose working file could not be put back: the kept source stays


def design_dir(vault_root: Path, slug: str) -> Path | None:
    """`<vault>/designs/<slug>`, resolved; None when it is a link, not a folder, or resolves elsewhere."""
    designs = vault_root.resolve() / "designs"
    folder = designs / slug
    try:
        if (designs.is_symlink() or folder.is_symlink() or not folder.is_dir()
                or folder.resolve() != folder or len(folder.relative_to(designs).parts) != 1):
            return None
    except (OSError, ValueError):
        return None
    return folder


def newest_revision(vault_root: Path, conv: Any) -> tuple[dict[str, str], tuple[str, int, str]] | None:
    """The conversation's newest design revision: (its attachment, (slug, version, file name))."""
    return next(((a, rev) for ex in reversed(conv.exchanges) for a in reversed(ex.attachments)
                 if (rev := design_studio.revision_of(vault_root, Path(a["path"])))), None)


def _read_source(live: Path) -> bytes | None:
    try:
        if live.is_symlink() or not live.is_file():
            return None
        return live.read_bytes()
    except OSError:
        return None


def _decode_uri(src: str) -> bytes | None:
    head, _, body = src.partition(",")
    if not head.lower().endswith(";base64"):
        return None
    try:
        data = base64.b64decode(re.sub(r"\s", "", body), validate=True)
    except (binascii.Error, ValueError):
        return None
    return data if len(data) <= design_images.PICTURE_MAX_BYTES and design_images.sniff(data) else None


def _pictures(folder: Path, sheet: list[Slot], all_slots: dict[str, Slot]) -> tuple[list[Slot], dict[str, str]]:
    """Write each picture still embedded as `data:` out to `images/`, and read each picture's size. A picture
    that cannot be written out leaves the worksheet."""
    kept: list[Slot] = []
    sizes: dict[str, str] = {}
    for slot in sheet:
        if slot.src == "data:":
            data = _decode_uri(slot.element.attrs.get("src", ""))
            if data is None:
                continue
            try:
                ref = design_images.write_out(folder, data, slot.id)
            except (design_images.ImageRefused, OSError):
                continue
            slot = dataclasses.replace(slot, src=ref)
            all_slots[slot.id] = slot
        try:
            dims = design_images.dimensions(design_images.load(folder, slot.src[len(design_images.IMAGES) + 1:])[1])
        except design_images.ImageRefused:
            dims = None
        if dims:
            sizes[slot.id] = f"{dims[0]}x{dims[1]} pixels"
        kept.append(slot)
    return kept, sizes


def _too_large(html: bytes, folder: Path) -> bool:
    """Whether the copy of this page would be over BRIDGE_MAX_BYTES or leave a picture out for its size."""
    data, notes = design_images.embed(html, folder, design_studio.BRIDGE_MAX_BYTES)
    return len(data) > design_studio.BRIDGE_MAX_BYTES or any(why == design_images.TOO_LARGE for _, why in notes)


def prepare(vault_root: Path, conv: Any, places: list[str], comments: list[dict[str, str]],
            page: str | None = None) -> tuple[PartTurn, str] | None:
    """The turn and its worksheet block for a helper that places `places` on one page (`page`, else the entry
    page) of this conversation's newest site version, or None: no design, a page that version does not hold,
    working files that are not exactly that version, a copy already too large (`_too_large`), or nothing on the
    worksheet. With comments, the worksheet holds the picked elements that are slots; without, every slot of the kind."""
    found = design_sites.newest(vault_root, conv)
    if found is None:
        return None
    slug, v = found
    page = page or v.entry
    folder = design_dir(vault_root, slug)
    if folder is None or page not in v.pages:
        return None
    name, version, copy = page, v.version, v.pages[page]
    live = folder / name
    raw = _read_source(live)
    if raw is None or not design_sites.is_current(vault_root, slug, v) or _read_source(live) != raw:
        return None
    if _too_large(raw, folder):  # the helper's copy would be refused, so the Designer takes it
        return None
    try:
        source = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    all_slots = design_parts.slots(source, folder)
    picked = [c.get("element_id", "") for c in comments] if comments else None
    for kind in places:
        sheet = design_parts.worksheet(all_slots, kind, picked)
        sizes: dict[str, str] = {}
        if kind == "images" and sheet:
            sheet, sizes = _pictures(folder, sheet, all_slots)
        if sheet:
            break
    else:
        return None
    turn = PartTurn(kind, slug, name, version, source, all_slots, [s.id for s in sheet], page=name, copy=copy, site=v)
    return turn, design_parts.block(f"designs/{slug}/{name}", version, sheet, kind, sizes)


def _replace(live: Path, data: bytes) -> None:
    """Write the file whole or not at all: a temporary file beside it, then a rename over it."""
    tmp = live.with_name(f".{live.name}.{uuid4().hex[:8]}.tmp")
    try:
        with open(tmp, "xb") as out:
            out.write(data)
        os.replace(tmp, live)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


NO_EARLIER = "the earlier version of the design is no longer there"
CHANGED_SINCE = "the design has changed since this version; ask the Designer for the change instead"


def restore(vault_root: Path, copy: Path, earlier: Path | None = None) -> str | None:
    """Put the working file back to the source kept before the helper's change that made the numbered
    `copy`. Only while the working file is still the helper's result, so no later edit is lost, and (with
    `earlier`, the numbered copy the helper started from) only when the kept source with today's pictures
    still renders as that copy: a picture changed in place since cannot be put back. Writes whole or not at
    all; returns the reason when it cannot (and then changes nothing)."""
    rev = design_studio.revision_of(vault_root, copy)
    before = design_studio.before_of(vault_root, copy)
    folder = design_dir(vault_root, rev[0]) if rev else None
    if rev is None or before is None or folder is None:
        return NO_EARLIER
    live = folder / rev[2]
    try:
        if live.is_symlink() or not live.is_file():
            return NO_EARLIER
        if not design_studio.is_current(vault_root, live, copy):
            return CHANGED_SINCE
        data = before.read_bytes()
        if earlier is not None and design_images.embed(
                data, folder, design_studio.BRIDGE_MAX_BYTES)[0] != earlier.read_bytes():
            return NO_EARLIER
        _replace(live, data)
    except OSError:
        return NO_EARLIER
    return None


def apply(vault_root: Path, turn: PartTurn) -> Applied:
    """Splice the turn's changes into the working file, keep the source it replaced, and take a numbered
    copy. Writes nothing unless the working file is still the one the worksheet was read from, every other page
    and shared file is still what the site version it was read from holds (the site version the task's end takes
    holds them all), and the copy stays within BRIDGE_MAX_BYTES; a failure part-way puts the working file back."""
    folder = design_dir(vault_root, turn.slug)
    if folder is None:
        return Applied(None, "folder", "My changes were not applied: the design folder is not a plain folder.")
    live = folder / turn.name
    raw = _read_source(live)
    if raw is None or raw != turn.source.encode("utf-8"):
        return Applied(None, "changed", CHANGED)
    if turn.site is not None and not design_sites.is_current(vault_root, turn.slug, turn.site, skip=turn.page):
        return Applied(None, "changed", CHANGED)
    try:
        new = design_parts.apply(turn.source, turn.slots, turn.changes).encode("utf-8")
    except PartRefused as e:
        return Applied(None, "refused", f"My changes were not applied: {e}.")
    if new == raw:
        start = folder / ".versions" / turn.copy  # the page copy the worksheet was read from
        if design_studio.is_current(vault_root, live, start):
            return Applied(None, "no change")
        return _pictures_changed(vault_root, live, folder, raw)
    if _too_large(new, folder):
        return Applied(None, "too large", TOO_LARGE)
    try:
        n = design_studio.next_number(vault_root, live)
        before = design_studio.keep_before(vault_root, live, n, raw)
    except (design_studio.SnapshotRefused, OSError):
        return Applied(None, "not kept", "My changes were not applied: the earlier version could not be kept.")
    try:
        _replace(live, new)
    except OSError:
        before.unlink(missing_ok=True)
        return Applied(None, "not written", "My changes were not applied: the design file could not be written.")
    try:
        copy = design_studio.snapshot(vault_root, live)
        if copy is None:
            raise design_studio.SnapshotRefused("not a design file")
    except (design_studio.SnapshotRefused, OSError) as e:
        why = str(e) if isinstance(e, design_studio.SnapshotRefused) else "the copy could not be written"
        try:
            _replace(live, raw)
        except OSError:  # the working file holds the changes: keep the source it replaced
            return Applied(None, "no copy", NO_COPY_KEPT, kept_before=True)
        before.unlink(missing_ok=True)
        return Applied(None, "no copy", f"My changes were not applied: {why}.")
    rev = design_studio.revision_of(vault_root, copy)
    if rev is None or rev[1] != n:
        # the page renders as the newest copy already does (a `data:` picture written out with the same bytes):
        # no new revision, so the kept source belongs to none and nothing is attached
        before.unlink(missing_ok=True)
        return Applied(None, "no change")
    return Applied(copy)


def _pictures_changed(vault_root: Path, live: Path, folder: Path, raw: bytes) -> Applied:
    """The source is unchanged but the page is not (a picture file was changed in place during the turn): a
    numbered copy of the page as it now is, with no kept source, so a Redo of it is refused rather than
    pretending to put the earlier pictures back."""
    if _too_large(raw, folder):
        return Applied(None, "too large", TOO_LARGE)
    try:
        n = design_studio.next_number(vault_root, live)
        copy = design_studio.snapshot(vault_root, live)
        if copy is None:
            raise design_studio.SnapshotRefused("not a design file")
    except (design_studio.SnapshotRefused, OSError) as e:
        why = str(e) if isinstance(e, design_studio.SnapshotRefused) else "the copy could not be written"
        return Applied(None, "no copy", f"A picture on the page changed, but no numbered copy could be made: {why}.")
    rev = design_studio.revision_of(vault_root, copy)
    if rev is None or rev[1] != n:
        return Applied(None, "no change")  # the page renders as an existing copy already does
    try:
        if (stale := design_studio.before_of(vault_root, copy)) is not None:
            stale.unlink(missing_ok=True)  # left from a crash; it belongs to no change of this copy
    except OSError:
        pass  # a Redo still checks the kept source against the version the helper started from
    return Applied(copy)
