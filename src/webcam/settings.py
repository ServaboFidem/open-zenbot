"""Webcam & facial recognition settings stored in `<vault>-settings/webcam.json` (never inside the vault)."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from src.vault_settings import settings_dir

SETTINGS_FILE = "webcam.json"
DB_FILE = "webcam.sqlite3"

MIN_DEVICE_INDEX = 0
MAX_DEVICE_INDEX = 15
MIN_POLL_S = 2
MAX_POLL_S = 60
MIN_AWAY_S = 15
MAX_AWAY_S = 3600
MIN_COOLDOWN_S = 30
MAX_COOLDOWN_S = 86400
MIN_THRESHOLD = 0.20
MAX_THRESHOLD = 0.85
MIN_VOLUME = 5
MAX_VOLUME = 80
DEFAULT_GREETING = "Welcome back, {name}!"


def clean_text(value: Any, limit: int = 120) -> str:
    text = " ".join(str(value or "").split()).strip()
    return text[:limit]


def check_device_index(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Camera index must be a whole number.")
    if not (MIN_DEVICE_INDEX <= value <= MAX_DEVICE_INDEX):
        raise ValueError(f"Camera index must be between {MIN_DEVICE_INDEX} and {MAX_DEVICE_INDEX}.")
    return value


def check_poll_interval(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Check interval must be a whole number of seconds.")
    if not (MIN_POLL_S <= value <= MAX_POLL_S):
        raise ValueError(f"Check interval must be between {MIN_POLL_S} and {MAX_POLL_S} seconds.")
    return value


def check_away_after(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Away timeout must be a whole number of seconds.")
    if not (MIN_AWAY_S <= value <= MAX_AWAY_S):
        raise ValueError(f"Away timeout must be between {MIN_AWAY_S} and {MAX_AWAY_S} seconds.")
    return value


def check_cooldown(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Greeting cooldown must be a whole number of seconds.")
    if not (MIN_COOLDOWN_S <= value <= MAX_COOLDOWN_S):
        raise ValueError(f"Greeting cooldown must be between {MIN_COOLDOWN_S} and {MAX_COOLDOWN_S} seconds.")
    return value


def check_threshold(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Match threshold must be a number.")
    val = round(float(value), 3)
    if not (MIN_THRESHOLD <= val <= MAX_THRESHOLD):
        raise ValueError(f"Match threshold must be between {MIN_THRESHOLD:.2f} and {MAX_THRESHOLD:.2f}.")
    return val


def check_volume(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Spoken greeting volume must be a whole number.")
    if not (MIN_VOLUME <= value <= MAX_VOLUME):
        raise ValueError(f"Spoken greeting volume must be between {MIN_VOLUME} and {MAX_VOLUME}.")
    return value


def check_speakers(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("Speakers must be a list of speaker names.")
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        name = clean_text(item, 80)
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            out.append(name)
    return out[:16]


def check_greeting(value: Any) -> str:
    text = clean_text(value, 160)
    return text or DEFAULT_GREETING


def check_person_name(value: Any) -> str:
    name = clean_text(value, 60)
    if not name:
        raise ValueError("Enter a name for the person to enroll.")
    return name


@dataclass
class WebcamSettings:
    enabled: bool = False
    device_index: int = 0
    presence_watch: bool = False
    poll_interval_seconds: int = 5
    away_after_seconds: int = 120
    greeting_cooldown_seconds: int = 600
    match_threshold: float = 0.38
    notify_desktop: bool = True
    notify_spoken: bool = False
    sonos_volume: int = 40
    sonos_speakers: list[str] = field(default_factory=list)
    greeting_template: str = DEFAULT_GREETING

    @classmethod
    def path_for(cls, vault_root: Path) -> Path:
        return settings_dir(vault_root) / SETTINGS_FILE

    @classmethod
    def load(cls, vault_root: Path) -> WebcamSettings:
        path = cls.path_for(vault_root)
        if not path.is_file():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        s = cls()
        if isinstance(raw.get("enabled"), bool):
            s.enabled = raw["enabled"]
        if isinstance(raw.get("presence_watch"), bool):
            s.presence_watch = raw["presence_watch"]
        if isinstance(raw.get("notify_desktop"), bool):
            s.notify_desktop = raw["notify_desktop"]
        if isinstance(raw.get("notify_spoken"), bool):
            s.notify_spoken = raw["notify_spoken"]
        for key, fn in (
            ("device_index", check_device_index),
            ("poll_interval_seconds", check_poll_interval),
            ("away_after_seconds", check_away_after),
            ("greeting_cooldown_seconds", check_cooldown),
            ("match_threshold", check_threshold),
            ("sonos_volume", check_volume),
            ("sonos_speakers", check_speakers),
            ("greeting_template", check_greeting),
        ):
            if key in raw:
                try:
                    setattr(s, key, fn(raw[key]))
                except ValueError:
                    pass
        return s

    def save(self, vault_root: Path) -> None:
        path = self.path_for(vault_root)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n"
        fd, tmp = tempfile.mkstemp(prefix=".webcam-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp, path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
