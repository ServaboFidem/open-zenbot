from __future__ import annotations

import json

import pytest

from src.providers.interface import ProviderError, ProviderUnavailable
from src.providers.models import ModelInfo
from src.providers.retire import (
    CONFIRM_GAP_S,
    MIN_LISTED,
    Change,
    Retired,
    RetireState,
    Slot,
    list_ok,
    load_shipped,
    may_be_missing,
    plan,
    sight,
)

SUCC = "deepseek/deepseek-v4.1-flash-1214"


def models(n, *, extra=(), kinds=("text",)):
    out = [ModelInfo(id=f"vendor/m{i}", name=f"m{i}", kinds=list(kinds)) for i in range(n)]
    out += [ModelInfo(id=e, name=e, kinds=list(kinds)) for e in extra]
    return out


def slot(key, model, kind="text", provider="openrouter", guessed=False):
    return Slot(key=key, label=key, kind=kind, provider=provider, model=model, guessed=guessed)


def test_load_shipped_reads_openrouter_only(tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps({
        "openrouter": {"meta/x": {"successor": SUCC, "kinds": ["text"], "retired": "2026-12-19"}},
        "other": {"a/b": {"successor": "c/d", "kinds": ["text"], "retired": "2026-01-01"}},
    }))
    got = load_shipped(f)
    assert list(got) == ["meta/x"]
    assert got["meta/x"] == Retired(SUCC, ("text",), "2026-12-19")


def test_load_shipped_missing_or_broken_is_empty(tmp_path):
    assert load_shipped(tmp_path / "none.json") == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    assert load_shipped(bad) == {}
    lst = tmp_path / "list.json"
    lst.write_text("[]")
    assert load_shipped(lst) == {}


def test_successor_without_kinds_is_dropped(tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"openrouter": {"meta/x": {"successor": SUCC, "retired": "2026-12-19"}}}))
    assert load_shipped(f)["meta/x"].successor is None


def test_short_list_decides_nothing():
    assert list_ok(models(30), None) is False
    assert list_ok(models(MIN_LISTED), None) is True
    assert list_ok(models(120), 300) is False
    assert list_ok(models(150), 300) is True


def test_one_sighting_is_not_gone():
    st = RetireState()
    assert sight(st, "openrouter", models(100), [slot("role:chat", "meta/x")], 0.0) == set()


def test_two_sightings_past_the_gap_are_gone():
    st = RetireState()
    s = [slot("role:chat", "meta/x")]
    sight(st, "openrouter", models(100), s, 0.0)
    assert sight(st, "openrouter", models(100), s, CONFIRM_GAP_S) == {"meta/x"}
    assert st.last_good["openrouter"] == 100


def test_two_sightings_inside_the_gap_are_not_gone():
    st = RetireState()
    s = [slot("role:chat", "meta/x")]
    sight(st, "openrouter", models(100), s, 0.0)
    assert sight(st, "openrouter", models(100), s, CONFIRM_GAP_S - 1) == set()


def test_a_list_holding_it_clears_the_sighting():
    st = RetireState()
    s = [slot("role:chat", "meta/x")]
    sight(st, "openrouter", models(100), s, 0.0)
    sight(st, "openrouter", models(100, extra=["meta/x"]), s, 300.0)
    assert sight(st, "openrouter", models(100), s, CONFIRM_GAP_S) == set()


def test_a_kind_the_list_lacks_is_never_gone():
    st = RetireState()
    s = [slot("role:decision", "meta/d", kind="decision")]
    sight(st, "openrouter", models(100), s, 0.0)
    assert sight(st, "openrouter", models(100), s, 10_000.0) == set()


def test_other_providers_slots_are_ignored():
    st = RetireState()
    s = [slot("role:chat", "meta/x", provider="local")]
    sight(st, "openrouter", models(100), s, 0.0)
    assert sight(st, "openrouter", models(100), s, 10_000.0) == set()



def test_a_guessed_id_is_never_gone():
    st = RetireState()
    s = [slot("role:chat", "meta/x:exacto", guessed=True)]
    sight(st, "openrouter", models(100), s, 0.0)
    assert sight(st, "openrouter", models(100), s, CONFIRM_GAP_S) == set()
    assert st.sightings["openrouter"] == {}


def test_a_variant_counts_as_listed_when_its_base_is():
    st = RetireState()
    s = [slot("role:chat", "vendor/m1:nitro")]
    assert sight(st, "openrouter", models(100), s, 0.0) == set()
    assert sight(st, "openrouter", models(100), s, CONFIRM_GAP_S) == set()
    assert st.sightings["openrouter"] == {}


def test_a_variant_whose_base_is_gone_is_gone():
    st = RetireState()
    s = [slot("role:chat", "meta/x:nitro")]
    sight(st, "openrouter", models(100), s, 0.0)
    assert sight(st, "openrouter", models(100), s, CONFIRM_GAP_S) == {"meta/x:nitro"}


def test_a_listed_variant_clears_its_own_sighting():
    st = RetireState()
    s = [slot("role:chat", "meta/x:free")]
    sight(st, "openrouter", models(100), s, 0.0)
    assert sight(st, "openrouter", models(100, extra=["meta/x:free"]), s, CONFIRM_GAP_S) == set()
    assert st.sightings["openrouter"] == {}


DEF = {
    "role:chat": "deepseek/chat-default",
    "role:decision": "vendor/decider",
    "tool:image": "vendor/img",
    "tool:speech": "vendor/tts",
}
OLD = "meta/x"
ENTRY = Retired(SUCC, ("text",), "2026-12-19")
NOSUCC = Retired(None, (), "2026-12-19")
P = "openrouter"


def one(changes, key):
    return next(c for c in changes if c.slot.key == key)


@pytest.mark.parametrize(
    "key,kind,entry,how,to",
    [
        ("bot:a", "text", ENTRY, "successor", SUCC),
        ("bot:a", "text", NOSUCC, "removed", None),
        ("role:chat", "text", NOSUCC, "default", "deepseek/chat-default"),
        ("role:decision", "decision", NOSUCC, "default", "vendor/decider"),
        ("role:dream", "text", NOSUCC, "cleared", None),
        ("tool:image", "image", NOSUCC, "default", "vendor/img"),
        ("tool:speech", "tts", NOSUCC, "default", "vendor/tts"),
    ],
)
def test_plan_rows(key, kind, entry, how, to):
    out = plan([slot(key, OLD, kind)], {(P, OLD): entry}, None, DEF, "list")
    assert out == [Change(slot(key, OLD, kind), to, how, "list")]


def test_summary_follows_the_chat_role():
    s = [slot("role:summary", OLD), slot("role:chat", OLD)]
    out = plan(s, {(P, OLD): NOSUCC}, None, DEF, "list")
    assert one(out, "role:summary").how == "chat"
    assert one(out, "role:summary").to == "deepseek/chat-default"
    assert [c.slot.key for c in out] == ["role:chat", "role:summary"]


def test_summary_follows_an_unmoved_chat_role():
    s = [slot("role:summary", OLD), slot("role:chat", "vendor/ok")]
    out = plan(s, {(P, OLD): NOSUCC}, None, DEF, "list")
    assert [(c.how, c.to) for c in out] == [("chat", "vendor/ok")]


def test_summary_with_successor_uses_it():
    out = plan([slot("role:summary", OLD)], {(P, OLD): ENTRY}, None, DEF, "shipped")
    assert (out[0].how, out[0].to) == ("successor", SUCC)


def test_image_off_when_default_is_also_gone():
    out = plan([slot("tool:image", OLD, "image")], {(P, OLD): NOSUCC, (P, "vendor/img"): None}, None, DEF, "list")
    assert (out[0].how, out[0].to) == ("off", None)


def test_successor_of_wrong_kind_or_unlisted_is_skipped():
    out = plan([slot("role:decision", OLD, "decision")], {(P, OLD): ENTRY}, None, DEF, "list")
    assert (out[0].how, out[0].to) == ("default", "vendor/decider")
    listed = {m.id: m for m in models(5, extra=["deepseek/chat-default"])}
    out = plan([slot("role:chat", OLD)], {(P, OLD): ENTRY}, listed, DEF, "list")
    assert (out[0].how, out[0].to) == ("default", "deepseek/chat-default")


def test_default_missing_from_listed_is_skipped():
    listed = {m.id: m for m in models(5)}
    out = plan([slot("tool:image", OLD, "image")], {(P, OLD): NOSUCC}, listed, DEF, "list")
    assert out[0].how == "off"


def test_dream_never_takes_another_role():
    s = [slot("role:dream", OLD), slot("role:chat", "vendor/ok")]
    out = plan(s, {(P, OLD): NOSUCC}, None, DEF, "list")
    assert (out[0].how, out[0].to) == ("cleared", None)


@pytest.mark.parametrize("key,kind", [("role:chat", "text"), ("role:decision", "decision")])
def test_a_required_role_with_nothing_to_move_to_is_left_alone(key, kind):
    gone = {(P, OLD): NOSUCC, (P, DEF[key]): None}
    assert plan([slot(key, OLD, kind)], gone, None, DEF, "list") == []


def test_summary_is_left_alone_when_chat_did_not_move():
    gone = {(P, OLD): NOSUCC, (P, DEF["role:chat"]): None}
    s = [slot("role:chat", OLD), slot("role:summary", OLD)]
    assert plan(s, gone, None, DEF, "list") == []
    assert plan([slot("role:summary", OLD)], {(P, OLD): NOSUCC}, None, DEF, "list") == []


def test_slots_not_gone_are_untouched():
    assert plan([slot("role:chat", "vendor/ok")], {(P, OLD): NOSUCC}, None, DEF, "list") == []


def test_state_round_trip_and_bad_fields():
    st = RetireState(
        shipped_done=["openrouter:meta/x"],
        sightings={"openrouter": {"meta/x": 12.5}},
        last_good={"openrouter": 321},
        retired=[{"model": "meta/x"}],
    )
    assert RetireState.from_dict(st.to_dict()) == st
    assert RetireState.from_dict({"sightings": 3}) == RetireState()
    assert RetireState.from_dict("x") == RetireState()


def test_another_providers_slot_with_the_same_model_id_is_untouched():
    s = [slot("role:chat", OLD, provider="local"), slot("bot:a", OLD)]
    out = plan(s, {(P, OLD): NOSUCC}, None, DEF, "list")
    assert [c.slot.key for c in out] == ["bot:a"]


def test_summary_does_not_follow_chat_on_another_provider():
    s = [slot("role:chat", "vendor/ok", provider="other"), slot("role:summary", OLD)]
    assert plan(s, {(P, OLD): NOSUCC}, None, DEF, "list") == []


def test_only_the_provider_that_lost_the_model_changes():
    s = [slot("bot:a", OLD, provider="or1"), slot("bot:b", OLD, provider="or2")]
    out = plan(s, {("or1", OLD): NOSUCC}, None, DEF, "list")
    assert [c.slot.key for c in out] == ["bot:a"]


def test_a_successor_that_is_itself_gone_is_skipped():
    gone = {(P, OLD): ENTRY, (P, SUCC): None}
    out = plan([slot("role:chat", OLD)], gone, None, DEF, "list")
    assert (out[0].how, out[0].to) == ("default", "deepseek/chat-default")


def test_may_be_missing():
    assert may_be_missing(ProviderError("HTTP 404: No endpoints found for x", status=404))
    assert may_be_missing(ProviderError("HTTP 400: x is not a valid model ID", status=400))
    assert not may_be_missing(ProviderUnavailable("HTTP 429", cause="rate_limit", status=429))
    assert not may_be_missing(ProviderError("HTTP 400: bad tool schema", status=400))
    assert not may_be_missing(ProviderError("no such model"))  # no status: nothing to go on
