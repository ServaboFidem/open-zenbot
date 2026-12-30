"""The retirer: saved model choices leave a model a release lists as retired, at harness start."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from src.generation import images
from src.harness.config import HarnessConfig
from src.harness.main import build_harness
from src.harness.model_retire import ModelRetirer
from src.harness.model_roles import ModelRoles
from src.providers.interface import ProviderError
from src.providers.models import ModelInfo, ModelLister
from src.providers.store import ProviderStore
from src.vault_settings import settings_dir

pytestmark = pytest.mark.usefixtures("offline_provider_http")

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


# -- noticing by itself: the live list ------------------------------------------------------------------------------

GONE = "vanished/model-1"


def _listing(n: int = 150, extra: tuple[str, ...] = ()) -> dict:
    ids = [f"vendor/m{i}" for i in range(n)] + list(extra)
    return {"data": [{"id": m, "name": m, "architecture": {"output_modalities": ["text"]}} for m in ids]}


class _Answers:
    """An OpenRouter model list that answers from a script: a dict is a 200 body, an int an error status."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/models")
        self.calls += 1
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return httpx.Response(a, json={"error": "no"}) if isinstance(a, int) else httpx.Response(200, json=a)


def _retirer(h, answers: _Answers, now: list[float]) -> ModelRetirer:
    return ModelRetirer(h, lister=ModelLister(transport=httpx.MockTransport(answers)), clock=lambda: now[0])


def _live(vault: Path, tmp_path: Path, monkeypatch, **kw):
    """A start whose shipped list names nothing saved, with the designer on a model OpenRouter is about to drop."""
    return _start(vault, tmp_path, monkeypatch, shipped={"openrouter": {}},
                  bot_models={"designer": {"provider": "openrouter", "model": GONE}},
                  enabled=[ModelInfo(GONE, GONE, ["text"]), ModelInfo(SUMMARY, SUMMARY, ["text"])], **kw)


def _sightings(vault: Path) -> dict:
    return _read(vault, "retired_models.json").get("sightings", {}).get("openrouter", {})


async def test_two_lists_without_the_model_move_it(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing()), now)
    assert await r.check() == []
    assert h.bots["designer"].model["model"] == GONE and GONE in _sightings(vault)
    now[0] = 600.0
    [change] = await r.check()
    assert change.slot.key == "bot:designer" and change.how == "removed" and change.reason == "list"
    assert "designer" not in _read(vault, "bot-models.json") and h.bots["designer"].model is None
    assert GONE not in _enabled(vault)
    [entry] = _events(h, "model_retired")
    assert entry.data["reason"] == "list" and entry.data["model"] == GONE and entry.data["successor"] is None
    [record] = r.pending()
    assert record["reason"] == "list" and record["moved"] == [{"label": "bot Designer", "to": None, "how": "removed"}]
    assert _sightings(vault) == {}  # nothing names it now: a later pick of it starts afresh


async def test_a_list_move_uses_the_shipped_successor(vault: Path, tmp_path: Path, monkeypatch):
    shipped = {"openrouter": {GONE: {"successor": NEW, "kinds": ["text"], "retired": "2026-12-19"}}}
    h = _start(vault, tmp_path, monkeypatch, shipped={"openrouter": {}},
               bot_models={"designer": {"provider": "openrouter", "model": GONE}},
               enabled=[ModelInfo(GONE, GONE, ["text"]), ModelInfo(SUMMARY, SUMMARY, ["text"])])
    # the next release lists it while this run goes on: the live check reads the successor from it
    (tmp_path / "retired-models.json").write_text(json.dumps(shipped), encoding="utf-8")
    now = [0.0]
    r = _retirer(h, _Answers(_listing(extra=(NEW,))), now)
    await r.check()
    now[0] = 600.0
    [change] = await r.check()
    assert change.to == NEW and change.how == "successor"
    assert _read(vault, "bot-models.json")["designer"]["model"] == NEW


async def test_a_guessed_choice_is_never_retired(vault: Path, tmp_path: Path, monkeypatch):
    nitro = "vanished/model-1:nitro"  # saved as typed: the list never carries a shortcut variant
    h = _start(vault, tmp_path, monkeypatch, shipped={"openrouter": {}},
               bot_models={"designer": {"provider": "openrouter", "model": nitro}},
               enabled=[ModelInfo(nitro, nitro, ["text"], guessed=True), ModelInfo(SUMMARY, SUMMARY, ["text"])])
    now = [0.0]
    r = _retirer(h, _Answers(_listing()), now)
    for t in (0.0, 600.0, 1200.0):
        now[0] = t
        assert await r.check() == []
    assert h.bots["designer"].model["model"] == nitro and _sightings(vault) == {}
    assert nitro in _enabled(vault)

async def test_failed_list_keeps_sighting_and_moves_nothing(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    answers = _Answers(_listing(), 429, 500, _listing())
    r = _retirer(h, answers, now)
    await r.check()
    for t in (600.0, 650.0):
        now[0] = t
        assert await r.check() == []
        assert h.bots["designer"].model["model"] == GONE
        assert _sightings(vault) == {GONE: 0.0}
    now[0] = 700.0
    [change] = await r.check()
    assert change.how == "removed" and answers.calls == 4
    assert _events(h, "model_retire_failed") == []


async def test_sighting_survives_restart(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    await _retirer(h, _Answers(_listing()), now).check()
    h = _start(vault, tmp_path, monkeypatch, first=False)
    now[0] = 600.0
    [change] = await _retirer(h, _Answers(_listing()), now).check()
    assert change.how == "removed" and h.bots["designer"].model is None


async def test_a_list_that_holds_the_model_clears_the_sighting(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing(), _listing(extra=(GONE,)), _listing()), now)
    await r.check()
    now[0] = 600.0
    assert await r.check() == [] and _sightings(vault) == {}
    now[0] = 1200.0
    assert await r.check() == []  # a fresh first sighting
    assert h.bots["designer"].model["model"] == GONE and _sightings(vault) == {GONE: 1200.0}


@pytest.mark.parametrize("answer", [_listing(30), {"data": 3}])
async def test_short_or_malformed_list_moves_nothing(vault: Path, tmp_path: Path, monkeypatch, answer):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(answer), now)
    for t in (0.0, 600.0, 1200.0):
        now[0] = t
        assert await r.check() == []
    assert r.state.sightings.get("openrouter", {}) == {} and "openrouter" not in r.state.last_good
    assert h.bots["designer"].model["model"] == GONE


async def test_a_list_far_shorter_than_the_last_moves_nothing(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing(400), _listing(150)), now)
    await r.check()
    now[0] = 600.0
    assert await r.check() == [] and h.bots["designer"].model["model"] == GONE


async def test_hint_alone_moves_nothing(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing(extra=(GONE,))), now)
    r.hint("openrouter", GONE)
    assert r.woken()
    assert await r.check() == []
    assert h.bots["designer"].model["model"] == GONE and r.state.sightings.get("openrouter", {}) == {}


async def test_hints_are_spaced(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [1000.0]
    r = _retirer(h, _Answers(_listing()), now)
    r.hint("openrouter", GONE)
    assert r.woken()
    r._wake.clear()
    now[0] = 1300.0
    r.hint("openrouter", GONE)
    assert not r.woken()  # within CONFIRM_GAP_S of the last
    now[0] = 1600.0
    r.hint("openrouter", GONE)
    assert r.woken()
    r._wake.clear()
    r.hint("local", GONE)  # not an OpenRouter provider: no list to read
    assert not r.woken()


async def _until(cond, n: int = 500) -> None:
    for _ in range(n):
        if cond():
            return
        await asyncio.sleep(0)
    raise AssertionError("never happened")


@pytest.mark.real_model_retire
async def test_run_checks_at_start_on_a_hint_and_stops(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    answers = _Answers(_listing(extra=(GONE,)))
    r = _retirer(h, answers, now)
    stop = asyncio.Event()
    task = asyncio.create_task(r.run(stop))
    await _until(lambda: answers.calls == 1)
    r.hint("openrouter", GONE)
    await _until(lambda: answers.calls == 2)
    stop.set()
    await asyncio.wait_for(task, 5)
    assert answers.calls == 2


@pytest.mark.real_model_retire
async def test_run_outlives_a_failed_check(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing()), now)
    calls = []

    async def broken() -> list:
        calls.append(1)
        raise RuntimeError("boom")

    monkeypatch.setattr(r, "check", broken)
    stop = asyncio.Event()
    task = asyncio.create_task(r.run(stop))
    await _until(lambda: calls)
    r.hint("openrouter", GONE)
    await _until(lambda: len(calls) == 2)
    stop.set()
    await asyncio.wait_for(task, 5)


def _never_answering() -> tuple[ModelLister, list]:
    """A lister whose request never answers: the check stays in flight until it is cancelled."""
    calls: list = []

    async def hang(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    return ModelLister(transport=httpx.MockTransport(hang)), calls


@pytest.mark.real_model_retire
async def test_a_check_in_flight_ends_when_its_task_is_cancelled(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    lister, calls = _never_answering()
    r = ModelRetirer(h, lister=lister, clock=lambda: 0.0)
    task = asyncio.create_task(r.run(asyncio.Event()))
    await _until(lambda: calls)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 5)
    assert h.bots["designer"].model["model"] == GONE


@pytest.mark.real_model_retire
async def test_shutdown_does_not_wait_for_a_check_in_flight(vault: Path, tmp_path: Path, monkeypatch):
    from src.harness.api import create_app

    h = _live(vault, tmp_path, monkeypatch)
    (tmp_path / "mcp.json").write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")
    h.config.mcp_config = tmp_path / "mcp.json"
    lister, calls = _never_answering()
    h.retirer = ModelRetirer(h, lister=lister, clock=lambda: 0.0)
    app = create_app(h)

    async def start_and_stop() -> None:
        async with app.router.lifespan_context(app):
            await _until(lambda: calls)

    await asyncio.wait_for(start_and_stop(), 20)

@pytest.mark.real_model_retire
async def test_sightings_on_a_provider_no_choice_names_are_dropped(vault: Path, tmp_path: Path, monkeypatch):
    from src.providers.retire import CHECK_EVERY_S

    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing(extra=(GONE,))), now)
    r.state.sightings["openrouter-old"] = {"vendor/left": 0.0}  # a provider no saved choice names any more
    stop = asyncio.Event()
    waits: list = []
    real_wait = asyncio.wait

    async def wait(fs, *, timeout=None, return_when=asyncio.ALL_COMPLETED):
        if timeout is not None:
            waits.append(timeout)
            stop.set()
        return await real_wait(fs, timeout=timeout, return_when=return_when)

    monkeypatch.setattr(asyncio, "wait", wait)
    await asyncio.wait_for(r.run(stop), 10)
    assert "openrouter-old" not in r.state.sightings
    assert "openrouter-old" not in _read(vault, "retired_models.json")["sightings"]
    assert waits == [CHECK_EVERY_S]

async def test_a_failed_plan_is_ledgered(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing()), now)
    import src.harness.model_retire as mr

    monkeypatch.setattr(mr, "sight", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    assert await r.check() == []
    [failed] = _events(h, "model_retire_failed")
    assert failed.data["step"] == "plan" and failed.data["error"] == "ValueError"


async def test_a_failed_state_save_is_ledgered(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch)
    now = [0.0]
    r = _retirer(h, _Answers(_listing()), now)
    import src.harness.model_retire as mr

    def refuse(*a, **k):
        raise OSError("disk")

    monkeypatch.setattr(mr, "save_state", refuse)
    assert await r.check() == []
    [failed] = _events(h, "model_retire_failed")
    assert failed.data["step"] == "state" and failed.data["error"] == "OSError"


def test_a_404_naming_the_model_hints_the_bots_own_choice(vault: Path, tmp_path: Path, monkeypatch):
    h = _live(vault, tmp_path, monkeypatch, roles=_roles(SUMMARY))
    hints: list = []
    monkeypatch.setattr(h.retirer, "hint", lambda p, m: hints.append((p, m)))
    h._provider_error(h.bots["designer"], ProviderError("HTTP 404: No endpoints found for x", status=404))
    h._provider_error(h.bots["music-librarian"], ProviderError("HTTP 400: x is not a valid model ID", status=400))
    h._provider_error(h.bots["designer"], ProviderError("HTTP 500: model overloaded", status=500))
    assert hints == [("openrouter", GONE), ("openrouter", SUMMARY)]


def test_a_failed_shipped_plan_is_ledgered_and_tried_again(vault: Path, tmp_path: Path, monkeypatch):
    import src.harness.model_retire as mr

    real = mr.plan

    def refuse(*a, **k):
        raise ValueError("x")

    monkeypatch.setattr(mr, "plan", refuse)
    h = _start(vault, tmp_path, monkeypatch, bot_models={"designer": {"provider": "openrouter", "model": OLD}})
    [failed] = _events(h, "model_retire_failed")
    assert failed.data["step"] == "plan" and failed.data["error"] == "ValueError"
    assert h.retirer.state.shipped_done == [] and h.bots["designer"].model["model"] == OLD
    monkeypatch.setattr(mr, "plan", real)
    h = _start(vault, tmp_path, monkeypatch, first=False)
    assert h.bots["designer"].model["model"] == NEW


async def test_the_lifespan_runs_the_retirer_until_shutdown(vault: Path, tmp_path: Path, monkeypatch):
    from src.harness.api import create_app

    h = _live(vault, tmp_path, monkeypatch)
    (tmp_path / "mcp.json").write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")
    h.config.mcp_config = tmp_path / "mcp.json"
    seen: list = []

    async def run(stop: asyncio.Event) -> None:
        seen.append("started")
        try:
            await stop.wait()
        finally:
            seen.append("ended")  # cancelled at shutdown

    monkeypatch.setattr(h.retirer, "run", run)
    app = create_app(h)
    async with app.router.lifespan_context(app):
        await _until(lambda: seen == ["started"])
    assert seen == ["started", "ended"]


async def test_routes_list_and_acknowledge(vault: Path, tmp_path: Path, monkeypatch):
    from src.harness.api import create_app

    h = _start(vault, tmp_path, monkeypatch, bot_models=_all_bots_on(OLD))
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        got = (await c.get("/settings/models/retired")).json()
        [move] = got["moves"]
        assert move["model"] == OLD and move["successor"] == NEW and move["reason"] == "shipped"
        assert [m["label"] for m in move["moved"]] == [f"bot {n}" for n in BOTS.values()]
        assert all(m["to"] == NEW and m["how"] == "successor" for m in move["moved"])
        assert (await c.post("/settings/models/retired/ack")).status_code == 422  # a POST takes a JSON body
        assert (await c.post("/settings/models/retired/ack", json={})).json() == {"acknowledged": 1}
        assert (await c.get("/settings/models/retired")).json() == {"moves": []}
        assert (await c.post("/settings/models/retired/ack", json={})).json() == {"acknowledged": 0}
    assert _read(vault, "retired_models.json")["retired"][0]["acknowledged"] is True


async def test_an_acknowledgement_that_cannot_be_saved_is_ledgered(vault: Path, tmp_path: Path, monkeypatch):
    from src.harness.api import create_app
    import src.harness.model_retire as mr

    h = _start(vault, tmp_path, monkeypatch, bot_models=_all_bots_on(OLD))

    def refuse(*a, **k):
        raise OSError("disk")

    monkeypatch.setattr(mr, "save_state", refuse)
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        got = await c.post("/settings/models/retired/ack", json={})
        assert got.status_code == 200 and got.json() == {"acknowledged": 1}
        assert (await c.get("/settings/models/retired")).json() == {"moves": []}  # dismissed for this run
    [failed] = _events(h, "model_retire_failed")
    assert failed.data["step"] == "state" and failed.data["error"] == "OSError"

async def test_routes_without_a_retirer(vault: Path, tmp_path: Path, monkeypatch):
    from src.harness.api import create_app

    h = _start(vault, tmp_path, monkeypatch)
    h.retirer = None
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        assert (await c.get("/settings/models/retired")).json() == {"moves": []}
        assert (await c.post("/settings/models/retired/ack", json={})).json() == {"acknowledged": 0}
