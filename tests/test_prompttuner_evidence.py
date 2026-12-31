from datetime import datetime, timedelta, timezone

from src.memory.ledger import Entry
from src.prompttuner.evidence import (
    Usage,
    count_usage,
    evidence_candidates,
    evidence_reason,
    read_window,
)

NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)
SINCE = NOW - timedelta(days=30)


def group_of(tool: str) -> str | None:
    return tool.split(".")[0] if "." in tool else None


def _ts(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def start(sid, routed, days_ago=1, bot="designer", with_key=True):
    data = {"event": "start"}
    if with_key:
        data["routed_mcps"] = routed
    return Entry(f"s{sid}", _ts(days_ago), "session", bot, sid, data)


def call(sid, tool, ok=True, days_ago=1, bot="designer"):
    return Entry(f"c{sid}{tool}", _ts(days_ago), "tool_call", bot, sid, {"tool": tool, "ok": ok})


def test_counts_offered_and_used_per_bot_and_server():
    entries = []
    for i in range(6):
        entries.append(start(f"s{i}", ["pexels"]))
    for i in range(5):
        entries.append(call(f"s{i}", "pexels.photos_search"))
    entries.append(call("s5", "pexels.photos_search", ok=False))
    usage = count_usage(read_window(entries, SINCE, group_of))
    assert usage[("designer", "pexels")] == Usage(offered=6, used=5)


def test_ignores_old_lines_null_routes_and_unknown_tools():
    entries = [
        start("a", ["pexels"]),
        call("a", "pexels.photos_search"),
        start("b", None),
        call("b", "pexels.photos_search"),
        start("c", None, with_key=False),
        start("d", ["pexels"]),
        call("d", "shell"),
        start("old", ["pexels"], days_ago=40),
        call("old", "pexels.photos_search", days_ago=40),
    ]
    usage = count_usage(read_window(entries, SINCE, group_of))
    assert usage == {("designer", "pexels"): Usage(2, 1)}


def test_recorded_group_wins_over_the_current_registry():
    renamed = call("a", "pexels.old_search")
    renamed.data["group"] = "pexels"
    builtin = call("b", "exa.search")
    builtin.data["group"] = None
    w = read_window([renamed, builtin], SINCE, lambda tool: "exa" if tool == "exa.search" else None)
    assert w.used == {"a": {"pexels"}}


def test_unparseable_ts_skipped_and_naive_since_ok():
    bad = Entry("x", "garbage", "session", "designer", "x", {"event": "start", "routed_mcps": ["p"]})
    w = read_window([bad, start("a", ["p"])], SINCE, group_of)
    assert list(w.starts) == ["a"]


def test_window_keeps_null_routes_in_starts():
    w = read_window([start("b", None)], SINCE, group_of)
    assert w.starts == {"b": ("designer", None)}


def test_candidates_need_five_uses_and_half_the_offers():
    usage = {("d", "a"): Usage(10, 5), ("d", "b"): Usage(11, 5), ("d", "c"): Usage(4, 4), ("d", "e"): Usage(9, 9)}
    assert [(b, s) for b, s, _ in evidence_candidates(usage, lambda b, s: True)] == [("d", "e"), ("d", "a")]
    assert evidence_candidates(usage, lambda b, s: s != "e")[0][1] == "a"


def test_reason_text():
    assert evidence_reason("Designer", Usage(12, 9)) == "Routed into 12 of Designer's tasks in the last 30 days; used in 9."
