"""The summary model's context window: read live from a local server, learned from a refusal, taken from the saved
model (its listing or the capability test), and reported; plus a ceiling a timed-out piece lowers.

Only a local provider is read over HTTP, and only a local one learns, warns or records an overrun; a hosted one's
context comes from its saved model alone. Nothing here holds message or summary text: numbers and ids only.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from src.context.fit import MAX_PIECE, RECOMMENDED_CONTEXT, ContextTooSmall, Overrun, piece_chars
from src.generation.generator import SUMMARY_SYSTEM
from src.providers.lmstudio import LmModel, find, read_models
from src.providers.local_context import loaded_context
from src.providers.models import ModelInfo
from src.providers.store import ProviderEntry

ALTERNATIVES_MAX = 8


class SummaryContext:
    def __init__(self, *, entry: ProviderEntry | None, model: str, key: Callable[[], str | None],
                 client: Any, clock: Callable[[], float] = time.monotonic,
                 ttl: float = 300.0, saved: Callable[[], ModelInfo | None] = lambda: None) -> None:
        self._entry = entry
        self._saved = saved  # the summary model as saved in the provider store, read fresh on each call
        self._model = model
        self._key = key
        self._client = client
        self._clock = clock
        self._ttl = ttl
        self._binding = 0  # bumped when the bound provider or model changes: a read or timeout from before is dropped
        self._reset()

    @property
    def entry(self) -> ProviderEntry | None:
        return self._entry

    @property
    def model(self) -> str:
        return self._model

    async def aclose(self) -> None:
        await self._client.aclose()

    def _reset(self) -> None:
        self._models: list[LmModel] | None = None
        self._live: int | None = None
        self._read_at: float | None = None
        self._ceiling: int | None = None
        self._learned: int | None = None
        self._overrun: dict[str, Any] | None = None
        self._recovered: str | None = None

    def _hosted(self) -> bool:
        return self._entry is None or not self._entry.local()

    async def _read(self, fresh: bool) -> list[LmModel] | None:
        """LM Studio's list (for the status) and the loaded context from whichever local server answers."""
        if self._hosted():
            return None
        if not fresh and self._read_at is not None and self._clock() - self._read_at < self._ttl:
            return self._models
        assert self._entry is not None
        # the binding as it is now, for every request of this read: a rebind meanwhile must not send this
        # provider's key to another, nor store this model's numbers for the next
        binding, base_url, model, key = self._binding, self._entry.base_url, self._model, self._key()
        models = await read_models(base_url, key, self._client)
        if binding != self._binding:
            return self._models
        bound = find(models, model) if models is not None else None
        if bound is not None and bound.loaded_context:
            live = bound.loaded_context
        else:
            live = await loaded_context(base_url, key, model, self._client)
            if binding != self._binding:
                return self._models
        self._models, self._live, self._read_at = models, live, self._clock()
        return self._models

    def _bound(self) -> LmModel | None:
        return find(self._models, self._model) if self._models is not None else None

    def _saved_context(self) -> tuple[int, str] | None:
        """The saved model's context and where it came from: any recorded source, or OpenRouter's listing for a
        model saved before sources were recorded."""
        m = self._saved()
        if m is None or not m.context_length:
            return None
        if m.context_source:
            return m.context_length, m.context_source
        if self._entry is not None and self._entry.kind == "openrouter":
            return m.context_length, "listing"
        return None

    def _known(self) -> tuple[int, str] | None:
        """What limit() answers once read: live, then learned, then saved; with its source."""
        if not self._hosted():
            if self._live:
                return self._live, "loaded"
            if self._learned:
                return self._learned, "refused"
        return self._saved_context()

    async def limit(self) -> int | None:
        await self._read(False)
        known = self._known()
        return known[0] if known else None

    def max_output(self) -> int | None:
        m = self._saved()
        return m.max_output_tokens if m is not None else None

    def ceiling(self) -> int | None:
        return self._ceiling

    def binding(self) -> int:
        """The current binding's number: what a request started now passes to `timed_out`."""
        return self._binding

    def timed_out(self, piece: int, binding: int | None = None) -> None:
        """A request of `piece` characters timed out: halve the ceiling (from the piece, or the ceiling when lower),
        never below MAX_PIECE. A timeout from a request sent under another binding (`binding`) is ignored."""
        if binding is not None and binding != self._binding:
            return
        current = self._ceiling if self._ceiling is not None else piece
        self._ceiling = max(MAX_PIECE, min(piece, current) // 2)

    def learn(self, o: Overrun) -> None:
        if self._hosted() or o.n_ctx is None:
            return
        self._learned = o.n_ctx
        self._read_at = None  # the model may have been reloaded smaller: read it again on the next limit()

    def record_overrun(self, where: str, o: Overrun | None, conversation_id: str = "") -> None:
        if self._hosted():
            return
        self._overrun = {
            "at": datetime.now(timezone.utc).isoformat(),
            "where": where,
            "n_ctx": o.n_ctx if o else None,
            "n_prompt_tokens": o.n_prompt_tokens if o else None,
        }
        self._recovered = None

    def record_success(self) -> None:
        if self._overrun is not None and self._recovered is None:
            self._recovered = datetime.now(timezone.utc).isoformat()

    def rebind(self, entry: ProviderEntry | None, model: str) -> None:
        """A new model, provider or provider address drops what was read and learned, and the ceiling; the same one
        keeps it."""
        def where(e: ProviderEntry | None) -> tuple[str | None, str | None]:
            return (e.id, e.base_url) if e else (None, None)
        same = model == self._model and where(entry) == where(self._entry)
        self._entry = entry
        if same:
            return
        self._model = model
        self._binding += 1
        self._reset()

    def _warning(self, bound: LmModel | None) -> str:
        if self._hosted():
            return ""
        if self._overrun is not None and self._recovered is None:
            return "overrun"
        if bound is not None and bound.loaded_context is not None:
            try:
                small = piece_chars(bound.loaded_context, len(SUMMARY_SYSTEM)) < MAX_PIECE
            except ContextTooSmall:
                small = True
            if small:
                at_max = bound.max_context is not None and bound.loaded_context >= bound.max_context
                return "at_max" if at_max else "small"
        return ""

    async def status(self, *, fresh: bool, enabled: set[str]) -> dict[str, Any]:
        await self._read(fresh)
        hosted = self._hosted()
        bound = None if hosted else self._bound()
        server = "hosted" if hosted else ("lmstudio" if self._models is not None else "other")
        max_ctx = bound.max_context if bound else None
        alternatives = []
        if not hosted and self._models is not None:
            alts = [m for m in self._models if m.type == "llm" and m is not bound
                    and m.max_context is not None and m.max_context >= RECOMMENDED_CONTEXT]
            alts.sort(key=lambda m: m.max_context or 0, reverse=True)
            alternatives = [{"id": m.id, "max_context": m.max_context, "loaded": m.loaded,
                             "enabled": m.id in enabled} for m in alts[:ALTERNATIVES_MAX]]
        known = self._known()
        return {
            "provider": {"id": self._entry.id, "name": self._entry.name} if self._entry else None,
            "model": self._model,
            "server": server,
            "loaded_context": bound.loaded_context if bound else None,
            "max_context": max_ctx,
            "loaded": bound.loaded if bound else False,
            "learned_context": self._learned,
            "last_overrun": dict(self._overrun) if self._overrun else None,
            "recovered_since": self._recovered,
            "warning": self._warning(bound),
            "recommended_context": min(max_ctx, RECOMMENDED_CONTEXT) if max_ctx else RECOMMENDED_CONTEXT,
            "alternatives": alternatives,
            "context": known[0] if known else None,
            "context_source": known[1] if known else None,
            "ceiling": self._ceiling,
        }
