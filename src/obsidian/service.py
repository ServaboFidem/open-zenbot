"""Obsidian knowledgebase service: tracks detection, settings, CLI search, and Librarian/skills gating."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
import threading
from typing import Any

from .client import DEFAULT_TIMEOUT_S, ObsidianClient, ObsidianHit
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
        self._lock = threading.Lock()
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
        with self._lock:
            was_active = self.active
            self._status = self._detector()
            self._client = self._client_factory(self._status.cli_path) if self._status.cli_path else None
            now_active = self.active
            snap = self.status()
            installed, cli_enabled, vaults_n = self._status.installed, self._status.cli_enabled, len(self._status.vaults)
        if now_active != was_active and self.on_change is not None:
            self.on_change(now_active)
        if self.ledger is not None:
            self.ledger.append("memory", "", "", event="obsidian_detect",
                               installed=installed, cli_enabled=cli_enabled,
                               active=now_active, vaults=vaults_n)
        return snap

    def update(self, *, enabled: bool | None = None, vault: str | None = None) -> dict[str, Any]:
        with self._lock:
            if enabled is True and not self._status.available:
                raise ValueError("Install Obsidian and enable Obsidian CLI before turning on the Obsidian knowledgebase.")
            was_active = self.active
            next_settings = ObsidianSettings(
                enabled=self.settings.enabled if enabled is None else enabled,
                vault=self.settings.vault if vault is None else vault.strip(),
            )
            next_settings.save(self.vault_root)
            self.settings = next_settings
            now_active = self.active
            snap = self.status()
        if now_active != was_active and self.on_change is not None:
            self.on_change(now_active)
        if self.ledger is not None:
            self.ledger.append("settings", "", "", event="obsidian", active=now_active,
                               enabled=next_settings.enabled, has_vault=bool(next_settings.vault))
        return snap

    def search_snippets(self, query: str, limit: int = 5) -> list[str]:
        """Search the configured vault, or all detected vaults concurrently within a bounded deadline."""
        if not self.active or self._client is None:
            return []
        cap = max(1, int(limit))
        if self.settings.vault:
            hits = self._client.search_context(query, vault=self.settings.vault, limit=cap)
            return [h.format() for h in hits][:cap]
        vaults = [v.name for v in self._status.vaults]
        if not vaults:
            hits = self._client.search_context(query, vault="", limit=cap)
            return [h.format() for h in hits][:cap]
        if len(vaults) == 1:
            hits = self._client.search_context(query, vault=vaults[0], limit=cap)
            return [h.format() for h in hits][:cap]

        client = self._client
        budget = getattr(client, "timeout", DEFAULT_TIMEOUT_S)
        per_vault: dict[str, list[ObsidianHit]] = {}
        pool = ThreadPoolExecutor(max_workers=min(4, len(vaults)))
        try:
            futs = {pool.submit(client.search_context, query, vault=v, limit=cap): v for v in vaults}
            done, _ = wait(futs, timeout=budget)
            for fut in done:
                vname = futs[fut]
                try:
                    per_vault[vname] = fut.result()
                except Exception:  # noqa: BLE001
                    per_vault[vname] = []
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

        # Round-robin across vaults in order so the first vault cannot starve later vaults
        out: list[str] = []
        seen: set[str] = set()
        lists = [(v, per_vault.get(v, [])) for v in vaults]
        idx = 0
        while len(out) < cap:
            progressed = False
            for vname, hits in lists:
                if idx < len(hits):
                    progressed = True
                    line = hits[idx].format().replace("[Obsidian: ", f"[Obsidian ({vname}): ", 1)
                    if line not in seen:
                        seen.add(line)
                        out.append(line)
                        if len(out) >= cap:
                            break
            if not progressed:
                break
            idx += 1
        return out
