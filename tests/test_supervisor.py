"""loop-supervisor: every CHECK_EVERY steps ask run_state, is_repeating,
completion over the rendered transcript. Halt pauses for confirm, nudge
injects a user message, errors fail open, protected task untouched."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from src.decider.interface import ChoiceAnswer, NoulAnswer, ScoreAnswer, SupervisorThresholds
from src.decider.supervisor import LoopSupervisor, SupervisorConfig
from src.harness.approvals import ApprovalStore
from src.harness.bot import Bot
from src.harness.loop import Session, SessionState, TaskLoop
from src.harness.pause import PauseController
from src.harness.tools import ToolRunner
from src.memory.ledger import Ledger
from src.providers.interface import ProviderUnavailable

from .conftest import MockScorer, ScriptedProvider, completion


def answers(looping: float, repeating: float, stuck: float = 0.0, done: float = 1.0) -> dict:
    prog = max(0.0, 1.0 - looping - stuck)
    return {
        "run_state": ChoiceAnswer(choice="looping" if looping >= 0.5 else "progressing", probabilities={"progressing": prog, "stuck": stuck, "looping": looping}),
        "is_repeating": NoulAnswer(repeating),
        "completion": ScoreAnswer(score=done, probabilities={"1": 0.5, "2": 0.3, "3": 0.2}),
    }


CONTINUE = answers(0.1, 0.1)
NUDGE = answers(0.6, 0.3)
HALT = answers(0.9, 0.9)


@pytest.fixture
def bot() -> Bot:
    return Bot(name="Worker", role="Do the thing", id="bot1")


def steps(n: int, final: str = "done") -> list:
    return [completion(calls=[(f"c{i}", "shell", {"command": f"echo {i}"})]) for i in range(1, n + 1)] + [completion(final)]


def make(provider, ledger, tmp_path, scorer, every=5, thresholds=None) -> tuple[TaskLoop, PauseController]:
    pause = PauseController(ledger, provider)
    sup = LoopSupervisor(scorer, ledger, pause, SupervisorConfig(check_every=every, thresholds=thresholds or SupervisorThresholds()))
    loop = TaskLoop(provider, ledger, ApprovalStore(), ToolRunner(tmp_path, timeout=10), pause, max_steps=30, supervisor=sup)
    return loop, pause


async def wait_paused(pause: PauseController, sid: str) -> None:
    for _ in range(200):
        if pause.is_paused(sid):
            return
        await asyncio.sleep(0.01)
    pytest.fail("session never paused")


async def test_checks_every_n_steps_with_rendered_transcript(bot: Bot, ledger: Ledger, tmp_path: Path):
    scorer = MockScorer(script=[CONTINUE, CONTINUE])
    loop, _ = make(ScriptedProvider(steps(10)), ledger, tmp_path, scorer, every=5)
    s = await loop.run(bot, "count to ten")
    assert s.state == SessionState.done and s.steps == 11
    assert len(scorer.requests) == 2  # steps 5 and 10, not 11
    req = scorer.requests[0]
    assert req.purpose == "supervise" and set(req.questions) == {"run_state", "is_repeating", "completion"}
    rendered = req.state["transcript"]
    assert "[tool call shell c5]" in rendered and "echo 5" in rendered and "[tool result shell c5]" in rendered
    assert "echo 6" not in rendered
    entries = ledger.tail(kind="supervisor", session_id=s.id)
    assert len(entries) == 2 and entries[0].data["action"] == "continue" and entries[0].data["step"] == 5
    assert entries[0].data["looping"] == pytest.approx(0.1) and entries[0].data["cost"] == pytest.approx(0.000002)


async def test_halt_pauses_and_waits_for_confirm(bot: Bot, ledger: Ledger, tmp_path: Path):
    scorer = MockScorer(script=[HALT, CONTINUE])
    loop, pause = make(ScriptedProvider(steps(7)), ledger, tmp_path, scorer, every=5)
    session = Session(bot_id=bot.id, task="loop forever")
    task = asyncio.create_task(loop.run(bot, session.task, session))

    await wait_paused(pause, session.id)
    assert not task.done() and session.state == SessionState.paused
    entry = ledger.tail(kind="pause", session_id=session.id)[0]
    assert "going in circles" in entry.data["reason"]
    assert ledger.tail(kind="supervisor", session_id=session.id)[0].data["action"] == "halt"

    # the user confirms by resuming; the loop carries on and finishes
    assert pause.resume(session.id, reason="user")
    s = await task
    assert s.state == SessionState.done and s.steps == 8 and s.halts == 1
    assert ledger.tail(kind="resume", session_id=session.id)[0].data["reason"] == "user"


async def test_halt_then_stop_while_paused_stops(bot: Bot, ledger: Ledger, tmp_path: Path):
    scorer = MockScorer(script=[HALT])
    loop, pause = make(ScriptedProvider(steps(7)), ledger, tmp_path, scorer, every=5)
    session = Session(bot_id=bot.id, task="loop forever")
    task = asyncio.create_task(loop.run(bot, session.task, session))
    await wait_paused(pause, session.id)
    # what the API's stop() does
    session.stop_requested = True
    pause.release_for_stop(session.id)
    s = await task
    assert s.state == SessionState.stopped


async def test_nudge_injects_user_message_without_confirm(bot: Bot, ledger: Ledger, tmp_path: Path):
    scorer = MockScorer(script=[NUDGE, CONTINUE])
    provider = ScriptedProvider(steps(10))
    loop, _ = make(provider, ledger, tmp_path, scorer, every=5)
    s = await loop.run(bot, "try again differently")
    assert s.state == SessionState.done and s.nudges == 1
    # the call for step 6 saw the nudge as the latest user turn
    sixth = provider.calls[5]
    assert sixth[-1].role == "user" and "looping" in sixth[-1].content.lower()
    assert any(m.role == "user" and "looping" in m.content.lower() for m in s.messages)
    assert ledger.tail(kind="supervisor", session_id=s.id)[0].data["action"] == "nudge"
    assert ledger.tail(kind="pause", session_id=s.id) == []


async def test_check_error_fails_open_and_logs(bot: Bot, ledger: Ledger, tmp_path: Path):
    scorer = MockScorer(script=[ProviderUnavailable("decider down"), CONTINUE])
    loop, _ = make(ScriptedProvider(steps(10)), ledger, tmp_path, scorer, every=5)
    s = await loop.run(bot, "keep going")
    assert s.state == SessionState.done and s.steps == 11
    entries = ledger.tail(kind="supervisor", session_id=s.id)
    assert entries[0].data["ok"] is False and "decider down" in entries[0].data["error"] and entries[0].data["action"] == "continue"
    assert entries[1].data["ok"] is True


async def test_thresholds_are_config(bot: Bot, ledger: Ledger, tmp_path: Path):
    # with a stricter nudge threshold the same answers do not nudge
    scorer = MockScorer(script=[NUDGE])
    loop, _ = make(ScriptedProvider(steps(5)), ledger, tmp_path, scorer, every=5, thresholds=SupervisorThresholds(nudge_looping=0.95, nudge_stuck=0.95))
    s = await loop.run(bot, "x")
    assert s.nudges == 0 and ledger.tail(kind="supervisor", session_id=s.id)[0].data["action"] == "continue"


async def test_supervisor_never_rewrites_protected_task(bot: Bot, ledger: Ledger, tmp_path: Path):
    scorer = MockScorer(script=[NUDGE, HALT, CONTINUE])
    loop, pause = make(ScriptedProvider(steps(15)), ledger, tmp_path, scorer, every=5)
    session = Session(bot_id=bot.id, task="the one true task")
    task = asyncio.create_task(loop.run(bot, session.task, session))
    await wait_paused(pause, session.id)
    pause.resume(session.id)
    s = await task
    assert s.state == SessionState.done and s.nudges == 1 and s.halts == 1
    assert s.protected == {"task": "the one true task", "constraints": []}
    assert s.messages[1].role == "user" and s.messages[1].content == "the one true task"


def test_config_reads_environment(monkeypatch):
    monkeypatch.setenv("ZEN_SUPERVISE_EVERY", "3")
    monkeypatch.setenv("ZEN_HALT_LOOPING", "0.7")
    monkeypatch.setenv("ZEN_NUDGE_STUCK", "0.3")
    c = SupervisorConfig()
    assert c.check_every == 3 and c.thresholds.halt_looping == 0.7 and c.thresholds.nudge_stuck == 0.3
    assert c.thresholds.halt_repeating == 0.8  # default kept


async def test_stop_during_a_check_stops_instead_of_hanging_paused(bot: Bot, ledger: Ledger, tmp_path: Path):
    thinking = asyncio.Event()

    class SlowHaltScorer(MockScorer):
        async def decide(self, request):
            thinking.set()
            await asyncio.sleep(0.05)
            return await super().decide(request)

    scorer = SlowHaltScorer(script=[HALT])
    loop, pause = make(ScriptedProvider(steps(7)), ledger, tmp_path, scorer, every=5)
    session = Session(bot_id=bot.id, task="loop forever")
    task = asyncio.create_task(loop.run(bot, session.task, session))
    await asyncio.wait_for(thinking.wait(), 2)
    # the API's stop(), fired while the decider is still thinking
    session.stop_requested = True
    pause.release_for_stop(session.id)
    s = await asyncio.wait_for(task, 2)
    assert s.state == SessionState.stopped and not pause.is_paused(session.id)


async def test_a_halt_pauses_with_a_plain_explanation(bot: Bot, ledger: Ledger, tmp_path: Path):
    loop, pause = make(ScriptedProvider(steps(7)), ledger, tmp_path, MockScorer(script=[HALT, CONTINUE]))
    s = Session(bot_id=bot.id, task="loop forever")
    task = asyncio.create_task(loop.run(bot, s.task, s))
    await wait_paused(pause, s.id)
    assert s.halted and "going in circles" in s.pause_reason
    assert "0." not in s.pause_reason and "supervisor" not in s.pause_reason
    pause.resume(s.id)
    await task
    assert not s.halted and s.state == SessionState.done


async def test_every_check_records_its_reading(bot: Bot, ledger: Ledger, tmp_path: Path):
    loop, _ = make(ScriptedProvider(steps(10)), ledger, tmp_path, MockScorer(script=[CONTINUE, answers(0.2, 0.3, stuck=0.1)]))
    s = await loop.run(bot, "count")
    assert s.supervision == pytest.approx({"looping": 0.2, "stuck": 0.1, "progressing": 0.7, "repeating": 0.3, "step": 10})


async def test_asking_for_the_best_answer_from_a_halt(bot: Bot, ledger: Ledger, tmp_path: Path):
    provider = ScriptedProvider(steps(5, final="here is what I found"))
    loop, pause = make(provider, ledger, tmp_path, MockScorer(script=[HALT]))
    s = Session(bot_id=bot.id, task="loop forever")
    task = asyncio.create_task(loop.run(bot, s.task, s))
    await wait_paused(pause, s.id)
    s.wrap_up_requested = True
    pause.resume(s.id, reason="wrap_up")
    await asyncio.wait_for(task, 5)
    assert s.state == SessionState.done and s.result == "here is what I found" and not s.halted
    assert "asked for its best answer" in s.cut_short
    assert len(provider.calls) == 6 and provider.tools[-1] == []
    asked = provider.calls[-1][-1]
    assert asked.role == "user" and asked.content.startswith("The user has asked you to stop now")
    assert "cannot use tools" in asked.content and "could not finish or find" in asked.content
    assert "of your steps" not in asked.content
    entry = [e for e in ledger.tail(kind="session", session_id=s.id) if e.data["event"] == "cut_short"]
    assert [e.data["cause"] for e in entry] == ["halt_wrap_up"]
    assert ledger.tail(kind="resume", session_id=s.id)[0].data["reason"] == "wrap_up"


async def test_a_halt_on_the_last_step_goes_straight_to_the_best_answer(bot: Bot, ledger: Ledger, tmp_path: Path):
    loop, pause = make(ScriptedProvider(steps(5, final="best I have")), ledger, tmp_path, MockScorer(script=[HALT]))
    loop.max_steps = 5
    s = await asyncio.wait_for(loop.run(bot, "loop forever"), 5)
    assert s.state == SessionState.done and s.result == "best I have" and s.halts == 1 and not s.halted
    assert "used all 5 of its steps" in s.cut_short and "going in circles" in s.cut_short
    assert ledger.tail(kind="pause", session_id=s.id) == []
    assert ledger.tail(kind="supervisor", session_id=s.id)[0].data["action"] == "halt"


async def test_stop_during_a_halt_is_still_a_plain_stop(bot: Bot, ledger: Ledger, tmp_path: Path):
    provider = ScriptedProvider(steps(7))
    loop, pause = make(provider, ledger, tmp_path, MockScorer(script=[HALT]))
    s = Session(bot_id=bot.id, task="loop forever")
    task = asyncio.create_task(loop.run(bot, s.task, s))
    await wait_paused(pause, s.id)
    s.stop_requested = True
    pause.release_for_stop(s.id)
    await asyncio.wait_for(task, 5)
    assert s.state == SessionState.stopped and len(provider.calls) == 5
    assert not s.cut_short and not s.halted


async def test_supervisor_clips_large_tool_outputs_and_transcript(bot: Bot, ledger: Ledger, tmp_path: Path):
    """Giant tool outputs (e.g. ASCII art dumps) must be clipped so the supervisor state stays bounded
    and never triggers HTTP 413/422 from the decision model."""
    scorer = MockScorer(script=[CONTINUE])
    pause = PauseController(ledger, ScriptedProvider())
    cfg = SupervisorConfig(check_every=5, max_tool_result_chars=120, max_transcript_chars=1200, max_task_chars=200)
    sup = LoopSupervisor(scorer, ledger, pause, cfg)
    tools = ToolRunner(tmp_path, timeout=10)
    tools.register("dump", "dump big output", {"type": "object", "properties": {}}, lambda: "X" * 5000)
    provider = ScriptedProvider(
        [completion(calls=[(f"c{i}", "dump", {})]) for i in range(1, 6)] + [completion("done")]
    )
    loop = TaskLoop(provider, ledger, ApprovalStore(), tools, pause, max_steps=10, supervisor=sup)
    s = await loop.run(bot, "T" * 500)
    assert s.state == SessionState.done and len(scorer.requests) == 1
    state = scorer.requests[0].state
    assert len(state["task"]) < 260 and "truncated" in state["task"]
    assert "[... truncated" in state["transcript"]
    assert len(state["transcript"]) <= 1300
    assert "X" * 500 not in state["transcript"]
