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
    "taken": "Tailscale already serves something on this computer's HTTPS port. "
             "Remove it to use ZenBot from your phone.",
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


def _make(state: str, name: str = "", fix: str = "") -> State:
    return State(state, name, f"https://{name}/" if state == "on" else "", SENTENCES[state], fix)


class _Odd(Exception):
    pass


def _dict(v):
    if not isinstance(v, dict):
        raise _Odd
    return v


def ours(serve, name: str, port: int) -> bool:
    """Whether port 443 of `name` is served by exactly ZenBot's handler: one route, `/`, proxied to 127.0.0.1:<port>."""
    web = serve.get("Web") if isinstance(serve, dict) else None
    entry = web.get(f"{name}:443") if isinstance(web, dict) else None
    return isinstance(entry, dict) and entry.get("Handlers") == {"/": {"Proxy": f"http://127.0.0.1:{port}"}}


def read(status: dict | None, serve: dict | None, port: int, error: str = "",
         platform: str = sys.platform) -> State:
    if error == "missing":
        return _make("missing", fix="https://tailscale.com/download")
    if error == "not_allowed":
        return _make("not_allowed", fix="sudo tailscale set --operator=$USER" if platform.startswith("linux") else "")
    if error:
        return _make("unknown")
    try:
        return _read(_dict(status), _dict(serve), port)
    except (_Odd, KeyError, TypeError):
        return _make("unknown")


def _read(status: dict, serve: dict, port: int) -> State:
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
    web = serve.get("Web") or {}
    tcp = serve.get("TCP") or {}
    funnel = serve.get("AllowFunnel") or {}
    if not isinstance(web, dict) or not isinstance(tcp, dict) or not isinstance(funnel, dict):
        raise _Odd
    # Funnel on for this machine's name on any port, whatever serves it: ZenBot's name is open to the internet
    open_ports = [int(k[len(name) + 1:]) for k, v in funnel.items()
                  if v is True and isinstance(k, str) and k.startswith(f"{name}:") and PORT.fullmatch(k[len(name) + 1:])]
    if open_ports:
        return _make("funnel", name, f"tailscale funnel --https={min(open_ports)} off")
    key = f"{name}:443"
    if ours(serve, name, port):
        return _make("on", name)
    if "443" in tcp or key in web:
        return _make("taken", name)
    return _make("off", name)
