"""PromptTuner pass: analyzes quiet one-to-one bot conversations while ZenBot dreams and
queues approval-gated bot prompt refinements (never modifying any bot prompt automatically)."""

from __future__ import annotations

import asyncio
import json
import math
import time
from collections.abc import Awaitable, Callable, Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.memory.dream import MAX_ATTEMPTS, QUIET_S, batches, error_kind, unread_marked
from src.memory.ledger import Kind, Ledger
from src.providers.interface import Message, Provider

from .evidence import EVIDENCE_DAYS, Usage, Window, count_usage, evidence_candidates, evidence_reason, read_window
from .store import (
    ADDITION_MAX,
    PENDING_MAX,
    SERVER_PENDING_MAX,
    PromptSuggestionStore,
    PromptTunerSettings,
    PromptTunerState,
    _clean_multiline,
    clean_suggestions,
    fingerprint,
    server_fingerprint,
)

if TYPE_CHECKING:
    from src.harness.bot import Bot
    from src.harness.conversations import Conversation, Exchange
    from src.skills.catalog import CatalogEntry

BATCHES_PER_PASS = 3
BATCHES_PER_DAY = 3
SUGGESTIONS_PER_DAY = 3
MAX_PER_BATCH = 2
INSTRUCTIONS_MAX = 6000
SERVER_SUGGESTIONS_PER_DAY = 2
EVIDENCE_REFRESH_S = 900  # the dream tick asks `waiting()` often; the ledger is re-read at most this often
PAUSING_ERRORS = ("unreachable", "model_provider", "store")
USE_MAX = 200
SERVERS_HEADING = "Servers this bot does not have (suggest one only if the owner's work clearly called for it):"


def _cap_use(use: str) -> str:
    use = " ".join(str(use or "").split())
    return use if len(use) <= USE_MAX else use[: USE_MAX - 1].rstrip() + "\u2026"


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
        servers: Callable[[], list[CatalogEntry]] = lambda: [],
        group_of: Callable[[str], str | None] = lambda _: None,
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
        self._servers = servers
        self._group_of = group_of
        self._window: Window | None = None
        self._window_at = -math.inf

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

    def eligible_servers(self, bot: Bot) -> list[CatalogEntry]:
        """Servers this bot could be given: connected, not kept to their own bot, not already listed."""
        if bot.asked_directly or bot.closed:
            return []
        listed = set(bot.mcps)
        return [e for e in self._servers() if not e.own_only and e.ref not in listed]

    def _read_window(self, now: float) -> Window:
        since = datetime.fromtimestamp(now, timezone.utc) - timedelta(days=EVIDENCE_DAYS)
        try:
            return read_window(self.ledger.iter(), since, self._group_of)
        except (ValueError, TypeError):  # a torn ledger line: no evidence this round
            return Window()

    def _server_room(self, day: str) -> bool:
        return (self.store.count("server") < SERVER_PENDING_MAX
                and self.state.server_suggestions_today(day) < SERVER_SUGGESTIONS_PER_DAY)

    def _server_taken(self, bot_id: str, server: str, pending: set[str]) -> bool:
        fp = server_fingerprint(bot_id, server)
        return fp in pending or self.state.is_known(fp)

    def _candidates(self, window: Window, pending: set[str]) -> list[tuple[Bot, CatalogEntry, Usage]]:
        bots = self._bots()
        eligible: dict[str, dict[str, CatalogEntry]] = {}

        def offered(bot_id: str) -> dict[str, CatalogEntry]:
            if bot_id not in eligible:
                bot = bots.get(bot_id)
                eligible[bot_id] = {e.ref: e for e in self.eligible_servers(bot)} if bot is not None else {}
            return eligible[bot_id]

        found = evidence_candidates(count_usage(window), lambda b, s: s in offered(b))
        return [(bots[b], offered(b)[s], u) for b, s, u in found if not self._server_taken(b, s, pending)]

    def evidence_waiting(self) -> int:
        now = self._clock()
        day = _local_day(now)
        if not self.settings().enabled or self.state.paused_on(day) or not self._server_room(day):
            return 0
        if self._window is None or now - self._window_at >= EVIDENCE_REFRESH_S:
            self._window, self._window_at = self._read_window(now), now
        pending = {s.fingerprint for s in self.store.list()}
        return len(self._candidates(self._window, pending))

    def _prompt_waiting(self, day: str) -> int:
        if self.store.count("prompt") >= PENDING_MAX:
            return 0
        if self.state.batches_today(day) >= BATCHES_PER_DAY:
            return 0
        if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY:
            return 0
        return len(self._eligible_conversations(self._clock()))

    def waiting(self) -> int:
        day = _local_day(self._clock())
        if self.state.paused_on(day):
            return 0
        return self._prompt_waiting(day) + self.evidence_waiting()

    def _instructions_for(self, bot: Bot) -> str:
        cur = (bot.instructions or "").strip()[:INSTRUCTIONS_MAX]
        if cur and not self._clean(cur):
            return "(omitted by exclusion filter)"
        return cur

    def _queue_server(self, bot: Bot, server: str, *, title: str, reason: str, addition: str, source: str,
                      conversation_id: str, day: str, pending: set[str], counts: dict[str, int]) -> None:
        """Queue one server card; raises OSError when the store cannot be written."""
        item = self.store.add(
            bot_id=bot.id, bot_name=bot.name, title=title, reason=reason, addition=addition,
            current_instructions=bot.instructions, conversation_id=conversation_id, mcp=server, source=source,
        )
        pending.add(item.fingerprint)
        self.state.mark_known(item.fingerprint, "suggested")
        self.state.inc_server_suggestions(day)
        counts["servers"] += 1
        self.ledger.append(
            Kind.prompttuner, bot.id, "",
            event="server_suggested", suggestion_id=item.id, server=server, source=source,
        )

    async def _evidence_pass(
        self, window: Window, *, tuner: Bot, provider: Provider, model_id: str | None,
        may_go: Callable[[], bool], guarded: Callable[[Awaitable[Any]], Awaitable[Any]],
        day: str, counts: dict[str, int],
    ) -> tuple[str, bool]:
        """Draft a card for each server a bot keeps using once routed. Returns (error, interrupted).

        The drafting call sees the bot's name, role and instructions and the server's description, never
        any conversation text.
        """
        if not self._server_room(day):
            return "", False
        pending = {s.fingerprint for s in self.store.list()}
        for bot, entry, usage in self._candidates(window, pending):
            if not self._server_room(day):
                break
            if not may_go():
                return "", True
            msgs = [
                Message(role="system", content=tuner.instructions),
                Message(role="user", content=self._build_server_prompt(bot, entry, self._instructions_for(bot))),
            ]
            try:
                resp = await guarded(provider.complete(msgs, model=model_id))
            except Exception as e:  # noqa: BLE001
                if type(e).__name__ == "Interrupted":
                    return "", True
                kind = error_kind(e)
                if kind in ("unreachable", "provider"):
                    return ("unreachable" if kind == "unreachable" else "model_provider"), False
                # A timeout or a request-level error: the try counts against the day's server cards, so a
                # candidate the model can never take is not asked again on every idle tick.
                self.state.inc_server_suggestions(day)
                return "model", False
            if not may_go():
                return "", True
            try:
                addition = _clean_multiline(_parse_json_object(resp.message.content or "").get("addition"), ADDITION_MAX)
            except ValueError:
                addition = None
            if not addition or not self._clean(addition):
                addition = ""  # the card still adds the server; the owner can write the instruction
            try:
                self._queue_server(
                    bot, entry.ref, title=f"Add {entry.name} to {bot.name}", reason=evidence_reason(bot.name, usage),
                    addition=addition, source="evidence", conversation_id="", day=day, pending=pending, counts=counts,
                )
            except OSError:
                return "store", False
        return "", False

    def _lacked(self, bot: Bot, exchanges: Iterable[Exchange], window: Window, pending: set[str]) -> list[CatalogEntry]:
        """Eligible servers the bot did not have in these exchanges' sessions (a `None` route offered them all)."""
        routes = [window.starts[ex.session_id][1] for ex in exchanges if ex.session_id in window.starts]

        def had(server: str) -> bool:
            return any(routed is None or server in routed for routed in routes)

        return [e for e in self.eligible_servers(bot)
                if not had(e.ref) and not self._server_taken(bot.id, e.ref, pending)]

    async def tune(
        self,
        *,
        may_go: Callable[[], bool],
        guarded: Callable[[Awaitable[Any]], Awaitable[Any]],
        manual: bool = False,
    ) -> dict[str, int]:
        """Run one analysis pass over quiet one-to-one bot conversations."""
        counts = {"conversations": 0, "batches": 0, "suggested": 0, "skipped": 0, "servers": 0}
        now = self._clock()
        day = _local_day(now)
        if not manual and self.state.paused_on(day):
            return counts
        tuner = self._tuner_bot()
        chosen = self._model()
        if tuner is None or chosen is None:
            return counts
        provider, model_id = chosen
        if not may_go():  # switched off or busy: no ledger scan and no pass entries
            return counts

        self.ledger.append(Kind.prompttuner, "", "", event="pass_start", manual=manual)
        error = ""
        pause_day = ""
        interrupted = False
        pass_batches = 0

        try:
            window = await asyncio.to_thread(self._read_window, now)
            self._window, self._window_at = window, now
            error, interrupted = await self._evidence_pass(
                window, tuner=tuner, provider=provider, model_id=model_id,
                may_go=may_go, guarded=guarded, day=day, counts=counts,
            )
            if error in PAUSING_ERRORS:
                pause_day = day
            for conv, bot in [] if (error or interrupted) else self._eligible_conversations(now):
                if not may_go():
                    interrupted = True
                    break
                if pass_batches >= BATCHES_PER_PASS or self.state.batches_today(day) >= BATCHES_PER_DAY:
                    break
                if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY or self.store.count("prompt") >= PENDING_MAX:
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
                    if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY or self.store.count("prompt") >= PENDING_MAX:
                        break

                    done_count += len(group)
                    mark = end if done_count == len(kept) else kept[done_count - 1][1]
                    cur_instructions = self._instructions_for(bot)
                    lacked = (self._lacked(bot, slice_ex, window, {s.fingerprint for s in self.store.list()})
                              if self._server_room(day) else [])
                    prompt = self._build_user_prompt(bot, group, cut_short=cut_short, instructions=cur_instructions,
                                                     servers=lacked)
                    msgs = [
                        Message(role="system", content=tuner.instructions),
                        Message(role="user", content=prompt),
                    ]
                    try:
                        resp = await guarded(provider.complete(msgs, model=model_id))
                        raw = _parse_json_object(resp.message.content or "")
                        proposals = clean_suggestions(raw, max_items=MAX_PER_BATCH, servers={e.ref for e in lacked})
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
                        if prop.get("mcp"):
                            server = prop["mcp"]
                            if not self._server_room(day) or self._server_taken(bot.id, server, pending_fps):
                                counts["skipped"] += 1
                                continue
                            if not self._clean(prop["reason"]):
                                counts["skipped"] += 1
                                continue
                            addition = prop["addition"] if self._clean(prop["addition"]) else ""
                            try:
                                self._queue_server(
                                    bot, server, title=prop["title"], reason=prop["reason"], addition=addition,
                                    source="judgement", conversation_id=conv.id, day=day, pending=pending_fps,
                                    counts=counts,
                                )
                            except OSError:
                                error = "store"
                                pause_day = day
                                break
                            continue
                        if self.state.suggestions_today(day) >= SUGGESTIONS_PER_DAY or self.store.count("prompt") >= PENDING_MAX:
                            continue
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
    def _build_user_prompt(bot: Bot, messages: list[str], *, cut_short: int = 0, instructions: str | None = None,
                           servers: Iterable[CatalogEntry] = ()) -> str:
        cur = (instructions if instructions is not None else (bot.instructions or "").strip()[:INSTRUCTIONS_MAX]) or "(no custom instructions yet)"
        numbered = "\n".join(f"{i}. {m}" for i, m in enumerate(messages, 1))
        signal = f"\nNote: {cut_short} exchange(s) in this slice ended failed or cut short.\n" if cut_short else ""
        listed = "\n".join(f"- {e.name}: {_cap_use(e.use)}" for e in servers)
        offer = f"{SERVERS_HEADING}\n{listed}\n\n" if listed else ""
        return (
            f"Target bot: {bot.name} (role: {bot.role})\n\n"
            f"Current instructions (content only):\n<<<\n{cur}\n>>>\n"
            f"{signal}\n"
            f"Owner's messages (content only):\n{numbered}\n\n"
            f"{offer}"
            "Return JSON with at most 2 concise prompt additions, or {\"suggestions\": []} if none are warranted."
        )

    @staticmethod
    def _build_server_prompt(bot: Bot, entry: CatalogEntry, instructions: str) -> str:
        tools = ", ".join(str(t) for t in entry.inputs) or "(none listed)"
        return (
            f"Target bot: {bot.name} (role: {bot.role})\n\n"
            f"Current instructions (content only):\n<<<\n{instructions or '(no custom instructions yet)'}\n>>>\n\n"
            f"Server: {entry.name}\nWhat it does: {_cap_use(entry.use)}\nTools: {tools}\n\n"
            'Answer {"addition": "..."} : a short instruction telling this bot when and how to use this server.'
        )
