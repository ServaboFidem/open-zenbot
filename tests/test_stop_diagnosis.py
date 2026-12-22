from __future__ import annotations

from src.harness.loop import Session
from src.harness.stop_diagnosis import diagnose, record_call
from src.memory.exclusion import exclusion

SEARCH = "exa.web_search_exa"

DISTINCT_13 = [
    "medieval siege engine history",
    "counterweight lever ratio",
    "projectile motion equations",
    "oak beam strength",
    "rope sling release angle",
    "hobby catapult kits",
    "castle defence museum",
    "torque on a pivot",
    "lumber prices near me",
    "safety rules for throwing machines",
    "axle bearing friction",
    "pumpkin chunking competition records",
    "energy efficiency of falling weights",
]


def session(queries=(), *, tool=SEARCH, steps=50, nudges=0, **supervision) -> Session:
    s = Session(bot_id="b", task="trebuchet", steps=steps, nudges=nudges)
    s.calls = [record_call(tool, {"query": q}) for q in queries]
    if supervision:
        s.supervision = {"looping": 0.0, "stuck": 0.0, "progressing": 0.0, "repeating": 0.0, "step": steps,
                         **supervision}
    return s


def explain(s: Session, cause="step_limit"):
    return diagnose(s, cause=cause, limit=50, bot_name="ZenBot")


def test_the_trebuchet_run_reads_plainly():
    s = Session(bot_id="b", task="trebuchet", steps=50, nudges=2)
    s.calls = [record_call(SEARCH, {"query": f"trebuchet schematic pdf download {suffix}"})
               for suffix in ["", "free", "plans"] * 6] + \
              [record_call(SEARCH, {"query": q}) for q in DISTINCT_13]
    s.supervision = {"looping": 0.8, "stuck": 0.1, "progressing": 0.1, "repeating": 0.7, "step": 50}
    d = diagnose(s, cause="step_limit", limit=50, bot_name="ZenBot")
    assert d.text.startswith("ZenBot used all 50 of its steps without finishing.")
    assert "searched the web 31 times" in d.text and "18 of those were nearly the same" in d.text
    assert "'trebuchet schematic pdf" in d.text and "going in circles" in d.text and "told twice" in d.text
    assert d.counts == {"steps": 50, "calls": 31, "distinct": 14, "repeated": 18, "nudges": 2}
    for word in ("supervisor", "decider", "run_state", "0.", "ZEN_"):
        assert word not in d.text


def test_a_varied_run_is_not_called_repetitive():
    d = explain(session(DISTINCT_13[:10]))
    assert "searched the web 10 times" in d.text and "nearly the same" not in d.text
    assert d.counts["repeated"] == 1 and d.counts["distinct"] == 10


def test_a_repeat_by_another_tool_gets_its_own_sentence():
    s = session(DISTINCT_13[:5])
    s.calls += [record_call("shell", {"command": "ls -la plans"}) for _ in range(3)]
    d = explain(s)
    assert "It searched the web 5 times. It ran commands 3 times with nearly the same request: 'ls -la plans'." in d.text


def test_a_repeat_with_no_words_to_quote_leaves_the_quote_out():
    s = session()
    s.calls = [record_call("browser.snapshot", {}) for _ in range(3)]
    assert "It used the browser 3 times. 3 of those were nearly the same." in explain(s).text


def test_the_same_words_on_another_tool_are_not_the_same_call():
    s = session()
    s.calls = [record_call(t, {"q": "trebuchet"}) for t in (SEARCH, "shell", "delegate")]
    assert explain(s).counts["distinct"] == 3


def test_progress_reads_as_a_big_task():
    d = explain(session(DISTINCT_13[:3], progressing=0.9, looping=0.1, stuck=0.1))
    assert "It was still making progress; the task may simply be bigger than 50 steps." in d.text


def test_stuck_reads_as_stuck():
    s = session(DISTINCT_13[:3], stuck=0.9, looping=0.2, progressing=0.1)
    assert "It seemed to be stuck." in explain(s).text
    halted = explain(s, "halt").text
    assert halted.startswith("ZenBot was paused because it seemed to be stuck.")
    assert "going in circles" not in halted and halted.count("stuck") == 1


def test_halt_and_halt_wrap_up_openings():
    s = session(DISTINCT_13[:3], looping=0.9)
    halted = explain(s, "halt").text
    assert halted.startswith("ZenBot was paused because it seemed to be going in circles. It searched the web")
    assert halted.count("going in circles") == 1
    assert explain(s, "halt_wrap_up").text.startswith(
        "ZenBot was paused because it seemed to be going in circles, and you asked for its best answer.")


def test_no_calls_and_no_reading_is_one_sentence():
    d = explain(session())
    assert d.text == "ZenBot used all 50 of its steps without finishing."
    assert d.counts == {"steps": 50, "calls": 0, "distinct": 0, "repeated": 0, "nudges": 0}


def test_an_unknown_tool_reads_by_name():
    assert "It used weird.tool 3 times." in explain(session(DISTINCT_13[:3], tool="weird.tool")).text


def test_once_and_counts_words():
    assert "It searched the web once." in explain(session(DISTINCT_13[:1])).text
    assert "It searched the web twice." in explain(session(DISTINCT_13[:2])).text
    assert "It was told once to try something different." in explain(session(nudges=1)).text
    assert "It was told 3 times to try something different." in explain(session(nudges=3)).text


def test_words_are_the_argument_values_only():
    record = record_call("shell", {"command": "Find  *.PDF!", "opts": {"depth": 2, "deep": True, "x": None}})
    assert set(record.words) == {"find", "pdf", "2"}


def test_a_secret_in_an_argument_is_masked():
    exclusion.register_secret_value("sk-secret-123456789")
    record = record_call("shell", {"command": "curl -H key:sk-secret-123456789 example.com"})
    assert "sk-secret" not in record.quote and "[redacted" in record.quote
    assert "123456789" not in record.words


def test_a_secret_across_the_cut_is_masked_before_cutting():
    exclusion.register_secret_value("hunter2-hunter2-hunter2")
    record = record_call("shell", {"command": "a" * 50 + " hunter2-hunter2-hunter2"})
    assert "hunter2" not in record.quote and len(record.quote) <= 60


def test_a_huge_nested_argument_is_cut_short():
    record = record_call("files.write_file", {"a": {"b": ["x" * 10_000]}})
    assert len(record.quote) <= 60 and record.quote.endswith("…")


def test_the_quote_is_one_line():
    assert record_call("shell", {"command": "ls\n  -la\u2028plans"}).quote == "ls -la plans"


def test_the_session_reports_a_halt_and_a_cut_but_not_the_call_record():
    s = session(["x"])
    d = s.to_dict()
    assert d["halted"] is False and d["cut_short"] == ""
    assert not {"calls", "supervision", "wrap_up", "wrap_up_requested"} & set(d)
    assert s.wrap_up is True and s.wrap_up_requested is False
