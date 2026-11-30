"""Paired phones and one-time pairing codes.

A phone holds a long-lived credential (`ozp_...`); the settings file keeps only its SHA-256, never the credential.
The file lives in the settings folder beside the vault, owner only, written tmp-then-replace. A file that cannot be
read whole makes the store read-only (copied to `phones.json.bad-<time>`, never rewritten), so nothing matches."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import logging
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.memory.exclusion import exclusion
from src.vault_settings import settings_dir

FILE = "phones.json"
MAX_PHONES = 10
UNUSED_DAYS = 90
SEEN_WRITE_S = 600
CODE_TTL_S = 600
MAX_WRONG = 5
PREFIX = "ozp_"
DAMAGED = "The list of paired phones could not be read. No phone can sign in until it is fixed."
BAD_NAME = "A phone's name must be 1 to 60 characters."
FULL = "At most 10 phones. Revoke one first."
REVOKE_UNSAVED = ("The phone is signed out, but the list of phones could not be saved. "
                  "ZenBot will keep trying to save it.")

_ID = re.compile(r"[0-9a-f]{16}")
_HASH = re.compile(r"[0-9a-f]{64}")
_UNUSED_S = UNUSED_DAYS * 86400
_LINE_SEPARATORS = "  "
log = logging.getLogger(__name__)


class PhoneError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Unsaved(PhoneError):
    """A revoke that holds in memory (the phones are signed out) but whose file write failed; `flush` keeps trying."""

    def __init__(self, ids: list[str]) -> None:
        super().__init__(500, REVOKE_UNSAVED)
        self.ids = ids


def _iso(t: float) -> str:
    return datetime.fromtimestamp(int(t), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s: str) -> float:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def _hash(credential: str) -> str:
    return hashlib.sha256(credential.encode()).hexdigest()


def _clean_name(name: object) -> str:
    if not isinstance(name, str):
        raise PhoneError(422, BAD_NAME)
    kept = "".join(c for c in name if not unicodedata.category(c).startswith("C") and c not in _LINE_SEPARATORS)
    kept = kept.strip()
    if not 1 <= len(kept) <= 60:
        raise PhoneError(422, BAD_NAME)
    return kept


class PhoneStore:
    def __init__(self, vault_root: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = settings_dir(Path(vault_root)) / FILE
        self.clock = clock
        self.read_only = False
        self.error = ""
        self._phones: list[dict[str, Any]] = []  # times as floats; last_seen_at None or float
        self._written_seen: dict[str, float | None] = {}
        self._dirty = False  # a write failed: the file is behind what is in force, and flush writes it
        self._watch: dict[str, set[asyncio.Event]] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw["phones"]
            if not isinstance(items, list):
                raise ValueError
            phones = []
            for e in items:
                if not (isinstance(e, dict) and isinstance(e.get("id"), str) and _ID.fullmatch(e["id"])
                        and isinstance(e.get("hash"), str) and _HASH.fullmatch(e["hash"])
                        and isinstance(e.get("name"), str)):
                    raise ValueError
                seen = e.get("last_seen_at")
                phones.append({"id": e["id"], "name": e["name"], "hash": e["hash"],
                               "paired_at": _parse(e["paired_at"]),
                               "last_seen_at": _parse(seen) if seen is not None else None})
        except FileNotFoundError:
            return  # no file yet: an empty store
        except (OSError, ValueError, KeyError, TypeError):  # a file there that cannot be read whole: fail closed
            self.read_only = True
            self.error = DAMAGED
            self._keep_copy()
            return
        self._phones = phones
        self._written_seen = {p["id"]: p["last_seen_at"] for p in phones}

    def _keep_copy(self) -> None:
        """Copy the damaged file to `phones.json.bad-<unix seconds>`, made new (never over an existing file) and owner
        only before any byte is written; the original is only read. Best effort: a failure is logged by class name."""
        bad = self.path.with_name(f"{FILE}.bad-{int(self.clock())}")
        try:
            data = self.path.read_bytes()
            fd = os.open(bad, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        except OSError as e:
            log.warning("phones: could not copy the damaged phones file (%s)", type(e).__name__)
            return
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        except OSError as e:
            log.warning("phones: could not copy the damaged phones file (%s)", type(e).__name__)

    def _write(self) -> None:
        body = {"phones": [{"id": p["id"], "name": p["name"], "paired_at": _iso(p["paired_at"]),
                            "last_seen_at": _iso(p["last_seen_at"]) if p["last_seen_at"] is not None else None,
                            "hash": p["hash"]} for p in self._phones]}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(body, f, indent=2)
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)
        self._written_seen = {p["id"]: p["last_seen_at"] for p in self._phones}
        self._dirty = False

    def _save(self) -> bool:
        """Write the file; a failed write is logged by class name, never undoes an in-memory revoke, and leaves the
        store dirty, so the next `flush` writes it."""
        try:
            self._write()
            return True
        except OSError as e:
            self._dirty = True
            log.warning("phones: could not write the phones file (%s)", type(e).__name__)
            return False

    def _expired(self, p: dict[str, Any]) -> bool:
        last = p["last_seen_at"] if p["last_seen_at"] is not None else p["paired_at"]
        return self.clock() - last > _UNUSED_S

    def _fire(self, phone_id: str) -> None:
        for ev in self._watch.pop(phone_id, set()):
            ev.set()

    def match(self, credential: str) -> str | None:
        if self.read_only or not isinstance(credential, str):
            return None
        digest = _hash(credential)
        found = None
        for p in self._phones:  # every entry is compared, so timing does not say which one matched
            if hmac.compare_digest(p["hash"], digest):
                found = p
        if found is None or self._expired(found):
            return None
        found["last_seen_at"] = self.clock()
        return found["id"]

    def active(self, phone_id: str) -> bool:
        if self.read_only:
            return False
        return any(p["id"] == phone_id and not self._expired(p) for p in self._phones)

    def ready_to_pair(self, name: object) -> str:
        """The cleaned name, or PhoneError for a read-only store (409), a bad name (422) or a full list (409). The
        pairing route asks this before it tries the code, so none of these refusals spends it."""
        if self.read_only:
            raise PhoneError(409, DAMAGED)
        clean = _clean_name(name)
        if len(self._phones) >= MAX_PHONES:
            raise PhoneError(409, FULL)
        return clean

    def pair(self, name: str) -> tuple[dict, str]:
        clean = self.ready_to_pair(name)
        credential = PREFIX + secrets.token_urlsafe(32)
        exclusion.register_secret_value(credential)
        phone = {"id": secrets.token_hex(8), "name": clean, "hash": _hash(credential),
                 "paired_at": self.clock(), "last_seen_at": None}
        self._phones.append(phone)
        try:
            self._write()
        except OSError:
            self._phones.remove(phone)
            raise PhoneError(500, "The phone could not be saved.") from None
        return self.listing(None)[-1], credential

    def revoke(self, phone_id: str) -> bool:
        if self.read_only:
            return False
        keep = [p for p in self._phones if p["id"] != phone_id]
        if len(keep) == len(self._phones):
            return False
        self._phones = keep
        self._fire(phone_id)
        if not self._save():
            raise Unsaved([phone_id])
        return True

    def revoke_all(self) -> list[str]:
        if self.read_only:
            return []
        ids = [p["id"] for p in self._phones]
        if ids:
            self._phones = []
            for i in ids:
                self._fire(i)
            if not self._save():
                raise Unsaved(ids)
        return ids

    def expire(self) -> list[str]:
        if self.read_only:
            return []
        gone = [p["id"] for p in self._phones if self._expired(p)]
        if gone:
            self._phones = [p for p in self._phones if p["id"] not in gone]
            for i in gone:
                self._fire(i)
            self._save()
        return gone

    def flush(self, force: bool = False) -> None:
        """Write the file when an earlier write failed (a revoke or an expiry the file does not hold yet), else
        last_seen_at changes that are at least SEEN_WRITE_S newer than what the file holds. Raises OSError when the
        write fails (the store stays dirty)."""
        if self.read_only:
            return
        if self._dirty:
            self._write()
            return
        for p in self._phones:
            seen = p["last_seen_at"]
            before = self._written_seen.get(p["id"])
            if seen == before:
                continue
            if force or before is None or seen - before >= SEEN_WRITE_S:
                self._write()
                return

    def listing(self, you: str | None) -> list[dict]:
        out = []
        for p in self._phones:
            last = p["last_seen_at"] if p["last_seen_at"] is not None else p["paired_at"]
            out.append({"id": p["id"], "name": p["name"], "paired_at": _iso(p["paired_at"]),
                        "last_seen_at": _iso(p["last_seen_at"]) if p["last_seen_at"] is not None else None,
                        "expires_at": _iso(last + _UNUSED_S), "you": p["id"] == you})
        return out

    def watch(self, phone_id: str) -> asyncio.Event:
        # revokes must run on the event loop: Event.set() is not thread-safe
        ev = asyncio.Event()
        self._watch.setdefault(phone_id, set()).add(ev)
        return ev

    def unwatch(self, phone_id: str, event: asyncio.Event) -> None:
        s = self._watch.get(phone_id)
        if s:
            s.discard(event)
            if not s:
                del self._watch[phone_id]


class Pairing:
    """One live pairing code at a time: 32 random bytes as URL-safe base64, single use, ten minutes, five wrong tries."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self.clock = clock
        self._code = ""
        self._expires = 0.0
        self._wrong = 0
        self._voided = False

    def make(self) -> dict:
        self._code = secrets.token_urlsafe(32)
        self._expires = self.clock() + CODE_TTL_S
        self._wrong = 0
        self._voided = False
        exclusion.register_secret_value(self._code)
        return {"code": self._code, "expires_at": _iso(self._expires)}

    def void(self) -> None:
        self._code = ""

    def _live(self) -> bool:
        return bool(self._code) and self.clock() <= self._expires

    def try_code(self, code: str) -> str:
        """`paired` (the code is spent), `wrong` or `voided` (a wrong try the live code counted; `voided` on the one
        that voids it), or an empty string when no live code counted the try (none made, expired, spent or voided)."""
        if not self._live() or not isinstance(code, str):
            return ""
        if hmac.compare_digest(code.encode(), self._code.encode()):
            self._code = ""
            return "paired"
        self._wrong += 1
        if self._wrong >= MAX_WRONG:
            self._code = ""
            self._voided = True
            return "voided"
        return "wrong"

    def take(self, code: str) -> bool:
        return self.try_code(code) == "paired"

    def status(self) -> dict:
        live = self._live()
        return {"live": live, "expires_at": _iso(self._expires) if live else None,
                "wrong": self._wrong, "voided": self._voided}
