"""Tailscale's state as ZenBot sees it, read once a minute, and the switch for `tailscale serve`.

Every CLI call runs in a worker thread under one lock, so two calls never overlap. The ledger gets the switch's
outcome and an error kind, never the program's output, a name or an address. `on_change` is called with the new
state after any read or switch that changed it (the harness voids the pairing code when it is not `on`)."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from src.memory.ledger import Kind, Ledger
from src.tailscale.cli import TailscaleCli, TailscaleError
from src.tailscale.state import State, ours, read

log = logging.getLogger(__name__)

TURNS_ON = frozenset({"off"})
# what a read that failed gives: it says nothing of the setup, so it changes nothing of which name is admitted
FAILED_READS = frozenset({"missing", "not_allowed", "unknown"})
TURNS_OFF = frozenset({"on", "funnel"})


class ServeRefused(Exception):
    """The switch was refused in this state; nothing was changed."""

    def __init__(self, state: State) -> None:
        super().__init__(state.state)
        self.state = state


class TailscaleService:
    def __init__(self, cli: TailscaleCli, port: int, ledger: Ledger,
                 on_change: Callable[[State], None] = lambda s: None, interval_s: float = 60) -> None:
        self.cli = cli
        self.port = port
        self.ledger = ledger
        self.on_change = on_change
        self.interval_s = interval_s
        self.state: State = read(None, None, port, "missing")
        # the tailnet name the host check admits: only while the last good read said `on`; any good read in another
        # state (off, taken, no_https, stopped, funnel) takes it out, and a failed read keeps the last decision
        self._names: frozenset[str] = frozenset()
        self._lock = asyncio.Lock()

    def allowed_names(self) -> frozenset[str]:
        return self._names

    def _set(self, st: State) -> State:
        before, self.state = self.state, st
        if st.state == "on":
            self._names = frozenset({st.name})
        elif st.state not in FAILED_READS:
            self._names = frozenset()
        if st != before:
            self.on_change(st)
        return st

    async def _read(self) -> tuple[State, dict | None]:
        """The state and the serve answer it came from (None when a call failed)."""
        try:
            status = await asyncio.to_thread(self.cli.status)
            serve = await asyncio.to_thread(self.cli.serve_status)
        except TailscaleError as e:
            return read(None, None, self.port, e.kind), None
        return read(status, serve, self.port), serve

    def _allows(self, on: bool, st: State, serve: dict | None) -> bool:
        if on:
            return st.state in TURNS_ON
        if st.state == "funnel":  # Funnel may sit on someone else's setup: only ZenBot's own handler is switched off
            return serve is not None and ours(serve, st.name, self.port)
        return st.state in TURNS_OFF

    async def refresh(self) -> State:
        async with self._lock:
            return self._set((await self._read())[0])

    async def set_serve(self, on: bool) -> State:
        """Switch serve on (only from `off`) or off (from `on`, or `funnel` on ZenBot's own handler), read fresh first;
        ServeRefused otherwise, with no change made."""
        async with self._lock:
            st, serve = await self._read()
            st = self._set(st)
            if not self._allows(on, st, serve):
                self.ledger.append(Kind.tailscale, "", "", event="serve", on=on, ok=False, error="refused", state=st.state)
                raise ServeRefused(st)
            try:
                await asyncio.to_thread(self.cli.serve_on, self.port) if on else await asyncio.to_thread(self.cli.serve_off)
            except TailscaleError as e:
                self.ledger.append(Kind.tailscale, "", "", event="serve", on=on, ok=False, error=e.kind)
                return self._set(read(None, None, self.port, e.kind))
            self.ledger.append(Kind.tailscale, "", "", event="serve", on=on, ok=True, error="")
            return self._set((await self._read())[0])

    async def run(self, stop: asyncio.Event) -> None:
        """Read now, then every `interval_s` until `stop`; outlives any failure (logged by class name only)."""
        while not stop.is_set():
            try:
                await self.refresh()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("tailscale read failed: %s", type(e).__name__)
            try:
                await asyncio.wait_for(stop.wait(), self.interval_s)
            except asyncio.TimeoutError:
                pass
