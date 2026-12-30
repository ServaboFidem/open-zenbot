"""MCP servers, Allowed Folders, and Routines routes."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.memory.ledger import Kind

from . import allowed_folders, mcp_keys
from .allowed_folders import AllowedFolders
from .mcp_client import load_config as load_mcp_config
from .mcp_keys import McpKeys
from .scheduler import Routine, RoutineError, RoutineStore, Schedule, Scheduler, next_run, parse_schedule
from .user_mcps import (
    TOKEN_VAR as REMOTE_TOKEN_VAR,
    RemoteMcpEntry,
    RemoteMcpError,
    UserMcps,
    probe_remote_mcp,
    suggest_name,
    validate_name,
    validate_remote_url,
)


class McpKeysIn(BaseModel):
    keys: dict[str, str]  # variable name -> key; a blank one keeps what is saved


class RemoteMcpProbeIn(BaseModel):
    url: str
    token: str | None = None
    transport: Literal["auto", "streamable_http", "sse"] = "auto"
    test: bool = False  # True: also perform full MCP initialize + list_tools check


class RemoteMcpCreateIn(BaseModel):
    name: str
    url: str
    transport: Literal["streamable_http", "sse"] = "streamable_http"
    auth_required: bool = False
    token: str | None = None
    use: str = ""


class RemoteMcpPatchIn(BaseModel):
    use: str = ""


class FolderIn(BaseModel):
    path: str  # an absolute folder path, typed or from the desktop app's folder picker
    access: Literal["full", "read_only"] = "full"  # Full Access (read and write) or Read-Only


class ScheduleIn(BaseModel):
    kind: Literal["weekly", "daily", "interval"]
    days: list[int] = []  # 0=Mon .. 6=Sun
    time: str = "09:00"
    hours: int = 0


class RoutineIn(BaseModel):
    name: str
    bot: str
    skill: str  # a skill slug
    enabled: bool = True
    schedule: ScheduleIn
    managed_by: str = ""


class RoutineImportIn(BaseModel):
    routines: list[dict[str, Any]]  # the GUI's localStorage routines: name, bot, skill, schedule (a string), enabled


def ops_router(
    h: Any,
    *,
    mcp_vars: Callable[[], dict[str, Any]],
    routines: RoutineStore,
    scheduler: Scheduler,
    refresh_windows_path: Callable[[], Any],
) -> tuple[APIRouter, Callable[[str], Awaitable[None]]]:
    """Returns `(router, reconnect_mcp)` so sibling routers can reconnect MCP servers on program changes."""
    r = APIRouter()

    def mcps_out() -> dict[str, Any]:
        st = h.mcps.status() if h.mcps else {}
        saved = McpKeys.load(h.config.vault_root)
        for name, s in st.items():
            s["keys"] = mcp_keys.public(s.pop("key_vars", []), saved.for_server(name))
        return st

    async def reconnect_mcp(name: str) -> None:
        """Load this server's entry again (from mcp.json or user_mcps.json), with the keys now saved, and swap it in."""
        saved = McpKeys.load(h.config.vault_root).servers
        mcp_json_err: ValueError | None = None
        try:
            servers = load_mcp_config(h.config.mcp_config, vars=mcp_vars(), saved=saved)
        except ValueError as e:
            servers = []
            mcp_json_err = e
        shipped_names = {c.name for c in servers}
        unifi_cfg = h.unifi.mcp_server_config() if getattr(h, "unifi", None) is not None else None
        if unifi_cfg is not None and unifi_cfg.name not in shipped_names:
            servers.append(unifi_cfg)
            shipped_names.add(unifi_cfg.name)
        user_configs = [c for c in UserMcps.load(h.config.vault_root).to_server_configs(saved) if c.name not in shipped_names]
        config = next((c for c in [*servers, *user_configs] if c.name == name), None)
        if config is None and mcp_json_err is not None:
            raise HTTPException(422, f"mcp.json: {mcp_json_err}") from None
        if config is None or h.mcps is None:
            raise HTTPException(404, f"no MCP server named {name}")
        await h.mcps.reconnect(config)
        st = h.mcps.status()[name]
        h.ledger.append(Kind.mcp, "", "", event=st["state"], server=name, transport=st["transport"], tools=st["tools"], error=st["error"])

    def mcp_key_vars(name: str) -> list[str]:
        st = (h.mcps.status() if h.mcps else {}).get(name)
        if st is None:
            raise HTTPException(404, f"no MCP server named {name}")
        return st["key_vars"]

    @r.get("/mcps")
    async def list_mcps() -> dict[str, Any]:
        return mcps_out()

    @r.post("/mcps/{name}/recheck")
    async def recheck_mcp(name: str) -> dict[str, Any]:
        """Probe the server's host requirements again (after an install) and reconnect it."""
        refresh_windows_path()
        await reconnect_mcp(name)
        return mcps_out()

    @r.put("/mcps/{name}/keys")
    async def set_mcp_keys(name: str, body: McpKeysIn) -> dict[str, Any]:
        allowed = mcp_key_vars(name)
        unknown = [k for k in body.keys if k not in allowed]
        if unknown:
            raise HTTPException(422, f"{name} does not take {', '.join(unknown)}; its mcp.json entry names {', '.join(allowed) or 'no keys'}")
        given = {k: v.strip() for k, v in body.keys.items() if v.strip()}
        if not given:
            raise HTTPException(422, "enter a key")
        if any(any(ch.isspace() or ord(ch) < 32 for ch in v) for v in given.values()):
            raise HTTPException(422, "a key has no spaces or line breaks")
        McpKeys.load(h.config.vault_root).with_keys(name, given).save(h.config.vault_root)
        h.ledger.append(Kind.settings, "", "", event="mcp_keys", server=name, saved=sorted(given))  # names, never values
        await reconnect_mcp(name)
        return mcps_out()

    @r.delete("/mcps/{name}/keys/{var}")
    async def clear_mcp_key(name: str, var: str) -> dict[str, Any]:
        if var not in mcp_key_vars(name):
            raise HTTPException(404, f"{name} does not take {var}")
        McpKeys.load(h.config.vault_root).without_key(name, var).save(h.config.vault_root)
        h.ledger.append(Kind.settings, "", "", event="mcp_keys", server=name, cleared=[var])
        await reconnect_mcp(name)
        return mcps_out()

    # user-added remote MCP servers (stored in vault-settings/user_mcps.json; tokens in vault-settings/mcp_keys.json)

    @r.post("/mcps/remote/probe")
    async def probe_remote(body: RemoteMcpProbeIn) -> dict[str, Any]:
        try:
            clean_url = validate_remote_url(body.url)
        except RemoteMcpError as e:
            raise HTTPException(422, str(e)) from None
        token = (body.token or "").strip() or None
        if token and any(ch.isspace() or ord(ch) < 32 for ch in token):
            raise HTTPException(422, "Token must not contain spaces or line breaks.")
        result = await probe_remote_mcp(
            clean_url,
            token=token,
            transport=body.transport,
            verify_tools=body.test or bool(token),
        )
        return {**result, "suggested_name": suggest_name(clean_url)}

    @r.post("/mcps/remote", status_code=201)
    async def add_remote_mcp(body: RemoteMcpCreateIn) -> dict[str, Any]:
        saved_keys = McpKeys.load(h.config.vault_root)
        try:
            existing_user = UserMcps.load(h.config.vault_root, strict=True)
        except RemoteMcpError as e:
            raise HTTPException(409, str(e)) from None
        try:
            shipped = load_mcp_config(h.config.mcp_config, vars=mcp_vars(), saved=saved_keys.servers)
        except ValueError:
            shipped = []
        reserved = {c.name for c in shipped}
        if getattr(h, "unifi", None) is not None and h.unifi.mcp_server_config() is not None:
            reserved.add("unifi")
        try:
            name = validate_name(body.name, reserved=reserved)
            url = validate_remote_url(body.url)
        except RemoteMcpError as e:
            raise HTTPException(422, str(e)) from None
        if name in existing_user.servers:
            raise HTTPException(409, f"A custom remote MCP server named {name!r} already exists. Remove it first to replace it.")
        token = (body.token or "").strip()
        if token and any(ch.isspace() or ord(ch) < 32 for ch in token):
            raise HTTPException(422, "Token must not contain spaces or line breaks.")
        entry = RemoteMcpEntry(
            name=name,
            url=url,
            transport=body.transport,
            auth_required=bool(body.auth_required or token),
            use=body.use.strip(),
        )
        existing_user.with_server(entry).save(h.config.vault_root)
        if token:
            try:
                saved_keys.with_keys(name, {REMOTE_TOKEN_VAR: token}).save(h.config.vault_root)
            except Exception:
                existing_user.save(h.config.vault_root)
                raise
        h.ledger.append(
            Kind.settings, "", "", event="remote_mcp_added", server=name,
            transport=entry.transport, auth_required=entry.auth_required,
        )
        if h.mcps is not None:
            await reconnect_mcp(name)
        return mcps_out()

    @r.patch("/mcps/remote/{name}")
    async def update_remote_mcp(name: str, body: RemoteMcpPatchIn) -> dict[str, Any]:
        try:
            store = UserMcps.load(h.config.vault_root, strict=True)
        except RemoteMcpError as e:
            raise HTTPException(409, str(e)) from None
        cur = store.servers.get(name)
        if cur is None:
            raise HTTPException(404, f"no user remote MCP server named {name}")
        use = body.use.strip()
        updated = RemoteMcpEntry(
            name=cur.name,
            url=cur.url,
            transport=cur.transport,
            auth_required=cur.auth_required,
            use=use,
        )
        store.with_server(updated).save(h.config.vault_root)
        if h.mcps is not None:
            h.mcps.set_use(name, use)
        h.ledger.append(Kind.settings, "", "", event="remote_mcp_updated", server=name)
        return mcps_out()

    @r.delete("/mcps/remote/{name}")
    async def delete_remote_mcp(name: str) -> dict[str, Any]:
        try:
            store = UserMcps.load(h.config.vault_root, strict=True)
        except RemoteMcpError as e:
            raise HTTPException(409, str(e)) from None
        if name not in store.servers:
            raise HTTPException(404, f"no user remote MCP server named {name}")
        store.without_server(name).save(h.config.vault_root)
        try:
            McpKeys.load(h.config.vault_root).without_key(name, REMOTE_TOKEN_VAR).save(h.config.vault_root)
        except Exception:
            store.save(h.config.vault_root)
            raise
        if h.mcps is not None:
            await h.mcps.remove(name)
        h.ledger.append(Kind.settings, "", "", event="remote_mcp_removed", server=name)
        return mcps_out()

    # allowed folders (Settings > Allowed Folders): what the files MCP server may read and write, beyond the vault

    def folders_out() -> dict[str, Any]:
        return allowed_folders.public(AllowedFolders.load(h.config.vault_root), h.config.vault_root)

    async def reconnect_folder_servers() -> None:
        """Every server whose args take the allowed folders (either list) gets the new lists now."""
        st = h.mcps.status() if h.mcps else {}
        try:
            servers = load_mcp_config(h.config.mcp_config, vars=mcp_vars(), saved=McpKeys.load(h.config.vault_root).servers)
        except ValueError as e:
            raise HTTPException(422, f"mcp.json: {e}") from None
        for c in servers:
            if any(v in c.arg_vars for v in allowed_folders.VARS) and c.name in st:
                await reconnect_mcp(c.name)

    def full_access_roots() -> list[Path]:
        """What the files server always gets with Full Access: the vault, and ZEN_FS_ROOT when set."""
        return allowed_folders.full_access_roots(h.config.vault_root)

    def folder_error(e: allowed_folders.FolderRefused) -> HTTPException:
        return HTTPException(409 if isinstance(e, allowed_folders.FolderConflict) else 422, str(e))

    @r.get("/settings/folders")
    async def get_folders() -> dict[str, Any]:
        return folders_out()

    @r.post("/settings/folders")
    async def add_folder(body: FolderIn) -> dict[str, Any]:
        try:
            p = allowed_folders.check(body.path, private=allowed_folders.private_folders(h.config.vault_root))
            new = AllowedFolders.load(h.config.vault_root).place(p, body.access, full_access_roots())
        except allowed_folders.FolderRefused as e:
            raise folder_error(e) from None
        new.save(h.config.vault_root)
        h.ledger.append(Kind.settings, "", "", event="allowed_folders", added=str(p), access=body.access)
        await reconnect_folder_servers()
        return folders_out()

    @r.patch("/settings/folders")
    async def set_folder_access(body: FolderIn) -> dict[str, Any]:
        """Switch a folder between Full Access and Read-Only; the files server restarts with it."""
        cur = AllowedFolders.load(h.config.vault_root)
        if cur.get(body.path) is None:
            raise HTTPException(404, f"{body.path} is not an allowed folder")
        try:
            new = cur.with_access(body.path, body.access, full_access_roots())
        except allowed_folders.FolderRefused as e:
            raise folder_error(e) from None
        if new.folders != cur.folders:
            new.save(h.config.vault_root)
            h.ledger.append(Kind.settings, "", "", event="allowed_folders", path=body.path, access=body.access)
            await reconnect_folder_servers()
        return folders_out()

    @r.delete("/settings/folders")
    async def remove_folder(path: str) -> dict[str, Any]:
        cur = AllowedFolders.load(h.config.vault_root)
        nxt = cur.without(path)
        if nxt.folders == cur.folders:
            raise HTTPException(404, f"{path} is not an allowed folder")
        nxt.save(h.config.vault_root)
        h.ledger.append(Kind.settings, "", "", event="allowed_folders", removed=path)
        await reconnect_folder_servers()
        return folders_out()

    # routines

    def routine_out(rt: Routine) -> dict[str, Any]:
        nxt, error = None, ""
        if rt.enabled:
            try:
                nxt = next_run(rt.schedule, scheduler.clock())
            except ValueError as e:  # a routines.json edited by hand: still listed, so it can be fixed or deleted
                error = str(e)
        return {**asdict(rt), "next_run": nxt.isoformat() if nxt else None, "error": error}

    def unattached(bot_id: str, skill: str) -> str:
        """Why a routine cannot pin this skill (a run pins only a skill attached to its bot), or ""."""
        bot = h.bots.get(bot_id)
        return "" if bot and any(sk.slug == skill for sk in bot.skills) else f"Skill '{skill}' is not attached to {bot_id}"

    def routine_from(rid: str, body: RoutineIn, old: Routine | None = None) -> Routine:
        sc = body.schedule
        if not (body.name.strip() and body.bot.strip() and body.skill.strip()):
            raise HTTPException(422, "name, bot and skill are required")
        if sc.kind == "weekly" and not sc.days:
            raise HTTPException(422, "a weekly routine needs at least one day")
        if sc.kind != "interval" and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", sc.time):
            raise HTTPException(422, "time must be HH:MM, 24-hour")
        if sc.kind == "interval" and sc.hours < 1:
            raise HTTPException(422, "an interval routine needs hours of 1 or more")
        if any(d < 0 or d > 6 for d in sc.days):
            raise HTTPException(422, "days are 0 (Monday) to 6 (Sunday)")
        if problem := unattached(body.bot, body.skill):
            raise HTTPException(422, problem)
        return Routine(rid, body.name.strip(), body.bot, body.skill, body.enabled,
                       Schedule(sc.kind, sorted(set(sc.days)), sc.time, sc.hours), old.last_run if old else None,
                       body.managed_by, old.last_skip if old else None)

    def writable() -> None:
        if routines.read_only:
            raise HTTPException(409, routines.errors[0] if routines.errors else "routines are read-only")

    @r.get("/routines")
    async def list_routines() -> list[dict[str, Any]]:
        return [routine_out(rt) for rt in routines.all()]

    @r.get("/routines/store")
    async def routines_store() -> dict[str, Any]:
        """What the load could not read: `read_only` when routines.json could not be read at all (nothing is saved)."""
        return {"read_only": routines.read_only, "errors": list(routines.errors)}

    @r.post("/routines", status_code=201)
    async def create_routine(body: RoutineIn) -> dict[str, Any]:
        writable()
        rt = routines.upsert(routine_from(uuid4().hex[:10], body))
        routines.save()
        return routine_out(rt)

    @r.put("/routines/{rid}")
    async def update_routine(rid: str, body: RoutineIn) -> dict[str, Any]:
        writable()
        old = routines.get(rid)
        if old is None:
            raise HTTPException(404, f"no routine {rid}")
        rt = routines.upsert(routine_from(rid, body, old))
        routines.save()
        return routine_out(rt)

    @r.delete("/routines/{rid}", status_code=204)
    async def delete_routine(rid: str) -> None:
        writable()
        if not routines.delete(rid):
            raise HTTPException(404, f"no routine {rid}")
        routines.save()

    @r.post("/routines/{rid}/run")
    async def run_routine(rid: str) -> dict[str, Any]:
        try:
            session = await scheduler.run_now(rid)
        except KeyError:
            raise HTTPException(404, f"no routine {rid}") from None
        except RoutineError as e:
            raise HTTPException(409, str(e)) from None
        return {"session_id": session.id, "routine": routine_out(routines.get(rid))}

    @r.post("/routines/import")
    async def import_routines(body: RoutineImportIn) -> dict[str, Any]:
        """Take the GUI's old localStorage routines. One that matches a saved routine by name and bot is left as
        it is (`existing`: the user made it again here); one whose schedule string parses is kept, paused (it never
        ran before, and turning it on silently would start paid model runs); the rest come back as `unparsed`."""
        writable()  # a 409 keeps them in the browser for the next load
        imported, existing, unparsed = [], [], []
        for item in body.routines:
            name, bot, skill = (str(item.get(k) or "").strip() for k in ("name", "bot", "skill"))
            if name and bot and any(rt.name == name and rt.bot == bot for rt in routines.all()):
                existing.append(name)
                continue
            sch = parse_schedule(str(item.get("schedule", "")))
            if sch is None or not (name and bot and skill):
                unparsed.append(item)
            else:
                rt = routines.upsert(Routine(uuid4().hex[:10], name, bot, skill, False, sch))
                problem = unattached(bot, skill)  # kept, paused, so the user can attach the skill or edit it
                imported.append({**routine_out(rt), **({"note": f"{problem}: attach it or edit the routine before turning it on."}
                                                       if problem else {})})
        routines.save()
        return {"imported": imported, "existing": existing, "unparsed": unparsed}

    return r, reconnect_mcp
