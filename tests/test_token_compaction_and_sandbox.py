"""Tests for token-based compaction budgeting and optional OS-level shell sandboxing."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.context.compaction import CompactionConfig, Compactor, context_chars, estimate_tokens
from src.context.protected import ProtectedBlock
from src.generation.generator import Generator
from src.harness.allowed_folders import Folders
from src.harness.approvals import ApprovalStore
from src.harness.bot import Bot
from src.harness.loop import SessionState, TaskLoop
from src.harness.sandbox import SandboxError, ShellSandbox, bwrap_argv
from src.harness.tools import ToolRunner
from src.memory.ledger import Ledger
from src.providers.interface import Completion, Message, ToolCall, Usage

from .conftest import ScriptedProvider, completion


# -- Token-based compaction -----------------------------------------------


def test_estimate_tokens_calibrates_from_observed_usage():
    m1 = [Message("system", "sys"), Message("user", "a" * 400)]
    c1 = context_chars(m1)
    # No observed usage -> returns 0 (fall back to budget_chars)
    assert estimate_tokens(m1) == 0

    # Observed: c1 chars was 200 tokens (~2 chars/token, dense code/JSON)
    m2 = m1 + [Message("assistant", "b" * 200)]
    est = estimate_tokens(m2, last_prompt_tokens=200, last_prompt_chars=c1)
    assert 290 <= est <= 310  # ~200 + 200/2

    # Attached images add a conservative char/token allowance
    m_img = m1 + [Message("user", "look", images=["data:image/png;base64,AAAA"])]
    assert context_chars(m_img) > context_chars(m1) + 3000
    assert estimate_tokens(m_img, last_prompt_tokens=200, last_prompt_chars=c1) > est


async def test_compactor_triggers_on_token_budget_even_when_under_char_budget(tmp_path: Path):
    ledger = Ledger(tmp_path / "vault")
    provider = ScriptedProvider([completion("SUMMARY: dense tokens compacted")])
    cfg = CompactionConfig(budget_chars=500_000, budget_tokens=1_000, keep_recent_turns=1)
    comp = Compactor(Generator(provider), ledger, cfg)

    msgs = [
        Message("system", "sys"),
        Message("user", "goal"),
        Message("assistant", "step 1", tool_calls=[ToolCall("c1", "shell", {"command": "echo 1"})]),
        Message("tool", "out 1 " + "x" * 200, tool_call_id="c1", name="shell"),
        Message("assistant", "step 2", tool_calls=[ToolCall("c2", "shell", {"command": "echo 2"})]),
        Message("tool", "out 2 " + "y" * 200, tool_call_id="c2", name="shell"),
    ]
    block = ProtectedBlock(task="goal")

    # Under token budget and under char budget -> no compaction
    res_under = await comp.maybe_compact(msgs, block, bot_id="b", session_id="s1", prompt_tokens=800)
    assert not res_under.compacted

    # Over token budget (1500 > 1000) despite tiny char count -> compacts and records token metadata
    res_over = await comp.maybe_compact(msgs, block, bot_id="b", session_id="s2", prompt_tokens=1_500)
    assert res_over.compacted
    assert "dense tokens compacted" in res_over.summary
    entry = ledger.tail(kind="compaction", session_id="s2")[0]
    assert entry.data["prompt_tokens"] == 1_500
    assert entry.data["token_budget"] == 1_000


async def test_task_loop_triggers_token_compaction_from_context_window(tmp_path: Path):
    ledger = Ledger(tmp_path / "vault")
    # Step 1 reports 8,500 prompt_tokens against a 10,000-token context window (ratio 0.75 -> 7,500 budget)
    # Step 2 should compact before calling the model again!
    chat_provider = ScriptedProvider(
        [
            Completion(
                Message("assistant", "step 1", tool_calls=[ToolCall("c1", "ping", {})]),
                "tool_calls",
                "m",
                Usage(prompt_tokens=8_500, completion_tokens=20),
            ),
            Completion(
                Message("assistant", "step 2", tool_calls=[ToolCall("c2", "ping", {})]),
                "tool_calls",
                "m",
                Usage(prompt_tokens=8_800, completion_tokens=20),
            ),
            Completion(Message("assistant", "done"), "stop", "m", Usage(prompt_tokens=500, completion_tokens=10)),
        ]
    )
    sum_provider = ScriptedProvider([completion("SUMMARY: compacted earlier pings")])
    comp = Compactor(
        Generator(sum_provider),
        ledger,
        CompactionConfig(budget_chars=500_000, budget_tokens=0, budget_ratio=0.75, keep_recent_turns=1),
    )
    tools = ToolRunner(tmp_path)
    tools.register("ping", "ping", {"type": "object"}, lambda: "pong")
    loop = TaskLoop(
        chat_provider,
        ledger,
        ApprovalStore(),
        tools,
        compactor=comp,
        context_window_for=lambda _bot: 10_000,
    )
    bot = Bot(name="Worker", role="worker", id="worker")
    prior = [
        Message("user", "earlier ask"),
        Message("assistant", "earlier answer"),
    ]
    session = await loop.run(bot, "do work", history=prior)

    assert session.state == SessionState.done
    assert session.compactions >= 1
    assert session.result == "done"
    # Verify compaction fired BEFORE the second provider call (not deferred until the third)
    second_call_texts = " ".join(m.content for m in chat_provider.calls[1])
    assert "SUMMARY: compacted earlier pings" in second_call_texts


# -- OS Shell Sandbox -----------------------------------------------------


def test_bwrap_argv_mounts_root_ro_allows_writable_and_masks_private(tmp_path: Path):
    vault = tmp_path / "vault"
    cwd = vault / "workspace"
    ro_nested = vault / "reference"  # nested Read-Only inside writable vault
    priv_dir = tmp_path / "vault-settings"
    missing_dir = tmp_path / "does-not-exist"
    for d in (cwd, ro_nested, priv_dir):
        d.mkdir(parents=True)

    argv = bwrap_argv(
        "echo hi",
        cwd=cwd,
        writable=[vault],
        read_only=[ro_nested, missing_dir],
        private=[priv_dir],
        bwrap_bin="/usr/bin/bwrap",
        unshare_net=True,
    )

    assert argv[0] == "/usr/bin/bwrap"
    assert "--unshare-pid" in argv
    assert "--die-with-parent" in argv
    assert "--unshare-net" in argv
    assert any(argv[i : i + 2] == ["--tmpfs", "/run"] for i in range(len(argv)))
    # Both cwd and writable vault are bound read-write
    cwd_idx = next(i for i in range(len(argv)) if argv[i : i + 3] == ["--bind", str(cwd), str(cwd)])
    vault_idx = next(i for i in range(len(argv)) if argv[i : i + 3] == ["--bind", str(vault), str(vault)])
    # Nested read-only folder MUST come AFTER writable parent so it overrides write access
    ro_idx = next(i for i in range(len(argv)) if argv[i : i + 3] == ["--ro-bind", str(ro_nested), str(ro_nested)])
    priv_idx = next(i for i in range(len(argv)) if argv[i : i + 2] == ["--tmpfs", str(priv_dir)])
    assert vault_idx < ro_idx < priv_idx
    assert cwd_idx < ro_idx
    # Non-existent folder skipped
    assert str(missing_dir) not in argv
    assert argv[-4:] == ["--chdir", str(cwd), "/bin/sh", "-c", "echo hi"][-4:]


def test_bwrap_argv_fails_closed_on_absent_private_under_writable(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    absent_private = vault / "secret-dir"
    with pytest.raises(SandboxError, match="absent beneath a writable ancestor"):
        bwrap_argv("echo hi", cwd=vault, writable=[vault], read_only=[], private=[absent_private])


def test_shell_sandbox_rejects_invalid_mode(tmp_path: Path):
    folders = lambda: Folders(full=[tmp_path], read_only=[], private=[])  # noqa: E731
    with pytest.raises(ValueError, match="Invalid sandbox mode"):
        ShellSandbox(folders, mode="bwarp")


def test_shell_sandbox_status_across_modes_and_platforms(tmp_path: Path):
    folders = lambda: Folders(full=[tmp_path], read_only=[], private=[])  # noqa: E731

    s_off = ShellSandbox(folders, mode="off", platform="linux", bwrap_bin="/usr/bin/bwrap")
    assert s_off.status() == {"mode": "off", "backend": "none", "active": False, "fs_isolated": False, "net_isolated": False}

    s_linux = ShellSandbox(folders, mode="auto", platform="linux", bwrap_bin="/usr/bin/bwrap", unshare_net=True)
    assert s_linux.status() == {"mode": "auto", "backend": "bwrap", "active": True, "fs_isolated": True, "net_isolated": True}

    s_win = ShellSandbox(folders, mode="auto", platform="win32", bwrap_bin=None)
    assert s_win.status() == {"mode": "auto", "backend": "job-object", "active": True, "fs_isolated": False, "net_isolated": False}


async def test_shell_sandbox_require_fails_closed_when_bwrap_unavailable(tmp_path: Path):
    folders = lambda: Folders(full=[tmp_path], read_only=[], private=[])  # noqa: E731
    sb = ShellSandbox(folders, mode="require", platform="win32", bwrap_bin=None)
    with pytest.raises(SandboxError, match="requires Linux Bubblewrap"):
        await sb.run("echo hi", cwd=tmp_path, env={}, timeout=5.0)


async def test_tool_runner_executes_shell_through_sandbox(tmp_path: Path):
    seen: list[tuple[str, Path]] = []

    class RecordingSandbox:
        async def run(self, command: str, *, cwd: Path, env: dict[str, str], timeout: float) -> tuple[str, int | None]:
            seen.append((command, cwd))
            return "sandbox-ok", 0

    runner = ToolRunner(tmp_path, timeout=10.0, sandbox=RecordingSandbox())  # type: ignore[arg-type]
    res = await runner.run(ToolCall("c1", "shell", {"command": "echo sandbox-ok"}))
    assert res.ok
    assert res.output == "sandbox-ok"
    assert seen == [("echo sandbox-ok", tmp_path.resolve())]
