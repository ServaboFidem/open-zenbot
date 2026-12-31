"""Pure counting of which routed MCP servers each bot actually uses.

Reads ledger entries only; no I/O. A session's ``start`` entry records the
servers the router added (``routed_mcps``); ``tool_call`` entries say which
servers produced at least one successful call.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from src.memory.ledger import Entry

EVIDENCE_DAYS = 30
EVIDENCE_MIN_USED = 5
EVIDENCE_MIN_SHARE = 0.5


@dataclass(frozen=True)
class Usage:
    offered: int
    used: int


@dataclass
class Window:
    # session -> (bot_id, routed_mcps); routed_mcps is None when no decision was made
    starts: dict[str, tuple[str, list[str] | None]] = field(default_factory=dict)
    # session -> servers with at least one ok call
    used: dict[str, set[str]] = field(default_factory=dict)


def _parse(ts: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def read_window(
    entries: Iterable[Entry],
    since: datetime,
    group_of: Callable[[str], str | None],
) -> Window:
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    window = Window()
    for e in entries:
        when = _parse(e.ts)
        if when is None or when < since:
            continue
        data = e.data or {}
        if e.kind == "session":
            if data.get("event") == "start" and "routed_mcps" in data:
                routed = data["routed_mcps"]
                window.starts[e.session_id] = (
                    e.bot_id,
                    list(routed) if isinstance(routed, list) else None,
                )
        elif e.kind == "tool_call" and data.get("ok"):
            tool = data.get("tool")
            if "group" in data:  # the server as recorded when the call ran
                group = data["group"]
            else:  # an entry from before calls recorded it: ask the current registry
                group = group_of(tool) if isinstance(tool, str) else None
            if group:
                window.used.setdefault(e.session_id, set()).add(group)
    return window


def count_usage(window: Window) -> dict[tuple[str, str], Usage]:
    offered: dict[tuple[str, str], int] = {}
    used: dict[tuple[str, str], int] = {}
    for session, (bot_id, routed) in window.starts.items():
        if routed is None:
            continue
        hit = window.used.get(session, set())
        for server in set(routed):
            key = (bot_id, server)
            offered[key] = offered.get(key, 0) + 1
            if server in hit:
                used[key] = used.get(key, 0) + 1
    return {k: Usage(n, used.get(k, 0)) for k, n in offered.items()}


def evidence_candidates(
    usage: dict[tuple[str, str], Usage],
    eligible: Callable[[str, str], bool],
) -> list[tuple[str, str, Usage]]:
    out = [
        (bot, server, u)
        for (bot, server), u in usage.items()
        if u.used >= EVIDENCE_MIN_USED
        and u.used / u.offered >= EVIDENCE_MIN_SHARE
        and eligible(bot, server)
    ]
    out.sort(key=lambda t: (-t[2].used, t[0], t[1]))
    return out


def evidence_reason(bot_name: str, u: Usage) -> str:
    return (
        f"Routed into {u.offered} of {bot_name}'s tasks in the last "
        f"{EVIDENCE_DAYS} days; used in {u.used}."
    )
