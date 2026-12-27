"""Built-in `memory_search` tool: lets any non-closed bot actively query Hindsight + memory on demand.

Respects namespace privacy (the calling bot's private namespace plus `shared`), passes every hit through
`exclusion.check_recall`, runs blocking store reads off the event loop, and logs counts (never secrets) to the ledger.
"""

from __future__ import annotations

import asyncio
from typing import Any

from src.harness.tools import ToolRunner, current_call
from src.memory.exclusion import exclusion
from src.memory.graph import SHARED, MemoryGraph, private_ns

TOOL_NAME = "memory_search"
DEFAULT_LIMIT = 10
MAX_LIMIT = 20
DEFAULT_TIMEOUT = 20.0


def register_memory_search(tools: ToolRunner, memory: MemoryGraph, ledger: Any = None, *,
                           timeout: float = DEFAULT_TIMEOUT, obsidian_search: Any = None) -> None:
    """Register `memory_search` as a built-in tool (idempotent; omitted automatically for closed bots)."""

    async def _search(query: str, limit: int = DEFAULT_LIMIT) -> str:
        q = (query or "").strip()
        if not q:
            return "Give a non-empty query to search memory."
        cap = max(1, min(MAX_LIMIT, int(limit)))
        bot_id, session_id = current_call.get()
        namespaces = [private_ns(bot_id), SHARED] if bot_id else [SHARED]

        def _facts():
            return memory.search(q, namespaces, limit=cap)

        def _graph():
            try:
                return memory.graph_context(q, namespaces, limit=cap, timeout=timeout), ""
            except Exception as e:  # noqa: BLE001 - facts still return even if graph fails
                return [], f"{type(e).__name__}: {e}"[:300]

        def _obsidian():
            if obsidian_search is None:
                return [], ""
            try:
                return obsidian_search(q, cap), ""
            except Exception as e:  # noqa: BLE001 - memory search continues without Obsidian
                return [], f"{type(e).__name__}: {e}"[:300]

        hits, (graph_lines, graph_error), (obs_lines, obs_error) = await asyncio.gather(
            asyncio.to_thread(_facts),
            asyncio.to_thread(_graph),
            asyncio.to_thread(_obsidian),
        )
        if graph_error and ledger is not None:
            ledger.append("error", bot_id, session_id, where="memory_search_graph",
                          error=graph_error, action="returning facts without graph")
        if obs_error and ledger is not None:
            ledger.append("error", bot_id, session_id, where="memory_search_obsidian",
                          error=obs_error, action="returning memory without obsidian")

        facts: list[str] = []
        seen: set[str] = set()
        blocked = 0
        for f in hits.facts:
            if f.text in seen:
                continue
            if not exclusion.check_recall({"kind": "memory", "text": f.text, "entities": f.entities}):
                blocked += 1
                continue
            seen.add(f.text)
            facts.append(f.text)

        observations: list[str] = []
        for line in graph_lines:
            text = (line or "").strip()
            if not text or text in seen:
                continue
            if not exclusion.check_recall({"kind": "memory", "text": text, "entities": []}):
                blocked += 1
                continue
            seen.add(text)
            observations.append(text)

        obsidian_notes: list[str] = []
        for line in obs_lines:
            text = (line or "").strip()
            if not text or text in seen:
                continue
            if not exclusion.check_recall({"kind": "memory", "text": text, "entities": []}):
                blocked += 1
                continue
            seen.add(text)
            obsidian_notes.append(text)

        # Apply the combined limit fairly across non-empty sources after dedup & exclusion
        buckets = [facts, observations, obsidian_notes]
        kept_buckets: list[list[str]] = [[], [], []]
        total = 0
        idx = 0
        while total < cap:
            progressed = False
            for b_i, bucket in enumerate(buckets):
                if idx < len(bucket):
                    progressed = True
                    kept_buckets[b_i].append(bucket[idx])
                    total += 1
                    if total >= cap:
                        break
            if not progressed:
                break
            idx += 1
        facts, observations, obsidian_notes = kept_buckets

        if ledger is not None:
            ledger.append("memory", bot_id, session_id, event="search", route=hits.route,
                          facts=len(facts), graph=len(observations), obsidian=len(obsidian_notes), blocked=blocked)

        if not facts and not observations and not obsidian_notes:
            return f"No matching memories found for {q!r}."

        sections: list[str] = []
        if facts:
            sections.append("Remembered facts:\n" + "\n".join(f"- {t}" for t in facts))
        if observations:
            sections.append("Knowledgebase observations:\n" + "\n".join(f"- {t}" for t in observations))
        if obsidian_notes:
            sections.append("Obsidian vault notes:\n" + "\n".join(f"- {t}" for t in obsidian_notes))
        return "\n\n".join(sections)

    tools.register(
        TOOL_NAME,
        "Search the user's memory and Hindsight knowledgebase for facts and observations about their projects, "
        "companies, people, preferences, or past decisions. Call this first before searching the web when a "
        "question may be about something the user already knows or has told ZenBot.",
        {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What to look up in memory (topic, name, project, company, or question).",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of facts and observations to return (1-20, default 10).",
                },
            },
            "required": ["query"],
        },
        _search,
    )
