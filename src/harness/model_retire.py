"""Moving saved model choices off a model OpenRouter no longer offers.

The pure decisions are `src/providers/retire.py`; this applies them through the harness's own save code and keeps
`vault-settings/retired_models.json` (the shipped entries applied, the sightings, the moves made for the notice).
At start `build_harness` runs the release's shipped list (`apply_shipped`) once the bots are built.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.generation import images, speech
from src.generation.images import ImageConfig
from src.generation.speech import SpeechConfig
from src.memory.ledger import Kind
from src.providers.models import ModelInfo, ModelLister
from src.providers.retire import Change, Retired, RetireState, Slot, load_shipped, plan
from src.providers.store import ProviderStoreError
from src.vault_settings import settings_dir

from .model_roles import ROLE_LABELS, ROLES, Choice, ModelRoles, save_bot_models
from .models_setup import DEFAULT_CHAT, DEFAULT_DECISION

if TYPE_CHECKING:
    from .api import Harness

STATE_FILE = "retired_models.json"
MAX_RECORDS = 50  # the moves kept for the notice

DEFAULTS: dict[str, str] = {"role:chat": DEFAULT_CHAT, "role:decision": DEFAULT_DECISION,
                            "tool:image": images.DEFAULT_MODEL, "tool:speech": speech.DEFAULT_MODEL}
DEFAULT_KINDS: dict[str, str] = {DEFAULT_CHAT: "text", DEFAULT_DECISION: "decision", images.DEFAULT_MODEL: "image",
                                 speech.DEFAULT_MODEL: "tts"}


def load_state(vault_root: Path) -> RetireState:
    """The retirer's state; a damaged file is moved to `.bad` and the state starts empty."""
    path = settings_dir(vault_root) / STATE_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return RetireState()
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except ValueError:
        try:
            path.replace(path.with_name(STATE_FILE + ".bad"))
        except OSError:
            pass
        return RetireState()
    return RetireState.from_dict(data)


def save_state(vault_root: Path, state: RetireState) -> None:
    path = settings_dir(vault_root) / STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state.to_dict(), indent=2), encoding="utf-8")
    tmp.replace(path)


def _tool_groups(vault_root: Path) -> set[str]:
    """The tool groups tools.json holds: only a saved choice is ever moved."""
    try:
        data = json.loads((settings_dir(vault_root) / images.SETTINGS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {k for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else set()


def _openrouter_ids(h: Harness) -> set[str]:
    store = h.provider_store
    return {e.id for e in store.entries.values() if e.kind == "openrouter"} if store is not None else set()


def slots_of(h: Harness) -> list[Slot]:
    """Every saved choice on an OpenRouter provider: the saved roles, the saved image and Read aloud tools, the bots'
    own models."""
    ours = _openrouter_ids(h)
    vault = h.config.vault_root
    out: list[Slot] = []
    roles = ModelRoles.load(vault)
    if roles is not None:
        for r, kind in ROLES.items():
            ch = roles.get(r)
            if ch is None or ch.provider not in ours or (r == "decision" and not roles.scorer):
                continue
            out.append(Slot(f"role:{r}", ROLE_LABELS[r], kind, ch.provider, ch.model))
    groups = _tool_groups(vault)
    if images.GROUP in groups:
        img = h.images.config if h.images is not None else ImageConfig.load(vault)
        if img.provider in ours:
            out.append(Slot("tool:image", "Image generation", "image", img.provider, img.model))
    if speech.GROUP in groups:
        sp = h.speech.config if h.speech is not None else SpeechConfig.load(vault)
        if sp.provider != speech.LOCAL and sp.provider in ours:
            out.append(Slot("tool:speech", "Read aloud", "tts", sp.provider, sp.model))
    for bot_id, ch in (h.bot_models or {}).items():
        if ch.provider in ours:
            label = f"bot {h.bots[bot_id].name}" if bot_id in h.bots else f"bot {bot_id}"
            out.append(Slot(f"bot:{bot_id}", label, "text", ch.provider, ch.model))
    return out


def _shipped(path: Path) -> dict[str, Retired]:
    """The release's list; one stderr line when it cannot be read, and then nothing is retired."""
    try:
        json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(f"models: the list of retired models could not be read ({path})", file=sys.stderr)
        return {}
    return load_shipped(path)


class ModelRetirer:
    def __init__(self, h: Harness, *, lister: ModelLister | None = None, clock: Callable[[], float] = time.time) -> None:
        self.h = h
        self.lister = lister if lister is not None else h.model_lister
        self.clock = clock
        self.state = load_state(h.config.vault_root)

    # -- the release's list ---------------------------------------------------

    def apply_shipped(self) -> list[Change]:
        """Apply each shipped entry this vault has not had yet; each is applied once, even when a step failed (the
        live check retries what is still gone)."""
        todo = {m: r for m, r in _shipped(self.h.config.retired_models).items()
                if f"openrouter:{m}" not in self.state.shipped_done}
        if not todo:
            return []
        gone: dict[tuple[str, str], Retired | None] = {
            (pid, m): r for pid in sorted(_openrouter_ids(self.h)) for m, r in todo.items()}
        changes = plan(slots_of(self.h), gone, None, DEFAULTS, "shipped")
        self.apply(changes, gone, None)
        self.state.shipped_done += [f"openrouter:{m}" for m in todo]
        save_state(self.h.config.vault_root, self.state)
        return changes

    # -- applying -------------------------------------------------------------

    def _failed(self, step: str, e: BaseException) -> None:
        self.h.ledger.append(Kind.settings, "", "", event="model_retire_failed", step=step, error=type(e).__name__)

    def _kinds_for(self, to: str, gone: dict[tuple[str, str], Retired | None], slot_kind: str) -> list[str]:
        for r in gone.values():
            if r is not None and r.successor == to and r.kinds:
                return list(r.kinds)
        return [DEFAULT_KINDS.get(to, slot_kind)]

    def apply(self, changes: list[Change], gone: dict[tuple[str, str], Retired | None],
              listed: dict[str, ModelInfo] | None) -> None:
        """Make the plan's changes, in the order that keeps every check satisfied; each step on its own, a failed one
        recorded in the ledger while the rest still run."""
        h = self.h
        vault = h.config.vault_root
        store = h.provider_store
        done: list[Change] = []

        try:  # 1: enable every target, so no later check refuses it as not enabled
            adds: dict[str, dict[str, ModelInfo]] = {}
            for c in changes:
                if c.to is None or c.slot.provider not in store.entries:
                    continue
                if store.entries[c.slot.provider].model(c.to) is not None:
                    continue
                info = listed.get(c.to) if listed else None
                if info is None:
                    info = ModelInfo(c.to, name=c.to, kinds=self._kinds_for(c.to, gone, c.slot.kind))
                adds.setdefault(c.slot.provider, {}).setdefault(c.to, info)
            for pid, new in adds.items():
                store.set_models(pid, store.entries[pid].models + list(new.values()))
        except Exception as e:
            self._failed("enable", e)

        roles_moved = [c for c in changes if c.slot.key.startswith("role:")]
        if roles_moved:
            try:  # 2: the roles, through the same code a Settings save runs; unbound, only the file
                roles = ModelRoles.load(vault)
                if roles is not None:
                    for c in roles_moved:
                        setattr(roles, c.slot.key.removeprefix("role:"), Choice(c.slot.provider, c.to) if c.to else None)
                    if h.bound:
                        h.set_roles(roles)
                    else:
                        roles.save(vault)
                    done += roles_moved
            except Exception as e:
                self._failed("roles", e)

        dirty = False
        for c in changes:  # 3: the bots' own models, one at a time
            if not c.slot.key.startswith("bot:"):
                continue
            bot_id = c.slot.key.removeprefix("bot:")
            choice = Choice(c.slot.provider, c.to) if c.to else None
            try:
                bot = h.bots.get(bot_id)
                try:
                    if bot is None:
                        raise LookupError(bot_id)
                    h.set_bot_model(bot, choice)
                except (LookupError, ProviderStoreError):
                    if bot is not None and h.bound:
                        raise
                    if choice is None:
                        h.bot_models.pop(bot_id, None)
                    else:
                        h.bot_models[bot_id] = choice
                    if bot is not None:
                        bot.model = choice.to_dict() if choice else None
                    dirty = True
                done.append(c)
            except Exception as e:
                self._failed("bots", e)
        if dirty:
            try:
                save_bot_models(vault, h.bot_models)
            except Exception as e:
                self._failed("bots", e)

        for c in changes:  # 4: image generation and Read aloud, as their Settings routes save them
            if not c.slot.key.startswith("tool:"):
                continue
            try:
                if c.slot.key == "tool:image":
                    cur = h.images.config if h.images is not None else ImageConfig.load(vault)
                    img = ImageConfig(provider=cur.provider, model=c.to or cur.model,
                                      enabled=False if c.how == "off" else cur.enabled)
                    img.save(vault)
                    if h.images is not None:
                        h.images.reconfigure(img)
                        h.images.register(h.tools, h.catalog)
                else:
                    cur_s = h.speech.config if h.speech is not None else SpeechConfig.load(vault)
                    sp = SpeechConfig(provider=cur_s.provider, model=c.to or cur_s.model, voice=cur_s.voice,
                                      enabled=False if c.how == "off" else cur_s.enabled)
                    sp.save(vault)
                    if h.speech is not None:
                        h.speech.reconfigure(sp)
                done.append(c)
            except Exception as e:
                self._failed("tools", e)

        try:  # 5: a gone model leaves the enabled list once nothing saved names it
            named = {(s.provider, s.model) for s in slots_of(h)}
            for pid, model in sorted(set(gone)):
                e = store.entries.get(pid)
                if e is None or e.kind != "openrouter" or e.model(model) is None or (pid, model) in named:
                    continue
                store.set_models(pid, [m for m in e.models if m.id != model])
        except Exception as e:
            self._failed("remove", e)

        self._record(done, gone)

    def _record(self, done: list[Change], gone: dict[tuple[str, str], Retired | None]) -> None:
        """One record for the notice and one ledger entry per retired model that moved anything."""
        by_model: dict[tuple[str, str], list[Change]] = {}
        for c in done:
            by_model.setdefault((c.slot.provider, c.slot.model), []).append(c)
        at = datetime.fromtimestamp(self.clock(), UTC).isoformat(timespec="seconds")
        for (pid, model), moved in by_model.items():
            entry = gone.get((pid, model))
            successor = entry.successor if entry is not None else None
            reason = moved[0].reason
            self.state.retired.append({
                "at": at, "provider": pid, "model": model, "successor": successor, "reason": reason,
                "moved": [{"label": c.slot.label, "to": c.to, "how": c.how} for c in moved], "acknowledged": False})
            labels = [c.slot.label for c in moved]
            self.h.ledger.append(Kind.settings, "", "", event="model_retired", provider=pid, model=model,
                                 successor=successor, reason=reason, moved=labels, n=len(labels))
        self.state.retired = self.state.retired[-MAX_RECORDS:]

    # -- the notice -----------------------------------------------------------

    def pending(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.state.retired if not r.get("acknowledged")]

    def acknowledge(self) -> int:
        n = 0
        for r in self.state.retired:
            if not r.get("acknowledged"):
                r["acknowledged"] = True
                n += 1
        if n:
            save_state(self.h.config.vault_root, self.state)
        return n
