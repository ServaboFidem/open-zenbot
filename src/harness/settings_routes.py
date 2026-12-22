"""Settings, media proxy, host programs, coding agents, tracing, providers, and model role routes."""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from src.decider import registry as scorers
from src.generation.images import DEFAULT_MODEL as DEFAULT_IMAGE_MODEL, ImageConfig
from src.generation.speech import LOCAL as LOCAL_SPEECH
from src.memory.exclusion import exclusion
from src.memory.ledger import Kind
from src.providers import lmstudio, local_context, registry as providers, tracing as llm_tracing
from src.providers.interface import ProviderAuthError, ProviderError
from src.providers.models import ModelInfo, guess_kinds
from src.providers.openrouter import OpenRouterHttp
from src.providers.probe import ProbeFailed
from src.providers.secrets import Secret
from src.providers.store import (
    KINDS as PROVIDER_KINDS,
    OPENROUTER_BASE,
    PRESETS as PROVIDER_PRESETS,
    ProviderStoreError,
)

from . import agent_clis, telemetry, thumbnails, tool_paths, tracing_settings
from .mcp_client import load_config as load_mcp_config
from .mcp_keys import McpKeys
from .media import MediaConsent, MediaRefused
from .model_roles import OPTIONAL_ROLES, ROLE_LABELS, ROLES, Choice, ModelRoles, pick_other_models
from .models_setup import default_models
from .speech_routes import speech_providers


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


class MediaConsentIn(BaseModel):
    urls: list[Annotated[str, Field(max_length=4096)]] = Field(max_length=20)


class SettingsIn(BaseModel):
    kind: str
    key: str
    model: str | None = None
    scorer: str | None = None  # a scorer kind; omitted keeps the current one, "" clears it
    decision_model: str | None = None


class OpenRouterKeyIn(BaseModel):
    key: str


class ImageToolIn(BaseModel):
    enabled: bool | None = None
    provider: str | None = None
    model: str | None = None  # "" goes back to the default model


class AgentIn(BaseModel):
    enabled: bool | None = None
    ask: bool | None = None
    model: str | None = None


class ProgramPathIn(BaseModel):
    path: str


class SentrySettingsIn(BaseModel):
    dsn: str = ""  # "" turns Sentry off


class LangfuseSettingsIn(BaseModel):
    public_key: str = ""  # "" turns Langfuse off
    secret_key: str = ""  # "" keeps the one in force: the page never holds it
    base_url: str = ""
    environment: str = ""


class ProviderIn(BaseModel):
    name: str
    kind: str
    base_url: str | None = None
    key: str | None = None  # stored in providers.json; never sent back
    key_ref: str | None = None  # or env:NAME / vault:NAME
    no_key: bool = False  # a server that needs no key


class ProviderPatch(BaseModel):
    name: str | None = None
    base_url: str | None = None
    key: str | None = None
    key_ref: str | None = None
    no_key: bool | None = None


class EnabledModelsIn(BaseModel):
    enabled: list[str]


class ProbeIn(BaseModel):
    model: str


class ChoiceIn(BaseModel):
    provider: str
    model: str


class ModelRolesIn(BaseModel):
    chat: ChoiceIn | None = None
    summary: ChoiceIn | None = None
    decision: ChoiceIn | None = None
    dream: ChoiceIn | None = None  # None keeps it
    clear_dream: bool = False
    scorer: str | None = None  # "" for none


def settings_router(
    h: Any,
    *,
    media_consent: MediaConsent,
    mcp_vars: Callable[[], dict[str, Any]],
    reconnect_mcp: Callable[[str], Awaitable[None]],
) -> APIRouter:
    """`h` is the Harness; it is read only inside the routes."""
    r = APIRouter()

    @r.get("/settings")
    async def get_settings() -> dict[str, Any]:
        return h.settings()

    @r.get("/media")
    async def get_media(url: str, request: Request, ok: str = "", w: int = 0) -> Response:
        """A remote image, video or PDF for the chat. A host off the trusted list needs `ok`, the consent
        token for this URL from `POST /media/consent`: the user clicked."""
        clicked = media_consent.valid(url, ok)
        if w:  # a copy fitted to the chat card or the viewer, never the original decoded by the page
            if w not in thumbnails.SIZES:
                raise HTTPException(422, f"w must be one of {', '.join(map(str, thumbnails.SIZES))}")
            try:
                data, kind = await h.media.thumbnail(url, clicked, w)
            except MediaRefused as e:
                raise HTTPException(e.status, str(e)) from None
            return Response(data, media_type=kind, headers={"X-Content-Type-Options": "nosniff",
                            "Content-Security-Policy": "sandbox", "Cache-Control": "private, max-age=3600"})
        try:
            stream = await h.media.open(url, clicked=clicked, range_header=request.headers.get("range"))
        except MediaRefused as e:
            raise HTTPException(e.status, str(e)) from None
        return StreamingResponse(stream.body, status_code=stream.status, headers=stream.headers,
                                 background=BackgroundTask(stream.close))

    @r.post("/media/consent")
    async def post_media_consent(body: MediaConsentIn, request: Request) -> dict[str, Any]:
        """The GUI, on the user's click: a consent token for each URL. JSON only: a page elsewhere can send
        a form or plain text across origins without a preflight, never `application/json`."""
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise HTTPException(415, "send JSON")
        return {"tokens": {u: media_consent.issue(u) for u in body.urls}}

    def image_providers() -> list[str]:
        return [e.id for e in h.provider_store.entries.values() if e.kind == "openrouter"]

    def in_use(provider_id: str, model_id: str | None = None) -> list[str]:
        """The Settings roles that run on this provider (and model, when given)."""
        roles = h.model_roles()
        used = [ROLE_LABELS[role] for role in ROLES if (ch := roles.get(role)) and ch.provider == provider_id
                and (model_id is None or ch.model == model_id) and (role != "decision" or roles.scorer)]
        if h.images and h.images.config.enabled and h.images.config.provider == provider_id and model_id in (None, h.images.config.model):
            used.append("Image generation")
        if h.speech and h.speech.config.enabled and h.speech.config.provider == provider_id != LOCAL_SPEECH and model_id in (None, h.speech.config.model):
            used.append("Read aloud")
        used += [f"bot {h.bots[b].name}" for b, ch in (h.bot_models or {}).items()
                 if b in h.bots and ch.provider == provider_id and model_id in (None, ch.model)]
        return used

    @r.get("/settings/tools")
    async def get_tool_settings() -> dict[str, Any]:
        """Harness tools the Settings page can turn on and off and configure: today, image generation."""
        tools = [{**h.images.status(image_providers()), "kind": "image"}] if h.images else []
        return {"tools": tools + ([h.speech.status(speech_providers(h))] if h.speech else [])}

    @r.put("/settings/tools/image")
    async def set_image_tool(body: ImageToolIn) -> dict[str, Any]:
        if h.images is None:
            raise HTTPException(503, "image generation is not available on this harness")
        cur = h.images.config
        provider = cur.provider if body.provider is None else body.provider.strip()
        model = cur.model if body.model is None else (body.model.strip() or DEFAULT_IMAGE_MODEL)
        if body.provider is not None or body.model is not None:  # a new choice must be an enabled image model
            if provider not in image_providers():
                raise HTTPException(422, f"{provider!r} is not a provider that makes images; known: {image_providers()}")
            m = h.provider_store.entries[provider].model(model)
            if m is None or "image" not in m.kinds:
                raise HTTPException(422, f"{model} is not an enabled image model on {h.provider_store.entries[provider].name}; "
                                         "enable it under Settings > Models > Providers")
        new = ImageConfig(provider=provider, model=model, enabled=cur.enabled if body.enabled is None else body.enabled)
        new.save(h.config.vault_root)
        h.images.reconfigure(new)
        h.images.register(h.tools, h.catalog)
        h.ledger.append(Kind.settings, "", "", event="tool", tool="image", enabled=new.enabled, provider=new.provider, model=new.model)
        return h.images.status(image_providers())

    # host programs the harness runs by full path (Settings > Programs): today ImageMagick

    def program(key: str) -> tool_paths.Program:
        prog = tool_paths.PROGRAMS.get(key)
        if prog is None:
            raise HTTPException(404, f"no host program setting named {key}")
        return prog

    async def program_changed(key: str) -> dict[str, Any]:
        """Reconnect the servers that require this program (a needs_install one may now start); its status."""
        prog = tool_paths.PROGRAMS[key]
        try:
            servers = load_mcp_config(h.config.mcp_config, vars=mcp_vars(), saved=McpKeys.load(h.config.vault_root).servers)
        except ValueError:
            servers = []
        st = h.mcps.status() if h.mcps else {}
        for c in servers:
            if c.name in st and any(req.setting == key or req.bin == prog.bin for req in c.requires):
                await reconnect_mcp(c.name)
        if key in agent_clis.AGENTS:  # a coding agent: found, moved or gone now, so offered or withdrawn now
            await h.agents.refresh(key)
            h.delegator.register(h.tools)
        return await asyncio.to_thread(tool_paths.status, h.config.vault_root, key)

    @r.get("/settings/tools/programs/{key}")
    async def get_program(key: str) -> dict[str, Any]:
        program(key)
        return await asyncio.to_thread(tool_paths.status, h.config.vault_root, key)

    @r.put("/settings/tools/programs/{key}")
    async def set_program(key: str, body: ProgramPathIn) -> dict[str, Any]:
        prog = program(key)
        path = body.path.strip().strip('"').strip("'")
        v = await asyncio.to_thread(tool_paths.verify, prog, path)
        if not v["ok"]:
            raise HTTPException(422, tool_paths.problem_text(prog, v["problem"], v["version"]))
        tool_paths.save(h.config.vault_root, key, path)
        h.ledger.append(Kind.settings, "", "", event="tool", tool=key, path=tool_paths.saved(h.config.vault_root, key),
                        version=v["version"])
        return await program_changed(key)

    @r.delete("/settings/tools/programs/{key}")
    async def clear_program(key: str) -> dict[str, Any]:
        program(key)
        tool_paths.save(h.config.vault_root, key, None)
        h.ledger.append(Kind.settings, "", "", event="tool", tool=key, path=None)
        return await program_changed(key)

    # delegating to Claude Code and Codex (Settings > Programs): detection and switches

    @r.get("/agents")
    async def get_agents() -> dict[str, Any]:
        agents = await h.agents.refresh()
        h.delegator.register(h.tools)  # an agent found, signed in or out since start is offered or withdrawn now
        return {"agents": agents}

    @r.put("/settings/agents/{key}")
    async def set_agent(key: str, body: AgentIn) -> dict[str, Any]:
        if key not in agent_clis.AGENTS:
            raise HTTPException(404, f"no agent named {key}")
        model = None if body.model is None else body.model.strip()
        if model and not agent_clis.MODEL.fullmatch(model):
            raise HTTPException(422, "A model name may hold only letters, digits, dots, dashes and underscores (64 at most).")
        started = h.agents.begin(key)
        now = await asyncio.to_thread(agent_clis.probe, h.config.vault_root, key)  # fresh: it may have been signed out since
        if body.enabled and not now["usable"]:
            raise HTTPException(422, now["reason"])
        # read and merged only now, with no await before the save: a request that waited on its probe while
        # another switched the agent off must not write the old switch back
        cur = h.agents.settings(key)
        new = agent_clis.AgentSettings(
            enabled=cur.enabled if body.enabled is None else body.enabled,
            ask=cur.ask if body.ask is None else body.ask,
            model=cur.model if model is None else model)
        agent_clis.save_settings(h.config.vault_root, key, new)
        h.ledger.append(Kind.settings, "", "", event="agent", agent=key, enabled=new.enabled, ask=new.ask, model=new.model)
        switches = {"enabled": new.enabled, "ask": new.ask, "model": new.model}
        if not h.agents.land(key, started, {**now, **switches}):  # a later probe has started: keep what it found
            h.agents.statuses[key] = {**h.agents.statuses.get(key, now), **switches}
        h.delegator.register(h.tools)  # on, off, or another agent's name in the tool's list
        return h.agents.statuses[key]

    # tracing (Settings > Tracing): saved over .env, applied now; the desktop app reads the DSN at launch

    def tracing_out() -> dict[str, Any]:
        eff = tracing_settings.effective(h.config.vault_root)
        return tracing_settings.public(eff, sentry_on=telemetry.sentry_on(), langfuse_on=llm_tracing.enabled())

    async def apply_sentry() -> None:
        dsn = tracing_settings.effective(h.config.vault_root)["sentry"]["dsn"]
        await asyncio.to_thread(telemetry.init_tracing, dsn=dsn)  # closing the old client flushes it

    async def apply_langfuse() -> None:
        lf = tracing_settings.effective(h.config.vault_root)["langfuse"]
        await asyncio.to_thread(llm_tracing.restart, tracing_settings.langfuse_env(lf))

    @r.get("/settings/tracing")
    async def get_tracing() -> dict[str, Any]:
        return tracing_out()

    @r.put("/settings/tracing/sentry")
    async def set_sentry(body: SentrySettingsIn) -> dict[str, Any]:
        dsn = body.dsn.strip()
        if dsn and not re.match(r"^https?://[^/@\s]+@[^/\s]+/\S+$", dsn):
            raise HTTPException(422, "a DSN looks like https://<key>@<host>/<project id>")
        tracing_settings.TracingSettings.load(h.config.vault_root).with_sentry(dsn).save(h.config.vault_root)
        await apply_sentry()
        h.ledger.append(Kind.settings, "", "", event="tracing", service="sentry", on=bool(dsn))  # never the DSN
        return tracing_out()

    @r.delete("/settings/tracing/sentry")
    async def clear_sentry() -> dict[str, Any]:
        tracing_settings.TracingSettings.load(h.config.vault_root).with_sentry(None).save(h.config.vault_root)
        await apply_sentry()
        h.ledger.append(Kind.settings, "", "", event="tracing", service="sentry", cleared=True)
        return tracing_out()

    @r.put("/settings/tracing/langfuse")
    async def set_langfuse(body: LangfuseSettingsIn) -> dict[str, Any]:
        cur = tracing_settings.effective(h.config.vault_root)["langfuse"]
        new = tracing_settings.TracingSettings.load(h.config.vault_root).with_langfuse(body.model_dump(), current_secret=cur["secret_key"])
        lf = new.langfuse or {}
        if lf.get("public_key"):
            if not lf.get("secret_key"):
                raise HTTPException(422, "enter the secret key")
            if lf["base_url"] and not re.match(r"^https?://\S+$", lf["base_url"]):
                raise HTTPException(422, "the server URL starts with https:// (or http://)")
            why = await asyncio.to_thread(llm_tracing.check_keys, lf["public_key"], lf["secret_key"], lf["base_url"])
            if why:  # nothing saved, the running client untouched
                raise HTTPException(422, f"Langfuse settings not saved: {why}")
        new.save(h.config.vault_root)
        await apply_langfuse()
        h.ledger.append(Kind.settings, "", "", event="tracing", service="langfuse", on=bool(lf.get("public_key")))
        return tracing_out()

    @r.delete("/settings/tracing/langfuse")
    async def clear_langfuse() -> dict[str, Any]:
        tracing_settings.TracingSettings.load(h.config.vault_root).without_langfuse().save(h.config.vault_root)
        await apply_langfuse()
        h.ledger.append(Kind.settings, "", "", event="tracing", service="langfuse", cleared=True)
        return tracing_out()

    # model providers (providers.json) and the models enabled on each

    def provider_out(e: Any) -> dict[str, Any]:
        return {**e.public(), "in_use": in_use(e.id)}

    @r.get("/settings/providers")
    async def list_providers() -> dict[str, Any]:
        for e in list(h.provider_store.entries.values()):  # models enabled before their facts were read (the first-start seed)
            if e.kind == "openrouter" and any(m.cost is None and m.name == m.id and not m.guessed for m in e.models):
                try:
                    h.provider_store.refresh_snapshots(e.id, await h.model_lister.list(e.id, e.kind, e.base_url, h.provider_store.secret(e.id)))
                except ProviderError:
                    pass  # offline: the pickers show ids until the list can be read
        return {"providers": [provider_out(e) for e in h.provider_store.entries.values()], "kinds": list(PROVIDER_KINDS), "presets": PROVIDER_PRESETS}

    @r.post("/settings/providers", status_code=201)
    async def add_provider(body: ProviderIn) -> dict[str, Any]:
        try:
            e = h.provider_store.add(body.name, body.kind, body.base_url, body.key, body.key_ref, body.no_key)
        except ProviderStoreError as ex:
            raise HTTPException(422, str(ex)) from None
        h.ledger.append(Kind.settings, "", "", event="provider_added", provider=e.id, provider_kind=e.kind, base_url=e.base_url,
                        key_source="stored" if e.key else e.key_ref, no_key=e.no_key)
        return provider_out(e)

    @r.patch("/settings/providers/{provider_id}")
    async def update_provider(provider_id: str, body: ProviderPatch) -> dict[str, Any]:
        try:
            e = h.provider_store.update(provider_id, body.name, body.base_url, body.key, body.key_ref, body.no_key)
        except ProviderStoreError as ex:
            raise HTTPException(404 if ex.args[0].startswith("no provider") else 422, str(ex)) from None
        h.model_lister.forget(provider_id)
        h.bind_saved_key()  # the first key saved here starts the harness on it
        h.ledger.append(Kind.settings, "", "", event="provider_changed", provider=e.id, key_changed=body.key is not None or body.key_ref is not None,
                        **({"no_key": e.no_key} if body.no_key is not None else {}))
        return provider_out(e)

    @r.delete("/settings/providers/{provider_id}", status_code=204)
    async def delete_provider(provider_id: str) -> None:
        if provider_id not in h.provider_store.entries:
            raise HTTPException(404, f"no provider {provider_id!r}")
        if used := in_use(provider_id):
            raise HTTPException(409, f"in use by {', '.join(used)}; {pick_other_models(used)}")
        h.provider_store.remove(provider_id)
        h.model_lister.forget(provider_id)
        h.ledger.append(Kind.settings, "", "", event="provider_removed", provider=provider_id)

    @r.get("/settings/providers/{provider_id}/models")
    async def provider_models(provider_id: str, refresh: bool = False) -> dict[str, Any]:
        """Everything the provider offers, with what it says about each, and which are enabled."""
        try:
            e = h.provider_store.get(provider_id)
        except ProviderStoreError as ex:
            raise HTTPException(404, str(ex)) from None
        try:
            listed = await h.model_lister.list(e.id, e.kind, e.base_url, h.provider_store.secret(e.id), refresh=refresh)
        except ProviderError as ex:
            raise HTTPException(502, exclusion.redact(f"{e.name}: {ex}")[0]) from None
        h.provider_store.refresh_snapshots(e.id, listed)
        # an enabled model shows its saved snapshot: for a probed one, that is what the probe found
        rows = [(e.model(m.id), True) if e.model(m.id) else (m, False) for m in listed]
        return {"provider": e.id, "models": [{**e.model_out(m), "enabled": on, "unusable": m.id in e.unusable} for m, on in rows]}

    @r.put("/settings/providers/{provider_id}/models")
    async def set_provider_models(provider_id: str, body: EnabledModelsIn) -> dict[str, Any]:
        """Replace the enabled set. Each model's details come from the provider's list, so the pickers
        can show kind, reasoning and cost; an id the list lacks (or a list that cannot be fetched) keeps
        what is already known, else is recorded as a text model."""
        try:
            e = h.provider_store.get(provider_id)
        except ProviderStoreError as ex:
            raise HTTPException(404, str(ex)) from None
        wanted = list(dict.fromkeys(m.strip() for m in body.enabled if m.strip()))
        if e.kind != "openrouter" and (new := [m for m in wanted if e.model(m) is None]):
            raise HTTPException(422, f"{e.name} lists model ids only, so each model is tested as it is enabled: "
                                     f"enable one at a time ({', '.join(new)})")
        dropped = [m.id for m in e.models if m.id not in wanted]
        uses = {mid: u for mid in dropped if (u := in_use(provider_id, mid))}
        if blocked := [f"{mid} ({', '.join(u)})" for mid, u in uses.items()]:
            raise HTTPException(409, f"in use: {'; '.join(blocked)}; {pick_other_models([x for u in uses.values() for x in u])}")
        before = {m.id for m in e.models}
        try:
            listed = {m.id: m for m in await h.model_lister.list(e.id, e.kind, e.base_url, h.provider_store.secret(e.id))}
        except ProviderError:
            listed = {}
        try:
            e = h.provider_store.get(provider_id)  # as it is now: a model test may have ended while the list was fetched
        except ProviderStoreError as ex:
            raise HTTPException(404, str(ex)) from None
        known = {m.id: m for m in e.models}

        def snapshot(mid: str) -> ModelInfo:
            if mid in known and known[mid].probed_at:  # an id-only list knows less than the test found (as refresh_snapshots)
                return known[mid]
            return listed.get(mid) or known.get(mid) or ModelInfo(id=mid, name=mid, kinds=guess_kinds(mid), guessed=True)

        # a model enabled since this request read the set was not in what the user saw, so the save does not drop it
        models = [snapshot(mid) for mid in wanted] + [m for m in e.models if m.id not in before and m.id not in wanted]
        h.provider_store.set_models(provider_id, models)
        h.bind_saved_key()
        h.ledger.append(Kind.settings, "", "", event="models_enabled", provider=provider_id, enabled=len(models), dropped=dropped)
        return provider_out(e)

    # -- testing a model as it is enabled, on a provider that lists ids only --

    @r.post("/settings/providers/{provider_id}/models/probe")
    async def start_probe(provider_id: str, body: ProbeIn) -> dict[str, Any]:
        """Test one model's capabilities, then enable it with what was found. Follow it on the events stream."""
        try:
            e = h.provider_store.get(provider_id)
        except ProviderStoreError as ex:
            raise HTTPException(404, str(ex)) from None
        mid = body.model.strip()
        if e.kind == "openrouter":
            raise HTTPException(422, f"{e.name} publishes its models' capabilities; enable models with Save")
        if not mid or e.model(mid) is not None:
            raise HTTPException(422, f"{mid or 'a model id'} is already enabled on {e.name}" if mid else "a model id is required")
        try:
            listed = {m.id: m for m in await h.model_lister.list(e.id, e.kind, e.base_url, h.provider_store.secret(e.id))}
        except ProviderError:
            listed = {}
        model = listed.get(mid) or ModelInfo(id=mid, name=mid, kinds=guess_kinds(mid), guessed=True)
        base_url, key = e.base_url, h.provider_store.secret(e.id)
        tested = (base_url, key.reveal() if key else None)

        def enable(probed: ModelInfo) -> dict[str, Any]:
            cur = h.provider_store.get(provider_id)
            now = h.provider_store.secret(provider_id)
            if (cur.base_url, now.reveal() if now else None) != tested:  # what was learned is about the old address or key
                raise ProbeFailed(f"{cur.name} was changed while {probed.id} was being tested; test it again")
            h.provider_store.set_models(provider_id, [*cur.models, probed])
            h.ledger.append(Kind.settings, "", "", event="models_enabled", provider=provider_id, enabled=len(cur.models),
                            dropped=[], probed=True, model=probed.id)
            return provider_out(cur)

        def hide(model_id: str) -> dict[str, Any]:
            h.ledger.append(Kind.settings, "", "", event="model_unusable", provider=provider_id, model=model_id)
            return provider_out(h.provider_store.mark_unusable(provider_id, model_id))

        read_loaded = on_end = None
        if e.local():  # the context step reads what the server has the model loaded with; a hosted one skips it
            reader = lmstudio.new_client()
            raw_key = key.reveal() if key else None

            async def read_loaded(model_id: str) -> int | None:
                return await local_context.loaded_context(base_url, raw_key, model_id, reader)
            on_end = reader.aclose
        try:
            job = h.probes.start(e.id, base_url, key, model, enable, hide, read_loaded=read_loaded, on_end=on_end)
        except RuntimeError as ex:
            if on_end is not None:
                await on_end()
            raise HTTPException(409, str(ex)) from None
        return {"probe_id": job.id, "model": mid, "steps": job.steps}

    def _probe(job_id: str):
        job = h.probes.get(job_id)
        if job is None:
            raise HTTPException(404, f"unknown probe {job_id}")
        return job

    @r.post("/settings/providers/{provider_id}/models/probe/{job_id}/stop")
    async def stop_probe(provider_id: str, job_id: str) -> dict[str, Any]:
        _probe(job_id)
        job = h.probes.stop(job_id)
        return {"probe_id": job.id, "state": job.state}

    @r.get("/settings/providers/{provider_id}/models/probe/{job_id}/events")
    async def probe_events(provider_id: str, job_id: str) -> StreamingResponse:
        _probe(job_id)
        q = h.probes.subscribe(job_id)

        async def gen():
            try:
                while True:
                    try:
                        ev = await asyncio.wait_for(q.get(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                    if ev.get("kind") == "end" and ev.get("error"):
                        ev = {**ev, "error": exclusion.redact(ev["error"])[0]}
                    yield _sse(ev)
                    if ev.get("kind") == "end":
                        return
            finally:
                h.probes.unsubscribe(job_id, q)

        return StreamingResponse(gen(), media_type="text/event-stream")

    # which provider and model the harness uses for each job

    def models_out() -> dict[str, Any]:
        return {**h.model_roles().to_dict(), "roles": ROLES, "labels": ROLE_LABELS, "optional": sorted(OPTIONAL_ROLES), "scorer_kinds": scorers.kinds(),
                "scorer_providers": {k: list(scorers.provider_kinds(k)) for k in scorers.kinds()},
                "scorer_needs": {k: scorers.needs(k) for k in scorers.kinds() if scorers.needs(k)},
                "bound": h.bound}

    @r.get("/settings/models")
    async def get_model_roles() -> dict[str, Any]:
        return models_out()

    @r.get("/settings/models/summary/context")
    async def summary_context_status(fresh: bool = False) -> dict[str, Any]:
        ctx = h.summary_context
        entry = ctx.entry if ctx is not None else None
        enabled = {m.id for m in entry.models} if entry is not None else set()
        return await ctx.status(fresh=fresh, enabled=enabled)

    @r.put("/settings/models")
    async def set_model_roles(body: ModelRolesIn) -> dict[str, Any]:
        cur = h.model_roles()
        pick = lambda v, old: old if v is None else Choice(v.provider, v.model)  # noqa: E731
        roles = ModelRoles(chat=pick(body.chat, cur.chat), summary=pick(body.summary, cur.summary), decision=pick(body.decision, cur.decision),
                           dream=None if body.clear_dream else pick(body.dream, cur.dream),
                           scorer=cur.scorer if body.scorer is None else body.scorer)
        try:
            h.set_roles(roles)
        except ProviderStoreError as ex:
            raise HTTPException(422, str(ex)) from None
        return models_out()

    @r.post("/settings/provider")
    async def set_provider(body: SettingsIn) -> dict[str, Any]:
        key = body.key.strip()
        if not key:
            raise HTTPException(422, "key is empty")
        if not providers.is_registered(body.kind):
            raise HTTPException(422, f"unknown provider kind {body.kind!r}; known: {providers.kinds()}")
        scorer_kind = h.scorer.kind if (body.scorer is None and h.scorer) else (body.scorer or None)
        if scorer_kind and not scorers.is_registered(scorer_kind):
            raise HTTPException(422, f"unknown scorer kind {scorer_kind!r}; known: {scorers.kinds()}")
        # a scorer on another provider needs that provider's address, which this route does not have: the one
        # already bound stays as it is, and a new one is chosen on Settings > Models > Jobs
        local = bool(scorer_kind) and "openrouter" not in scorers.provider_kinds(scorer_kind)
        kept = h.scorer if local else None
        if local and body.scorer is not None:
            raise HTTPException(422, f"the {scorer_kind} scorer is chosen on Settings > Models > Jobs: it needs its provider")
        c = h.config
        exclusion.register_secret_value(key)  # before anything can log it
        os.environ[c.gui_key_env] = key
        ref = f"env:{c.gui_key_env}"
        try:
            provider = providers.get(body.kind, key_ref=ref, model=body.model)
            scorer = kept or (scorers.get(scorer_kind, key_ref=ref, model=body.decision_model) if scorer_kind else None)
        except Exception as e:  # noqa: BLE001 - a factory refused; say why, without the key
            raise HTTPException(422, exclusion.redact(f"{type(e).__name__}: {e}")[0]) from None
        c.provider_kind, c.key_ref, c.model = body.kind, ref, body.model
        if kept is None:
            c.decision_model = body.decision_model
        c.scorer_kind = scorer_kind or c.scorer_kind
        h.summary_provider, h.openrouter_ref = None, None
        if h.summary_context is not None:
            h.summary_context.rebind(None, c.summary_model)  # the summary now runs on the chat provider: no local entry to read
        h.rebind(provider, scorer)
        h.ledger.append(Kind.settings, "", "", event="provider", provider=body.kind, model=body.model, scorer=scorer_kind, key_ref=ref)
        return h.settings()

    @r.post("/settings/openrouter-key")
    async def set_openrouter_key(body: OpenRouterKeyIn) -> dict[str, Any]:
        """The first-start screen's one step: check the key with OpenRouter, keep it in providers.json (so it
        survives a restart) and bind the models on it. A refused or unchecked key leaves the store untouched; an
        accepted key stays saved even when the models then fail to bind (422 with the reason)."""
        key = body.key.strip()
        if not key:
            raise HTTPException(422, "key is empty")
        exclusion.register_secret_value(key)  # before anything can log it
        store = h.provider_store
        http = OpenRouterHttp(Secret(key), base_url=OPENROUTER_BASE, timeout=30.0, transport=h.model_lister.transport)
        try:  # the authenticated key endpoint: the model list is public and would take any key
            await http.check_key()
        except ProviderAuthError:
            raise HTTPException(422, "OpenRouter did not accept that key.") from None
        except ProviderError:
            raise HTTPException(503, "Could not reach OpenRouter. Check your connection and try again.") from None
        finally:
            await http.aclose()
        # looked up after the check, with no await before the save: another request cannot remove it in between
        entry = next((e for e in store.entries.values() if e.kind == "openrouter"), None)
        if entry is None:  # removed since the first start: add it back as the seed made it
            entry = store.add("OpenRouter", "openrouter", key=key)
            store.set_models(entry.id, default_models(h.config))
        else:
            store.update(entry.id, key=key)
        h.model_lister.forget(entry.id)
        h.ledger.append(Kind.settings, "", "", event="provider_changed", provider=entry.id, key_changed=True)
        roles = h.model_roles()
        try:
            h.apply_models(roles)
        except ProviderStoreError as ex:
            raise HTTPException(422, str(ex)) from None
        roles.save(h.config.vault_root)
        return h.settings()

    return r
