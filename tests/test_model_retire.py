"""The retirer: saved model choices leave a model a release lists as retired, at harness start."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.generation import images
from src.harness.config import HarnessConfig
from src.harness.main import build_harness
from src.harness.model_roles import ModelRoles
from src.providers.models import ModelInfo
from src.providers.store import ProviderStore
from src.vault_settings import settings_dir

OLD = "meta/muse-spark-1.3-contributor"
NEW = "deepseek/deepseek-v4.1-flash-1214"
SUMMARY = "scaledown/summarize"
BOTS = {"music-librarian": "Music librarian", "designer": "Designer", "darkroom-bot": "Darkroom bot",
        "event-scout": "Event scout", "research-partner": "Research partner"}
SHIPPED = {"openrouter": {OLD: {"successor": NEW, "kinds": ["text"], "retired": "2026-12-19"}}}


def _start(vault: Path, tmp_path: Path, monkeypatch, *, key: bool = True, shipped: dict | None = None,
           roles: dict | None = None, tools: dict | None = None, bot_models: dict | None = None,
           enabled: list[ModelInfo] | None = None, first: bool = True):
    """Write the settings files a release finds, then build the harness the way a start does."""
    if first:
        listed = tmp_path / "retired-models.json"
        listed.write_text(json.dumps(SHIPPED if shipped is None else shipped), encoding="utf-8")
        monkeypatch.setenv("ZEN_RETIRED_MODELS", str(listed))
        if key:
            monkeypatch.setenv("ZEN_TEST_OR_KEY", "sk-or-v1-retire0123456789abcdef")
        else:
            monkeypatch.delenv("ZEN_TEST_OR_KEY", raising=False)
            monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
            monkeypatch.setenv("ZEN_PROVIDER_OPENROUTER_API_KEY", "")
            monkeypatch.delenv("ZEN_PROVIDER_OPENROUTER_API_KEY")
        prompts = tmp_path / "bot-prompts"
        prompts.mkdir(exist_ok=True)
        for bot_id, name in BOTS.items():
            (prompts / f"{bot_id}.md").write_text(f"---\nname: {name}\nrole: Helps\n---\nGo.\n", encoding="utf-8")
        store = ProviderStore(vault).load()
        store.seed("env:ZEN_TEST_OR_KEY" if key else None, enabled if enabled is not None else [
            ModelInfo(OLD, OLD, ["text"]), ModelInfo(SUMMARY, SUMMARY, ["text"])])
        d = settings_dir(vault)
        d.mkdir(parents=True, exist_ok=True)
        if roles is not None:
            (d / "harness.json").write_text(json.dumps(roles), encoding="utf-8")
        if tools is not None:
            (d / "tools.json").write_text(json.dumps(tools), encoding="utf-8")
        if bot_models is not None:
            (d / "bot-models.json").write_text(json.dumps(bot_models), encoding="utf-8")
    cfg = HarnessConfig(vault_root=vault, shell_cwd=tmp_path / "ws", key_ref="env:ZEN_TEST_OR_KEY",
                        skills_dir=tmp_path / "none", bot_prompts_dir=tmp_path / "bot-prompts")
    return build_harness(cfg)


def _all_bots_on(model: str, provider: str = "openrouter") -> dict:
    return {b: {"provider": provider, "model": model} for b in BOTS}


def _roles(chat: str, summary: str = SUMMARY, **more) -> dict:
    return {"chat": {"provider": "openrouter", "model": chat}, "summary": {"provider": "openrouter", "model": summary},
            "decision": None, "dream": None, "scorer": "", **more}


def _read(vault: Path, name: str) -> dict:
    return json.loads((settings_dir(vault) / name).read_text(encoding="utf-8"))


def _enabled(vault: Path, provider: str = "openrouter") -> dict[str, list[str]]:
    e = ProviderStore(vault).load().entries[provider]
    return {m.id: m.kinds for m in e.models}


def _events(h, event: str) -> list:
    return [e for e in h.ledger.iter() if e.kind == "settings" and e.data.get("event") == event]


def test_shipped_pass_moves_every_saved_choice(vault: Path, tmp_path: Path, monkeypatch):
    h = _start(vault, tmp_path, monkeypatch, roles=_roles(OLD), bot_models=_all_bots_on(OLD))
    assert _read(vault, "bot-models.json") == _all_bots_on(NEW)
    assert _read(vault, "harness.json")["chat"] == {"provider": "openrouter", "model": NEW}
    enabled = _enabled(vault)
    assert enabled[NEW] == ["text"] and OLD not in enabled
    for b in BOTS:
        assert h.bots[b].model["model"] == NEW
    assert h.bound and h.config.model == NEW
    [entry] = _events(h, "model_retired")
    assert entry.data["provider"] == "openrouter" and entry.data["model"] == OLD and entry.data["successor"] == NEW
    assert entry.data["reason"] == "shipped" and entry.data["n"] == 6
    assert set(entry.data["moved"]) == {"Chat model"} | {f"bot {n}" for n in BOTS.values()}
    [record] = h.retirer.pending()
    assert record["model"] == OLD and record["successor"] == NEW and record["acknowledged"] is False
    assert {"label": "Chat model", "to": NEW, "how": "successor"} in record["moved"]
    state = _read(vault, "retired_models.json")
    assert state["shipped_done"] == [f"openrouter:{OLD}"]
    assert h.retirer.acknowledge() == 1 and h.retirer.pending() == []
    assert _read(vault, "retired_models.json")["retired"][0]["acknowledged"] is True


def test_shipped_entry_applies_once(vault: Path, tmp_path: Path, monkeypatch):
    _start(vault, tmp_path, monkeypatch, roles=_roles(OLD), bot_models=_all_bots_on(OLD))
    models = _read(vault, "bot-models.json")
    models["designer"] = {"provider": "openrouter", "model": OLD}  # the owner picks it again
    (settings_dir(vault) / "bot-models.json").write_text(json.dumps(models), encoding="utf-8")
    store = ProviderStore(vault).load()
    store.set_models("openrouter", store.entries["openrouter"].models + [ModelInfo(OLD, OLD, ["text"])])
    h = _start(vault, tmp_path, monkeypatch, first=False)
    assert _read(vault, "bot-models.json")["designer"]["model"] == OLD
    assert OLD in _enabled(vault)
    assert h.bots["designer"].model["model"] == OLD
    assert len(_events(h, "model_retired")) == 1  # the first start's only


def test_shipped_pass_when_unbound_writes_files(vault: Path, tmp_path: Path, monkeypatch):
    h = _start(vault, tmp_path, monkeypatch, key=False, roles=_roles(OLD), bot_models=_all_bots_on(OLD))
    assert not h.bound
    assert _read(vault, "harness.json")["chat"] == {"provider": "openrouter", "model": NEW}
    assert _read(vault, "bot-models.json") == _all_bots_on(NEW)
    assert NEW in _enabled(vault) and OLD not in _enabled(vault)
    assert all(h.bots[b].model["model"] == NEW for b in BOTS)
    assert _events(h, "model_retire_failed") == []


def test_no_successor_rows(vault: Path, tmp_path: Path, monkeypatch):
    gone = "old/x"
    shipped = {"openrouter": {gone: {"retired": "2026-12-19"}}}
    h = _start(vault, tmp_path, monkeypatch, shipped=shipped,
               enabled=[ModelInfo(gone, gone, ["text", "image"])],
               roles=_roles(gone, gone, dream={"provider": "openrouter", "model": gone}),
               tools={"image": {"enabled": True, "provider": "openrouter", "model": gone}},
               bot_models={"designer": {"provider": "openrouter", "model": gone}})
    assert "designer" not in _read(vault, "bot-models.json") and h.bots["designer"].model is None
    roles = ModelRoles.load(vault)
    assert roles.chat.model == "deepseek/deepseek-v4.1-flash-1214"  # models_setup.DEFAULT_CHAT
    assert roles.summary.model == roles.chat.model and roles.dream is None
    assert _read(vault, "tools.json")["image"] == {"enabled": True, "provider": "openrouter", "model": images.DEFAULT_MODEL}
    assert h.images.config.model == images.DEFAULT_MODEL
    enabled = _enabled(vault)
    assert enabled[images.DEFAULT_MODEL] == ["image"] and gone not in enabled
    [record] = h.retirer.pending()
    assert record["successor"] is None
    assert {(m["label"], m["how"]) for m in record["moved"]} == {
        ("Chat model", "default"), ("Summary model", "chat"), ("Dreaming model", "cleared"),
        ("Image generation", "default"), ("bot Designer", "removed")}


def test_unsaved_choices_are_left_alone(vault: Path, tmp_path: Path, monkeypatch):
    h = _start(vault, tmp_path, monkeypatch, bot_models={"designer": {"provider": "openrouter", "model": OLD}})
    assert not (settings_dir(vault) / "harness.json").exists()
    assert not (settings_dir(vault) / "tools.json").exists()
    assert h.bots["designer"].model["model"] == NEW


def test_old_model_kept_while_still_named(vault: Path, tmp_path: Path, monkeypatch):
    from src.harness.api import Harness

    real = Harness.set_bot_model

    def flaky(self, bot, choice):
        if bot.id == "designer":
            raise RuntimeError("no")
        return real(self, bot, choice)

    monkeypatch.setattr(Harness, "set_bot_model", flaky)
    h = _start(vault, tmp_path, monkeypatch, roles=_roles(NEW), bot_models=_all_bots_on(OLD),
               enabled=[ModelInfo(OLD, OLD, ["text"]), ModelInfo(SUMMARY, SUMMARY, ["text"]), ModelInfo(NEW, NEW, ["text"])])
    models = _read(vault, "bot-models.json")
    assert models["designer"]["model"] == OLD
    assert all(models[b]["model"] == NEW for b in BOTS if b != "designer")
    assert OLD in _enabled(vault)
    [failed] = _events(h, "model_retire_failed")
    assert failed.data["step"] == "bots" and failed.data["error"] == "RuntimeError"
    [entry] = _events(h, "model_retired")
    assert "bot Designer" not in entry.data["moved"] and entry.data["n"] == 4


def test_other_provider_kinds_untouched(vault: Path, tmp_path: Path, monkeypatch):
    store = ProviderStore(vault).load()
    store.add("Local", "openai-compatible", "http://127.0.0.1:1234/v1")
    store.update("local", no_key=True)
    store.set_models("local", [ModelInfo(OLD, OLD, ["text"])])
    h = _start(vault, tmp_path, monkeypatch, bot_models={"designer": {"provider": "local", "model": OLD}},
               enabled=[ModelInfo(SUMMARY, SUMMARY, ["text"])])
    assert _read(vault, "bot-models.json") == {"designer": {"provider": "local", "model": OLD}}
    assert OLD in _enabled(vault, "local")
    assert h.bots["designer"].model == {"provider": "local", "model": OLD}
    assert _events(h, "model_retired") == []


def test_damaged_state_file_is_kept_aside(vault: Path, tmp_path: Path, monkeypatch):
    d = settings_dir(vault)
    d.mkdir(parents=True, exist_ok=True)
    (d / "retired_models.json").write_text("{", encoding="utf-8")
    h = _start(vault, tmp_path, monkeypatch, bot_models={"designer": {"provider": "openrouter", "model": OLD}})
    assert (d / "retired_models.json.bad").read_text(encoding="utf-8") == "{"
    assert h.bots["designer"].model["model"] == NEW
    assert _read(vault, "retired_models.json")["shipped_done"] == [f"openrouter:{OLD}"]


def test_a_missing_list_changes_nothing(vault: Path, tmp_path: Path, monkeypatch):
    h = _start(vault, tmp_path, monkeypatch, bot_models={"designer": {"provider": "openrouter", "model": OLD}})
    assert h.bots["designer"].model["model"] == NEW  # the list was there for this start
    monkeypatch.setenv("ZEN_RETIRED_MODELS", str(tmp_path / "nowhere.json"))
    h = _start(vault, tmp_path, monkeypatch, first=False)
    assert h.retirer is not None and h.retirer.apply_shipped() == []


@pytest.mark.parametrize("missing", [True, False])
def test_the_shipped_file_says_when_it_cannot_be_read(vault: Path, tmp_path: Path, monkeypatch, capsys, missing):
    _start(vault, tmp_path, monkeypatch)
    path = tmp_path / "broken.json"
    if not missing:
        path.write_text("{", encoding="utf-8")
    monkeypatch.setenv("ZEN_RETIRED_MODELS", str(path))
    capsys.readouterr()
    _start(vault, tmp_path, monkeypatch, first=False)
    assert "models: the list of retired models could not be read" in capsys.readouterr().err
