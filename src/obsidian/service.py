"""Obsidian knowledgebase service: tracks detection, settings, CLI search, and Librarian/skills gating."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from .client import ObsidianClient
from .detect import ObsidianStatus, detect_obsidian
from .settings import ObsidianSettings

LIBRARIAN_ID = "librarian"
OBSIDIAN_SKILLS_DIR = Path(__file__).resolve().parent / "skills"
LIBRARIAN_PROMPT_PATH = Path(__file__).resolve().parent / "librarian.md"


class ObsidianService:
    """Coordinates Obsidian detection, settings, CLI queries, and activating the Librarian bot + Obsidian skills."""

    def __init__(
        self,
        vault_root: Path,
        *,
        detector: Callable[[], ObsidianStatus] | None = None,
        client_factory: Callable[[str], ObsidianClient] = ObsidianClient,
        ledger: Any = None,
        on_change: Callable[[bool], None] | None = None,
    ) -> None:
        self.vault_root = Path(vault_root)
        self._detector = detector or (lambda: detect_obsidian())
        self._client_factory = client_factory
        self.ledger = ledger
        self.on_change = on_change
        self.settings = ObsidianSettings.load(self.vault_root)
        self._status: ObsidianStatus = self._detector()
        self._client: ObsidianClient | None = (
            self._client_factory(self._status.cli_path) if self._status.cli_path else None
        )

    @property
    def active(self) -> bool:
        """True only when Obsidian + obsidian-cli are both detected and the user has not switched it off."""
        return self._status.available and (self.settings.enabled is not False)

    def status(self) -> dict[str, Any]:
        return {
            **self._status.to_dict(),
            "active": self.active,
            "enabled": self.active if self.settings.enabled is None else self.settings.enabled,
            "vault": self.settings.vault,
            "librarian_enabled": self.active,
        }

    def refresh(self) -> dict[str, Any]:
        was_active = self.active
        self._status = self._detector()
        self._client = self._client_factory(self._status.cli_path) if self._status.cli_path else None
        if self.active != was_active and self.on_change is not None:
            self.on_change(self.active)
        if self.ledger is not None:
            self.ledger.append("memory", "", "", event="obsidian_detect",
                               installed=self._status.installed, cli_enabled=self._status.cli_enabled,
                               active=self.active, vaults=len(self._status.vaults))
        return self.status()

    def update(self, *, enabled: bool | None = None, vault: str | None = None) -> dict[str, Any]:
        if enabled is True and not self._status.available:
            raise ValueError("Install Obsidian and enable Obsidian CLI before turning on the Obsidian knowledgebase.")
        was_active = self.active
        if enabled is not None:
            self.settings.enabled = enabled
        if vault is not None:
            self.settings.vault = vault.strip()
        self.settings.save(self.vault_root)
        if self.active != was_active and self.on_change is not None:
            self.on_change(self.active)
        if self.ledger is not None:
            self.ledger.append("settings", "", "", event="obsidian", active=self.active,
                               enabled=self.settings.enabled, has_vault=bool(self.settings.vault))
        return self.status()

    def search_snippets(self, query: str, limit: int = 5) -> list[str]:
        """Search the configured vault, or all detected vaults when none is pinned."""
        if not self.active or self._client is None:
            return []
        if self.settings.vault:
            hits = self._client.search_context(query, vault=self.settings.vault, limit=limit)
            return [h.format() for h in hits]
        vaults = [v.name for v in self._status.vaults]
        if not vaults:
            hits = self._client.search_context(query, vault="", limit=limit)
            return [h.format() for h in hits]
        out: list[str] = []
        seen: set[str] = set()
        for vname in vaults:
            if len(out) >= limit:
                break
            hits = self._client.search_context(query, vault=vname, limit=limit - len(out))
            for h in hits:
                line = f"[Obsidian ({vname}): {h.file}] {h.snippet}".strip() if len(vaults) > 1 else h.format()
                if len(vaults) > 1:
                    formatted = h.format()
                    # inject vault name cleanly after "[Obsidian"
                    line = formatted.replace("[Obsidian: ", f"[Obsidian ({vname}): ", 1)
                if line in seen:
                    continue
                seen.add(line)
                out.append(line)
                if len(out) >= limit:
                    break
        return out
