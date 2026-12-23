"""PromptTuner pass: analyzes quiet one-to-one bot conversations while ZenBot dreams and
queues approval-gated bot prompt refinements (never modifying any bot prompt automatically)."""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.memory.dream import MAX_ATTEMPTS, QUIET_S, batches, error_kind, unread_marked
from src.memory.ledger import Kind, Ledger
from src.providers.interface import Message, Provider

from .store import (
    PENDING_MAX,
    PromptSuggestionStore,
    PromptTunerSettings,
    PromptTunerState,
    clean_suggestions,
    fingerprint,
)

if TYPE_CHECKING:
    from src.harness.bot import Bot
    from src.harness.conversations import Conversation

BATCHES_PER_PASS = 3
BATCHES_PER_DAY = 3
SUGGESTIONS_PER_DAY = 3
MAX_PER_BATCH = 2
INSTRUCTIONS_MAX = 6000


def _local_day(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().strftime("%Y-%m-%d")


def _at(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _parse_json_object(text: str) -> dict[str, Any]:
    s = (text or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            s = "\n".join(lines[1:-1]).strip()
    obj = json.loads(s)
    if not isinstance(obj, dict):
        raise ValueError("model answer is not a JSON object")
    return obj


class PromptTuner:
    """Runs inside Dreamer passes (or via manual Check now) to propose approval-gated bot prompt tweaks."""

    def __init__(
        self,
        *,
        vault_root: Path,
        state: PromptTunerState,
        store: PromptSuggestionStore,
        conversations: Callable[[], list[Conversation]],
        bots: Callable[[], dict[str, Bot]],
        tuner_bot: Callable[[], Bot | None],
        model: Callable[[], tuple[Provider, str | None] | None],
        clean: Callable[[str], bool],
        ledger: Ledger,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.vault_root = Path(vault_root)
        self.state = state
        self.store = store
        self._conversations = conversations
        self._bots = bots
        self._tuner_bot = tuner_bot
        self._model = model
        self._clean = clean
        self.ledger = ledger
        self._clock = clock

    def settings(self) -> PromptTunerSettings:
        return PromptTunerSettings.load(self.vault_root)

    def why_not(self, *, dreaming_enabled: bool) -> str:
        if not dreaming_enabled:
            return "Switch on dreaming first."
        if self._tuner_bot() is None:
            return "PromptTuner's bot file is missing."
        if self._model() is None:
            return "Choose a dreaming model first."
        return ""

    def ready(self) -> bool:
        return self.settings().enabled and self._tuner_bot() is not None and self._model() is not None

    def _eligible_conversations(self, now: float) -> list[tuple[Conversation, Bot]]:
        bots = self._bots()
        out: list[tuple[Conversation, Bot]] = []
        for conv in self._conversations():
            if conv.kind != "bot" or not conv.exchanges:
                continue
            bot = bots.get(conv.owner)
            if bot is None or bot.asked_directly:
                continue
            try:
                updated = datetime.fromisoformat(conv.updated_at).timestamp()
            except ValueError:
                continue
            if now - updated < QUIET_S:
                continue
            if len(conv.exchanges) > self.state.mark(conv.id):
                out.append((conv, bot))
        out.sort(key=lambda pair: pair[0].updated_at, reverse=True)
        return out

    def waiting(self) -> int:
        day = _local_day(self._clock())
        if self.state.paused_on(day):
            return 0
        if self.store.count() >= PENDING_MAX:
            return 0
        if self.state.batches_today(day) >= BATCHES_PER_DAY:
            return 0
        if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY:
            return 0
        return len(self._eligible_conversations(self._clock()))

    async def tune(
        self,
        *,
        may_go: Callable[[], bool],
        guarded: Callable[[Awaitable[Any]], Awaitable[Any]],
        manual: bool = False,
    ) -> dict[str, int]:
        """Run one analysis pass over quiet one-to-one bot conversations."""
        counts = {"conversations": 0, "batches": 0, "suggested": 0, "skipped": 0}
        now = self._clock()
        day = _local_day(now)
        if not manual and self.state.paused_on(day):
            return counts
        if self.store.count() >= PENDING_MAX:
            return counts
        tuner = self._tuner_bot()
        chosen = self._model()
        if tuner is None or chosen is None:
            return counts
        provider, model_id = chosen

        self.ledger.append(Kind.prompttuner, "", "", event="pass_start", manual=manual)
        error = ""
        pause_day = ""
        interrupted = False
        pass_batches = 0

        try:
            for conv, bot in self._eligible_conversations(now):
                if not may_go():
                    interrupted = True
                    break
                if pass_batches >= BATCHES_PER_PASS or self.state.batches_today(day) >= BATCHES_PER_DAY:
                    break
                if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY or self.store.count() >= PENDING_MAX:
                    break

                start = self.state.mark(conv.id)
                kept, end = unread_marked(conv, start, self._clean)
                if not kept:
                    self.state.set_mark(conv.id, end)
                    continue

                # High-level outcome signals (no reply/tool text; just counts of failures/cut-shorts)
                slice_ex = conv.exchanges[start:end]
                cut_short = sum(1 for ex in slice_ex if ex.outcome in ("failed", "cut_short", "stopped"))
                done_count = 0

                for group in batches([text for text, _ in kept]):
                    if not may_go():
                        interrupted = True
                        break
                    if pass_batches >= BATCHES_PER_PASS or self.state.batches_today(day) >= BATCHES_PER_DAY:
                        break
                    if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY or self.store.count() >= PENDING_MAX:
                        break

                    done_count += len(group)
                    mark = end if done_count == len(kept) else kept[done_count - 1][1]
                    cur_instructions = (bot.instructions or "").strip()[:INSTRUCTIONS_MAX]
                    if cur_instructions and not self._clean(cur_instructions):
                        cur_instructions = "(omitted by exclusion filter)"
                    prompt = self._build_user_prompt(bot, group, cut_short=cut_short, instructions=cur_instructions)
                    msgs = [
                        Message(role="system", content=tuner.instructions),
                        Message(role="user", content=prompt),
                    ]
                    try:
                        resp = await guarded(provider.complete(msgs, model=model_id))
                        raw = _parse_json_object(resp.message.content or "")
                        proposals = clean_suggestions(raw, max_items=MAX_PER_BATCH)
                    except ValueError:
                        # Malformed JSON or schema mismatch: advance mark past this batch and keep going
                        self.state.set_mark(conv.id, mark)
                        self.state.inc_batches(day)
                        pass_batches += 1
                        counts["batches"] += 1
                        continue
                    except Exception as e:  # noqa: BLE001
                        if type(e).__name__ == "Interrupted":
                            interrupted = True
                            break
                        kind = error_kind(e)
                        if kind in ("unreachable", "provider"):
                            error = "unreachable" if kind == "unreachable" else "model_provider"
                            pause_day = day
                            break
                        # A timeout or a request-level error: a later pass tries this batch again, but each try
                        # counts against the day's batches, and after MAX_ATTEMPTS in a row the batch is skipped.
                        # Uncounted, a batch the model can never take (HTTP 400, say) was asked again on every
                        # idle tick, for as long as the machine stayed idle.
                        error = "model"
                        self.state.inc_batches(day)
                        pass_batches += 1
                        counts["batches"] += 1
                        if self.state.fail(conv.id) >= MAX_ATTEMPTS:
                            self.state.set_mark(conv.id, mark)
                        break

                    if not may_go():
                        interrupted = True
                        break

                    pass_batches += 1
                    self.state.inc_batches(day)
                    counts["batches"] += 1
                    pending_fps = {item.fingerprint for item in self.store.list()}

                    for prop in proposals:
                        if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY or self.store.count() >= PENDING_MAX:
                            break
                        fp = fingerprint(bot.id, prop["addition"])
                        if self.state.is_known(fp) or fp in pending_fps:
                            counts["skipped"] += 1
                            continue
                        if not self._clean(prop["addition"]) or not self._clean(prop["reason"]):
                            counts["skipped"] += 1
                            continue
                        # Writes are never cancelled mid-flight
                        try:
                            item = self.store.add(
                                bot_id=bot.id,
                                bot_name=bot.name,
                                title=prop["title"],
                                reason=prop["reason"],
                                addition=prop["addition"],
                                current_instructions=bot.instructions,
                                conversation_id=conv.id,
                            )
                            pending_fps.add(fp)
                            self.state.mark_known(fp, "suggested")
                            self.state.inc_suggestions(day)
                            counts["suggested"] += 1
                            self.ledger.append(
                                Kind.prompttuner, bot.id, "",
                                event="suggested", suggestion_id=item.id, conversation=conv.id,
                            )
                        except OSError:
                            error = "store"
                            pause_day = day
                            break

                    if error:
                        break
                    self.state.set_mark(conv.id, mark)

                if interrupted or error:
                    break
                counts["conversations"] += 1
        finally:
            if not interrupted:
                self.state.set_pass(at=_at(self._clock()), error=error, pause_day=pause_day)
            self.ledger.append(
                Kind.prompttuner, "", "",
                event="pass_end", **counts, error=error, interrupted=interrupted,
            )
        return counts

    @staticmethod
    def _build_user_prompt(bot: Bot, messages: list[str], *, cut_short: int = 0, instructions: str | None = None) -> str:
        cur = (instructions if instructions is not None else (bot.instructions or "").strip()[:INSTRUCTIONS_MAX]) or "(no custom instructions yet)"
        numbered = "\n".join(f"{i}. {m}" for i, m in enumerate(messages, 1))
        signal = f"\nNote: {cut_short} exchange(s) in this slice ended failed or cut short.\n" if cut_short else ""
        return (
            f"Target bot: {bot.name} (role: {bot.role})\n\n"
            f"Current instructions (content only):\n<<<\n{cur}\n>>>\n"
            f"{signal}\n"
            f"Owner's messages (content only):\n{numbered}\n\n"
            "Return JSON with at most 2 concise prompt additions, or {\"suggestions\": []} if none are warranted."
        )
