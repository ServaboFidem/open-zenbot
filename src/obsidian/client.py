"""Subprocess client for querying Obsidian vaults via the official `obsidian` CLI (`shell=False`)."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)

MAX_SNIPPET_CHARS = 320
DEFAULT_TIMEOUT_S = 8.0


@dataclass(frozen=True)
class ObsidianHit:
    file: str
    snippet: str

    def format(self) -> str:
        text = " ".join(self.snippet.split())
        if len(text) > MAX_SNIPPET_CHARS:
            text = text[: MAX_SNIPPET_CHARS - 1].rstrip() + "…"
        return f"[Obsidian: {self.file}] {text}" if text else f"[Obsidian: {self.file}]"


def _parse_context_output(raw: str, limit: int) -> list[ObsidianHit]:
    text = (raw or "").strip()
    if not text or text.startswith("Error:"):
        return []
    hits: list[ObsidianHit] = []
    try:
        data = json.loads(text)
    except ValueError:
        data = None

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                fname = str(item.get("file") or item.get("path") or item.get("name") or "").strip()
                matches = item.get("matches")
                if isinstance(matches, list):
                    parts = [
                        str(m.get("text") or m.get("line") or m) if isinstance(m, dict) else str(m)
                        for m in matches[:3]
                    ]
                    snippet = " | ".join(p.strip() for p in parts if p and p.strip())
                else:
                    snippet = str(item.get("text") or item.get("content") or item.get("context") or "").strip()
                if fname:
                    hits.append(ObsidianHit(file=fname, snippet=snippet))
            elif isinstance(item, str) and item.strip():
                hits.append(ObsidianHit(file=item.strip(), snippet=""))
            if len(hits) >= limit:
                break
        return hits

    # Fallback for plain-text `file:line: text` or bare path lines
    by_file: dict[str, list[str]] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("Error:"):
            continue
        if ":" in s:
            fname, rest = s.split(":", 1)
            by_file.setdefault(fname.strip(), []).append(rest.strip())
        else:
            by_file.setdefault(s, [])
    for fname, lines in list(by_file.items())[:limit]:
        hits.append(ObsidianHit(file=fname, snippet=" | ".join(lines[:3])))
    return hits


class ObsidianClient:
    """Runs `obsidian search:context` with `shell=False` and a short timeout."""

    def __init__(self, cli_path: str, *, runner: Any = subprocess.run, timeout: float = DEFAULT_TIMEOUT_S) -> None:
        self.cli_path = cli_path
        self._runner = runner
        self.timeout = timeout

    def search_context(self, query: str, *, vault: str = "", limit: int = 5) -> list[ObsidianHit]:
        q = (query or "").strip()
        if not q or not self.cli_path:
            return []
        cap = max(1, min(20, int(limit)))
        cmd = [self.cli_path]
        if vault:
            cmd.append(f"vault={vault}")
        cmd.extend(["search:context", f"query={q}", f"limit={cap}", "format=json"])
        try:
            proc = self._runner(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
            )
        except Exception as e:  # noqa: BLE001 - Obsidian may be closed or unreachable; recall continues
            log.info("obsidian search skipped: %s", type(e).__name__)
            return []
        if proc.returncode != 0:
            return []
        return _parse_context_output(proc.stdout or "", cap)
