"""Settings, state, and approval-gated suggestion store for PromptTuner.

All files live outside `<vault>/` so no bot can read, forge, or clear suggestions:
- `vault-settings/prompttuner.json`: `PromptTunerSettings` (`enabled: bool`)
- `<vault>-ledger/prompttuner.json`: `PromptTunerState` (read marks, daily counts, known fingerprints)
- `<vault>-prompttuner/<id>.json`: `PromptSuggestionStore` (pending approval-gated prompt tweaks)
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from collections.abc import Collection
from typing import Any
from uuid import uuid4

from src.vault_settings import prompt_tuner_dir, settings_dir

SETTINGS_FILE = "prompttuner.json"
PENDING_MAX = 20
SERVER_PENDING_MAX = 5
TITLE_MAX = 100
REASON_MAX = 300
ADDITION_MAX = 1000
ID_RE = re.compile(r"^[a-f0-9]{16}$")


def _replace_file(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def _whole(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _clean_single_line(text: Any, limit: int) -> str | None:
    if not isinstance(text, str):
        return None
    s = " ".join(text.split()).strip()
    if not s or len(s) > limit:
        return None
    if any(unicodedata.category(ch).startswith("C") for ch in s):
        return None
    return s


def _clean_multiline(text: Any, limit: int) -> str | None:
    if not isinstance(text, str):
        return None
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    s = "\n".join(lines).strip()
    if not s or len(s) > limit:
        return None
    for ch in s:
        if ch in ("\n", "\t"):
            continue
        if unicodedata.category(ch).startswith("C"):
            return None
    return s


def fingerprint(bot_id: str, addition: str) -> str:
    """Stable hash of `(bot_id, normalized addition)` so rejected/approved tweaks are never re-suggested."""
    norm = " ".join(addition.casefold().split())
    return hashlib.sha256(f"{bot_id}\0{norm}".encode("utf-8")).hexdigest()[:24]


def server_fingerprint(bot_id: str, server: str) -> str:
    """Stable hash of `(bot_id, server)`: a server card is the same card whatever instruction it carries.
    The name is hashed as is, since the config and catalog keep `Docs` and `docs` apart."""
    return hashlib.sha256(f"{bot_id}\0server\0{server}".encode("utf-8")).hexdigest()[:24]


def append_addition(current_instructions: str, addition: str) -> str:
    """Deterministically append an approved addition without deleting existing instructions or duplicating it."""
    base = (current_instructions or "").rstrip()
    add = addition.strip()
    if not add:
        return base
    if not base:
        return add
    if add in base:
        return base
    return f"{base}\n\n{add}"


@dataclass
class PromptTunerSettings:
    enabled: bool = False

    @staticmethod
    def _path(vault_root: Path) -> Path:
        return settings_dir(vault_root) / SETTINGS_FILE

    @classmethod
    def load(cls, vault_root: Path) -> PromptTunerSettings:
        try:
            d = json.loads(cls._path(vault_root).read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("enabled"), bool):
                return cls(enabled=d["enabled"])
        except (OSError, ValueError, TypeError):
            pass
        return cls()

    def save(self, vault_root: Path) -> None:
        _replace_file(self._path(vault_root), asdict(self))


class PromptTunerState:
    """Per-conversation marks, daily caps, pause date, and known fingerprints in `<vault>-ledger/prompttuner.json`."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self._marks: dict[str, int] = {}
        self._attempts: dict[str, int] = {}  # conversation -> failed tries at its next batch, in a row
        self._batches_by_day: dict[str, int] = {}
        self._suggestions_by_day: dict[str, int] = {}
        self._server_suggestions_by_day: dict[str, int] = {}
        self.pause_until: str = ""
        self.last_pass_at: str = ""
        self.error: str = ""
        self.known: dict[str, str] = {}  # fingerprint -> "suggested" | "approved" | "rejected"
        self._load()

    def _load(self) -> None:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return
        try:
            d = json.loads(text)
            if not isinstance(d, dict):
                raise TypeError("not an object")
            marks = {str(k): int(v) for k, v in d.get("marks", {}).items() if _whole(v)}
            attempts = {str(k): int(v) for k, v in d.get("attempts", {}).items() if _whole(v)}
            batches = {str(k): int(v) for k, v in d.get("batches_by_day", {}).items() if _whole(v)}
            suggs = {str(k): int(v) for k, v in d.get("suggestions_by_day", {}).items() if _whole(v)}
            server_suggs = {str(k): int(v) for k, v in d.get("server_suggestions_by_day", {}).items() if _whole(v)}
            known = {str(k): str(v) for k, v in d.get("known", {}).items() if v in ("suggested", "approved", "rejected")}
            pause_until = str(d.get("pause_until") or "")
            last_pass_at = str(d.get("last_pass_at") or "")
            error = str(d.get("error") or "")
        except (ValueError, TypeError, AttributeError):
            try:
                self.path.replace(self.path.with_name(self.path.name + ".bad"))
            except OSError:
                pass
            return
        self._marks = marks
        self._attempts = attempts
        self._batches_by_day = batches
        self._suggestions_by_day = suggs
        self._server_suggestions_by_day = server_suggs
        self.known = known
        self.pause_until = pause_until
        self.last_pass_at = last_pass_at
        self.error = error

    def _save(self) -> None:
        _replace_file(
            self.path,
            {
                "marks": self._marks,
                "attempts": self._attempts,
                "batches_by_day": self._batches_by_day,
                "suggestions_by_day": self._suggestions_by_day,
                "server_suggestions_by_day": self._server_suggestions_by_day,
                "pause_until": self.pause_until,
                "last_pass_at": self.last_pass_at,
                "error": self.error,
                "known": self.known,
            },
        )

    def mark(self, conv_id: str) -> int:
        with self._lock:
            return self._marks.get(conv_id, 0)

    def set_mark(self, conv_id: str, n: int) -> None:
        with self._lock:
            self._marks[conv_id] = n
            self._attempts.pop(conv_id, None)  # the batch behind the mark is done with: the next one starts clean
            self._save()

    def fail(self, conv_id: str) -> int:
        """Count a failed try at this conversation's next batch; returns how many it has had in a row."""
        with self._lock:
            n = self._attempts.get(conv_id, 0) + 1
            self._attempts[conv_id] = n
            self._save()
            return n

    def batches_today(self, day: str) -> int:
        with self._lock:
            return self._batches_by_day.get(day, 0)

    def inc_batches(self, day: str) -> None:
        with self._lock:
            self._batches_by_day = {day: self._batches_by_day.get(day, 0) + 1}
            self._save()

    def suggestions_today(self, day: str) -> int:
        with self._lock:
            return self._suggestions_by_day.get(day, 0)

    def inc_suggestions(self, day: str) -> None:
        with self._lock:
            self._suggestions_by_day = {day: self._suggestions_by_day.get(day, 0) + 1}
            self._save()

    def server_suggestions_today(self, day: str) -> int:
        with self._lock:
            return self._server_suggestions_by_day.get(day, 0)

    def inc_server_suggestions(self, day: str) -> None:
        with self._lock:
            self._server_suggestions_by_day = {day: self._server_suggestions_by_day.get(day, 0) + 1}
            self._save()

    def is_known(self, fp: str) -> bool:
        with self._lock:
            return fp in self.known

    def mark_known(self, fp: str, status: str) -> None:
        with self._lock:
            self.known[fp] = status
            self._save()

    def paused_on(self, day: str) -> bool:
        with self._lock:
            return bool(self.pause_until and self.pause_until == day)

    def set_pass(self, *, at: str, error: str = "", pause_day: str = "") -> None:
        with self._lock:
            self.last_pass_at = at
            self.error = error
            if pause_day:
                self.pause_until = pause_day
            elif not error:
                self.pause_until = ""
            self._save()


@dataclass
class PromptSuggestion:
    id: str
    bot_id: str
    bot_name: str
    title: str
    reason: str
    addition: str
    current_instructions: str
    proposed_instructions: str
    fingerprint: str
    conversation_id: str
    created_at: str
    mcp: str = ""
    source: str = ""  # "evidence" | "judgement" for server cards

    @property
    def is_server(self) -> bool:
        return bool(self.mcp)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PromptSuggestion:
        return cls(
            id=str(d["id"]),
            bot_id=str(d["bot_id"]),
            bot_name=str(d["bot_name"]),
            title=str(d["title"]),
            reason=str(d["reason"]),
            addition=str(d["addition"]),
            current_instructions=str(d.get("current_instructions", "")),
            proposed_instructions=str(d.get("proposed_instructions", "")),
            fingerprint=str(d["fingerprint"]),
            conversation_id=str(d.get("conversation_id", "")),
            created_at=str(d.get("created_at", "")),
            mcp=str(d.get("mcp") or ""),
            source=str(d.get("source") or ""),
        )


class PromptSuggestionStore:
    """Pending approval-gated prompt tweaks stored in `<vault>-prompttuner/<id>.json`."""

    def __init__(self, vault_root: Path) -> None:
        self.dir = prompt_tuner_dir(vault_root)
        self._lock = threading.Lock()

    def _path(self, suggestion_id: str) -> Path | None:
        if not ID_RE.fullmatch(suggestion_id):
            return None
        return self.dir / f"{suggestion_id}.json"

    def list(self) -> list[PromptSuggestion]:
        with self._lock:
            if not self.dir.is_dir():
                return []
            out: list[PromptSuggestion] = []
            for p in sorted(self.dir.glob("*.json")):
                if p.is_symlink() or not ID_RE.fullmatch(p.stem):
                    continue
                try:
                    out.append(PromptSuggestion.from_dict(json.loads(p.read_text(encoding="utf-8"))))
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            out.sort(key=lambda s: s.created_at, reverse=True)
            return out

    def count(self, kind: str | None = None) -> int:
        items = self.list()
        if kind == "prompt":
            items = [s for s in items if not s.is_server]
        elif kind == "server":
            items = [s for s in items if s.is_server]
        return len(items)

    def get(self, suggestion_id: str) -> PromptSuggestion | None:
        path = self._path(suggestion_id)
        if path is None:
            return None
        with self._lock:
            if not path.is_file() or path.is_symlink():
                return None
            try:
                return PromptSuggestion.from_dict(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError, KeyError, TypeError):
                return None

    def add(
        self,
        *,
        bot_id: str,
        bot_name: str,
        title: str,
        reason: str,
        addition: str,
        current_instructions: str,
        conversation_id: str,
        mcp: str = "",
        source: str = "",
    ) -> PromptSuggestion:
        if not addition.strip() and not mcp:
            raise ValueError("a prompt suggestion needs an addition")
        sid = uuid4().hex[:16]
        fp = server_fingerprint(bot_id, mcp) if mcp else fingerprint(bot_id, addition)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        item = PromptSuggestion(
            id=sid,
            bot_id=bot_id,
            bot_name=bot_name,
            title=title,
            reason=reason,
            addition=addition,
            current_instructions=current_instructions,
            proposed_instructions=append_addition(current_instructions, addition),
            fingerprint=fp,
            conversation_id=conversation_id,
            created_at=now,
            mcp=mcp,
            source=source,
        )
        with self._lock:
            _replace_file(self.dir / f"{sid}.json", item.to_dict())
        return item

    def delete(self, suggestion_id: str) -> bool:
        path = self._path(suggestion_id)
        if path is None:
            return False
        with self._lock:
            try:
                path.unlink()
                return True
            except FileNotFoundError:
                return False


def clean_suggestions(raw: Any, *, max_items: int = 2, servers: Collection[str] = ()) -> list[dict[str, str]]:
    """Validate and sanitize the JSON answer from the PromptTuner model.

    An item naming an `mcp` is kept only when that server was offered; its addition may then be empty.
    """
    if not isinstance(raw, dict):
        raise ValueError("answer is not a JSON object")
    items = raw.get("suggestions")
    if not isinstance(items, list):
        raise ValueError("missing suggestions list")
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        if len(out) >= max_items:
            break
        if not isinstance(item, dict):
            continue
        title = _clean_single_line(item.get("title"), TITLE_MAX)
        reason = _clean_single_line(item.get("reason"), REASON_MAX)
        addition = _clean_multiline(item.get("addition"), ADDITION_MAX)
        mcp = item.get("mcp")
        if isinstance(mcp, str) and mcp.strip():
            mcp = mcp.strip()
            if not (title and reason) or mcp not in servers or f"mcp:{mcp}" in seen:
                continue
            seen.add(f"mcp:{mcp}")
            out.append({"title": title, "reason": reason, "addition": addition or "", "mcp": mcp})
            continue
        if not (title and reason and addition):
            continue
        key = " ".join(addition.casefold().split())
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": title, "reason": reason, "addition": addition})
    return out
