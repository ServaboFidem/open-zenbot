"""The only code that runs the `tailscale` program. An argument array, no shell, ten seconds a call.

Errors carry a kind and never the program's output (stdout and stderr can hold names and addresses)."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

TIMEOUT_S = 10
DENIED = re.compile(r"(?i)access denied|permission|operator|administrator")


class TailscaleError(Exception):
    """kind: missing, not_allowed, timeout, failed or unreadable."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


def find_binary() -> str | None:
    """Where the program is, looked up at each call (tests replace this)."""
    return _search()


def candidates() -> list[Path]:
    """The usual install places, in order."""
    if sys.platform == "win32":
        roots = [os.environ.get(v) for v in ("ProgramW6432", "ProgramFiles")]
        return [Path(r) / "Tailscale" / "tailscale.exe" for r in dict.fromkeys(roots) if r]
    return [Path(p) for p in ("/usr/bin/tailscale", "/usr/sbin/tailscale", "/usr/local/bin/tailscale",
                              "/opt/homebrew/bin/tailscale")]


def _same(d: str) -> str:
    return os.path.normcase(os.path.realpath(d))


def _on_path() -> str | None:
    """The program in an absolute folder on PATH, never the working folder. Not shutil.which: on Windows it puts the
    working folder first even when given an explicit path, and a bot may have written a tailscale.exe there."""
    name = "tailscale.exe" if sys.platform == "win32" else "tailscale"
    try:
        here = _same(os.getcwd())
    except OSError:  # the working folder is gone: nothing can resolve to it
        here = None
    for d in os.environ.get("PATH", "").split(os.pathsep):
        d = d.strip().strip('"')
        if not d or not os.path.isabs(d):
            continue
        if here is not None and _same(d) == here:  # an absolute entry that is the working folder, by any spelling
            continue
        p = Path(d) / name
        if p.is_file() and (sys.platform == "win32" or os.access(p, os.X_OK)):
            return str(p)
    return None


def _search() -> str | None:
    """The program on PATH (absolute folders only), else the first usual install place that holds it."""
    found = _on_path()
    if found:
        return found
    for p in candidates():
        if p.is_file():
            return str(p)
    return None


def default_run(argv: list[str]) -> tuple[int, str, str]:
    extra: dict[str, Any] = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    r = subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S, shell=False,
                       stdin=subprocess.DEVNULL, **extra)
    return r.returncode, r.stdout or "", r.stderr or ""


class TailscaleCli:
    def __init__(self, binary: Callable[[], str | None] | None = None,
                 run: Callable[[list[str]], tuple[int, str, str]] = default_run) -> None:
        self._binary = binary or (lambda: find_binary())
        self._run = run

    def _call(self, *args: str) -> str:
        binary = self._binary()
        if not binary:
            raise TailscaleError("missing")
        try:
            code, out, err = self._run([binary, *args])
        except subprocess.TimeoutExpired:
            raise TailscaleError("timeout") from None
        except OSError:
            raise TailscaleError("missing") from None
        except Exception:  # nothing raw escapes: a message could hold output
            raise TailscaleError("failed") from None
        if code != 0:
            raise TailscaleError("not_allowed" if DENIED.search(err or "") else "failed")
        return out

    def _json(self, *args: str) -> dict:
        try:
            data = json.loads(self._call(*args))
        except ValueError:
            raise TailscaleError("unreadable") from None
        if not isinstance(data, dict):
            raise TailscaleError("unreadable")
        return data

    def status(self) -> dict:
        return self._json("status", "--json")

    def serve_status(self) -> dict:
        return self._json("serve", "status", "--json")

    def serve_on(self, local_port: int, https_port: int) -> None:
        self._call("serve", "--bg", f"--https={https_port}", f"http://127.0.0.1:{local_port}")

    def serve_off(self, https_port: int) -> None:
        self._call("serve", f"--https={https_port}", "off")
