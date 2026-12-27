"""Persisted Obsidian knowledgebase settings in `vault-settings/obsidian.json`."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.vault_settings import settings_dir

FILENAME = "obsidian.json"


@dataclass
class ObsidianSettings:
    """`enabled` is None for auto (enabled iff Obsidian and obsidian-cli are both detected),
    or an explicit True/False override set by the user in Settings > Memory > Knowledgebase."""

    enabled: bool | None = None
    vault: str = ""

    @classmethod
    def path(cls, vault_root: Path) -> Path:
        return settings_dir(vault_root) / FILENAME

    @classmethod
    def load(cls, vault_root: Path) -> "ObsidianSettings":
        p = cls.path(vault_root)
        if not p.is_file():
            return cls()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        en = raw.get("enabled")
        enabled = en if isinstance(en, bool) else None
        vault = raw.get("vault") if isinstance(raw.get("vault"), str) else ""
        return cls(enabled=enabled, vault=vault.strip())

    def save(self, vault_root: Path) -> None:
        p = self.path(vault_root)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(p)

    def to_dict(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "vault": self.vault}
