"""Loop supervision.

Every CHECK_EVERY steps the supervisor renders the transcript, tool
calls included, and asks the decider three fixed questions: run_state,
is_repeating, completion. `decide_action` turns the probabilities into
continue, nudge, or halt. A nudge injects one user message and needs
no confirm. A halt pauses the session through the PauseController, with
a plain explanation, and waits for the user to resume or to ask for the
best answer; it never stops the session outright. On the last step there
is no pause: the step limit's wrap-up explains instead. A
failed check fails open: the loop continues and the ledger has the
error. The supervisor never touches the protected task.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from src.context.render import render_transcript
from src.harness.stop_diagnosis import diagnose
from src.providers.interface import Message

from .interface import (
    SUPERVISOR_QUESTIONS,
    DecisionRequest,
    RunState,
    Scorer,
    SupervisorAction,
    SupervisorCheck,
    SupervisorThresholds,
    decide_action,
    decide_and_log,
)

if TYPE_CHECKING:
    from src.harness.bot import Bot
    from src.harness.loop import Session
    from src.harness.pause import PauseController

NUDGE_TEXT = (
    "Supervisor note: you appear to be {cause}. Stop repeating the same action. "
    "State in one line what you have learned so far, then try a different approach or ask for what you are missing."
)


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def thresholds_from_env() -> SupervisorThresholds:
    d = SupervisorThresholds()
    return SupervisorThresholds(
        halt_looping=_env_float("ZEN_HALT_LOOPING", d.halt_looping),
        halt_repeating=_env_float("ZEN_HALT_REPEATING", d.halt_repeating),
        nudge_looping=_env_float("ZEN_NUDGE_LOOPING", d.nudge_looping),
        nudge_stuck=_env_float("ZEN_NUDGE_STUCK", d.nudge_stuck),
    )


@dataclass
class SupervisorConfig:
    check_every: int = field(default_factory=lambda: int(os.environ.get("ZEN_SUPERVISE_EVERY", "5")))
    thresholds: SupervisorThresholds = field(default_factory=thresholds_from_env)
    max_tool_result_chars: int = 800
    max_transcript_chars: int = 24_000
    max_task_chars: int = 4_000


def _clipped_messages(messages: list[Message], max_tool_chars: int) -> list[Message]:
    """Keep tool results compact so noisy stdout (ASCII art, HTML, dumps) cannot blow the decider's token limit."""
    if max_tool_chars <= 0:
        return messages
    out: list[Message] = []
    for m in messages:
        if m.role == "tool" and len(m.content) > max_tool_chars:
            cut = len(m.content) - max_tool_chars
            out.append(Message(
                role=m.role,
                content=f"{m.content[:max_tool_chars]}\n[... truncated {cut} chars]",
                tool_call_id=m.tool_call_id,
                name=m.name,
            ))
        else:
            out.append(m)
    return out


def _trim_tail(text: str, limit: int, marker: str) -> str:
    if limit <= 0 or len(text) <= limit:
        return text
    tail = text[-limit:]
    nl = tail.find("\n")
    if 0 < nl < limit // 4:
        tail = tail[nl + 1:]
    return f"{marker}\n\n{tail}"


def _trim_head(text: str, limit: int) -> str:
    if limit <= 0 or len(text) <= limit:
        return text
    return f"{text[:limit]}\n[... truncated {len(text) - limit} chars]"


class LoopSupervisor:
    kind = "loop-supervisor"

    def __init__(self, scorer: Scorer, ledger: Any, pause: "PauseController", config: SupervisorConfig | None = None) -> None:
        self.scorer = scorer
        self.ledger = ledger
        self.pause = pause
        self.config = config or SupervisorConfig()

    def due(self, session: "Session") -> bool:
        n = self.config.check_every
        return n > 0 and session.steps > 0 and session.steps % n == 0

    async def after_step(
        self, bot: "Bot", session: "Session", *, limit: int = 50, last_step: bool = False,
    ) -> SupervisorAction | None:
        """Called by the loop after each step. Returns the action taken,
        or None when no check was due. Halt returns only after the pause
        ends, or after a stop while paused (then session.state is stopped);
        on the last step it does not pause."""
        if not self.due(session):
            return None
        rendered = render_transcript(_clipped_messages(session.messages, self.config.max_tool_result_chars))
        transcript = _trim_tail(rendered, self.config.max_transcript_chars, "[earlier transcript omitted]")
        task = _trim_head(session.task, self.config.max_task_chars)
        request = DecisionRequest(
            state={"task": task, "step": session.steps, "transcript": transcript},
            questions=SUPERVISOR_QUESTIONS,
            purpose="supervise",
        )
        try:
            result = await decide_and_log(self.scorer, request, self.ledger, bot.id, session.id)
            check = SupervisorCheck.from_result(result)
        except Exception as e:  # noqa: BLE001 - fail open
            self.ledger.append(
                "supervisor", bot.id, session.id, ok=False, step=session.steps, action=str(SupervisorAction.continue_),
                error=f"{type(e).__name__}: {e}",
            )
            return SupervisorAction.continue_

        looping, stuck, progressing = (check.p(s) for s in (RunState.looping, RunState.stuck, RunState.progressing))
        session.supervision = {
            "looping": looping, "stuck": stuck, "progressing": progressing,
            "repeating": check.is_repeating.noul, "step": session.steps,
        }
        action = decide_action(check, self.config.thresholds)
        if session.stop_requested:  # the stop won the race with the check; act on nothing
            return SupervisorAction.continue_
        self.ledger.append(
            "supervisor", bot.id, session.id, ok=True, step=session.steps, action=str(action),
            run_state=check.run_state.choice, looping=looping, stuck=stuck, progressing=progressing,
            repeating=check.is_repeating.noul, completion=check.completion.score, cost=result.usage.cost, scorer=result.kind,
        )
        if action == SupervisorAction.nudge:
            cause = "looping" if looping >= stuck else "stuck"
            session.messages.append(Message("user", NUDGE_TEXT.format(cause=cause)))
            session.nudges += 1
        elif action == SupervisorAction.halt:
            session.halts += 1
            if not last_step:
                session.halted = True
                try:
                    reason = diagnose(session, cause="halt", limit=limit, bot_name=bot.name).text
                    await self.pause.hold_reason(session, reason)
                finally:
                    session.halted = False
        return action
