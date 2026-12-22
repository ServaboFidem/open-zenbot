"""Design Studio routes: `/designs`, `/design-systems`, design system selection, direct edits, restore, export, and site pages."""

from __future__ import annotations

import asyncio
import base64
import binascii
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, StrictFloat, StrictInt, StrictStr

from src.memory.exclusion import exclusion
from src.memory.ledger import Kind

from . import design_images, design_sites, design_studio, design_systems, studio_edits, studio_helpers


class DesignSystemIn(BaseModel):
    slug: str | None


class DesignPictureIn(BaseModel):
    name: StrictStr
    data: StrictStr  # base64, decoded by the route after its size is checked
    alt: StrictStr | None = None


class DesignPageChangesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texts: dict[str, StrictStr] = {}
    images: dict[str, DesignPictureIn] = {}


class DesignChangesIn(BaseModel):
    """One save: the texts and pictures of each page, and the site's tweaks (a range knob's value is a number).
    `version` is the newest site version. A field of the old one-page shape (`texts` at the top) is refused."""
    model_config = ConfigDict(extra="forbid")
    version: StrictInt
    pages: dict[str, DesignPageChangesIn] = {}
    tweaks: dict[str, StrictStr | StrictInt | StrictFloat] = {}


class DesignRestoreIn(BaseModel):
    version: StrictInt
    newest: StrictInt


def design_router(
    h: Any,
    *,
    conversation_view: Callable[[Any], dict[str, Any]],
    preview_csp: str,
) -> tuple[APIRouter, Callable[..., Response]]:
    """Returns `(router, site_page)` so attachment serving can render site pages identically."""
    r = APIRouter()

    @r.get("/designs")
    async def list_designs() -> dict[str, Any]:
        """Every design made in a studio bot's own conversation, newest conversation first, for the Design page:
        one entry per conversation and design, with its newest numbered copy. Names only, never a path."""
        found: list[dict[str, Any]] = []
        studio = {bid for bid, b in h.bots.items() if b.studio}
        root = h.config.vault_root
        for c in h.conversations.recent(studio, 10_000):
            for slug in design_sites.designs_of(root, c):
                hist = design_sites.history(root, slug, c)
                if not hist:
                    continue
                v = hist[-1]
                title, last_att = "", ""
                for ex in c.exchanges:
                    for a in ex.attachments:
                        ref = design_sites.site_ref(a)
                        rev = None if ref else design_studio.revision_of(root, Path(a["path"]))
                        if (ref and ref[0] == slug) or (rev and rev[0] == slug):
                            title, last_att = a["title"], a["id"]
                found.append({"conversation_id": c.id, "bot_id": c.owner, "design": slug, "title": title, "name": v.entry,
                              "entry": v.entry, "version": v.version, "versions": len(hist), "pages": len(v.pages),
                              "attachment_id": v.att_id or last_att, "updated_at": c.updated_at})
        out, _ = exclusion.redact_obj({"designs": found})
        return out

    @r.get("/design-systems")
    async def list_design_systems() -> dict[str, Any]:
        return {"design_systems": design_systems.available(h.config.design_systems_dir, h.config.vault_root)}

    @r.put("/conversations/{conv_id}/design-system")
    async def set_design_system(conv_id: str, body: DesignSystemIn) -> dict[str, str]:
        if h.conversations.get(conv_id) is None:
            raise HTTPException(404, "no such conversation")
        source = ""
        if body.slug is not None:  # picking loads it, so a too-large or unsafe one is refused now with its reason
            try:
                source = design_systems.load(h.config.design_systems_dir, h.config.vault_root, body.slug).source
            except KeyError:
                raise HTTPException(404, "no such design system") from None
            except design_systems.DesignSystemError as e:
                raise HTTPException(422, str(e)) from None
        h.conversations.set_design_system(conv_id, body.slug or "", source)
        return {"design_system": body.slug or ""}

    # The user's own changes to a design (studio_edits): each new version is recorded as an `edit` exchange, so
    # the pane and GET /designs find it as they find any revision. No route holds an `await` between its first
    # check and its last write; a body is decoded and checked before the first check.

    def _studio_design(conv_id: str) -> Any:
        """A studio bot's own conversation that has a design (else 404) and no task under way (else 409)."""
        conv = h.conversations.get(conv_id)
        owner = h.bots.get(conv.owner) if conv is not None else None
        if (conv is None or owner is None or not owner.studio or conv.kind != "bot"
                or not design_sites.designs_of(h.config.vault_root, conv)):
            raise HTTPException(404, "no such design")
        if any(ex.outcome == "pending" for ex in conv.exchanges):
            raise HTTPException(409, "Wait for the task to finish.")
        return conv

    def _site_version_now(conv: Any) -> int | None:
        found = design_sites.newest(h.config.vault_root, conv)
        return found[1].version if found else None

    def _edit_refused(conv: Any, action: str, e: studio_edits.EditRefused) -> HTTPException:
        h.ledger.append(Kind.design_edit, conv.owner, "", event="refused", action=action, reason=e.status,
                        site_version=_site_version_now(conv))
        message = "The design would be too large." if e.message == studio_edits.TOO_LARGE else e.message
        return HTTPException(e.status, message)

    def _record_version(conv: Any, slug: str, v: design_sites.SiteVersion, page: str, reply: str) -> Any:
        """Attach a new site version in a finished `edit` exchange, opening on `page`, and write its `version`
        entry. It keeps the title of the conversation's newest attachment of the same design (the name the
        Designer gave it), else the page."""
        root = h.config.vault_root
        newest = studio_helpers.newest_revision(root, conv)
        title = newest[0].get("title") if newest and newest[1][0] == slug else ""
        copy = root.resolve() / "designs" / slug / ".versions" / v.pages[page]
        ex = h.conversations.record_edit(conv.id, reply, {
            "id": uuid4().hex[:10], "title": title or page, "path": str(copy), "version": v.version,
            "design": slug, "page": page, "site": True})
        h.log_site_version(conv.owner, ex.session_id, v)
        return ex

    def _slug(conv: Any) -> str:
        return design_sites.designs_of(h.config.vault_root, conv)[-1]  # the design `studio_edits` worked on

    def _catch_up(conv: Any, action: str, refused: str | None = None) -> None:
        """Working files the Designer changed or added without attaching them become a site version first. A
        catch-up that cannot take one answers its own sentence, or `refused` when given."""
        try:
            v = studio_edits.catch_up(h.config.vault_root, conv)
        except studio_edits.EditRefused as e:
            if refused is not None:
                e = studio_edits.EditRefused(e.status, refused)
            raise _edit_refused(conv, action, e) from None
        if v is not None:
            ex = _record_version(conv, _slug(conv), v, v.entry,
                                 f"Changes the Designer had not shown are now Version {v.version}.")
            h.ledger.append(Kind.design_edit, conv.owner, ex.session_id, event="catch_up", version=v.version,
                            site_version=v.version)

    def _counted(n: int, word: str) -> str:
        return f"{n} {word}" + ("" if n == 1 else "s")

    def _changed_reply(made: studio_edits.Made) -> str:
        """One group per changed page in page-name order, then the tweaks: "(every page)" when they went to
        `styles.css`, else the pages whose own tweak block took them."""
        groups = []
        for page in sorted(made.pages):
            texts, images = made.pages[page]
            parts = [_counted(n, word) for n, word in ((len(texts), "text"), (len(images), "picture")) if n]
            if parts:
                groups.append(" and ".join(parts) + f" on {page}")
        if made.tweaks:
            where = made.tweak_pages
            on = ("every page" if not where else "on " + (where[0] if len(where) == 1
                                                         else ", ".join(where[:-1]) + " and " + where[-1]))
            groups.append(_counted(len(made.tweaks), "tweak") + f" ({on})")
        if not groups:
            return "You changed the design."
        return "You changed " + (groups[0] if len(groups) == 1 else ", ".join(groups[:-1]) + " and " + groups[-1]) + "."

    def _pictures(body: DesignChangesIn) -> dict[str, dict[str, studio_edits.Picture]]:
        """Each page's pictures decoded, counted across the pages and each checked for size before any is
        decoded; else 422."""
        if sum(len(p.images) for p in body.pages.values()) > studio_edits.MAX_IMAGES:
            raise HTTPException(422, f"At most {studio_edits.MAX_IMAGES} pictures can be saved at once.")
        for p in body.pages.values():
            for pic in p.images.values():
                padding = len(pic.data) - len(pic.data.rstrip("="))
                if len(pic.data) // 4 * 3 - padding > design_images.PICTURE_MAX_BYTES:
                    raise HTTPException(422, f"A picture can be at most {design_images.PICTURE_MAX_BYTES:,} bytes.")
        out: dict[str, dict[str, studio_edits.Picture]] = {}
        for page, p in body.pages.items():
            out[page] = {}
            for sid, pic in p.images.items():
                try:
                    data = base64.b64decode(pic.data, validate=True)
                except (binascii.Error, ValueError):
                    raise HTTPException(422, "That picture could not be read.") from None
                out[page][sid] = studio_edits.Picture(pic.name, data, pic.alt)
        return out

    @r.get("/conversations/{conv_id}/design/slots")
    async def design_slots(conv_id: str, page: str | None = None) -> dict[str, Any]:
        conv = _studio_design(conv_id)
        _catch_up(conv, "slots")
        try:
            view = studio_edits.slots_view(h.config.vault_root, conv, page)
        except studio_edits.EditRefused as e:
            raise _edit_refused(conv, "slots", e) from None
        out, _ = exclusion.redact_obj(view)
        return out

    @r.post("/conversations/{conv_id}/design/changes")
    async def save_design_changes(conv_id: str, body: DesignChangesIn) -> dict[str, Any]:
        pictures = _pictures(body)
        conv = _studio_design(conv_id)
        _catch_up(conv, "changes")
        try:
            made = studio_edits.save(h.config.vault_root, conv, body.version,
                                     {page: (dict(p.texts), pictures[page]) for page, p in body.pages.items()},
                                     dict(body.tweaks))
        except studio_edits.EditRefused as e:
            raise _edit_refused(conv, "changes", e) from None
        if made is None:
            return {"version": None, "conversation": conversation_view(conv)}
        ex = _record_version(conv, _slug(conv), made.site, made.page, _changed_reply(made))
        ids = [i for page in sorted(made.pages) for i in made.pages[page][0] + made.pages[page][1]]
        h.ledger.append(Kind.design_edit, conv.owner, ex.session_id, event="save", version=made.version,
                        site_version=made.version, pages=sorted(made.pages),
                        texts=sum(len(t) for t, _ in made.pages.values()),
                        pictures=sum(len(i) for _, i in made.pages.values()), tweaks=len(made.tweaks), ids=ids)
        return {"version": made.version, "conversation": conversation_view(conv)}

    @r.post("/conversations/{conv_id}/design/restore")
    async def restore_design_version(conv_id: str, body: DesignRestoreIn) -> dict[str, Any]:
        conv = _studio_design(conv_id)
        _catch_up(conv, "restore", studio_edits.NOT_RESTORABLE)  # every live page is in the newest version first
        try:
            made = studio_edits.restore(h.config.vault_root, conv, body.version, body.newest)
        except studio_edits.EditRefused as e:
            raise _edit_refused(conv, "restore", e) from None
        if made is None:
            return {"version": None, "conversation": conversation_view(conv)}
        ex = _record_version(conv, _slug(conv), made.site, made.page,
                             f"You restored Version {body.version} as Version {made.version}.")
        h.ledger.append(Kind.design_edit, conv.owner, ex.session_id, event="restore", **{"from": body.version},
                        to=made.version)
        return {"version": made.version, "conversation": conversation_view(conv)}

    @r.get("/conversations/{conv_id}/design/export.zip")
    async def export_design_zip(conv_id: str) -> Response:
        conv = _studio_design(conv_id)
        _catch_up(conv, "export")
        slug, version = _slug(conv), _site_version_now(conv)
        try:
            data = await asyncio.to_thread(studio_edits.zip_bytes, h.config.vault_root, conv,
                                           h.config.design_fonts_dir)
        except studio_edits.EditRefused as e:
            raise _edit_refused(conv, "export", e) from None
        h.ledger.append(Kind.design_edit, conv.owner, "", event="export", format="zip", version=version,
                        site_version=version)
        filename = re.sub(r"[^A-Za-z0-9._-]", "", slug) or "design"
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{filename}.zip"',
                                 "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})

    def site_page(slug: str, n: int, page: str, studio: bool, conv: Any, policy: str = preview_csp) -> Response:
        """One page of a site version as served: its style sheet inlined, closed, the bridge only for the pane."""
        root = h.config.vault_root
        v = next((x for x in design_sites.history(root, slug, conv) if x.version == n), None)
        if v is None:
            raise HTTPException(404, "no such design")
        try:
            data = design_sites.page_html(root, slug, v, page, bridge=studio, fonts=h.config.design_fonts_dir)
        except KeyError:
            raise HTTPException(404, design_sites.NOT_IN_VERSION.format(n=n)) from None
        except (design_sites.SiteRefused, design_studio.SnapshotRefused):  # a linked `.versions` is no copy to read
            raise HTTPException(409, "This page cannot be shown.") from None
        return Response(data, media_type="text/html", headers={
            "Content-Security-Policy": policy, "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline"})

    @r.get("/conversations/{conv_id}/design/{slug}/v/{n}/{page}")
    async def conversation_design_page(conv_id: str, slug: str, n: str, page: str, studio: str = "") -> Response:
        """A page of a site version. The design is in the path, so a signature names it; only `studio` (which adds
        the bridge) rides unsigned in the query."""
        conv = h.conversations.get(conv_id)
        if conv is None or not n.isascii() or not n.isdigit() or len(n) > 9:
            raise HTTPException(404, "no such design")
        if slug not in design_sites.designs_of(h.config.vault_root, conv) or not design_sites.page_name_ok(page):
            raise HTTPException(404, "no such design")
        return site_page(slug, int(n), page, studio == "1", conv)

    return r, site_page
