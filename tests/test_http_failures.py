"""A TLS failure after the handshake is a network failure in every client, not a crash."""

from __future__ import annotations

import re
import ssl
from pathlib import Path

import httpx

from src.providers.http_failures import HTTP_FAILURES

SRC = Path(__file__).resolve().parents[1] / "src"
# catching httpx's errors alone lets a raw ssl.SSLError (SSLV3_ALERT_BAD_RECORD_MAC) through
ALONE = re.compile(r"except\s*\(?\s*httpx\.(HTTPError|TransportError|NetworkError|RequestError)\b(?![^\n]*SSLError)")
OWN_HANDLING = {"providers/openrouter.py"}  # tells timeouts from network losses, and catches ssl.SSLError itself


def test_http_failures_holds_httpx_errors_and_raw_tls_failures():
    assert issubclass(httpx.ReadError, HTTP_FAILURES)
    assert isinstance(ssl.SSLError(1, "[SSL: SSLV3_ALERT_BAD_RECORD_MAC] bad record mac"), HTTP_FAILURES)


def test_no_client_catches_httpx_errors_alone():
    found = []
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(SRC).as_posix()
        if rel in OWN_HANDLING:
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if ALONE.search(line):
                found.append(f"{rel}:{n}: {line.strip()}")
    assert not found, "catch HTTP_FAILURES (src/providers/http_failures.py) instead:\n" + "\n".join(found)


def test_openrouter_still_catches_raw_tls_failures_itself():
    text = (SRC / "providers" / "openrouter.py").read_text(encoding="utf-8")
    assert text.count("ssl.SSLError") >= 3
