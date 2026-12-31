"""Tests for approval-gated PromptTuner idle dreaming refinements."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from src.harness.allowed_folders import private_folders
from src.harness.api import Harness, create_app
from src.harness.bot import Bot
from src.harness.bot_prompts import parse as parse_bot_prompt
from src.harness.config import HarnessConfig
from src.harness.conversations import Conversation, Exchange
from src.memory.dream import DreamSettings
from src.memory.ledger import Kind, Ledger
from src.prompttuner.evidence import Usage, evidence_reason
from src.prompttuner.store import (
    ADDITION_MAX,
    PromptSuggestionStore,
    PromptTunerSettings,
    PromptTunerState,
    append_addition,
    clean_suggestions,
    fingerprint,
    server_fingerprint,
)
from src.prompttuner.tuner import PromptTuner, _local_day
from src.providers.interface import Completion, Message
from src.skills.catalog import Catalog, CatalogEntry
from src.vault_settings import prompt_tuner_dir, user_bots_dir

from .conftest import TEST_TOKEN

REPO = Path(__file__).resolve().parent.parent


class _FakeProvider:
    def __init__(self, payload: str) -> None:
        self.payload = payload
        self.calls: list[list] = []

    async def complete(self, messages, *, tools=None, model=None, session_id=None):
        self.calls.append(messages)
        return Completion(message=Message(role="assistant", content=self.payload), finish_reason="stop", model=model or "test-model")


def _quiet_conv(conv_id: str, bot_id: str, texts: list[str]) -> Conversation:
    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(timespec="seconds")
    return Conversation(
        id=conv_id,
        kind="bot",
        owner=bot_id,
        title=texts[0][:40],
        created_at=old,
        updated_at=old,
        exchanges=[Exchange(user=t, reply="ok", outcome="done", at=old, session_id=f"s-{i}") for i, t in enumerate(texts)],
    )


def test_shipped_prompt_tuner_bot_parses_and_is_asked_directly():
    raw = (REPO / "bot-prompts" / "prompt-tuner.md").read_text(encoding="utf-8")
    bp = parse_bot_prompt(raw, "prompt-tuner")
    assert bp.tunes_prompts is True
    assert bp.skills == []
    bot = Bot(bp.name, bp.role, bp.instructions, id=bp.id, tunes_prompts=bp.tunes_prompts)
    assert bot.asked_directly is True
    assert '"mcp"' in bot.instructions

    with pytest.raises(ValueError, match="no skills"):
        parse_bot_prompt("---\nname: Bad\nrole: Bad\ntunes_prompts: true\nskills: [foo]\n---\nBody\n", "bad")


def test_prompt_tuner_dir_is_private_and_outside_vault(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    d = prompt_tuner_dir(vault)
    assert d.parent == vault.parent
    assert not d.is_relative_to(vault)
    assert d in private_folders(vault)


def test_clean_suggestions_and_append_addition():
    cleaned = clean_suggestions({
        "suggestions": [
            {"title": "Keep summaries brief", "reason": "User asked for bullets twice.", "addition": "- Use 3 concise bullets."},
            {"title": "Duplicate", "reason": "Dup.", "addition": "-   use 3 concise bullets."},
            {"title": "", "reason": "Missing title", "addition": "Ignored."},
        ]
    })
    assert len(cleaned) == 1
    assert cleaned[0]["title"] == "Keep summaries brief"
    assert append_addition("Be helpful.", "- Use 3 concise bullets.") == "Be helpful.\n\n- Use 3 concise bullets."
    # Idempotent: appending the same addition twice does not duplicate it
    assert append_addition("Be helpful.\n\n- Use 3 concise bullets.", "- Use 3 concise bullets.") == "Be helpful.\n\n- Use 3 concise bullets."


async def test_prompt_tuner_filters_confidential_instructions_and_rechecks_may_go(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    bot = Bot("Secret Bot", "Private", "Always use SECRET_API_KEY.", id="secret-bot")
    pt_bot = Bot("PromptTuner", "Tunes prompts", "Return JSON.", id="prompt-tuner", tunes_prompts=True)
    conv = _quiet_conv("c-sec", "secret-bot", ["Please keep answers short."])

    go = True

    class _ToggleProvider:
        def __init__(self) -> None:
            self.prompts: list[str] = []

        async def complete(self, messages, *, tools=None, model=None, session_id=None):
            nonlocal go
            self.prompts.append(messages[1].content)
            go = False  # owner disabled PromptTuner while call was in flight
            return Completion(
                message=Message(
                    role="assistant",
                    content=json.dumps({
                        "suggestions": [{"title": "Short", "reason": "Asked for short.", "addition": "- Keep answers short."}]
                    }),
                ),
                finish_reason="stop",
                model="test-model",
            )

    provider = _ToggleProvider()
    tuner = PromptTuner(
        vault_root=vault,
        state=PromptTunerState(tmp_path / "vault-ledger" / "prompttuner.json"),
        store=PromptSuggestionStore(vault),
        conversations=lambda: [conv],
        bots=lambda: {"secret-bot": bot, "prompt-tuner": pt_bot},
        tuner_bot=lambda: pt_bot,
        model=lambda: (provider, "test-model"),
        clean=lambda text: "SECRET" not in text,
        ledger=Ledger(vault),
    )
    PromptTunerSettings(enabled=True).save(vault)
    counts = await tuner.tune(may_go=lambda: go, guarded=lambda coro: coro)
    assert len(provider.prompts) == 1
    assert "SECRET_API_KEY" not in provider.prompts[0]
    assert "(omitted by exclusion filter)" in provider.prompts[0]
    # Because may_go became False before commit, nothing was queued and mark did not advance
    assert counts["suggested"] == 0
    assert tuner.store.list() == []
    assert tuner.state.mark("c-sec") == 0


async def test_prompt_tuner_pass_queues_approval_gated_suggestions_without_modifying_bot(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    bot = Bot("Research Partner", "Deep research", "Verify sources carefully.", id="research-partner")
    pt_bot = Bot("PromptTuner", "Tunes prompts", "Return JSON.", id="prompt-tuner", tunes_prompts=True)
    conv = _quiet_conv("c1", "research-partner", ["Please always give me a 3-bullet executive summary first."])
    provider = _FakeProvider(json.dumps({
        "suggestions": [{
            "title": "Lead with 3-bullet summary",
            "reason": "The owner requested a brief 3-bullet executive summary up front.",
            "addition": "- Start every research answer with a 3-bullet executive summary.",
        }]
    }))
    state = PromptTunerState(tmp_path / "vault-ledger" / "prompttuner.json")
    store = PromptSuggestionStore(vault)
    ledger = Ledger(vault)
    tuner = PromptTuner(
        vault_root=vault,
        state=state,
        store=store,
        conversations=lambda: [conv],
        bots=lambda: {"research-partner": bot, "prompt-tuner": pt_bot},
        tuner_bot=lambda: pt_bot,
        model=lambda: (provider, "test-model"),
        clean=lambda text: "SECRET" not in text,
        ledger=ledger,
    )
    PromptTunerSettings(enabled=True).save(vault)
    assert tuner.waiting() == 1

    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["suggested"] == 1
    assert len(provider.calls) == 1
    # Bot instructions are NEVER modified before owner approval
    assert bot.instructions == "Verify sources carefully."

    pending = store.list()
    assert len(pending) == 1
    assert pending[0].bot_id == "research-partner"
    assert "3-bullet executive summary" in pending[0].proposed_instructions

    # Already marked as known/read: a second pass proposes nothing new
    counts2 = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts2["suggested"] == 0


async def test_prompt_tuner_routes_approve_reject_and_guard_bot_tasks(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    h = Harness(HarnessConfig(vault_root=vault, api_token=TEST_TOKEN), None, Ledger(vault), Catalog())
    bot = Bot("Writer", "Drafts prose", "Write clearly.", id="writer")
    pt_bot = Bot("PromptTuner", "Tunes prompts", "Return JSON.", id="prompt-tuner", tunes_prompts=True)
    h.add_bot(bot)
    h.add_bot(pt_bot)

    app = create_app(h)
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8765", headers=headers) as client:
        # PromptTuner bot refuses direct tasks
        t = await client.post("/bots/prompt-tuner/tasks", json={"task": "hello"})
        assert t.status_code == 409

        # Cannot enable while dreaming is off
        r_off = await client.put("/prompttuner/settings", json={"enabled": True})
        assert r_off.status_code == 409

        # Enable once dreaming is on
        DreamSettings(enabled=True, idle_minutes=5).save(vault)
        r_on = await client.put("/prompttuner/settings", json={"enabled": True})
        assert r_on.status_code == 200
        assert r_on.json()["enabled"] is True

        # Seed two pending suggestions
        s1 = h.prompt_suggestions.add(
            bot_id="writer",
            bot_name="Writer",
            title="Use active voice",
            reason="User repeatedly edited passive sentences.",
            addition="- Prefer active voice.",
            current_instructions=bot.instructions,
            conversation_id="c1",
        )
        s2 = h.prompt_suggestions.add(
            bot_id="writer",
            bot_name="Writer",
            title="Add emojis",
            reason="Test rejection.",
            addition="- Add emojis everywhere.",
            current_instructions=bot.instructions,
            conversation_id="c2",
        )

        listed = await client.get("/prompttuner/suggestions")
        assert listed.status_code == 200
        assert len(listed.json()) == 2

        # Reject s2: removed and fingerprint recorded as rejected
        rej = await client.post(f"/prompttuner/suggestions/{s2.id}/reject", json={})
        assert rej.status_code == 200
        assert h.prompt_tuner_state.known[fingerprint("writer", "- Add emojis everywhere.")] == "rejected"
        assert h.prompt_suggestions.get(s2.id) is None

        # Approve s1 with owner-edited addition: updates bot in memory and persists to <vault>-bots/writer.md
        app_res = await client.post(
            f"/prompttuner/suggestions/{s1.id}/approve",
            json={"addition": "- Prefer crisp active voice."},
        )
        assert app_res.status_code == 200
        assert "Prefer crisp active voice." in bot.instructions
        saved_file = user_bots_dir(vault) / "writer.md"
        assert saved_file.is_file()
        assert "Prefer crisp active voice." in saved_file.read_text(encoding="utf-8")
        assert h.prompt_suggestions.get(s1.id) is None
        # Double approve answers 404
        dup = await client.post(f"/prompttuner/suggestions/{s1.id}/approve", json={})
        assert dup.status_code == 404


async def test_prompt_tuner_counts_a_failed_batch_and_skips_it_after_max_attempts(tmp_path: Path):
    """A batch the model refuses (HTTP 400) is not asked again on every idle tick: each try counts against the
    day's batches, the attempt count survives a restart, and after MAX_ATTEMPTS in a row the batch is skipped so
    it cannot hold other conversations back."""
    from src.memory.dream import MAX_ATTEMPTS
    from src.prompttuner.tuner import BATCHES_PER_DAY
    from src.providers.interface import Completion, Message, ProviderError, Usage

    vault = tmp_path / "vault"
    vault.mkdir()
    bot = Bot("Research Partner", "Deep research", "Verify sources carefully.", id="research-partner")
    pt_bot = Bot("PromptTuner", "Tunes prompts", "Return JSON.", id="prompt-tuner", tunes_prompts=True)
    bad_conv = _quiet_conv("c1", "research-partner", ["BAD_BATCH: Please keep answers short."])
    good_conv = _quiet_conv("c2", "research-partner", ["GOOD_BATCH: Cite sources cleanly."])

    class _Model:
        bad_calls = 0
        good_calls = 0

        async def complete(self, messages, *, tools=None, model=None, session_id=None):
            prompt = messages[-1].content
            if "BAD_BATCH" in prompt:
                _Model.bad_calls += 1
                raise ProviderError("HTTP 400: context too long", status=400)
            _Model.good_calls += 1
            return Completion(Message("assistant", '{"suggestions": []}'), "stop", "test-model", Usage())

    state_path = tmp_path / "vault-ledger" / "prompttuner.json"
    clock = [datetime.now().timestamp()]

    def build() -> PromptTuner:
        return PromptTuner(
            vault_root=vault, state=PromptTunerState(state_path), store=PromptSuggestionStore(vault),
            conversations=lambda: [bad_conv, good_conv], bots=lambda: {"research-partner": bot, "prompt-tuner": pt_bot},
            tuner_bot=lambda: pt_bot, model=lambda: (_Model(), "test-model"), clean=lambda text: True,
            ledger=Ledger(vault), clock=lambda: clock[0],
        )

    # First failed attempt: mark has not moved, but the attempt count is persisted on disk
    tuner = build()
    await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert _Model.bad_calls == 1
    assert tuner.state.mark("c1") == 0

    # Rebuild from disk before attempts are cleared by set_mark(): the persisted count carries across restart
    tuner = build()
    for _ in range(10):  # remaining idle ticks on day 1
        if tuner.waiting():
            await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert _Model.bad_calls == min(BATCHES_PER_DAY, MAX_ATTEMPTS)
    assert _Model.bad_calls == MAX_ATTEMPTS
    assert tuner.state.mark("c1") == 1  # skipped after MAX_ATTEMPTS total (1 before restart + 2 after)
    # Failed attempts consumed BATCHES_PER_DAY, so c2 waits until the next day
    assert _Model.good_calls == 0
    assert tuner.state.mark("c2") == 0

    # Next day: c1 stays skipped and c2 is now processed
    clock[0] += 86400
    tuner = build()
    await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert _Model.bad_calls == MAX_ATTEMPTS
    assert _Model.good_calls == 1
    assert tuner.state.mark("c2") == 1
    assert build().waiting() == 0


def _add(store, **kw):
    base = dict(
        bot_id="designer", bot_name="Designer", title="Add Pexels", reason="Placeholders.",
        addition="Use it well.", current_instructions="Base.", conversation_id="c1",
    )
    base.update(kw)
    return store.add(**base)


def test_old_cards_load_as_prompt_cards(tmp_path: Path):
    store = PromptSuggestionStore(tmp_path / "vault")
    item = _add(store)
    path = prompt_tuner_dir(tmp_path / "vault") / f"{item.id}.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    d.pop("mcp", None)
    d.pop("source", None)
    path.write_text(json.dumps(d), encoding="utf-8")
    got = store.get(item.id)
    assert got is not None and not got.is_server and got.mcp == "" and got.source == ""


def test_server_card_fingerprint_ignores_the_instruction(tmp_path: Path):
    store = PromptSuggestionStore(tmp_path / "vault")
    a = _add(store, mcp="pexels", source="evidence")
    assert a.fingerprint == server_fingerprint("designer", "pexels")
    assert a.is_server and a.source == "evidence"
    assert a.proposed_instructions == "Base.\n\nUse it well."
    b = _add(store, mcp="pexels", source="judgement", addition="Different.")
    assert b.fingerprint == a.fingerprint
    assert store.count("server") == 2 and store.count("prompt") == 0
    _add(store)
    assert store.count("prompt") == 1 and store.count() == 3


def test_server_fingerprint_keeps_names_that_differ_by_case_apart():
    assert server_fingerprint("designer", "Docs") != server_fingerprint("designer", "docs")


def test_empty_addition_only_for_server_cards(tmp_path: Path):
    store = PromptSuggestionStore(tmp_path / "vault")
    card = _add(store, mcp="pexels", source="judgement", addition="")
    assert card.proposed_instructions == "Base."
    with pytest.raises(ValueError):
        _add(store, addition="")


def test_clean_suggestions_keeps_only_offered_servers():
    raw = {"suggestions": [
        {"title": "Add Pexels", "reason": "Placeholders.", "addition": "Search Pexels.", "mcp": "pexels"},
        {"title": "Add image", "reason": "x", "addition": "y", "mcp": "image"},
        {"title": "Add Pexels again", "reason": "x", "addition": "z", "mcp": "pexels"},
        {"title": "Tone", "reason": "Asked twice.", "addition": "Be brief."}]}
    out = clean_suggestions(raw, max_items=3, servers={"pexels"})
    assert [o.get("mcp") for o in out] == ["pexels", None]
    assert [o["title"] for o in clean_suggestions(raw, max_items=3)] == ["Tone"]


def test_server_suggestion_day_count_persists(tmp_path: Path):
    path = tmp_path / "vault-ledger" / "prompttuner.json"
    state = PromptTunerState(path)
    state.inc_server_suggestions("2026-12-30")
    state.inc_server_suggestions("2026-12-30")
    assert PromptTunerState(path).server_suggestions_today("2026-12-30") == 2
    state.inc_server_suggestions("2026-12-31")
    assert PromptTunerState(path).server_suggestions_today("2026-12-30") == 0


PEXELS = CatalogEntry(kind="mcp", name="pexels", use="Stock photos.", inputs=["photos_search"], ref="pexels")
HOUND = CatalogEntry(kind="mcp", name="hound", use="Finds files.", inputs=["hound_search"], ref="hound")
MAPS = CatalogEntry(kind="mcp", name="maps", use="Directions.", inputs=["maps_route"], ref="maps")
IMAGE = CatalogEntry(kind="mcp", name="image", use="Makes pictures.", inputs=["image_generate"], ref="image", own_only=True)
TOOL_GROUP = {"photos_search": "pexels", "hound_search": "hound", "maps_route": "maps", "image_generate": "image"}
DRAFT = json.dumps({"addition": "Search Pexels when a design needs photos."})


def _log_sessions(ledger: Ledger, bot_id: str, server: str, *, routed: int = 6, used: int = 5) -> None:
    tool = next(t for t, g in TOOL_GROUP.items() if g == server)
    for i in range(routed):
        sid = f"{bot_id}-{server}-{i}"
        ledger.append(Kind.session, bot_id, sid, event="start", routed_mcps=[server])
        if i < used:
            ledger.append(Kind.tool_call, bot_id, sid, tool=tool, arguments={}, ok=True)


def _designer() -> Bot:
    return Bot("Designer", "Designs pages", "Make it nice.", id="designer")


def _server_tuner(tmp_path: Path, provider, *, bots: dict[str, Bot] | None = None, servers=(PEXELS,),
                  conversations=lambda: [], clock=None) -> PromptTuner:
    vault = tmp_path / "vault"
    vault.mkdir(exist_ok=True)
    pt_bot = Bot("PromptTuner", "Tunes prompts", "Return JSON.", id="prompt-tuner", tunes_prompts=True)
    all_bots = {"prompt-tuner": pt_bot, **(bots if bots is not None else {"designer": _designer()})}
    kw = {"clock": clock} if clock is not None else {}
    PromptTunerSettings(enabled=True).save(vault)
    return PromptTuner(
        vault_root=vault,
        state=PromptTunerState(tmp_path / "vault-ledger" / "prompttuner.json"),
        store=PromptSuggestionStore(vault),
        conversations=conversations,
        bots=lambda: all_bots,
        tuner_bot=lambda: pt_bot,
        model=lambda: (provider, "test-model"),
        clean=lambda text: "SECRET" not in text,
        ledger=Ledger(vault),
        servers=lambda: list(servers),
        group_of=TOOL_GROUP.get,
        **kw,
    )


async def test_evidence_pass_queues_a_server_card_without_reading_conversations(tmp_path: Path):
    provider = _FakeProvider(DRAFT)
    conv = _quiet_conv("c1", "designer", ["My secret lake cabin plan is zanzibar-42."])
    tuner = _server_tuner(tmp_path, provider, conversations=lambda: [conv])
    designer = tuner._bots()["designer"]
    _log_sessions(tuner.ledger, "designer", "pexels")
    assert tuner.evidence_waiting() == 1

    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 1 and counts["suggested"] == 0
    [card] = tuner.store.list()
    assert card.mcp == "pexels" and card.source == "evidence"
    assert card.title == "Add pexels to Designer"
    assert card.addition == "Search Pexels when a design needs photos."
    assert card.reason == evidence_reason("Designer", Usage(6, 5))
    user = provider.calls[0][1].content  # the evidence drafting call runs first
    assert "Make it nice." in user and "Stock photos." in user and "photos_search" in user
    assert "Owner's messages" not in user and "zanzibar-42" not in user
    assert designer.instructions == "Make it nice." and designer.mcps == []
    assert tuner.state.server_suggestions_today(_local_day(tuner._clock())) == 1
    events = [e.data.get("event") for e in tuner.ledger.iter() if e.kind == "prompttuner"]
    assert "server_suggested" in events
    assert tuner.waiting() == 0


async def test_evidence_runs_with_prompt_cards_full_and_caps_used(tmp_path: Path):
    provider = _FakeProvider(DRAFT)
    tuner = _server_tuner(tmp_path, provider)
    for i in range(20):
        _add(tuner.store, addition=f"Rule {i}.")
    day = _local_day(tuner._clock())
    for _ in range(3):
        tuner.state.inc_batches(day)
        tuner.state.inc_suggestions(day)
    _log_sessions(tuner.ledger, "designer", "pexels")
    assert tuner.waiting() > 0

    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 1
    assert tuner.store.count("server") == 1 and tuner.store.count("prompt") == 20


async def test_evidence_respects_server_caps_and_known_fingerprints(tmp_path: Path):
    import time as _time

    offset = 0.0
    provider = _FakeProvider(DRAFT)
    tuner = _server_tuner(tmp_path, provider, servers=(PEXELS, HOUND, MAPS), clock=lambda: _time.time() + offset)
    for server in ("pexels", "hound", "maps"):
        _log_sessions(tuner.ledger, "designer", server)
    assert tuner.evidence_waiting() == 3

    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 2
    assert sorted(c.mcp for c in tuner.store.list()) == ["hound", "maps"]
    assert tuner.evidence_waiting() == 0  # the day's server cards are used up

    tuner.state.mark_known(server_fingerprint("designer", "pexels"), "rejected")
    offset = 86400.0
    assert tuner.evidence_waiting() == 0
    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 0 and tuner.store.count("server") == 2


async def test_evidence_skips_closed_asked_directly_listed_and_own_only(tmp_path: Path):
    provider = _FakeProvider(DRAFT)
    bots = {
        "shut": Bot("Shut", "Closed", "x", id="shut", closed=True),
        "narrator": Bot("Narrator", "Asked", "x", id="narrator", tunes_prompts=True),
        "lister": Bot("Lister", "Has it", "x", id="lister", mcps=["pexels"]),
        "designer": _designer(),
    }
    tuner = _server_tuner(tmp_path, provider, bots=bots, servers=(PEXELS, IMAGE))
    for bot_id in ("shut", "narrator", "lister"):
        _log_sessions(tuner.ledger, bot_id, "pexels")
    _log_sessions(tuner.ledger, "designer", "image")
    _log_sessions(tuner.ledger, "designer", "maps")  # not connected
    assert tuner.eligible_servers(bots["shut"]) == []
    assert tuner.eligible_servers(bots["narrator"]) == []
    assert tuner.eligible_servers(bots["lister"]) == []
    assert tuner.eligible_servers(bots["designer"]) == [PEXELS]
    assert tuner.waiting() == 0

    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 0 and provider.calls == []


async def test_unparseable_draft_queues_an_empty_instruction(tmp_path: Path):
    provider = _FakeProvider("I think it should search photos.")
    tuner = _server_tuner(tmp_path, provider)
    _log_sessions(tuner.ledger, "designer", "pexels")
    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 1
    [card] = tuner.store.list()
    assert card.mcp == "pexels" and card.addition == "" and card.proposed_instructions == "Make it nice."


SERVERS_HEADING = "Servers this bot does not have"


async def test_judgement_lists_only_servers_the_slice_lacked(tmp_path: Path):
    def run(root: Path, routed):
        root.mkdir()
        provider = _FakeProvider(json.dumps({"suggestions": []}))
        conv = _quiet_conv("c1", "designer", ["Find me a hero photo of a lake."])
        tuner = _server_tuner(root, provider, servers=(PEXELS, HOUND), conversations=lambda: [conv])
        tuner.ledger.append(Kind.session, "designer", "s-0", event="start", routed_mcps=routed)
        return tuner, provider

    tuner, provider = run(tmp_path / "a", ["hound"])
    await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    [msgs] = provider.calls
    prompt = msgs[1].content
    assert SERVERS_HEADING in prompt
    assert "- pexels: Stock photos." in prompt and "hound" not in prompt

    tuner, provider = run(tmp_path / "b", None)
    await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    [msgs] = provider.calls
    assert SERVERS_HEADING not in msgs[1].content


async def test_judgement_server_proposal_becomes_a_server_card(tmp_path: Path):
    provider = _FakeProvider(json.dumps({"suggestions": [
        {"title": "Add Pexels", "reason": "The owner keeps asking for real photos.",
         "addition": "Search Pexels for photos.", "mcp": "pexels"},
        {"title": "Add hound", "reason": "Not offered.", "addition": "x", "mcp": "hound"},
    ]}))
    conv = _quiet_conv("c1", "designer", ["Find me a hero photo of a lake."])
    tuner = _server_tuner(tmp_path, provider, conversations=lambda: [conv])
    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 1 and counts["suggested"] == 0
    [card] = tuner.store.list()
    assert card.mcp == "pexels" and card.source == "judgement" and card.conversation_id == "c1"
    assert card.addition == "Search Pexels for photos."
    day = _local_day(tuner._clock())
    assert tuner.state.server_suggestions_today(day) == 1 and tuner.state.suggestions_today(day) == 0
    assert tuner._bots()["designer"].mcps == []


async def test_judgement_offers_no_servers_when_server_caps_are_reached(tmp_path: Path):
    provider = _FakeProvider(json.dumps({"suggestions": [
        {"title": "Add Pexels", "reason": "Photos.", "addition": "Search Pexels.", "mcp": "pexels"},
        {"title": "Be brief", "reason": "Owner asks for short replies.", "addition": "- Be brief."},
    ]}))
    conv = _quiet_conv("c1", "designer", ["Find me a hero photo of a lake."])
    tuner = _server_tuner(tmp_path, provider, conversations=lambda: [conv])
    day = _local_day(tuner._clock())
    tuner.state.inc_server_suggestions(day)
    tuner.state.inc_server_suggestions(day)
    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    [msgs] = provider.calls
    assert SERVERS_HEADING not in msgs[1].content
    assert counts["servers"] == 0 and counts["suggested"] == 1
    [card] = tuner.store.list()
    assert card.mcp == "" and card.addition == "- Be brief."


async def test_a_torn_ledger_line_does_not_break_waiting_or_tune(tmp_path: Path):
    provider = _FakeProvider(DRAFT)
    tuner = _server_tuner(tmp_path, provider)
    _log_sessions(tuner.ledger, "designer", "pexels")
    ledger_files = [p for p in (tmp_path / "vault-ledger").rglob("*") if p.is_file() and p.suffix == ".jsonl"]
    assert ledger_files
    with ledger_files[0].open("a", encoding="utf-8") as f:
        f.write('{"kind": "session", "bot\n[1, 2]\n')
    assert tuner.waiting() == 0
    counts = await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    assert counts["servers"] == 0


def test_evidence_waiting_is_zero_while_disabled_without_reading_the_ledger(tmp_path: Path):
    tuner = _server_tuner(tmp_path, _FakeProvider(DRAFT))
    _log_sessions(tuner.ledger, "designer", "pexels")
    assert tuner.evidence_waiting() == 1
    PromptTunerSettings(enabled=False).save(tmp_path / "vault")
    reads: list[float] = []
    tuner._read_window = lambda now: reads.append(now)  # type: ignore[method-assign]
    tuner._window = None
    assert tuner.evidence_waiting() == 0 and reads == []


async def test_tune_reads_no_ledger_when_the_guard_is_already_closed(tmp_path: Path):
    provider = _FakeProvider(DRAFT)
    tuner = _server_tuner(tmp_path, provider)
    _log_sessions(tuner.ledger, "designer", "pexels")
    before = len(list(tuner.ledger.iter()))
    reads: list[float] = []
    tuner._read_window = lambda now: reads.append(now)  # type: ignore[method-assign]
    counts = await tuner.tune(may_go=lambda: False, guarded=lambda coro: coro)
    assert reads == [] and provider.calls == [] and not any(counts.values())
    assert len(list(tuner.ledger.iter())) == before


async def test_server_use_lines_are_capped_in_both_prompts(tmp_path: Path):
    long_use = "Does everything. " * 40
    big = CatalogEntry(kind="mcp", name="pexels", use=long_use, inputs=["photos_search"], ref="pexels")
    provider = _FakeProvider(json.dumps({"suggestions": []}))
    conv = _quiet_conv("c1", "designer", ["Find me a hero photo of a lake."])
    tuner = _server_tuner(tmp_path, provider, servers=(big,), conversations=lambda: [conv])
    await tuner.tune(may_go=lambda: True, guarded=lambda coro: coro)
    judge = provider.calls[0][1].content
    line = next(ln for ln in judge.splitlines() if ln.startswith("- pexels: "))
    assert len(line) <= len("- pexels: ") + 200 and line.endswith("\u2026")

    provider2 = _FakeProvider(DRAFT)
    (tmp_path / "two").mkdir()
    tuner2 = _server_tuner(tmp_path / "two", provider2, servers=(big,))
    _log_sessions(tuner2.ledger, "designer", "pexels")
    await tuner2.tune(may_go=lambda: True, guarded=lambda coro: coro)
    draft = provider2.calls[0][1].content
    what = next(ln for ln in draft.splitlines() if ln.startswith("What it does: "))
    assert len(what) <= len("What it does: ") + 200 and what.endswith("\u2026")


# -- server card routes ---------------------------------------------------------------------------------------------


def _server_app(tmp_path: Path, *, bot: Bot | None = None, entries=(PEXELS,), persist=None):
    vault = tmp_path / "vault"
    vault.mkdir()
    catalog = Catalog()
    for e in entries:
        catalog.add_mcp(e)
    h = Harness(HarnessConfig(vault_root=vault, api_token=TEST_TOKEN), None, Ledger(vault), catalog)
    bot = bot or Bot("Designer", "Designs", "Make it nice.", id="designer")
    h.add_bot(bot)
    if persist is not None:
        import src.harness.api as api_mod

        orig = api_mod._persist
        api_mod._persist = persist
        try:
            app = create_app(h)
        finally:
            api_mod._persist = orig
    else:
        app = create_app(h)
    return h, bot, app, vault


def _client(app):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8765",
        headers={"Authorization": f"Bearer {TEST_TOKEN}"},
    )


def _server_card(h: Harness, bot: Bot, **kw):
    base = dict(
        bot_id=bot.id, bot_name=bot.name, title="Add Pexels", reason="Placeholders.",
        addition="Use Pexels for photos.", current_instructions=bot.instructions, conversation_id="",
        mcp="pexels", source="evidence",
    )
    base.update(kw)
    return h.prompt_suggestions.add(**base)


async def test_approve_server_card_adds_server_and_instruction(tmp_path: Path):
    h, bot, app, vault = _server_app(tmp_path)
    card = _server_card(h, bot)
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={})
    assert r.status_code == 200
    assert bot.mcps == ["pexels"] and "Use Pexels for photos." in bot.instructions
    saved = parse_bot_prompt((user_bots_dir(vault) / "designer.md").read_text(encoding="utf-8"), "designer")
    assert saved.mcps == ["pexels"] and "Use Pexels for photos." in saved.instructions
    assert h.prompt_suggestions.get(card.id) is None
    assert h.prompt_tuner_state.known[card.fingerprint] == "approved"


async def test_approve_server_card_with_empty_instruction_adds_server_only(tmp_path: Path):
    h, bot, app, vault = _server_app(tmp_path)
    card = _server_card(h, bot)
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={"addition": "  "})
    assert r.status_code == 200
    assert bot.mcps == ["pexels"] and bot.instructions == "Make it nice."
    assert h.prompt_suggestions.get(card.id) is None


@pytest.mark.parametrize("edit", ["x" * (ADDITION_MAX + 1), "Use it.\x07"])
async def test_approve_server_card_with_an_invalid_edit_is_422_and_keeps_the_card(tmp_path: Path, edit: str):
    h, bot, app, _ = _server_app(tmp_path)
    card = _server_card(h, bot)
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={"addition": edit})
    assert r.status_code == 422
    assert bot.mcps == [] and bot.instructions == "Make it nice."
    assert h.prompt_suggestions.get(card.id) is not None


async def test_approve_server_card_when_already_listed_appends_only(tmp_path: Path):
    bot = Bot("Designer", "Designs", "Make it nice.", id="designer", mcps=["pexels"])
    h, bot, app, _ = _server_app(tmp_path, bot=bot)
    card = _server_card(h, bot)
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={})
    assert r.status_code == 200
    assert bot.mcps.count("pexels") == 1 and "Use Pexels for photos." in bot.instructions


async def test_approve_server_card_for_a_disconnected_server_is_409(tmp_path: Path):
    h, bot, app, vault = _server_app(tmp_path, entries=(HOUND,))
    card = _server_card(h, bot)
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={})
    assert r.status_code == 409 and r.json()["detail"] == "Server 'pexels' is no longer connected."
    assert bot.mcps == [] and bot.instructions == "Make it nice."
    assert not (user_bots_dir(vault) / "designer.md").exists()
    assert h.prompt_suggestions.get(card.id) is not None


async def test_approve_server_card_for_an_own_only_server_is_409(tmp_path: Path):
    h, bot, app, _ = _server_app(tmp_path, entries=(IMAGE,))
    card = _server_card(h, bot, mcp="image")
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={})
    assert r.status_code == 409 and bot.mcps == []


async def test_approve_server_card_for_a_closed_bot_is_409(tmp_path: Path):
    bot = Bot("Designer", "Designs", "Make it nice.", id="designer", closed=True)
    h, bot, app, _ = _server_app(tmp_path, bot=bot)
    card = _server_card(h, bot)
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={})
    assert r.status_code == 409 and r.json()["detail"] == "Bot 'Designer' is no longer available to update."
    assert bot.mcps == []


async def test_approve_rolls_back_mcps_and_instructions_on_persist_failure(tmp_path: Path):
    def boom(h, bot):
        raise OSError("disk full")

    h, bot, app, _ = _server_app(tmp_path, persist=boom)
    card = _server_card(h, bot)
    async with _client(app) as c:
        with pytest.raises(OSError):
            await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={})
    assert bot.mcps == [] and bot.instructions == "Make it nice."
    assert h.prompt_suggestions.get(card.id) is not None


async def test_prompt_card_empty_addition_is_still_422(tmp_path: Path):
    h, bot, app, _ = _server_app(tmp_path)
    card = h.prompt_suggestions.add(
        bot_id="designer", bot_name="Designer", title="T", reason="R", addition="- Be brief.",
        current_instructions=bot.instructions, conversation_id="c1",
    )
    async with _client(app) as c:
        r = await c.post(f"/prompttuner/suggestions/{card.id}/approve", json={"addition": "  "})
    assert r.status_code == 422 and bot.instructions == "Make it nice."


async def test_suggestions_and_status_report_server_fields(tmp_path: Path):
    h, bot, app, _ = _server_app(tmp_path)
    server = _server_card(h, bot)
    prompt = h.prompt_suggestions.add(
        bot_id="designer", bot_name="Designer", title="T", reason="R", addition="- Be brief.",
        current_instructions=bot.instructions, conversation_id="c1",
    )
    async with _client(app) as c:
        listed = {i["id"]: i for i in (await c.get("/prompttuner/suggestions")).json()}
        status = (await c.get("/prompttuner/status")).json()
    assert listed[server.id]["mcp"] == "pexels" and listed[server.id]["source"] == "evidence"
    assert listed[prompt.id]["mcp"] == "" and listed[prompt.id]["source"] == ""
    assert status["pending"] == 2 and status["pending_servers"] == 1
    assert status["waiting_servers"] == 0 and status["waiting"] >= status["waiting_servers"]
