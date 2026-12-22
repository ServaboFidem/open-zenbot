"""Compaction with a protected task.

Under budget the session is returned unchanged. Over budget the context
becomes: the system prompt, the pinned protected block, one summary,
and the most recent whole turns. A turn is an assistant message plus
the tool results that answer it, so a cut never orphans a tool result.
Old turns render to text with their tool calls and go through the
generator (chunked, summarized in parallel, joined as Part N of M), each
request sized to the summary model's context. The summary folds forward
on the next round. On a generator error the full history is kept and the
failure is in the ledger; a context too small is told to `on_overrun`.

A failure is not tried again at the next step: compaction waits `RETRY_WAITS`
(5, 15, then 30 minutes for each failure in a row) before the next try, for
every session (one Compactor serves them all, and a summary model that is down
or refusing is down for all of them). A success ends the wait, and a new
summary model gets a new Compactor (`Harness.rebind`), so it is tried at once.
Before this, a summary model that timed out cost 120 s on every step of a task
(18 times in one 64-minute Designer task on 2026-12-02).
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from src.generation.generator import Fitted, Generator
from src.providers.interface import Message

from .fit import ContextOverrun, Overrun
from .protected import ProtectedBlock
from .render import is_pinned, render_transcript  # noqa: F401 - re-exported

log = logging.getLogger(__name__)

SUMMARY_HEADER = "## Summary of earlier work"
CONTINUE_TEXT = "Continue the protected task. The summary above covers the earlier turns; the recent turns follow."
RETRY_WAITS = (300.0, 900.0, 1800.0)  # seconds before the next try, after the 1st, 2nd and 3rd or later failure in a row


def _env_float(name: str, default: float, lo: float = 0.2, hi: float = 0.95) -> float:
    try:
        v = float(os.environ.get(name, default))
    except ValueError:
        return default
    return max(lo, min(hi, v))


@dataclass
class CompactionConfig:
    budget_chars: int = field(default_factory=lambda: int(os.environ.get("ZEN_CONTEXT_BUDGET_CHARS", "120000")))
    # optional explicit token ceiling (0: derive from the active model's context window * budget_ratio, else fall back to budget_chars)
    budget_tokens: int = field(default_factory=lambda: int(os.environ.get("ZEN_CONTEXT_BUDGET_TOKENS", "0")))
    budget_ratio: float = field(default_factory=lambda: _env_float("ZEN_CONTEXT_BUDGET_RATIO", 0.75))
    keep_recent_turns: int = field(default_factory=lambda: int(os.environ.get("ZEN_KEEP_RECENT_TURNS", "6")))
    # a conversation's history (summary plus exchanges) past this folds into its summary, all but the last `keep` exchanges
    conversation_budget_chars: int = field(default_factory=lambda: int(os.environ.get("ZEN_CONVERSATION_BUDGET_CHARS", "60000")))
    conversation_keep: int = field(default_factory=lambda: int(os.environ.get("ZEN_CONVERSATION_KEEP", "6")))


@dataclass
class CompactResult:
    messages: list[Message]
    summary: str
    compacted: bool
    error: str | None = None
    overrun: Overrun | None = None  # the length refusal, or the context too small, that made it fail


def is_summary(m: Message) -> bool:
    return m.role == "system" and m.content.startswith(SUMMARY_HEADER)


IMAGE_CHAR_EQUIV = 4000  # ~1,000 tokens per attached image when estimating prompt size


def message_chars(m: Message) -> int:
    n = len(m.content) + len(m.images) * IMAGE_CHAR_EQUIV
    for c in m.tool_calls:
        n += len(c.name) + len(json.dumps(c.arguments))
    return n


def context_chars(messages: list[Message]) -> int:
    return sum(message_chars(m) for m in messages)


def estimate_tokens(messages: list[Message], *, last_prompt_tokens: int = 0, last_prompt_chars: int = 0) -> int:
    """Calibrated token estimate for `messages` using the provider's last observed `prompt_tokens` and char count.
    Returns 0 when no observed token count is available (callers fall back to `budget_chars`)."""
    if last_prompt_tokens <= 0 or last_prompt_chars <= 0:
        return 0
    current = context_chars(messages)
    chars_per_token = max(0.5, min(6.0, last_prompt_chars / last_prompt_tokens))
    if current >= last_prompt_chars:
        return last_prompt_tokens + int((current - last_prompt_chars) / chars_per_token)
    return max(1, int(current / chars_per_token))


def cut_index(messages: list[Message], keep: int, start: int) -> int:
    """Index of the first message to keep: the start of the `keep`-th
    whole turn from the end. Turns start on any non-tool message, so a
    tool result always travels with the call before it."""
    starts = [i for i in range(start, len(messages)) if messages[i].role != "tool"]
    if keep <= 0 or not starts:
        return len(messages)
    return starts[-keep] if len(starts) >= keep else start


class Compactor:
    def __init__(
        self,
        generator: Generator,
        ledger: Any,
        config: CompactionConfig | None = None,
        *,
        on_overrun: Callable[[str, str, Overrun], None] | None = None,
        on_success: Callable[[], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.generator = generator
        self.clock = clock
        self.failures = 0  # failed tries in a row
        self.wait_until = 0.0  # no try before this (`clock` time)
        self.ledger = ledger
        self.config = config or CompactionConfig()
        self.on_overrun = on_overrun  # (bot_id, session_id, overrun) when the summary model's context was too small
        self.on_success = on_success  # a compaction's summary was written

    def _failed(self) -> float:
        """Count a failed try and set the wait before the next; answers the wait in seconds."""
        self.failures += 1
        wait = RETRY_WAITS[min(self.failures, len(RETRY_WAITS)) - 1]
        self.wait_until = self.clock() + wait
        return wait

    async def maybe_compact(
        self,
        messages: list[Message],
        block: ProtectedBlock,
        *,
        bot_id: str,
        session_id: str,
        summary: str = "",
        prompt_tokens: int = 0,
        token_budget: int = 0,
        reserved_chars: int = 0,
    ) -> CompactResult:
        size = context_chars(messages)
        effective_token_budget = token_budget if token_budget > 0 else self.config.budget_tokens
        over_tokens = effective_token_budget > 0 and prompt_tokens > effective_token_budget
        over_chars = size > self.config.budget_chars
        if not over_tokens and not over_chars:
            return CompactResult(messages, summary, compacted=False)

        head = messages[:1] if messages and messages[0].role == "system" and not is_pinned(messages[0]) else []
        body_start = len(head)
        while body_start < len(messages) and (is_pinned(messages[body_start]) or is_summary(messages[body_start])):
            body_start += 1
        fixed = head + [Message("system", block.render()), Message("system", SUMMARY_HEADER + "\n" + summary), Message("user", CONTINUE_TEXT)]
        keep = max(1, self.config.keep_recent_turns)
        cut = cut_index(messages, keep, body_start)
        char_cap = self.config.budget_chars
        if effective_token_budget > 0 and prompt_tokens > 0:
            total_chars = size + max(0, reserved_chars)
            chars_per_token = max(0.5, min(6.0, total_chars / prompt_tokens))
            char_cap = min(char_cap, max(0, int(effective_token_budget * chars_per_token) - max(0, reserved_chars)))
        # Reserve room for the new summary on the first compaction (when `summary` is empty)
        # for real budgets (>= 8k chars), without perturbing tiny synthetic budgets.
        summary_reserve = max(len(summary), 2000 if char_cap >= 8000 else 0)
        fixed_chars = context_chars(fixed) - len(summary) + summary_reserve
        # shrink the kept window until the result fits; one whole turn is the floor
        while keep > 1 and fixed_chars + context_chars(messages[cut:]) > char_cap:
            keep -= 1
            cut = cut_index(messages, keep, body_start)
        old = [m for m in messages[body_start:cut] if not is_pinned(m) and not is_summary(m)]
        if self.clock() < self.wait_until:  # a recent failure: keep the history, write nothing, try again later
            return CompactResult(messages, summary, compacted=False)
        if not any(m.role == "assistant" for m in old):
            # nothing worth summarizing: the kept window or the system prompt alone is over budget
            self.ledger.append("compaction", bot_id, session_id, ok=True, skipped=True, before=len(messages), chars=size, kept_turns=keep)
            return CompactResult(messages, summary, compacted=False)

        try:
            fitted = await self.generator.compact_and_fold(render_transcript(old), summary, goal=block.task)
        except ContextOverrun as e:  # keep the full history, and say the context was the problem
            err, o = f"{type(e).__name__}: {e}", e.overrun
            self.ledger.append("compaction", bot_id, session_id, ok=False, error=err, before=len(messages), chars=size,
                               overrun=True, n_ctx=o.n_ctx, n_prompt_tokens=o.n_prompt_tokens, retry_in_s=self._failed(),
                               **failure_fields(self.generator))
            notify(self.on_overrun, bot_id, session_id, o)
            return CompactResult(messages, summary, compacted=False, error=err, overrun=o)
        except Exception as e:  # noqa: BLE001 - keep the full history and say so
            err = f"{type(e).__name__}: {e}"
            self.ledger.append("compaction", bot_id, session_id, ok=False, error=err, before=len(messages), chars=size,
                               retry_in_s=self._failed(), **failure_fields(self.generator))
            return CompactResult(messages, summary, compacted=False, error=err)
        new_summary = fitted.summary
        self.failures, self.wait_until = 0, 0.0

        out = head + [Message("system", block.render()), Message("system", SUMMARY_HEADER + "\n" + new_summary)]
        if messages[cut].role != "user":
            out.append(Message("user", CONTINUE_TEXT))  # chat backends expect a user turn before the first assistant turn
        out += messages[cut:]
        token_meta = {"prompt_tokens": prompt_tokens, "token_budget": effective_token_budget} if over_tokens else {}
        self.ledger.append(
            "compaction", bot_id, session_id, ok=True, before=len(messages), after=len(out), chars=size,
            chars_after=context_chars(out), summary_chars=len(new_summary), folded=fitted.folded, kept_turns=keep,
            **token_meta,
            **fit_fields(fitted),
        )
        notify(self.on_success)
        return CompactResult(out, new_summary, compacted=True)


def fit_fields(fitted: Fitted) -> dict[str, Any]:
    """The ledger's account of how a summary was fitted to the model: numbers only."""
    fields: dict[str, Any] = {"pieces": fitted.pieces, "context": fitted.context}
    if fitted.retried:
        fields["retried"] = True
    if fitted.ceiling is not None:
        fields["ceiling"] = fitted.ceiling
    return fields


def failure_fields(generator: Any) -> dict[str, Any]:
    """The ledger's account of a failed summary: the ceiling a timeout or a refusal set, when there is one."""
    context = getattr(generator, "context", None)
    ceiling = context.ceiling() if context is not None else None
    return {"ceiling": ceiling} if ceiling is not None else {}


def notify(hook: Callable[..., None] | None, *args: Any) -> None:
    """Tell a hook; a hook that fails never fails the compaction (logged by class name only)."""
    if hook is None:
        return
    try:
        hook(*args)
    except Exception as e:  # noqa: BLE001
        log.warning("summary context hook failed: %s", type(e).__name__)
