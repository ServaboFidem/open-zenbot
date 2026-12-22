"""What counts as an HTTP request failing in transit, for every client that catches it.

httpx turns a TLS failure during the handshake into `httpx.ConnectError`, but one after it (a damaged record on
a read, `SSLV3_ALERT_BAD_RECORD_MAC`, say) reaches the caller as a raw `ssl.SSLError`: anyio re-raises it as it
is, and httpcore and httpx pass it on unmapped. Catch `HTTP_FAILURES` wherever `httpx.HTTPError` alone was
meant to mean "the request did not get an answer", so a broken connection is a network failure and not a crash.
"""

from __future__ import annotations

import ssl

import httpx

HTTP_FAILURES: tuple[type[Exception], ...] = (httpx.HTTPError, ssl.SSLError)

__all__ = ["HTTP_FAILURES"]
