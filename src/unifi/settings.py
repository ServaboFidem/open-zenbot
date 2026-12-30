"""UniFi settings (unifi.json) and API key (unifi_keys.json, owner only).

Both live in the settings folder beside the vault, never inside it: bots can write the vault.
A key saved in Settings > Connected apps > UniFi wins over UNIFI_API_KEY in .env."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.harness.mcp_keys import hint
from src.memory.exclusion import exclusion
from src.vault_settings import settings_dir

SETTINGS_FILE = "unifi.json"
KEYS_FILE = "unifi_keys.json"
EVENTS_FILE = "unifi_events.sqlite3"

BAD_KEY = "A UniFi API key is plain text with no spaces, at most 200 characters."
BAD_HOST = "Enter a valid local UniFi console IP address or hostname (no https:// or path)."
BAD_PORT = "The port is a whole number from 1 to 65535."
BAD_SITE = "A site id is 1 to 64 letters, digits, dots, dashes or underscores."
BAD_COOLDOWN = "Doorbell cooldown is a whole number from 5 to 300 seconds."
BAD_VOLUME = "Sonos announcement volume is a whole number from 1 to 100."
BAD_CA_FILE = "The CA file path must be plain text, at most 500 characters."
BAD_TLS_NAME = "Enter a valid TLS server hostname (for example unifi.local), or leave empty."
BAD_SPEAKERS = "Choose 1 to 32 Sonos speaker names, or leave empty for all speakers."

_SITE_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
_LABEL_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_LINE_BREAKS = {"\u2028", "\u2029"}


def _read(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def clean_text(value: object, limit: int = 120) -> str:
    """Strip control chars, line breaks, and lone UTF-16 surrogates, collapse whitespace, and cap length."""
    if not isinstance(value, str):
        return ""
    chars: list[str] = []
    for ch in value:
        code = ord(ch)
        if 0xD800 <= code <= 0xDFFF:
            continue
        if ch in _LINE_BREAKS or unicodedata.category(ch) in ("Cc", "Cf"):
            chars.append(" ")
        else:
            chars.append(ch)
    return " ".join("".join(chars).split())[:limit]


def _valid_hostname(host: str) -> bool:
    if not host or len(host) > 253 or host.startswith(".") or host.endswith("."):
        return False
    return all(_LABEL_RE.fullmatch(label) for label in host.split("."))


def check_key(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError(BAD_KEY)
    key = value.strip()
    if not key or len(key) > 200 or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        raise ValueError(BAD_KEY)
    return key


def check_host(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(BAD_HOST)
    host = value.strip()
    if not host:
        return ""
    if len(host) > 253 or any(c.isspace() or ord(c) < 32 for c in host):
        raise ValueError(BAD_HOST)
    if any(ch in host for ch in ("/", "\\", "?", "#", "@")):
        raise ValueError(BAD_HOST)
    bare = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    try:
        ipaddress.ip_address(bare)
        return host if host.startswith("[") else bare
    except ValueError:
        pass
    if ":" in host:
        raise ValueError(BAD_HOST)
    if not _valid_hostname(host):
        raise ValueError(BAD_HOST)
    return host


def check_port(value: object) -> int:
    if not _is_int(value) or not (1 <= value <= 65535):  # type: ignore[operator]
        raise ValueError(BAD_PORT)
    return int(value)  # type: ignore[arg-type]


def check_site(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(BAD_SITE)
    site = value.strip()
    if not site:
        return ""
    if not _SITE_RE.fullmatch(site):
        raise ValueError(BAD_SITE)
    return site


def check_cooldown(value: object) -> int:
    if not _is_int(value) or not (5 <= value <= 300):  # type: ignore[operator]
        raise ValueError(BAD_COOLDOWN)
    return int(value)  # type: ignore[arg-type]


def check_volume(value: object) -> int:
    if not _is_int(value) or not (1 <= value <= 100):  # type: ignore[operator]
        raise ValueError(BAD_VOLUME)
    return int(value)  # type: ignore[arg-type]


def check_ca_file(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(BAD_CA_FILE)
    path = value.strip()
    if len(path) > 500 or any(ord(c) < 32 or c in _LINE_BREAKS for c in path):
        raise ValueError(BAD_CA_FILE)
    return path


def check_tls_server_name(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(BAD_TLS_NAME)
    name = value.strip()
    if not name:
        return ""
    if not _valid_hostname(name):
        raise ValueError(BAD_TLS_NAME)
    return name


def check_speakers(value: object) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError(BAD_SPEAKERS)
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            raise ValueError(BAD_SPEAKERS)
        name = clean_text(item, 120)
        if not name:
            continue
        folded = name.casefold()
        if folded not in seen:
            seen.add(folded)
            out.append(name)
    if not out:
        return None
    if len(out) > 32:
        raise ValueError(BAD_SPEAKERS)
    return out


def _env_port(env: Mapping[str, str]) -> int:
    raw = str(env.get("UNIFI_LOCAL_PORT") or "").strip()
    if not raw:
        return 443
    try:
        p = int(raw)
    except ValueError:
        return 443
    return p if 1 <= p <= 65535 else 443


def _env_verify_ssl(env: Mapping[str, str]) -> bool:
    raw = str(env.get("UNIFI_LOCAL_VERIFY_SSL") or "").strip().lower()
    if raw in ("false", "0", "no"):
        return False
    return True


@dataclass
class UniFiSettings:
    """Non-secret settings for the local UniFi OS console and doorbell alerts."""

    enabled: bool = True
    host: str = ""
    port: int | None = None
    verify_ssl: bool | None = None
    ca_file: str = ""
    tls_server_name: str = ""
    default_site: str = ""
    doorbell_watch: bool = True
    notify_desktop: bool = True
    notify_sonos: bool = True
    notify_sms: bool = True
    sonos_volume: int = 45
    sonos_speakers: list[str] | None = None
    cooldown_seconds: int = 30

    @classmethod
    def load(cls, vault_root: Path) -> "UniFiSettings":
        raw = _read(settings_dir(vault_root) / SETTINGS_FILE)
        kwargs: dict[str, Any] = {}
        if isinstance(raw.get("enabled"), bool):
            kwargs["enabled"] = raw["enabled"]
        try:
            if "host" in raw:
                kwargs["host"] = check_host(raw["host"])
        except ValueError:
            pass
        if raw.get("port") is not None:
            try:
                kwargs["port"] = check_port(raw["port"])
            except ValueError:
                pass
        if isinstance(raw.get("verify_ssl"), bool):
            kwargs["verify_ssl"] = raw["verify_ssl"]
        try:
            if "ca_file" in raw:
                kwargs["ca_file"] = check_ca_file(raw["ca_file"])
        except ValueError:
            pass
        try:
            if "tls_server_name" in raw:
                kwargs["tls_server_name"] = check_tls_server_name(raw["tls_server_name"])
        except ValueError:
            pass
        try:
            if "default_site" in raw:
                kwargs["default_site"] = check_site(raw["default_site"])
        except ValueError:
            pass
        for flag in ("doorbell_watch", "notify_desktop", "notify_sonos", "notify_sms"):
            if isinstance(raw.get(flag), bool):
                kwargs[flag] = raw[flag]
        if "sonos_volume" in raw:
            try:
                kwargs["sonos_volume"] = check_volume(raw["sonos_volume"])
            except ValueError:
                pass
        if "sonos_speakers" in raw:
            try:
                kwargs["sonos_speakers"] = check_speakers(raw["sonos_speakers"])
            except ValueError:
                pass
        if "cooldown_seconds" in raw:
            try:
                kwargs["cooldown_seconds"] = check_cooldown(raw["cooldown_seconds"])
            except ValueError:
                pass
        return cls(**kwargs)

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "host": self.host,
            "port": self.port,
            "verify_ssl": self.verify_ssl,
            "ca_file": self.ca_file,
            "tls_server_name": self.tls_server_name,
            "default_site": self.default_site,
            "doorbell_watch": self.doorbell_watch,
            "notify_desktop": self.notify_desktop,
            "notify_sonos": self.notify_sonos,
            "notify_sms": self.notify_sms,
            "sonos_volume": self.sonos_volume,
            "sonos_speakers": list(self.sonos_speakers) if self.sonos_speakers is not None else None,
            "cooldown_seconds": self.cooldown_seconds,
        }

    def save(self, vault_root: Path) -> None:
        path = settings_dir(vault_root) / SETTINGS_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(path)

    def effective_host(self, env: Mapping[str, str] | None = None) -> tuple[str, str]:
        e = os.environ if env is None else env
        if self.host:
            return self.host, "saved"
        raw = str(e.get("UNIFI_LOCAL_HOST") or "").strip()
        if raw:
            try:
                return check_host(raw), ".env"
            except ValueError:
                return "", ""
        return "", ""

    def effective_port(self, env: Mapping[str, str] | None = None) -> int:
        if self.port is not None:
            return self.port
        return _env_port(os.environ if env is None else env)

    def effective_verify_ssl(self, env: Mapping[str, str] | None = None) -> bool:
        if self.verify_ssl is not None:
            return self.verify_ssl
        return _env_verify_ssl(os.environ if env is None else env)

    def effective_ca_file(self, env: Mapping[str, str] | None = None) -> str:
        if self.ca_file:
            return self.ca_file
        return str((os.environ if env is None else env).get("UNIFI_LOCAL_CA_FILE") or "").strip()

    def effective_tls_server_name(self, env: Mapping[str, str] | None = None) -> str:
        if self.tls_server_name:
            return self.tls_server_name
        return str((os.environ if env is None else env).get("UNIFI_LOCAL_TLS_SERVER_NAME") or "").strip()

    def effective_site(self, env: Mapping[str, str] | None = None) -> str:
        if self.default_site:
            return self.default_site
        raw = str((os.environ if env is None else env).get("UNIFI_DEFAULT_SITE") or "").strip()
        if raw:
            try:
                return check_site(raw) or "default"
            except ValueError:
                return "default"
        return "default"

    def public(self, env: Mapping[str, str] | None = None) -> dict[str, Any]:
        host, host_source = self.effective_host(env)
        return {
            "enabled": self.enabled,
            "host": host,
            "host_source": host_source,
            "port": self.effective_port(env),
            "verify_ssl": self.effective_verify_ssl(env),
            "ca_file": self.effective_ca_file(env),
            "tls_server_name": self.effective_tls_server_name(env),
            "default_site": self.effective_site(env),
            "doorbell_watch": self.doorbell_watch,
            "notify_desktop": self.notify_desktop,
            "notify_sonos": self.notify_sonos,
            "notify_sms": self.notify_sms,
            "sonos_volume": self.sonos_volume,
            "sonos_speakers": list(self.sonos_speakers) if self.sonos_speakers is not None else None,
            "cooldown_seconds": self.cooldown_seconds,
        }


@dataclass
class UniFiKeys:
    """The UniFi API key, kept in <vault>-settings/unifi_keys.json (owner only)."""

    api_key: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if self.api_key:
            exclusion.register_secret_value(self.api_key)

    @classmethod
    def load(cls, vault_root: Path) -> "UniFiKeys":
        raw = _read(settings_dir(vault_root) / KEYS_FILE)
        val = raw.get("api_key")
        return cls(api_key=val.strip() if isinstance(val, str) else "")

    def save(self, vault_root: Path) -> None:
        path = settings_dir(vault_root) / KEYS_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"api_key": self.api_key}, f, indent=2)
        os.chmod(tmp, 0o600)
        tmp.replace(path)

    def effective(self, env: Mapping[str, str] | None = None) -> tuple[str, str]:
        """Return (key, source) where source is 'saved', '.env', or ''."""
        if self.api_key:
            exclusion.register_secret_value(self.api_key)
            return self.api_key, "saved"
        e = os.environ if env is None else env
        val = str(e.get("UNIFI_API_KEY") or "").strip()
        if val:
            exclusion.register_secret_value(val)
            return val, ".env"
        return "", ""

    def public(self, env: Mapping[str, str] | None = None) -> dict[str, Any]:
        key, source = self.effective(env)
        return {"key_set": bool(key), "key_source": source, "key_hint": hint(key)}
