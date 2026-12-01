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
from src.tailscale.settings import ServePort, check_port
from src.tailscale.state import State, ours, read, zen_ports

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


PORT_BUSY = "Turn off Reach ZenBot from your phone first."
PORT_UNREAD = "ZenBot could not read Tailscale just now. Try again."


class PortBusy(Exception):
    """The port cannot change now (ZenBot's handler is on, or Tailscale could not be read); nothing was changed."""

    def __init__(self, state: State, sentence: str = PORT_BUSY) -> None:
        super().__init__(sentence)
        self.state = state
        self.sentence = sentence


class PortNotSaved(Exception):
    """The port could not be written; the old one stays."""


class TailscaleService:
    def __init__(self, cli: TailscaleCli, port: int, ledger: Ledger,
                 on_change: Callable[[State], None] = lambda s: None, interval_s: float = 60,
                 https: ServePort | None = None) -> None:
        self.cli = cli
        self.port = port
        # the HTTPS port ZenBot is served on; without a saved setting, 443 in memory (the harness always passes its file)
        self.https = https if https is not None else ServePort(None, 443)
        self.ledger = ledger
        self.on_change = on_change
        self.interval_s = interval_s
        self.state: State = read(None, None, port, "missing")
        # the tailnet host the host check admits, as the Host header carries it (`<name>:<port>`, and the bare name too
        # on 443): only while the last good read said `on`; any good read in another state (off, taken, no_https,
        # stopped, funnel) takes it out, and a failed read keeps the last decision
        self._names: frozenset[str] = frozenset()
        self._lock = asyncio.Lock()

    @property
    def https_port(self) -> int:
        return self.https.get()

    def allowed_names(self) -> frozenset[str]:
        return self._names

    def _hosts(self, name: str) -> frozenset[str]:
        p = self.https_port
        return frozenset({f"{name}:{p}", name}) if p == 443 else frozenset({f"{name}:{p}"})

    def _set(self, st: State) -> State:
        before, self.state = self.state, st
        if st.state == "on":
            self._names = self._hosts(st.name)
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
        st = read(status, serve, self.port, https_port=self.https_port)
        # ZenBot's own handler alone on another port (served before the port setting existed, on 443, or a port saved
        # behind a read that could not see it): that port is ZenBot's, so it is taken as the setting and never left behind
        ports = zen_ports(serve, self.port)
        if st.name and st.state != "on" and len(ports) == 1 and ports != {self.https_port}:
            (p,) = ports
            try:
                self.https.set(p)
            except OSError as e:
                log.warning("tailscale port not saved: %s", type(e).__name__)
                return st, serve
            self.ledger.append(Kind.tailscale, "", "", event="port", port=p, adopted=True)
            st = read(status, serve, self.port, https_port=p)
        return st, serve

    def _allows(self, on: bool, st: State, serve: dict | None) -> bool:
        if on:  # never a second handler beside ZenBot's own on another port (one whose adoption could not be saved)
            return st.state in TURNS_ON and not zen_ports(serve, self.port) - {self.https_port}
        if st.state == "funnel":  # Funnel may sit on someone else's setup: only ZenBot's own handler is switched off
            return serve is not None and ours(serve, st.name, self.port, self.https_port)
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
                if on:
                    await asyncio.to_thread(self.cli.serve_on, self.port, self.https_port)
                else:
                    await asyncio.to_thread(self.cli.serve_off, self.https_port)
            except TailscaleError as e:
                self.ledger.append(Kind.tailscale, "", "", event="serve", on=on, ok=False, error=e.kind)
                return self._set(read(None, None, self.port, e.kind))
            self.ledger.append(Kind.tailscale, "", "", event="serve", on=on, ok=True, error="")
            return self._set((await self._read())[0])

    async def set_port(self, n: int) -> State:
        """Change the HTTPS port, read fresh first. ValueError for a bad port; PortBusy while ZenBot's handler is on any
        port, or when Tailscale could not be read (unless it is not installed), so its handler is never left behind;
        PortNotSaved when the file cannot be written. The same port writes nothing."""
        check_port(n)
        async with self._lock:
            st, serve = await self._read()
            st = self._set(st)
            if (serve is None and st.state != "missing") or st.state == "unknown":
                raise PortBusy(st, PORT_UNREAD)
            if st.state == "on" or zen_ports(serve, self.port):
                raise PortBusy(st)
            if n == self.https_port:
                return st
            try:
                self.https.set(n)
            except OSError:
                raise PortNotSaved() from None
            self.ledger.append(Kind.tailscale, "", "", event="port", port=n)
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
