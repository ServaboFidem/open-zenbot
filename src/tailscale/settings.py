"""The HTTPS port ZenBot is served on over Tailscale: `vault-settings/tailscale.json` `{"https_port": n}`.

The owner picks it in Settings > Phone so ZenBot can sit beside other `tailscale serve` handlers (443 is often taken).
A file that is absent or cannot be read whole reads as the default. No secret."""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_PORT = 8443
FILE = "tailscale.json"


def check_port(v) -> int:
    """A whole number from 1 to 65535 (not a bool, not a string), else ValueError."""
    if type(v) is not int or not 1 <= v <= 65535:
        raise ValueError("Pick a port from 1 to 65535.")
    return v


class ServePort:
    """The saved port. `path` None keeps it in memory only."""

    def __init__(self, path: Path | None, port: int = DEFAULT_PORT) -> None:
        self.path = Path(path) if path is not None else None
        self._port = self._load(check_port(port))

    def _load(self, default: int) -> int:
        if self.path is None:
            return default
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return check_port(data["https_port"])
        except (OSError, ValueError, KeyError, TypeError):
            return default

    def get(self) -> int:
        return self._port

    def set(self, n: int) -> None:
        """Save `n` (ValueError for a bad port, OSError when the file cannot be written; the old value stays)."""
        check_port(n)
        if self.path is not None:
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps({"https_port": n}), encoding="utf-8")
            os.replace(tmp, self.path)
        self._port = n
