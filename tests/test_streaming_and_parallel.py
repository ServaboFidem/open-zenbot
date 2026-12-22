"""Tests for provider SSE token streaming, parallel tool execution in TaskLoop, and live token SSE events."""

from __future__ import annotations

import asyncio
import json
import ssl
from pathlib import Path
from typing import Any

import httpx
import pytest

from src.harness.approvals import ApprovalStore
from src.harness.bot import Bot
from src.harness.loop import SessionState, TaskLoop
from src.harness.tools import ToolRunner
from src.memory.ledger import Kind, Ledger
from src.providers.interface import (
    Completion,
    Message,
    ProviderAuthError,
    ProviderUnavailable,
    ToolCall,
    ToolSpec,
    Usage,
)
from src.providers.openrouter import OpenRouterProvider
from src.providers.secrets import Secret
from src.skills.loader import Skill


def _sse_body(chunks: list[dict[str, Any]], *, done: bool = True) -> bytes:
    lines = [": openrouter keepalive\n\n"]
    for c in chunks:
        lines.append(f"data: {json.dumps(c)}\n\n")
    if done:
        lines.append("data: [DONE]\n\n")
    return "".join(lines).encode("utf-8")


# -- Provider streaming ---------------------------------------------------


async def test_openrouter_complete_stream_text_and_usage():
    chunks = [
        {"model": "test/model", "choices": [{"delta": {"reasoning": "think "}}]},
        {"model": "test/model", "choices": [{"delta": {"content": "Hello"}}]},
        {"model": "test/model", "choices": [{"delta": {"content": ", world!"}}]},
        {
            "model": "test/model",
            "choices": [{"delta": {}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": 12,
                "completion_tokens": 4,
                "cost": 0.0005,
                "prompt_tokens_details": {"cached_tokens": 5},
            },
        },
    ]

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        assert body["stream"] is True
        return httpx.Response(200, content=_sse_body(chunks), headers={"content-type": "text/event-stream"})

    p = OpenRouterProvider(Secret("sk-test"), model="test/model", transport=httpx.MockTransport(handler))
    deltas: list[str] = []
    comp = await p.complete_stream([Message("user", "hi")], on_delta=deltas.append)
    await p.aclose()

    assert deltas == ["Hello", ", world!"]
    assert comp.message.content == "Hello, world!"
    assert comp.reasoning == "think "
    assert comp.finish_reason == "stop"
    assert comp.usage.prompt_tokens == 12
    assert comp.usage.completion_tokens == 4
    assert comp.usage.cached_tokens == 5
    assert comp.usage.cost == 0.0005


async def test_openrouter_complete_stream_tool_calls_reassembly():
    chunks = [
        {
            "model": "test/model",
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {"index": 0, "id": "call_1", "type": "function", "function": {"name": "files__read", "arguments": '{"path":'}},
                        ]
                    }
                }
            ],
        },
        {
            "model": "test/model",
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {"index": 0, "function": {"arguments": '"a.txt"}'}},
                            {"index": 1, "id": "call_2", "type": "function", "function": {"name": "files__read", "arguments": '{"path":"b.txt"}'}},
                        ]
                    }
                }
            ],
        },
        {"model": "test/model", "choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
    ]

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=_sse_body(chunks), headers={"content-type": "text/event-stream"})

    p = OpenRouterProvider(Secret("sk-test"), model="test/model", transport=httpx.MockTransport(handler))
    tools = [ToolSpec("files.read", "read a file", {"type": "object"})]
    comp = await p.complete_stream([Message("user", "read both")], tools=tools)
    await p.aclose()

    assert comp.finish_reason == "tool_calls"
    assert len(comp.message.tool_calls) == 2
    assert comp.message.tool_calls[0] == ToolCall("call_1", "files.read", {"path": "a.txt"})
    assert comp.message.tool_calls[1] == ToolCall("call_2", "files.read", {"path": "b.txt"})


async def test_openrouter_complete_stream_images_refused_fallback():
    calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(422, json={"error": {"message": "images not supported"}})
        return httpx.Response(
            200,
            content=_sse_body([{"choices": [{"delta": {"content": "no vision"}, "finish_reason": "stop"}]}]),
            headers={"content-type": "text/event-stream"},
        )

    p = OpenRouterProvider(Secret("sk-test"), model="test/model", transport=httpx.MockTransport(handler))
    deltas: list[str] = []
    comp = await p.complete_stream([Message("user", "see?", images=["data:image/png;base64,AAAA"])], on_delta=deltas.append)
    await p.aclose()

    assert calls == 2
    assert comp.images_dropped is True
    assert comp.message.content == "no vision"
    assert deltas == ["no vision"]


async def test_openrouter_complete_stream_handles_json_response_fallback():
    """Servers (or mocks) that ignore `stream: true` and reply with `application/json` still parse cleanly."""
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "test/model",
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "plain json"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2},
            },
        )

    p = OpenRouterProvider(Secret("sk-test"), model="test/model", transport=httpx.MockTransport(handler))
    deltas: list[str] = []
    comp = await p.complete_stream([Message("user", "hi")], on_delta=deltas.append)
    await p.aclose()

    assert comp.message.content == "plain json"
    assert deltas == ["plain json"]
    assert comp.usage.prompt_tokens == 5


async def test_openrouter_complete_stream_error_mapping():
    def auth_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad key"})

    p1 = OpenRouterProvider(Secret("sk-bad"), model="test/model", transport=httpx.MockTransport(auth_handler))
    with pytest.raises(ProviderAuthError):
        await p1.complete_stream([Message("user", "hi")])
    await p1.aclose()

    def ssl_handler(req: httpx.Request) -> httpx.Response:
        raise ssl.SSLError("bad record mac")

    p2 = OpenRouterProvider(Secret("sk-test"), model="test/model", transport=httpx.MockTransport(ssl_handler))
    with pytest.raises(ProviderUnavailable) as exc:
        await p2.complete_stream([Message("user", "hi")])
    assert exc.value.cause == "network"
    await p2.aclose()


# -- TaskLoop parallel tool execution & streaming -------------------------


class _ScriptedStreamingProvider:
    kind = "fake-stream"

    def __init__(self, turns: list[Completion], chunks: list[str] | None = None) -> None:
        self.turns = list(turns)
        self.chunks = chunks or []
        self.stream_calls = 0

    async def complete(self, messages, *, tools=None, model=None, session_id=None) -> Completion:
        return self.turns.pop(0)

    async def complete_stream(self, messages, *, tools=None, model=None, session_id=None, on_delta=None) -> Completion:
        self.stream_calls += 1
        comp = self.turns.pop(0)
        if on_delta is not None and comp.message.content:
            for piece in (self.chunks or [comp.message.content]):
                on_delta(piece)
        return comp

    async def probe(self) -> bool:
        return True


async def test_task_loop_runs_approval_free_tools_in_parallel_preserving_order(tmp_path: Path):
    both_started = asyncio.Event()
    active = 0
    max_concurrent = 0

    async def slow_tool(label: str) -> str:
        nonlocal active, max_concurrent
        active += 1
        max_concurrent = max(max_concurrent, active)
        if active >= 2:
            both_started.set()
        # Would time out if tools ran sequentially!
        await asyncio.wait_for(both_started.wait(), timeout=1.0)
        await asyncio.sleep(0.01)
        active -= 1
        return f"result:{label}"

    tools = ToolRunner(tmp_path)
    tools.register("echo_slow", "slow echo", {"type": "object", "properties": {"label": {"type": "string"}}}, slow_tool)

    provider = _ScriptedStreamingProvider(
        [
            Completion(
                Message(
                    "assistant",
                    "",
                    tool_calls=[
                        ToolCall("c1", "echo_slow", {"label": "first"}),
                        ToolCall("c2", "echo_slow", {"label": "second"}),
                        ToolCall("c3", "echo_slow", {"label": "third"}),
                    ],
                ),
                "tool_calls",
                "fake",
                Usage(),
            ),
            Completion(Message("assistant", "all done"), "stop", "fake", Usage()),
        ],
        chunks=["all ", "done"],
    )

    deltas: list[tuple[str, str, str]] = []
    ledger = Ledger(tmp_path / "vault")
    loop = TaskLoop(
        provider,
        ledger,
        ApprovalStore(),
        tools,
        max_parallel_tools=4,
        on_delta=lambda sid, bid, text: deltas.append((sid, bid, text)),
    )
    bot = Bot(name="Worker", role="worker", id="worker")
    session = await loop.run(bot, "run 3 tools")

    assert session.state == SessionState.done
    assert session.result == "all done"
    assert max_concurrent >= 2
    assert provider.stream_calls == 2
    assert [t for _, _, t in deltas] == ["all ", "done"]

    tool_msgs = [m for m in session.messages if m.role == "tool"]
    assert [(m.tool_call_id, m.content) for m in tool_msgs] == [
        ("c1", "result:first"),
        ("c2", "result:second"),
        ("c3", "result:third"),
    ]


async def test_task_loop_keeps_approval_gated_calls_sequential_and_ordered(tmp_path: Path):
    tools = ToolRunner(tmp_path)
    tools.register("fast", "fast tool", {"type": "object", "properties": {"x": {"type": "string"}}}, lambda x: f"fast:{x}")
    tools.register("risky", "risky tool", {"type": "object", "properties": {"x": {"type": "string"}}}, lambda x: f"risky:{x}")

    skill = Skill(
        slug="guarded",
        name="Guarded",
        use="use when testing",
        body="do stuff",
        approvals=["risky"],
    )
    approvals = ApprovalStore()
    provider = _ScriptedStreamingProvider(
        [
            Completion(
                Message(
                    "assistant",
                    "",
                    tool_calls=[
                        ToolCall("c1", "risky", {"x": "1"}),
                        ToolCall("c2", "fast", {"x": "2"}),
                        ToolCall("c3", "fast", {"x": "3"}),
                    ],
                ),
                "tool_calls",
                "fake",
                Usage(),
            ),
            Completion(Message("assistant", "finished"), "stop", "fake", Usage()),
        ]
    )

    ledger = Ledger(tmp_path / "vault")
    loop = TaskLoop(provider, ledger, approvals, tools)
    bot = Bot(name="Worker", role="worker", id="worker", skills=[skill])

    task = asyncio.create_task(loop.run(bot, "mix risky and fast"))
    for _ in range(50):
        pending = approvals.list("pending")
        if pending:
            approvals.decide(pending[0].id, True)
            break
        await asyncio.sleep(0.01)

    session = await task
    assert session.state == SessionState.done
    tool_msgs = [m for m in session.messages if m.role == "tool"]
    assert [(m.tool_call_id, m.content) for m in tool_msgs] == [
        ("c1", "risky:1"),
        ("c2", "fast:2"),
        ("c3", "fast:3"),
    ]


async def test_harness_emits_token_sse_without_polluting_ledger(tmp_path: Path):
    from src.harness.api import Harness
    from src.harness.config import HarnessConfig
    from src.skills.catalog import Catalog

    vault = tmp_path / "vault"
    vault.mkdir()
    h = Harness(HarnessConfig(vault_root=vault), None, Ledger(vault), Catalog())
    q = h.subscribe_tokens("sess-1")
    h.emit_token("sess-1", "bot-1", "Hel")
    h.emit_token("sess-1", "bot-1", "lo")
    h.emit_token("sess-2", "bot-1", "other")

    assert q.get_nowait() == "Hel"
    assert q.get_nowait() == "lo"
    assert q.empty()

    # Token deltas are ephemeral and never written to the ledger
    assert [e for e in h.ledger.tail(50) if e.kind == "token"] == []
    assert all(e.kind != Kind.turn for e in h.ledger.tail(50))

    h.unsubscribe_tokens("sess-1", q)
    assert "sess-1" not in h._token_subs
