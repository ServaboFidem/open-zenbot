"""Deciding which saved model choices leave a model OpenRouter has discontinued.

Pure logic: no network and no saved settings are touched here, except that
`load_shipped` reads the release's table of retired models.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .interface import ProviderError
from .models import ModelInfo

MIN_LISTED = 100  # a list with fewer models decides nothing
CONFIRM_GAP_S = 600.0  # a model is gone only when two good lists this far apart both lack it
CHECK_EVERY_S = 21600.0

ROLE_ORDER = ("role:chat", "role:summary", "role:decision", "role:dream")


@dataclass(frozen=True)
class Retired:
    successor: str | None
    kinds: tuple[str, ...]
    retired: str


def load_shipped(path: Path) -> dict[str, Retired]:
    """The release's retired models for OpenRouter; a missing or bad file gives nothing."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        block = data.get("openrouter") if isinstance(data, dict) else None
    except (OSError, ValueError):
        return {}
    if not isinstance(block, dict):
        return {}
    out: dict[str, Retired] = {}
    for model, entry in block.items():
        if not isinstance(model, str) or not model or not isinstance(entry, dict):
            continue
        succ = entry.get("successor")
        kinds = entry.get("kinds")
        retired = entry.get("retired")
        kinds_t = (
            tuple(k for k in kinds if isinstance(k, str) and k) if isinstance(kinds, list) else ()
        )
        if not isinstance(succ, str) or not succ or not kinds_t:
            succ, kinds_t = None, ()
        out[model] = Retired(succ, kinds_t, retired if isinstance(retired, str) else "")
    return out


@dataclass(frozen=True)
class Slot:
    key: str  # role:chat, role:summary, role:decision, role:dream, tool:image, tool:speech or bot:<id>
    label: str  # what the owner sees: "Chat model", "Image generation", "bot <name>"
    kind: str  # text, decision, image or tts
    provider: str
    model: str
    guessed: bool = False  # the enabled entry's kinds were guessed from the id: the list may never carry it


@dataclass(frozen=True)
class Change:
    slot: Slot
    to: str | None  # the new model on the same provider; None for removed, cleared and off
    how: str  # successor, default, chat, removed, cleared or off
    reason: str


@dataclass
class RetireState:
    shipped_done: list[str] = field(default_factory=list)
    sightings: dict[str, dict[str, float]] = field(default_factory=dict)
    last_good: dict[str, int] = field(default_factory=dict)
    retired: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "shipped_done": list(self.shipped_done),
            "sightings": {p: dict(m) for p, m in self.sightings.items()},
            "last_good": dict(self.last_good),
            "retired": [dict(r) for r in self.retired],
        }

    @classmethod
    def from_dict(cls, d: object) -> RetireState:
        if not isinstance(d, dict):
            return cls()
        done = d.get("shipped_done")
        done = [x for x in done if isinstance(x, str)] if isinstance(done, list) else []
        seen: dict[str, dict[str, float]] = {}
        raw = d.get("sightings")
        if isinstance(raw, dict):
            for p, ms in raw.items():
                if isinstance(p, str) and isinstance(ms, dict):
                    seen[p] = {
                        m: float(t)
                        for m, t in ms.items()
                        if isinstance(m, str) and isinstance(t, (int, float)) and not isinstance(t, bool)
                    }
        good: dict[str, int] = {}
        raw = d.get("last_good")
        if isinstance(raw, dict):
            good = {
                p: n for p, n in raw.items()
                if isinstance(p, str) and isinstance(n, int) and not isinstance(n, bool)
            }
        ret = d.get("retired")
        ret = [r for r in ret if isinstance(r, dict)] if isinstance(ret, list) else []
        return cls(done, seen, good, ret)


def may_be_missing(err: ProviderError) -> bool:
    """Whether a failed request may mean "no such model": an HTTP 400 or 404 that speaks of a model or an endpoint.
    Only a hint to read the list soon; it never retires anything by itself."""
    if getattr(err, "status", None) not in (400, 404):
        return False
    text = str(err).lower()
    return "model" in text or "endpoint" in text


def list_ok(models: list[ModelInfo], last_count: int | None) -> bool:
    """Whether a provider's list is whole enough to decide anything from."""
    if len(models) < MIN_LISTED:
        return False
    return last_count is None or len(models) * 2 >= last_count


def present(model: str, listed: set[str]) -> bool:
    """Whether a list carries the model: its own id, or the id before any `:` (a variant of a listed base)."""
    if model in listed:
        return True
    parts = model.split(":")
    return any(":".join(parts[:i]) in listed for i in range(1, len(parts)))


def sight(
    state: RetireState, provider_id: str, models: list[ModelInfo], slots: list[Slot], now: float
) -> set[str]:
    """Note a good list; answer the models seen missing in two lists at least CONFIRM_GAP_S apart.

    Never judged gone: a slot whose enabled entry was guessed (an id the list did not carry when it was enabled, such
    as a shortcut variant), and an id `base:variant` whose `base` is listed (OpenRouter's list never carries
    `:nitro`, `:floor`, `:online`, `:exacto` or `:thinking`)."""
    state.last_good[provider_id] = len(models)
    listed = {m.id for m in models}
    kinds = {k for m in models for k in m.kinds}
    seen = state.sightings.setdefault(provider_id, {})
    gone: set[str] = set()
    for s in slots:
        if s.provider != provider_id:
            continue
        if s.guessed or present(s.model, listed):
            seen.pop(s.model, None)
            continue
        if s.kind not in kinds:
            continue
        first = seen.setdefault(s.model, now)
        if now - first >= CONFIRM_GAP_S:
            gone.add(s.model)
    return gone


def plan(
    slots: list[Slot],
    gone: dict[tuple[str, str], Retired | None],
    listed: dict[str, ModelInfo] | None,
    defaults: dict[str, str],
    reason: str,
) -> list[Change]:
    """Where each saved choice naming a gone model moves to."""

    def usable(model: str | None, s: Slot) -> bool:
        if not model or model == s.model or (s.provider, model) in gone:
            return False
        return listed is None or model in listed

    def successor(s: Slot) -> str | None:
        entry = gone.get((s.provider, s.model))
        if entry and entry.successor and s.kind in entry.kinds and usable(entry.successor, s):
            return entry.successor
        return None

    def order(s: Slot) -> int:
        if s.key in ROLE_ORDER:
            return ROLE_ORDER.index(s.key)
        return 10 if s.key.startswith("tool:") else 20

    out: list[Change] = []
    chat_model: str | None = None
    chat_provider = ""
    chat_seen = False
    for s in sorted(slots, key=order):
        if s.key == "role:chat":
            chat_seen, chat_model, chat_provider = True, s.model, s.provider
        if (s.provider, s.model) not in gone:
            continue
        if s.key == "role:chat":
            chat_model = None  # until its own move says otherwise
        succ = successor(s)
        if succ:
            change = Change(s, succ, "successor", reason)
        elif s.key.startswith("bot:"):
            change = Change(s, None, "removed", reason)
        elif s.key == "role:dream":
            change = Change(s, None, "cleared", reason)
        elif s.key == "role:summary":
            if not (chat_seen and chat_model) or chat_provider != s.provider:
                continue  # no chat model on this provider to follow: stays as it is
            change = Change(s, chat_model, "chat", reason)
        else:
            default = defaults.get(s.key)
            if usable(default, s):
                change = Change(s, default, "default", reason)
            elif s.key.startswith("tool:"):
                change = Change(s, None, "off", reason)
            else:
                continue  # a required role is never cleared; the next pass tries again
        if s.key == "role:chat":
            chat_model = change.to
        out.append(change)
    return out
