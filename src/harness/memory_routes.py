"""Profile, knowledge UI, warmup, memory, vault ingest/import, and onboarding routes."""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from src.memory.exclusion import ExclusionError, exclusion
from src.memory.graph import SHARED, Tier
from src.memory.import_dir import scan_dir, scan_file, unchanged_in
from src.memory.ingest import IngestError
from src.memory.ledger import Kind
from src.providers.interface import ProviderError

from .bot import Bot
from .onboarding import ASSISTANT_ID, NEW_TOPICS, TOPICS


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _looks_like_text(raw: bytes) -> bool:
    if bytes([0]) in raw[:4096]:
        return False
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _bot(h: Any, bot_id: str) -> Bot:
    try:
        return h.bots[bot_id]
    except KeyError:
        raise HTTPException(404, "no such bot") from None


class UploadIn(BaseModel):
    name: str
    text: str | None = None
    content_b64: str | None = None


class IngestIn(BaseModel):
    path: str


class ScanIn(BaseModel):
    dir: str


class OnboardingStartIn(BaseModel):
    topics: Literal["all", "new"] = "all"  # "new": only the topics added with the personal graph


class ReplyIn(BaseModel):
    text: str


class ImportIn(BaseModel):
    token: str


class ImportFileIn(BaseModel):
    path: str


class OwnerIn(BaseModel):
    name: str
    aliases: list[str] = []


class FactIn(BaseModel):
    text: str
    namespace: str = "shared"
    tier: str = "project"
    bot_id: str = ""
    entities: list[str] = []
    source: str = ""


NAME_FIRST = "Add your name in Settings first: the rebuild re-learns your people under it"


def memory_router(h: Any, *, scan_dir_fn: Callable[..., Any] = scan_dir) -> APIRouter:
    """`h` is the Harness; it is read only inside the routes."""
    r = APIRouter()
    rebuilding = asyncio.Lock()  # the queue check, the drop, and the queueing are one step

    def _extraction() -> None:
        if h.extract_queue is None:
            raise HTTPException(503, f"graph extraction needs the Hindsight memory store; this one is {h.memory.kind}")

    @r.get("/profile")
    async def get_profile() -> dict[str, Any]:
        return h.profile_status()

    @r.put("/profile/owner")
    async def set_owner(body: OwnerIn) -> dict[str, Any]:
        try:
            h.profile.people.set_owner(body.name, body.aliases)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        h.ledger.append(Kind.settings, "", "", event="owner")
        if h.extract_queue is not None:
            h.extract_queue.wake()  # work waiting for the name can run now
        return h.profile_status()

    @r.get("/knowledge/ui")
    async def knowledge_ui() -> dict[str, Any]:
        """Where the memory store's own dashboard (Hindsight's control plane) is, and whether it is up."""
        status = getattr(h.memory.store, "ui_status", None)
        if status is None:
            return {"url": "", "state": "unavailable", "reason": "this memory store has no control plane"}
        return status()

    def _rebuild_plan() -> list[tuple[Any, int]]:
        from src.memory.extract_queue import rebuild_jobs

        return rebuild_jobs(h.memory.facts(SHARED), h.config.vault_root)

    @r.get("/memory/rebuild")
    async def rebuild_preview() -> dict[str, Any]:
        """What a rebuild would queue: the shared facts, and about how many model calls extracting them takes."""
        _extraction()
        plan = _rebuild_plan()
        return {"facts": len(plan), "extraction_calls": sum(n for _, n in plan)}

    @r.post("/memory/rebuild")
    async def rebuild() -> dict[str, Any]:
        """Drop the shared datasets, then queue every shared fact for extraction.
        Refused (409) while any extraction is queued (a rebuild's own jobs, or
        others that would re-extract into the datasets being dropped) and while
        the owner's name is unknown: every rebuild job waits for it, so the
        graph would be cleared and never refilled."""
        _extraction()
        from src.memory.hindsight_http import HindsightTimeout

        async with rebuilding:
            if n := len(h.extract_queue.pending()):
                if h.extract_queue.waiting_for_owner():
                    raise HTTPException(409, NAME_FIRST)
                raise HTTPException(409, f"{n} extraction job{'s are' if n != 1 else ' is'} still queued; rebuild once extraction finishes")
            if h.profile.people.owner() is None:
                raise HTTPException(409, NAME_FIRST)
            try:
                dropped = await asyncio.to_thread(h.memory.drop_shared)  # the store deletes under its write lock: off the loop
            except HindsightTimeout as e:
                raise HTTPException(504, str(e)) from None
            except Exception as e:  # noqa: BLE001 - some datasets may be gone already; the drop is safe to repeat
                raise HTTPException(502, f"the memory store failed while clearing the shared memory ({type(e).__name__}: {e}); rebuild again to finish") from None
            plan = _rebuild_plan()  # after the drop: a shared write that landed during it is queued too
            for job, _ in plan:
                h.extract_queue.add(job)
            h.ledger.append(Kind.rebuild, "", "", datasets=dropped, queued=len(plan), extraction_calls=sum(n for _, n in plan))
            return {"queued": len(plan)}

    @r.get("/warmup")
    async def warmup_status() -> dict[str, Any]:
        return h.warmup.status()

    # vault: work docs

    @r.post("/vault/upload")
    async def upload_doc(body: UploadIn) -> dict[str, Any]:
        name = Path(body.name).name
        if not name or name != body.name.replace("\\", "/").split("/")[-1] or name.startswith(".") or "/" in body.name or "\\" in body.name:
            raise HTTPException(422, "name must be a bare file name")
        if (body.text is None) == (body.content_b64 is None):
            raise HTTPException(422, "send exactly one of text or content_b64")
        dest = h.config.vault_root / "uploads" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if body.text is not None:
            raw = body.text.encode("utf-8")
        else:
            try:
                raw = base64.b64decode(body.content_b64, validate=True)
            except (binascii.Error, ValueError):
                raise HTTPException(422, "content_b64 is not base64")
        text = raw.decode("utf-8", errors="strict") if _looks_like_text(raw) else None
        staged_redactions = 0
        if text is not None:  # the staged copy is already redacted: the vault never holds the raw secret
            clean, found = exclusion.redact(text)
            staged_redactions = len(found)
            dest.write_text(clean, encoding="utf-8")
        else:
            dest.write_bytes(raw)
        try:
            out = (await h.ingestor.ingest(dest)).to_dict(h.config.vault_root)
            out["redactions"] += staged_redactions
            return out
        except IngestError as e:
            raise HTTPException(422, str(e))

    @r.post("/vault/ingest")
    async def ingest_path(body: IngestIn) -> dict[str, Any]:
        try:
            return (await h.ingestor.ingest(Path(body.path))).to_dict(h.config.vault_root)
        except IngestError as e:
            raise HTTPException(422, str(e))

    @r.post("/vault/scan")
    async def scan_directory(body: ScanIn) -> dict[str, Any]:
        try:
            scan = await asyncio.to_thread(scan_dir_fn, Path(body.dir), h.ingestor.converter.accepts,  # a home folder walk takes seconds
                                           unchanged=unchanged_in(h.ingestor.sync_log, lambda fid: h.memory.get(fid) is not None))
            return h.scans.put(scan).to_dict()
        except IngestError as e:
            raise HTTPException(422, str(e))

    @r.post("/vault/import")
    async def start_import(body: ImportIn) -> dict[str, Any]:
        scan = h.scans.get(body.token)
        if scan is None:
            raise HTTPException(404, "unknown or expired scan token; scan the directory again")
        try:
            job = h.importer.start(scan)
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return {"import_id": job.id}

    @r.post("/vault/import-file")
    async def import_file(body: ImportFileIn) -> dict[str, Any]:
        """One picked file, run as an import job: no count-and-confirm,
        the same progress events and stop as a directory."""
        try:
            scan = scan_file(Path(body.path), h.ingestor.converter.accepts)
        except IngestError as e:
            raise HTTPException(422, str(e))
        try:
            job = h.importer.start(scan)
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return {"import_id": job.id, "dir": str(scan.dir), "files": 1}

    def _import(job_id: str):
        job = h.importer.get(job_id)
        if job is None:
            raise HTTPException(404, f"unknown import {job_id}")
        return job

    @r.get("/vault/import/{job_id}")
    async def import_status(job_id: str) -> dict[str, Any]:
        return _import(job_id).to_dict()

    @r.post("/vault/import/{job_id}/stop")
    async def stop_import(job_id: str) -> dict[str, Any]:
        _import(job_id)
        return h.importer.stop(job_id).to_dict()

    @r.get("/vault/import/{job_id}/events")
    async def import_events(job_id: str) -> StreamingResponse:
        _import(job_id)
        q = h.importer.subscribe(job_id)

        async def gen():
            try:
                while True:
                    try:
                        e = await asyncio.wait_for(q.get(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                    yield _sse(e)
                    if e.get("kind") == "end":
                        return
            finally:
                h.importer.unsubscribe(job_id, q)

        return StreamingResponse(gen(), media_type="text/event-stream")

    # onboarding

    @r.post("/onboarding/start")
    async def onboarding_start(body: OnboardingStartIn | None = None) -> dict[str, Any]:
        if not h.bound:
            raise HTTPException(503, "no provider bound; enter a provider and key in Settings")
        bot = h.bots.get(ASSISTANT_ID)
        if bot is None:
            raise HTTPException(404, f"no {ASSISTANT_ID} bot: add bot-prompts/{ASSISTANT_ID}.md")
        try:
            iv, message = await h.interviews.start(bot, NEW_TOPICS if body and body.topics == "new" else TOPICS)
        except ProviderError as e:
            raise HTTPException(502, exclusion.redact(f"{type(e).__name__}: {e}")[0])
        return {"interview": iv.to_dict(), "message": message}

    def _interview(interview_id: str):
        iv = h.interviews.get(interview_id)
        if iv is None:
            raise HTTPException(404, f"unknown interview {interview_id}")
        return iv

    @r.get("/onboarding/{interview_id}")
    async def onboarding_status(interview_id: str) -> dict[str, Any]:
        return _interview(interview_id).to_dict()

    @r.post("/onboarding/{interview_id}/reply")
    async def onboarding_reply(interview_id: str, body: ReplyIn) -> dict[str, Any]:
        iv = _interview(interview_id)
        if iv.done:
            raise HTTPException(409, "the interview is done")
        try:
            return await h.interviews.reply(interview_id, body.text.strip())
        except ProviderError as e:
            raise HTTPException(502, exclusion.redact(f"{type(e).__name__}: {e}")[0])

    @r.get("/vault/sync")
    async def sync_entries() -> list[dict[str, Any]]:
        return [e.to_dict() for e in h.ingestor.sync_log.entries()]

    @r.post("/vault/rescan")
    async def rescan() -> list[dict[str, Any]]:
        return [res.to_dict(h.config.vault_root) for res in await h.ingestor.rescan()]

    # memory

    @r.get("/memory")
    async def list_facts(namespace: str = "shared") -> list[dict[str, Any]]:
        return [f.to_dict() for f in h.memory.facts(namespace)]

    @r.post("/memory")
    async def remember(body: FactIn) -> dict[str, Any]:
        try:
            tier = Tier(body.tier)
        except ValueError:
            raise HTTPException(422, f"unknown tier {body.tier!r}")
        try:
            return (await h.remember(body.text, body.namespace, tier, bot_id=body.bot_id, entities=body.entities, source=body.source)).to_dict()
        except ExclusionError as e:
            raise HTTPException(422, str(e))

    @r.delete("/memory/{fact_id}")
    async def forget(fact_id: str) -> dict[str, Any]:
        if not await asyncio.to_thread(h.memory.forget, fact_id, bot_id="user"):
            raise HTTPException(404, "no such fact")
        return {"forgotten": fact_id}

    @r.get("/memory/recall")
    async def recall_facts(bot: str, q: str, session_id: str = "") -> dict[str, Any]:
        b = _bot(h, bot)
        return (await h.recall.recall_detail(b, q, session_id)).to_dict()

    @r.post("/memory/{fact_id}/promote")
    async def promote_fact(fact_id: str, bot_id: str = "user", session_id: str = "") -> dict[str, Any]:
        try:
            gate = await h.recall.promote(fact_id, session_id=session_id, bot_id=bot_id)
        except KeyError:
            raise HTTPException(404, "no such fact")
        except ValueError as e:
            raise HTTPException(409, str(e))
        return {"fact_id": fact_id, "allowed": gate.allowed, "probability": gate.probability, "from_tier": gate.from_tier,
                "to_tier": gate.to_tier, "confirm": str(gate.confirm)}

    @r.post("/memory/{fact_id}/promote/confirm")
    async def confirm_promotion(fact_id: str) -> dict[str, Any]:
        try:
            return {"fact_id": fact_id, "confirm": str((await h.recall.confirm_promotion(fact_id)).confirm)}
        except KeyError:
            raise HTTPException(404, "no pending promotion")

    @r.post("/memory/{fact_id}/promote/deny")
    async def deny_promotion(fact_id: str) -> dict[str, Any]:
        try:
            return {"fact_id": fact_id, "confirm": str(h.recall.deny_promotion(fact_id).confirm)}
        except KeyError:
            raise HTTPException(404, "no pending promotion")

    return r
