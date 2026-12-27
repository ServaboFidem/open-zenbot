"""Detect whether Obsidian is installed and whether Obsidian CLI is enabled on this machine."""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ObsidianVault:
    id: str
    name: str
    path: str
    open: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "path": self.path, "open": self.open}


@dataclass(frozen=True)
class ObsidianStatus:
    installed: bool
    cli_enabled: bool
    cli_path: str | None = None
    config_path: str | None = None
    vaults: list[ObsidianVault] = field(default_factory=list)

    @property
    def available(self) -> bool:
        return self.installed and self.cli_enabled and bool(self.cli_path)

    def to_dict(self) -> dict[str, Any]:
        return {
            "installed": self.installed,
            "cli_enabled": self.cli_enabled,
            "available": self.available,
            "cli_path": self.cli_path,
            "vaults": [v.to_dict() for v in self.vaults],
        }


def default_config_path() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "obsidian" / "obsidian.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "obsidian" / "obsidian.json"
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg) / "obsidian" / "obsidian.json"


def _candidate_cli_paths() -> list[Path]:
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
        return [
            Path(pf) / "Obsidian" / "Obsidian.com",
            Path(local) / "Programs" / "obsidian" / "Obsidian.com",
            Path(local) / "Obsidian" / "Obsidian.com",
        ]
    if sys.platform == "darwin":
        return [Path("/Applications/Obsidian.app/Contents/MacOS/obsidian")]
    return [Path("/usr/bin/obsidian"), Path("/usr/local/bin/obsidian")]


def _candidate_app_paths() -> list[Path]:
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
        return [
            Path(pf) / "Obsidian" / "Obsidian.exe",
            Path(local) / "Programs" / "obsidian" / "Obsidian.exe",
            Path(local) / "Obsidian" / "Obsidian.exe",
        ]
    if sys.platform == "darwin":
        return [Path("/Applications/Obsidian.app")]
    return [Path("/usr/bin/obsidian"), Path("/opt/Obsidian/obsidian")]


def _find_cli(which: Callable[[str], str | None], exists: Callable[[Path], bool]) -> str | None:
    names = ("Obsidian.com", "obsidian") if sys.platform == "win32" else ("obsidian",)
    for name in names:
        found = which(name)
        if found:
            return found
    for p in _candidate_cli_paths():
        if exists(p):
            return str(p)
    return None


def detect_obsidian(
    *,
    config_path: Path | None = None,
    which: Callable[[str], str | None] = shutil.which,
    exists: Callable[[Path], bool] | None = None,
) -> ObsidianStatus:
    """Inspect local Obsidian config and CLI binary without launching Obsidian."""
    check = exists or (lambda p: p.exists())
    cfg = config_path or default_config_path()
    cli_path = _find_cli(which, check)

    data: dict[str, Any] = {}
    has_cfg = False
    if check(cfg):
        has_cfg = True
        try:
            raw = json.loads(cfg.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        except (OSError, ValueError):
            data = {}

    vaults: list[ObsidianVault] = []
    raw_vaults = data.get("vaults")
    if isinstance(raw_vaults, dict):
        for vid, info in raw_vaults.items():
            if not isinstance(info, dict):
                continue
            vpath = str(info.get("path") or "").strip()
            if not vpath:
                continue
            name = Path(vpath).name or vid
            vaults.append(ObsidianVault(id=str(vid), name=name, path=vpath, open=bool(info.get("open", False))))
    vaults.sort(key=lambda v: (not v.open, v.name.lower()))

    has_app = any(check(p) for p in _candidate_app_paths())
    installed = bool(cli_path) or has_cfg or has_app
    cli_flag = bool(data.get("cli", False))
    cli_enabled = cli_flag and bool(cli_path)

    return ObsidianStatus(
        installed=installed,
        cli_enabled=cli_enabled,
        cli_path=cli_path,
        config_path=str(cfg) if has_cfg else None,
        vaults=vaults,
    )
