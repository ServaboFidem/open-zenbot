"""A TLS failure after the handshake is a network failure in every client, not a crash."""

from __future__ import annotations

import ast
import ssl
from pathlib import Path

import httpx

from src.providers.http_failures import HTTP_FAILURES

SRC = Path(__file__).resolve().parents[1] / "src"
# a handler naming any of these also catches a raw ssl.SSLError
COVERS_TLS = {"HTTP_FAILURES", "SSLError", "OSError", "Exception", "BaseException"}


def test_http_failures_holds_httpx_errors_and_raw_tls_failures():
    assert issubclass(httpx.ReadError, HTTP_FAILURES)
    assert isinstance(ssl.SSLError(1, "[SSL: SSLV3_ALERT_BAD_RECORD_MAC] bad record mac"), HTTP_FAILURES)


def _httpx_names(tree: ast.Module) -> dict[str, str]:
    """Local names bound to httpx: the module (`import httpx [as h]`, mapped to "") and its classes
    (`from httpx import ReadError [as R]`, mapped to the class's own name)."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update({a.asname or a.name: "" for a in node.names if a.name == "httpx"})
        elif isinstance(node, ast.ImportFrom) and node.module == "httpx":
            names.update({a.asname or a.name: a.name for a in node.names})
    return names


def _network_error(expr: ast.expr, names: dict[str, str]) -> str | None:
    """The httpx class `expr` names when a broken connection raises it (an httpx.HTTPError), else None."""
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name) and names.get(expr.value.id) == "":
        name = expr.attr
    elif isinstance(expr, ast.Name) and names.get(expr.id):
        name = names[expr.id]
    else:
        return None
    cls = getattr(httpx, name, None)
    return name if isinstance(cls, type) and issubclass(cls, httpx.HTTPError) else None


def _label(expr: ast.expr) -> str:
    if isinstance(expr, ast.Starred):  # (*HTTP_FAILURES, ValueError)
        expr = expr.value
    return expr.attr if isinstance(expr, ast.Attribute) else expr.id if isinstance(expr, ast.Name) else ""


def unguarded(source: str) -> list[str]:
    """Each `try` that catches one of httpx's network errors and none of its handlers catches a raw ssl.SSLError,
    as "<line>: <classes>". It reads the code, not its lines: an `except` split over lines, an alias of httpx or of
    one of its classes, and a narrower class (ConnectError) all count."""
    tree = ast.parse(source)
    names = _httpx_names(tree)
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Try, ast.TryStar)) or not names:
            continue
        if any(h.type is None for h in node.handlers):  # a bare except catches it
            continue
        caught = [e for h in node.handlers if h.type is not None
                  for e in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type])]
        network = [n for n in (_network_error(e, names) for e in caught) if n]
        if network and not any(_label(e) in COVERS_TLS for e in caught):
            out.append(f"{node.lineno}: {', '.join(network)}")
    return out


def test_no_client_catches_httpx_errors_without_tls_failures():
    found = [f"{p.relative_to(SRC).as_posix()}:{hit}"
             for p in SRC.rglob("*.py") for hit in unguarded(p.read_text(encoding="utf-8"))]
    assert not found, "catch HTTP_FAILURES (src/providers/http_failures.py) too:\n" + "\n".join(found)


def test_the_guard_sees_split_aliased_and_narrow_catches():
    try_ = "try:\n    pass\n"
    assert unguarded("import httpx\n" + try_ + "except (\n    httpx.HTTPError,\n    ValueError,\n):\n    pass\n")
    assert unguarded("import httpx as h\n" + try_ + "except h.ReadError:\n    pass\n")
    assert unguarded("from httpx import ConnectError as CE\n" + try_ + "except CE:\n    pass\n")
    assert not unguarded("import httpx\n" + try_ + "except httpx.ConnectError:\n    pass\nexcept HTTP_FAILURES:\n    pass\n")
    assert not unguarded("import httpx\n" + try_ + "except (*HTTP_FAILURES, ValueError):\n    pass\n")
    assert not unguarded("import httpx\n" + try_ + "except (httpx.HTTPError, ssl.SSLError):\n    pass\n")
    assert not unguarded("import httpx\n" + try_ + "except httpx.InvalidURL:\n    pass\n")  # a bad address, no network
