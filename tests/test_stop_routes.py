"""Ending a halted task with its best answer: POST /sessions/{id}/wrap-up."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from src.harness.api import Harness, create_app
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.harness.loop import SessionState
from src.memory.ledger import Ledger
from src.providers.interface import ProviderUnavailable
from src.skills.catalog import Catalog

from .conftest import MockScorer, ScriptedProvider, completion
from .test_supervisor import HALT, wait_paused

REFUSED = "This task is not paused for going in circles."


def _answer(request):
    if request.purpose == "supervise":
        return HALT
    return ProviderUnavailable("not asked here")  # every other judgment fails open


@pytest.fixture
def harness(vault: Path, tmp_path: Path, example_skill_dir: Path) -> Harness:
    cfg = HarnessConfig(vault_root=vault, skills_dir=example_skill_dir.parent, shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog(),
                scorer=MockScorer(answer=_answer))
    h.add_bot(Bot(name="Research partner", role="Research things", id="bot1"))
    h.supervisor.config.check_every = 1
    return h


@pytest.fixture
async def client(harness: Harness):
    transport = httpx.ASGITransport(app=create_app(harness))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        yield c


async def _paused(client, h: Harness, *script) -> str:
    h.provider.script = list(script)
    r = await client.post("/bots/bot1/tasks", json={"task": "look it up"})
    assert r.status_code == 202, r.text
    sid = r.json()["session_id"]
    await wait_paused(h.pause, sid)
    return sid


def _step():
    return completion(calls=[("c1", "no_such_tool", {"q": "same"})])


async def test_wrap_up_route_needs_a_halt(client, harness: Harness):
    sid = await _paused(client, harness, ProviderUnavailable("down"))
    r = await client.post(f"/sessions/{sid}/wrap-up", json={})
    assert r.status_code == 409 and r.json()["detail"] == REFUSED
    assert harness.pause.is_paused(sid) and not harness.sessions[sid].wrap_up_requested
    await client.post(f"/sessions/{sid}/stop")
    await asyncio.wait_for(harness.tasks[sid], 5)


async def test_wrap_up_route_runs_once(client, harness: Harness):
    sid = await _paused(client, harness, _step(), completion("my best answer"))
    first = await client.post(f"/sessions/{sid}/wrap-up", json={})
    second = await client.post(f"/sessions/{sid}/wrap-up", json={})
    assert first.status_code == 200, first.text
    assert first.json()["id"] == sid and "messages" not in first.json()
    assert second.status_code == 409 and second.json()["detail"] == REFUSED
    await asyncio.wait_for(harness.tasks[sid], 5)
    s = harness.sessions[sid]
    assert s.state == SessionState.done and s.result == "my best answer" and s.cut_short
    assert len(harness.provider.calls) == 2


async def test_wrap_up_route_takes_a_json_body(client, harness: Harness):
    sid = await _paused(client, harness, _step())
    assert (await client.post(f"/sessions/{sid}/wrap-up")).status_code == 422
    assert harness.pause.is_paused(sid)
    await client.post(f"/sessions/{sid}/stop")
    await asyncio.wait_for(harness.tasks[sid], 5)


async def test_wrap_up_route_unknown_session(client, harness: Harness):
    assert (await client.post("/sessions/nope/wrap-up", json={})).status_code == 404
    with pytest.raises(KeyError):
        harness.wrap_up("nope")


# -- where a cut-short result lands ----------------------------------------------


def _cap(h: Harness, *script) -> None:
    """A step limit of 3, with no supervisor verdict in the way."""
    h.loop.max_steps = 3
    h.supervisor.config.check_every = 100
    h.provider.script = list(script)


async def _run(client, h: Harness, **body) -> str:
    r = await client.post("/bots/bot1/tasks", json={"task": "look it up", **body})
    assert r.status_code == 202, r.text
    sid = r.json()["session_id"]
    await asyncio.wait_for(h.tasks[sid], 5)
    return sid


async def test_a_cut_short_task_lands_in_the_chat(client, harness: Harness):
    _cap(harness, _step(), _step(), _step(), completion("Best so far."))
    sid = await _run(client, harness)
    conv_id = harness.sessions[sid].conversation_id
    ex = (await client.get(f"/conversations/{conv_id}")).json()["exchanges"][-1]
    assert ex["outcome"] == "cut_short" and ex["reply"] == "Best so far."
    assert ex["stop_note"].startswith("Research partner used all 3 of its steps")
    [brief] = (await client.get("/sessions")).json()  # what the Activity panel reads
    assert brief["state"] == "done" and brief["cut_short"] == ex["stop_note"]


async def test_a_cut_short_answer_is_not_cached(client, harness: Harness):
    _cap(harness, _step(), _step(), _step(), completion("Best so far."))
    sid = await _run(client, harness)
    assert harness.sessions[sid].result == "Best so far." and harness.cache.facts(sid) == []


async def test_a_task_without_a_conversation_gets_no_wrap_up(client, harness: Harness):
    _cap(harness, _step(), _step(), _step(), completion("Best so far."))
    sid = await _run(client, harness, conversation=False)
    s = harness.sessions[sid]
    assert s.state == SessionState.failed
    assert s.error.startswith("Research partner used all 3 of its steps")
    assert len(harness.provider.calls) == 3


async def test_a_cut_short_reply_goes_with_a_new_room(client, harness: Harness):
    _cap(harness, _step(), _step(), _step(), completion("Best so far."))
    await _run(client, harness)
    carried = harness.recent_exchange("bot1")
    assert "Research partner: Best so far.\n\n(This answer was cut short: Research partner used all 3" in carried
