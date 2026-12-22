"""Why a task stopped, in plain words, from the session's own record.

Pure: no I/O and no model call. `record_call` keeps what a tool call asked
for, outside what compaction rewrites; `diagnose` counts those records and
reads the supervisor's last reading.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from src.memory.exclusion import exclusion

if TYPE_CHECKING:
    from .loop import Session

Cause = Literal["step_limit", "halt", "halt_wrap_up"]

# A tool's full name, else its server's "<server>." prefix, to what it did.
VERBS: dict[str, str] = {
    "exa.": "searched the web",
    "hound.": "read web pages",
    "browser.": "used the browser",
    "files.": "worked with files",
    "shell": "ran commands",
    "museum.": "searched museum collections",
    "pexels.": "searched stock photos",
    "toolsmonk.": "used utilities",
    "magick.": "edited images",
    "paddleocr.": "read text from images",
    "delegate": "handed work to a coding agent",
    "attach_file": "attached files",
}

QUOTE_MAX = 60
WORDS_MAX = 500  # a file's whole content is an argument too
SIMILAR = (4, 5)  # near-identical at this Jaccard similarity of the words, or more
REPEATED_FROM = 3


@dataclass(frozen=True)
class CallRecord:
    tool: str
    words: tuple[str, ...]
    quote: str


@dataclass(frozen=True)
class Diagnosis:
    text: str
    counts: dict[str, int]


def record_call(tool: str, arguments: dict[str, Any]) -> CallRecord:
    values = [(exclusion.redact(str(v))[0], isinstance(v, str)) for v in _values(arguments)]
    words = [w for text, _ in values for w in re.sub(r"[\W_]+", " ", text.lower()).split()]
    longest = max((text for text, is_str in values if is_str), key=len, default="")
    quote = " ".join(longest.split())
    if len(quote) > QUOTE_MAX:
        quote = quote[: QUOTE_MAX - 1] + "…"
    return CallRecord(tool, tuple(words[:WORDS_MAX]), quote)


def _values(obj: Any) -> Iterator[str | int | float]:
    if isinstance(obj, dict):
        obj = list(obj.values())
    if isinstance(obj, (list, tuple)):
        for item in obj:
            yield from _values(item)
    elif isinstance(obj, (str, int, float)) and not isinstance(obj, bool):
        yield obj


def diagnose(session: Session, *, cause: Cause, limit: int, bot_name: str) -> Diagnosis:
    groups = _groups(session.calls)
    largest = max(groups, key=len, default=[])
    reading = session.supervision
    sentences = [_opening(cause, reading, limit, bot_name)]
    if session.calls:
        sentences += _evidence(session.calls, largest)
    if cause == "step_limit" and reading:
        sentences.append(_reading(reading, limit))
    if session.nudges:
        sentences.append(f"It was told {_times(session.nudges)} to try something different.")
    counts = {
        "steps": session.steps,
        "calls": len(session.calls),
        "distinct": len(groups),
        "repeated": len(largest),
        "nudges": session.nudges,
    }
    return Diagnosis(" ".join(sentences), counts)


def _groups(calls: list[CallRecord]) -> list[list[CallRecord]]:
    """Each call joins the first group whose first member it is near-identical to."""
    groups: list[list[CallRecord]] = []
    for call in calls:
        for group in groups:
            if _near(group[0], call):
                group.append(call)
                break
        else:
            groups.append([call])
    return groups


def _near(a: CallRecord, b: CallRecord) -> bool:
    if a.tool != b.tool:
        return False
    x, y = set(a.words), set(b.words)
    share, of = SIMILAR
    return x == y or len(x & y) * of >= len(x | y) * share


def _verb(tool: str) -> str:
    server, dot, _ = tool.partition(".")
    return VERBS.get(tool) or VERBS.get(server + dot) or f"used {tool}"


def _times(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def _opening(cause: Cause, reading: dict[str, float] | None, limit: int, bot_name: str) -> str:
    if cause == "step_limit":
        return f"{bot_name} used all {limit} of its steps without finishing."
    stuck = reading is not None and reading["stuck"] > reading["looping"]
    paused = f"{bot_name} was paused because it seemed to be {'stuck' if stuck else 'going in circles'}"
    return f"{paused}, and you asked for its best answer." if cause == "halt_wrap_up" else f"{paused}."


def _evidence(calls: list[CallRecord], largest: list[CallRecord]) -> list[str]:
    verb, count = Counter(_verb(c.tool) for c in calls).most_common(1)[0]
    sentences = [f"It {verb} {_times(count)}."]
    if len(largest) >= REPEATED_FROM:
        first = largest[0]
        quoted = f": '{first.quote}'." if first.quote else "."
        if _verb(first.tool) == verb:
            sentences.append(f"{len(largest)} of those were nearly the same{quoted}")
        else:
            sentences.append(f"It {_verb(first.tool)} {len(largest)} times with nearly the same request{quoted}")
    return sentences


def _reading(reading: dict[str, float], limit: int) -> str:
    looping, stuck, progressing = reading["looping"], reading["stuck"], reading["progressing"]
    if looping >= stuck and looping >= progressing:
        return "It seemed to be going in circles."
    if stuck >= progressing:
        return "It seemed to be stuck."
    return f"It was still making progress; the task may simply be bigger than {limit} steps."
