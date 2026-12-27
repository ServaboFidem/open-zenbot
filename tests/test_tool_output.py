"""Tests for src.harness.tool_output and its integration with ToolRunner, TaskLoop, and Harness."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

from src.harness import tool_paths
from src.harness.api import Harness
from src.harness.approvals import ApprovalStore
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.harness.loop import SessionState, TaskLoop
from src.harness.tool_output import (
    RECALL_MAX_CHARS,
    RECALL_MIN_CHARS,
    RECALL_TOOL,
    SPILL_ID_RE,
    ToolOutputStore,
    clean_noise,
    compact_format,
    is_compactable,
    process_tool_output,
    resolve_tokrim,
    run_tokrim_pipe,
    smart_truncate,
    spill_dir,
)
from src.harness.tools import OUTPUT_CAP, ToolCall, ToolRunner
from src.memory.exclusion import ExclusionFilter
from src.memory.ledger import Ledger, ledger_path_for
from src.skills.catalog import Catalog

from .conftest import ScriptedProvider, completion


# -- clean_noise ----------------------------------------------------------------------------------------------


def test_clean_noise_strips_ansi_progress_trailing_ws_blanks_and_repeats():
    raw = (
        "\x1b[32mOK\x1b[0m   \r\n"
        "\x1b]0;Window Title\x07title line\t \r\n"
        "\x1bMafter esc\n"
        "downloading 10%\rdownloading 50%\rdownloading 100%\n"
        "\r\r\n"
        "gap before\n\n\n\n\ngap after\n"
        "same3\nsame3\nsame3\n"
        "same5\nsame5\nsame5\nsame5\nsame5\n"
        "end"
    )
    cleaned = clean_noise(raw)
    assert cleaned == (
        "OK\n"
        "title line\n"
        "after esc\n"
        "downloading 100%\n"
        "\n"
        "gap before\n"
        "\n"
        "gap after\n"
        "same3\nsame3\nsame3\n"
        "same5\n"
        "[... repeated 4 more times]\n"
        "end"
    )


# -- compact_format -------------------------------------------------------------------------------------------


def test_compact_format_elides_lockfile_diff_but_keeps_code_diff():
    diff = (
        "diff --git a/src/app.py b/src/app.py\n"
        "--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\n-old\n+new\n"
        "diff --git a/package-lock.json b/package-lock.json\n"
        "--- a/package-lock.json\n+++ b/package-lock.json\n@@ -1,5 +1,5 @@\n"
        + "".join(f"+  \"k{i}\": {i},\n" for i in range(40))
    )
    out, lossy = compact_format(diff, tool_name="shell", cap=50_000, allow_lossy=True)
    assert lossy is True
    assert "diff --git a/src/app.py b/src/app.py" in out
    assert "-old\n+new" in out
    assert "[diff omitted for lockfile: package-lock.json" in out
    assert '"k39": 39' not in out


def test_compact_format_strips_html_noise():
    script_body = "var x = 1;\n" * 40
    style_body = ".a { color: red; }\n" * 30
    svg_body = "<path d='M0 0 L10 10'/>" * 20
    html = (
        "<!DOCTYPE html><html><head>"
        f"<style>{style_body}</style>"
        f"<script>{script_body}</script>"
        "</head><body><!-- secret comment --><h1>Hello</h1>"
        f"<svg>{svg_body}</svg>"
        "<p>Real content</p></body></html>"
    )
    out, lossy = compact_format(html, tool_name="hound.fetch", cap=50_000, allow_lossy=True)
    assert lossy is True
    assert "<h1>Hello</h1>" in out and "<p>Real content</p>" in out
    assert "<script" not in out and "<style" not in out and "<svg" not in out
    assert "secret comment" not in out


def test_compact_format_strips_large_base64_data_uri():
    blob = "A" * 1_200
    text = f"prefix data:image/png;base64,{blob} suffix"
    out, lossy = compact_format(text, tool_name="shell", cap=500, allow_lossy=True)
    assert lossy is True
    assert "[base64 data omitted:" in out
    assert blob not in out
    assert "prefix " in out and " suffix" in out


def test_compact_format_compacts_large_json():
    payload = {
        "items": [{"id": i, "text": "x" * 1_500} for i in range(20)],
        "wide": {f"k{i}": i for i in range(60)},
    }
    raw = json.dumps(payload)
    out, lossy = compact_format(raw, tool_name="exa.search", cap=5_000, allow_lossy=True)
    assert lossy is True
    assert len(out) < len(raw)
    assert "more items omitted" in out
    assert "__omitted_keys__" in out
    assert "truncated" in out
    json.loads(out)  # remains valid JSON


# -- verbatim vs compactable ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tool_name", "group"),
    [
        ("files.read_file", "files"),
        ("music_search", "music"),
        ("discover_events", "discover"),
        ("sonos_say", "sonos"),
        ("image.generate", "image"),
        ("delegate", None),
        ("attach_file", None),
        ("invite_to_room", None),
        ("learn_page", None),
        ("design_add_image", None),
        ("design_set_text", None),
        ("design_set_image", None),
        (RECALL_TOOL, None),
    ],
)
def test_verbatim_tools_are_untouched_under_cap(tool_name: str, group: str | None):
    assert is_compactable(tool_name, group) is False
    noisy = "\x1b[31mred\x1b[0m\n\n\n\n" + ("dup\n" * 6) + "<html><script>alert(1)</script></html>"
    assert len(noisy) < OUTPUT_CAP
    assert process_tool_output(noisy, tool_name=tool_name, group=group, cap=OUTPUT_CAP) == noisy


# -- smart_truncate -------------------------------------------------------------------------------------------


def test_smart_truncate_keeps_head_middle_errors_and_tail_for_compactable():
    head = "START_HEADER_LINE\n" + ("ok setup line\n" * 40)
    middle = ("normal output line " + "a" * 40 + "\n") * 200
    middle += "FATAL: database connection refused on port 5432\n"
    middle += ("more normal line " + "b" * 40 + "\n") * 200
    tail = "FINAL_SUMMARY_LINE\n[exit 1]"
    full = head + middle + tail
    cap = 2_000
    out = smart_truncate(full, cap=cap, keep_errors=True)
    assert len(out) <= cap
    assert "START_HEADER_LINE" in out
    assert "FATAL: database connection refused" in out
    assert "FINAL_SUMMARY_LINE" in out and "[exit 1]" in out
    assert "error highlights from middle" in out


def test_smart_truncate_keeps_head_and_tail_for_verbatim():
    head = "Folder: /vault/delegated/job-1\nChanged: a.py, b.py\n"
    body = ("detail line " * 10 + "\n") * 200
    tail = "TAIL_MARKER_DONE"
    full = head + body + tail
    cap = 1_500
    out = smart_truncate(full, cap=cap, keep_errors=False)
    assert len(out) <= cap
    assert "Folder: /vault/delegated/job-1" in out
    assert "TAIL_MARKER_DONE" in out
    assert "error highlights" not in out


def test_smart_truncate_tiny_cap():
    assert len(smart_truncate("x" * 500, cap=50, keep_errors=True)) == 50
    assert smart_truncate("short", cap=50, keep_errors=True) == "short"


# -- ToolOutputStore ------------------------------------------------------------------------------------------


def test_store_redacts_secrets_and_enforces_max_spill_bytes(tmp_path: Path):
    filt = ExclusionFilter()
    filt.register_secret_value("super-secret-value-123")
    vault = tmp_path / "vault"
    store = ToolOutputStore(spill_dir(vault), redactor=filt, max_spill_bytes=500)
    assert store.root == ledger_path_for(vault) / "tool-output"

    raw = (
        "token=super-secret-value-123\n"
        "openai=sk-abcdefghijklmnopqrstuvwxyz\n"
        + ("é" * 400)
    )
    rec = store.save(raw, tool="shell", bot_id="b1", session_id="s1")
    assert SPILL_ID_RE.fullmatch(rec.id)
    assert rec.truncated_spill is True
    data = rec.path.read_bytes()
    assert len(data) <= 500
    text = data.decode("utf-8")  # valid UTF-8 boundary
    assert "super-secret-value-123" not in text
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in text
    assert "[redacted:registered-secret]" in text
    assert "[redacted:openai-style-key]" in text
    assert "[spill truncated at 500 bytes]" in text


def test_store_read_modes_and_clamping(tmp_path: Path):
    store = ToolOutputStore(tmp_path / "spills")
    lines = [f"line-{i}" for i in range(1, 31)]
    lines[11] = "ValueError: bad widget"
    lines[24] = "needle [unclosed here"
    rec = store.save("\n".join(lines), tool="shell")

    r_range = store.read(rec.id, start_line=3, end_line=5)
    assert "lines 3-5 of 30" in r_range
    assert "L3: line-3" in r_range and "L5: line-5" in r_range and "L6:" not in r_range
    assert "start_line=6" in r_range

    r_past = store.read(rec.id, start_line=99)
    assert "past end" in r_past

    r_tail = store.read(rec.id, tail=3)
    assert "last 3 line(s) of 30" in r_tail
    assert "L28: line-28" in r_tail and "L30: line-30" in r_tail and "L27:" not in r_tail

    r_err = store.read(rec.id, errors=True, context=1)
    assert "1 error line(s)" in r_err
    assert "L11: line-11" in r_err and "L12: ValueError: bad widget" in r_err and "L13: line-13" in r_err

    # Regex and invalid-regex literal fallback
    r_rx = store.read(rec.id, query=r"line-(2|3)$", context=0)
    assert "2 match(es)" in r_rx and "L2: line-2" in r_rx and "L3: line-3" in r_rx
    r_lit = store.read(rec.id, query="[unclosed", context=0)
    assert "1 match(es)" in r_lit and "L25: needle [unclosed here" in r_lit
    r_zero = store.read(rec.id, query="nonexistent-xyz")
    assert "0 matches" in r_zero

    # JSON path mode
    jrec = store.save(json.dumps({"items": [{"name": "first"}, {"name": "second"}], "n": 42}), tool="exa.search")
    assert '"first"' in store.read(jrec.id, json_path="items[0].name")
    assert "not found" in store.read(jrec.id, json_path="items[9].name")
    assert "not found" in store.read(jrec.id, json_path="missing.key")
    assert "not valid JSON" in store.read(rec.id, json_path="items[0]")

    # max_chars clamping
    big_rec = store.save("\n".join(f"row {i} " + "x" * 100 for i in range(500)), tool="shell")
    r_min = store.read(big_rec.id, max_chars=10)
    assert len(r_min) <= RECALL_MIN_CHARS
    r_max = store.read(big_rec.id, max_chars=999_999)
    assert len(r_max) <= RECALL_MAX_CHARS


@pytest.mark.parametrize("bad_id", ["../secret", "short", "zzzzzzzzzzzzzzzz", "/etc/passwd", "0" * 17, ""])
def test_store_rejects_invalid_ids(tmp_path: Path, bad_id: str):
    store = ToolOutputStore(tmp_path / "spills")
    assert "Invalid output id" in store.read(bad_id)


def test_store_missing_id_and_symlink_refusal(tmp_path: Path):
    store = ToolOutputStore(tmp_path / "spills")
    store.root.mkdir(parents=True)
    missing_id = "0123456789abcdef"
    assert "No saved output found" in store.read(missing_id)

    secret = tmp_path / "secret.txt"
    secret.write_text("top secret", encoding="utf-8")
    link = store.root / f"{'fedcba9876543210'}.txt"
    try:
        link.symlink_to(secret)
    except OSError:
        pytest.skip("symlinks unavailable on this platform/user")
    out = store.read("fedcba9876543210")
    assert "No saved output found" in out
    assert "top secret" not in out


def test_store_sweep_ttl_tmp_limits_and_symlinks(tmp_path: Path):
    store = ToolOutputStore(tmp_path / "spills", ttl_s=100, max_files=2, max_total_bytes=100)
    store.root.mkdir(parents=True)
    now = 10_000.0

    # Expired spill
    expired = store.root / "0000000000000001.txt"
    expired.write_text("old", encoding="utf-8")
    os.utime(expired, (now - 200, now - 200))

    # Stale and fresh .tmp
    stale_tmp = store.root / "0000000000000002.tmp"
    stale_tmp.write_text("stale", encoding="utf-8")
    os.utime(stale_tmp, (now - 400, now - 400))
    fresh_tmp = store.root / "0000000000000003.tmp"
    fresh_tmp.write_text("fresh", encoding="utf-8")
    os.utime(fresh_tmp, (now - 10, now - 10))

    # 3 valid files; max_files=2 keeps the newest 2
    f1 = store.root / "0000000000000011.txt"
    f2 = store.root / "0000000000000012.txt"
    f3 = store.root / "0000000000000013.txt"
    for idx, f in enumerate((f1, f2, f3), start=1):
        f.write_text("x" * 30, encoding="utf-8")
        os.utime(f, (now - 40 + idx * 10, now - 40 + idx * 10))

    # Symlink should be skipped
    target = tmp_path / "outside.txt"
    target.write_text("keep", encoding="utf-8")
    link = store.root / "0000000000000099.txt"
    has_link = False
    try:
        link.symlink_to(target)
        has_link = True
    except OSError:
        pass

    removed = store.sweep(now=now)
    assert removed == 3
    assert not expired.exists() and not stale_tmp.exists() and not f1.exists()
    assert fresh_tmp.exists() and f2.exists() and f3.exists()
    if has_link:
        assert link.is_symlink() and target.exists()

    # Now verify max_total_bytes trimming (30 + 30 + 80 = 140 > 100, so f2 and f3 are both evicted)
    f4 = store.root / "0000000000000014.txt"
    f4.write_text("y" * 80, encoding="utf-8")
    os.utime(f4, (now, now))
    removed2 = store.sweep(now=now)
    assert removed2 == 2
    assert not f2.exists() and not f3.exists() and f4.exists()


# -- ToolRunner, TaskLoop, and Harness integration ------------------------------------------------------------


async def test_standalone_tool_runner_has_no_recall_tool_and_head_tail_truncates(tmp_path: Path):
    runner = ToolRunner(tmp_path, output_cap=500)
    assert {s.name for s in runner.specs(groups=set())} == {"shell"}

    runner.register("noisy", "n", {"type": "object"}, lambda: "HEAD\n" + ("mid\n" * 400) + "TAIL")
    res = await runner.run(ToolCall("c1", "noisy", {}))
    assert res.ok and len(res.output) <= 500
    assert "HEAD" in res.output and "TAIL" in res.output
    assert "showing head and tail" in res.output
    assert RECALL_TOOL not in res.output


async def test_tool_runner_spills_recalls_and_does_not_respill_recall(tmp_path: Path):
    store = ToolOutputStore(tmp_path / "spills")
    runner = ToolRunner(tmp_path, output_store=store, output_cap=600)
    store.register(runner)

    big = "START\n" + "\n".join(f"row {i:03d}" + (" SPECIAL_ERROR_HERE" if i == 150 else "") for i in range(300)) + "\nEND"
    runner.register("noisy", "n", {"type": "object"}, lambda: big)
    res = await runner.run(ToolCall("c1", "noisy", {}))
    assert res.ok and len(res.output) <= 600
    m = re.search(r"id: ([0-9a-f]{16})", res.output)
    assert m is not None
    spill_id = m.group(1)

    files_before = list(store.root.glob("*.txt"))
    assert len(files_before) == 1

    recalled = await runner.run(ToolCall("c2", RECALL_TOOL, {"id": spill_id, "query": "SPECIAL_ERROR_HERE", "context": 1}))
    assert recalled.ok
    assert "SPECIAL_ERROR_HERE" in recalled.output
    assert len(list(store.root.glob("*.txt"))) == 1  # recall never re-spills


async def test_shell_lossy_compaction_under_cap_spills_with_note(tmp_path: Path):
    store = ToolOutputStore(tmp_path / "spills")
    runner = ToolRunner(tmp_path, output_store=store, output_cap=20_000)
    store.register(runner)

    diff = (
        "diff --git a/a.py b/a.py\n+ok\n"
        "diff --git a/uv.lock b/uv.lock\n"
        + "".join(f"+pkg-{i} = '1.0.{i}'\n" for i in range(250))
    )
    assert 4_000 < len(diff) < 20_000
    # Call process_tool_output directly for tool_name="shell" so we stay hermetic (no subprocess needed).
    out = process_tool_output(
        diff,
        tool_name="shell",
        group=None,
        cap=20_000,
        store=store,
        recall_available=True,
    )
    assert "[diff omitted for lockfile: uv.lock" in out
    assert "full output saved (id:" in out
    assert len(list(store.root.glob("*.txt"))) == 1


async def test_task_loop_spill_then_recall_and_closed_bot_wall(tmp_path: Path):
    store = ToolOutputStore(tmp_path / "spills")
    runner = ToolRunner(tmp_path, output_store=store, output_cap=600)
    store.register(runner)

    payload = json.dumps({"items": [{"name": f"item-{i}", "desc": "d" * 200} for i in range(20)]})
    runner.register("fetch", "fetch", {"type": "object"}, lambda: payload, group="web")

    def make_recall_call(seen_messages):
        tool_msg = next(m for m in seen_messages if m.role == "tool")
        m = re.search(r"id: ([0-9a-f]{16})", tool_msg.content)
        assert m is not None
        return m.group(1)

    class DynamicProvider(ScriptedProvider):
        async def complete(self, messages, *, tools=None, model=None, session_id=None):
            if len(self.calls) == 1:
                sid = make_recall_call(messages)
                self.script[0] = completion(calls=[("c2", RECALL_TOOL, {"id": sid, "json_path": "items[12].name"})])
            return await super().complete(messages, tools=tools, model=model, session_id=session_id)

    provider = DynamicProvider([
        completion(calls=[("c1", "fetch", {})]),
        completion("placeholder"),
        completion("Found item-12."),
    ])
    ledger = Ledger(tmp_path / "vault")
    loop = TaskLoop(provider, ledger, ApprovalStore(), runner, max_steps=5)
    s = await loop.run(Bot(name="Helper", role="r"), "find item 12")
    assert s.state == SessionState.done and s.result == "Found item-12."
    recall_result = provider.calls[2][-1].content
    assert '"item-12"' in recall_result

    # Closed bot cannot see or invoke read_tool_output
    closed_bot = Bot(name="Closed", role="r", mcps=["web"], closed=True)
    closed_provider = ScriptedProvider([
        completion(calls=[("c1", RECALL_TOOL, {"id": "0123456789abcdef"})]),
        completion("blocked"),
    ])
    closed_loop = TaskLoop(closed_provider, ledger, ApprovalStore(), runner, max_steps=5)
    s_closed = await closed_loop.run(closed_bot, "try recall")
    assert s_closed.state == SessionState.done
    assert "not available to this bot" in closed_provider.calls[1][-1].content
    assert RECALL_TOOL not in [sp.name for sp in runner.specs({"web"}, builtins=False)]


def test_harness_wires_output_store_and_preserves_across_rebind(tmp_path: Path):
    vault = tmp_path / "vault"
    cfg = HarnessConfig(vault_root=vault)
    ledger = Ledger(vault)
    h = Harness(cfg, ScriptedProvider([]), ledger, Catalog())
    assert h.output_store is not None
    assert h.output_store.root == spill_dir(vault)
    assert h.output_store.redactor is ledger.filter
    assert h.tools is not None and h.tools.output_store is h.output_store
    assert RECALL_TOOL in h.tools.names()

    store_before = h.output_store
    tools_before = h.tools
    h.rebind(ScriptedProvider([]), None)
    assert h.output_store is store_before
    assert h.tools is tools_before
    assert RECALL_TOOL in h.tools.names()


# -- Bot prompt hint and optional Tokrim (tkr) integration ----------------------------------------------------


def _make_fake_tkr(d: Path, script_py: str, stem: str = "tkr") -> Path:
    d.mkdir(parents=True, exist_ok=True)
    py_file = d / f"{stem}_impl.py"
    py_file.write_text(script_py, encoding="utf-8")
    if sys.platform == "win32":
        wrapper = d / f"{stem}.bat"
        wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{py_file}" %*\r\n', encoding="utf-8")
    else:
        wrapper = d / stem
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py_file}" "$@"\n', encoding="utf-8")
        wrapper.chmod(0o755)
    return wrapper


def test_bot_base_prompt_hints_read_tool_output_only_for_open_bots():
    open_bot = Bot(name="Helper", role="r")
    assert RECALL_TOOL in open_bot.base_prompt()
    closed_bot = Bot(name="Closed", role="r", closed=True)
    assert RECALL_TOOL not in closed_bot.base_prompt()


def test_run_tokrim_pipe_isolates_env_strips_raw_footer_and_fails_open(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-should-never-leak-1234567890")
    record = tmp_path / "seen_env.json"
    fake_tkr = _make_fake_tkr(
        tmp_path / "bin",
        f"""
import json, os, sys
if sys.argv[1:] == ["--version"]:
    print("tkr 1.31.2")
    raise SystemExit(0)
data = sys.stdin.read()
open({str(record)!r}, "w", encoding="utf-8").write(json.dumps({{
    "argv": sys.argv[1:],
    "has_key": "OPENROUTER_API_KEY" in os.environ,
    "spill": os.environ.get("TOKRIM_SPILL_DIR"),
    "home": os.environ.get("HOME"),
    "max_bytes": os.environ.get("TOKRIM_MAX_BYTES"),
    "cwd": os.getcwd(),
}}))
sys.stdout.write("[tkr: omitted lockfile diff uv.lock (50 lines)]\\nkept\\n")
sys.stdout.write("[tkr: compacted 5KB -> 50B | raw: C:\\\\tmp\\\\pipe-abc.raw | grep/read raw if missing]\\n")
""",
    )
    out = run_tokrim_pipe("diff --git a/uv.lock b/uv.lock\n" + "x" * 200, tkr_path=str(fake_tkr), max_bytes=2048)
    assert out == "[tkr: omitted lockfile diff uv.lock (50 lines)]\nkept\n"
    assert "raw:" not in out and "pipe-abc.raw" not in out

    seen = json.loads(record.read_text(encoding="utf-8"))
    assert seen["argv"] == ["pipe"]
    assert seen["has_key"] is False
    assert seen["max_bytes"] == "2048"
    assert seen["spill"] == seen["home"] == seen["cwd"]

    fail_tkr = _make_fake_tkr(tmp_path / "fail", "import sys; sys.exit(2)\n")
    assert run_tokrim_pipe("hello", tkr_path=str(fail_tkr), max_bytes=2048) is None
    assert run_tokrim_pipe("hello", tkr_path=str(tmp_path / "missing-tkr"), max_bytes=2048) is None

    slow_tkr = _make_fake_tkr(tmp_path / "slow", "import time; time.sleep(5)\n")
    assert run_tokrim_pipe("hello", tkr_path=str(slow_tkr), max_bytes=2048, timeout=0.2) is None


def test_process_tool_output_uses_tokrim_with_log_retry_fallback_and_verbatim_skip(tmp_path: Path):
    store = ToolOutputStore(tmp_path / "spills")
    log_calls: list[list[str]] = []
    fake_tkr = _make_fake_tkr(
        tmp_path / "bin",
        f"""
import sys
args = sys.argv[1:]
data = sys.stdin.read()
open({str(tmp_path / 'calls.log')!r}, "a", encoding="utf-8").write(" ".join(args) + "\\n")
if args == ["pipe", "--log"]:
    sys.stdout.write("LOG_COMPACTED\\n")
elif "TRIGGER_FAIL" in data:
    raise SystemExit(1)
elif "TRIGGER_NO_SHRINK" in data:
    sys.stdout.write(data)
else:
    sys.stdout.write("TKR_SHORT\\n")
""",
    )
    # 1. Oversized shell output where auto mode does not shrink retries with --log and spills raw text.
    big_log = "TRIGGER_NO_SHRINK\n" + "".join(
        f"2026-01-01 INFO worker-{i % 3} processed request id={i}\n" for i in range(60)
    )
    out = process_tool_output(
        big_log,
        tool_name="shell",
        group=None,
        cap=500,
        store=store,
        recall_available=True,
        tokrim_path=lambda: str(fake_tkr),
    )
    assert "LOG_COMPACTED" in out and "full output saved (id:" in out
    assert (tmp_path / "calls.log").read_text(encoding="utf-8").splitlines() == ["pipe", "pipe --log"]

    # 2. Failure in tkr falls back cleanly to built-in Python compaction.
    big_fail = (
        "TRIGGER_FAIL\n"
        + "<html><script>"
        + "".join(f"var a{i}={i};\n" for i in range(60))
        + "</script><p>Kept</p></html>"
    )
    out_fail = process_tool_output(
        big_fail,
        tool_name="hound.fetch",
        group="hound",
        cap=500,
        store=store,
        recall_available=True,
        tokrim_path=lambda: str(fake_tkr),
    )
    assert "<p>Kept</p>" in out_fail and "<script" not in out_fail

    # 3. Verbatim tools never invoke tokrim_path.
    def boom():
        log_calls.append(["called"])
        raise AssertionError("tokrim_path must not be called for verbatim tools")

    for tname, grp in (("files.read_file", "files"), ("delegate", None), ("music_search", "music"), (RECALL_TOOL, None)):
        process_tool_output("x" * 1_000, tool_name=tname, group=grp, cap=500, tokrim_path=boom)
    assert log_calls == []


def test_harness_tokrim_disabled_env_and_real_tokrim_marker(tmp_path: Path, monkeypatch):
    vault = tmp_path / "vault"
    monkeypatch.setenv("ZEN_TOKRIM", "0")
    cfg = HarnessConfig(vault_root=vault)
    assert cfg.tokrim_enabled is False
    h = Harness(cfg, ScriptedProvider([]), Ledger(vault), Catalog())
    assert h.tools is not None and h.tools.tokrim_path is None


@pytest.mark.real_tokrim
def test_real_tokrim_marker_resolves_saved_fake_tkr(tmp_path: Path):
    vault = tmp_path / "vault"
    fake_tkr = _make_fake_tkr(tmp_path / "bin", "print('tkr 1.31.2')\n")
    tool_paths.save(vault, "tokrim", str(fake_tkr))
    assert resolve_tokrim(vault) == tool_paths.canonical(str(fake_tkr))
    cfg = HarnessConfig(vault_root=vault, tokrim_enabled=True)
    h = Harness(cfg, ScriptedProvider([]), Ledger(vault), Catalog())
    assert h.tools is not None and h.tools.tokrim_path is not None
    assert h.tools.tokrim_path() == tool_paths.canonical(str(fake_tkr))
