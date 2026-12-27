"""Tests for the built-in `memory_search` tool."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from src.harness.api import Harness
from src.harness.config import HarnessConfig
from src.harness.tools import ToolRunner, current_call
from src.memory.graph import SHARED, Fact, Tier, private_ns
from src.memory.ledger import Ledger
from src.memory.search_tool import TOOL_NAME, register_memory_search
from src.providers.interface import ToolCall
from src.skills.catalog import Catalog

from .conftest import ScriptedProvider


class _StubGraph:
    def __init__(self, facts: list[Fact], observations: list[str] | None = None, *, graph_error: Exception | None = None):
        self._facts = facts
        self._observations = observations or []
        self._graph_error = graph_error
        self.calls: list[tuple[str, str, list[str], int]] = []

    def search(self, query: str, namespaces: list[str], limit: int = 10):
        self.calls.append(("search", query, list(namespaces), limit))
        matched = [f for f in self._facts if f.namespace in namespaces][:limit]
        return SimpleNamespace(facts=matched, route="semantic")

    def graph_context(self, query: str, namespaces: list[str], limit: int = 12, timeout: float | None = None) -> list[str]:
        self.calls.append(("graph", query, list(namespaces), limit))
        if self._graph_error is not None:
            raise self._graph_error
        return list(self._observations[:limit])


async def test_memory_search_returns_facts_and_graph_observations_for_caller(tmp_path: Path):
    facts = [
        Fact(text="Elysium Silver is a proprietary age-hardened silver alloy.", namespace=SHARED, tier=Tier.project,
             bot_id="personal-assistant", id="f1"),
        Fact(text="Private note for research partner.", namespace=private_ns("research-partner"), tier=Tier.private,
             bot_id="research-partner", id="f2"),
        Fact(text="Other bot's secret note.", namespace=private_ns("copywriter"), tier=Tier.private,
             bot_id="copywriter", id="f3"),
    ]
    obs = ["Deus Ex Labs develops Elysium Silver in Columbus, Ohio."]
    graph = _StubGraph(facts, obs)
    ledger = Ledger(tmp_path / "vault")
    tools = ToolRunner(cwd=tmp_path)
    register_memory_search(tools, graph, ledger)

    token = current_call.set(("research-partner", "sess-1"))
    try:
        res = await tools.run(ToolCall(id="1", name=TOOL_NAME, arguments={"query": "Elysium Silver"}))
    finally:
        current_call.reset(token)

    assert res.ok
    assert "Elysium Silver is a proprietary age-hardened silver alloy." in res.output
    assert "Private note for research partner." in res.output
    assert "Other bot's secret note." not in res.output
    assert "Deus Ex Labs develops Elysium Silver in Columbus, Ohio." in res.output

    entries = [e.data for e in ledger.iter() if e.kind == "memory" and e.data.get("event") == "search"]
    assert len(entries) == 1
    assert entries[0]["facts"] == 2 and entries[0]["graph"] == 1 and entries[0]["blocked"] == 0

    # Combined limit=1 caps total returned items across facts + graph to 1
    tok2 = current_call.set(("research-partner", "sess-1b"))
    try:
        res1 = await tools.run(ToolCall(id="1b", name=TOOL_NAME, arguments={"query": "Elysium Silver", "limit": 1}))
    finally:
        current_call.reset(tok2)
    assert res1.ok
    assert res1.output.count("\n- ") == 1


async def test_memory_search_blocks_secrets_via_exclusion_filter(tmp_path: Path):
    facts = [
        Fact(text="Safe fact about Elysium Silver.", namespace=SHARED, tier=Tier.project, bot_id="zen", id="f1"),
        Fact(text="OPENROUTER_API_KEY=sk-or-v1-1234567890abcdef1234567890abcdef", namespace=SHARED, tier=Tier.project,
             bot_id="zen", id="f2"),
    ]
    graph = _StubGraph(facts, [])
    ledger = Ledger(tmp_path / "vault")
    tools = ToolRunner(cwd=tmp_path)
    register_memory_search(tools, graph, ledger)

    token = current_call.set(("personal-assistant", "sess-2"))
    try:
        res = await tools.run(ToolCall(id="2", name=TOOL_NAME, arguments={"query": "key"}))
    finally:
        current_call.reset(token)

    assert res.ok
    assert "Safe fact about Elysium Silver." in res.output
    assert "sk-or-v1-" not in res.output
    entries = [e.data for e in ledger.iter() if e.kind == "memory" and e.data.get("event") == "search"]
    assert entries[0]["blocked"] == 1


async def test_memory_search_returns_facts_when_graph_times_out(tmp_path: Path):
    facts = [Fact(text="Elysium Silver pours at 985-1025C.", namespace=SHARED, tier=Tier.project, bot_id="zen", id="f1")]
    graph = _StubGraph(facts, graph_error=TimeoutError("hindsight timed out"))
    ledger = Ledger(tmp_path / "vault")
    tools = ToolRunner(cwd=tmp_path)
    register_memory_search(tools, graph, ledger)

    res = await tools.run(ToolCall(id="3", name=TOOL_NAME, arguments={"query": "Elysium Silver"}))
    assert res.ok
    assert "Elysium Silver pours at 985-1025C." in res.output
    errors = [e.data for e in ledger.iter() if e.kind == "error" and e.data.get("where") == "memory_search_graph"]
    assert len(errors) == 1


def test_memory_search_is_registered_on_harness_and_hidden_from_closed_bots(vault: Path, tmp_path: Path):
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    assert TOOL_NAME in h.tools.names()
    open_names = {s.name for s in h.tools.specs(builtins=True)}
    closed_names = {s.name for s in h.tools.specs(groups=set(), builtins=False)}
    assert TOOL_NAME in open_names
    assert TOOL_NAME not in closed_names
