"""What Tailscale's two JSON answers mean for ZenBot: one State, the first matching row of the table winning."""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass

SENTENCES = {
    "missing": "Tailscale is not installed on this computer.",
    "not_allowed": "Tailscale did not let ZenBot change what it serves.",
    "unknown": "Tailscale answered in a way ZenBot does not understand.",
    "stopped": "Tailscale is not running or not signed in. Open Tailscale and sign in.",
    "no_https": "Turn on MagicDNS and HTTPS certificates for your tailnet.",
    "funnel": "ZenBot is open to the internet through Tailscale Funnel. Turn Funnel off for this computer.",
    "on": "ZenBot can be reached from your tailnet.",
    "taken": "Tailscale already serves something on port {port} of this computer. "
             "Pick another port for ZenBot, or remove it.",
    "off": "ZenBot is not reachable from your tailnet.",
}
NAME = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.ts\.net")
PORT = re.compile(r"[0-9]{1,5}")


@dataclass(frozen=True)
class State:
    state: str
    name: str
    address: str
    sentence: str
    fix: str


def address(name: str, https_port: int) -> str:
    """`https://<name>/` on 443, else `https://<name>:<port>/`."""
    return f"https://{name}/" if https_port == 443 else f"https://{name}:{https_port}/"


def _make(state: str, name: str = "", fix: str = "", https_port: int = 443) -> State:
    return State(state, name, address(name, https_port) if state == "on" else "",
                 SENTENCES[state].format(port=https_port), fix)


class _Odd(Exception):
    pass


def _dict(v):
    if not isinstance(v, dict):
        raise _Odd
    return v


def _part(config: dict, key: str) -> dict:
    """A serve config's map: absent (or null) reads as empty, anything present that is not a map is odd."""
    v = config.get(key)
    return {} if v is None else _dict(v)


def ours(serve, name: str, port: int, https_port: int = 443) -> bool:
    """Whether `https_port` of `name` is served by exactly ZenBot's handler: one route, `/`, proxied to
    127.0.0.1:<port>."""
    web = serve.get("Web") if isinstance(serve, dict) else None
    entry = web.get(f"{name}:{https_port}") if isinstance(web, dict) else None
    return isinstance(entry, dict) and entry.get("Handlers") == {"/": {"Proxy": f"http://127.0.0.1:{port}"}}


def zen_ports(serve, port: int) -> frozenset[int]:
    """The HTTPS ports whose top-level handler is exactly ZenBot's (`/` proxied to 127.0.0.1:<port>), on any name."""
    web = serve.get("Web") if isinstance(serve, dict) else None
    if not isinstance(web, dict):
        return frozenset()
    found = set()
    for key, entry in web.items():
        tail = key.rpartition(":")[2] if isinstance(key, str) else ""
        if PORT.fullmatch(tail) and isinstance(entry, dict) and                 entry.get("Handlers") == {"/": {"Proxy": f"http://127.0.0.1:{port}"}}:
            found.add(int(tail))
    return frozenset(found)


def read(status: dict | None, serve: dict | None, port: int, error: str = "",
         platform: str = sys.platform, https_port: int = 443) -> State:
    if error == "missing":
        return _make("missing", fix="https://tailscale.com/download")
    if error == "not_allowed":
        return _make("not_allowed", fix="sudo tailscale set --operator=$USER" if platform.startswith("linux") else "")
    if error:
        return _make("unknown")
    try:
        return _read(_dict(status), _dict(serve), port, https_port)
    except (_Odd, KeyError, TypeError):
        return _make("unknown")


def _read(status: dict, serve: dict, port: int, https_port: int) -> State:
    backend = status["BackendState"]
    if not isinstance(backend, str):
        raise _Odd
    if backend != "Running":
        return _make("stopped")
    dns = _dict(status["Self"])["DNSName"]
    if not isinstance(dns, str):
        raise _Odd
    name = dns.removesuffix(".").lower()
    if not NAME.fullmatch(name):
        raise _Odd
    magic = _dict(status["CurrentTailnet"])["MagicDNSEnabled"]
    certs = status.get("CertDomains")
    if certs is None:
        certs = []
    if not isinstance(magic, bool) or not isinstance(certs, list):
        raise _Odd
    if not magic or not certs:
        return _make("no_https", name, "https://login.tailscale.com/admin/dns")
    web, tcp, funnel = _part(serve, "Web"), _part(serve, "TCP"), _part(serve, "AllowFunnel")
    key, tcp_key = f"{name}:{https_port}", str(https_port)
    # A foreground session (`tailscale serve` or `funnel` without --bg) is a serve config of its own: its AllowFunnel
    # counts as the top level's, and a handler on ZenBot's port in it that is not exactly ZenBot's makes the port taken. It is never
    # ZenBot's own (`ours` reads the top level only: ZenBot serves with --bg). `Services` is not read.
    funnels, taken = [funnel], tcp_key in tcp or key in web
    for session in _part(serve, "Foreground").values():
        session = _dict(session)
        s_web, s_tcp = _part(session, "Web"), _part(session, "TCP")
        funnels.append(_part(session, "AllowFunnel"))
        if (tcp_key in s_tcp or key in s_web) and not ours(session, name, port, https_port):
            taken = True
    # Funnel on for this machine's name on any port, whatever serves it: ZenBot's name is open to the internet
    prefix = f"{name}:"
    open_ports = [int(k[len(prefix):]) for f in funnels for k, v in f.items()
                  if v and isinstance(k, str) and k.startswith(prefix) and PORT.fullmatch(k[len(prefix):])]
    if open_ports:
        return _make("funnel", name, f"tailscale funnel --https={min(open_ports)} off")
    if ours(serve, name, port, https_port):
        return _make("on", name, https_port=https_port)
    if taken:
        return _make("taken", name, https_port=https_port)
    return _make("off", name)
