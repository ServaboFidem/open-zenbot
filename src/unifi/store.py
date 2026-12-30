"""Persistent SQLite store for UniFi doorbell rings and alerts (<vault>-settings/unifi_events.sqlite3)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any


class UniFiEventStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                device_id TEXT NOT NULL,
                device_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                received_at REAL NOT NULL,
                read_at TEXT,
                channels TEXT NOT NULL,
                metadata TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_unifi_events_received ON events (received_at DESC)")
            yield db

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        try:
            channels = json.loads(row["channels"])
        except (TypeError, ValueError):
            channels = {}
        try:
            metadata = json.loads(row["metadata"])
        except (TypeError, ValueError):
            metadata = {}
        return {
            "id": row["id"],
            "kind": row["kind"],
            "device_id": row["device_id"],
            "device_name": row["device_name"],
            "summary": row["summary"],
            "occurred_at": row["occurred_at"],
            "received_at": row["received_at"],
            "read_at": row["read_at"],
            "channels": channels if isinstance(channels, dict) else {},
            "metadata": metadata if isinstance(metadata, dict) else {},
        }

    def record(
        self,
        event_id: str,
        *,
        kind: str,
        device_id: str,
        device_name: str,
        summary: str,
        occurred_at: str,
        received_at: float,
        channels: dict[str, str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """Insert a new event, returning False if its id was already recorded."""
        with self._db() as db:
            cur = db.execute(
                """INSERT OR IGNORE INTO events
                   (id, kind, device_id, device_name, summary, occurred_at, received_at, read_at, channels, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)""",
                (
                    event_id,
                    kind,
                    device_id,
                    device_name,
                    summary,
                    occurred_at,
                    float(received_at),
                    json.dumps(channels or {}, ensure_ascii=False),
                    json.dumps(metadata or {}, ensure_ascii=False),
                ),
            )
            return cur.rowcount == 1

    def update_channels(self, event_id: str, channels: dict[str, str]) -> None:
        with self._db() as db:
            row = db.execute("SELECT channels FROM events WHERE id=?", (event_id,)).fetchone()
            if row is None:
                return
            try:
                existing = json.loads(row["channels"])
            except (TypeError, ValueError):
                existing = {}
            merged = {**(existing if isinstance(existing, dict) else {}), **channels}
            db.execute("UPDATE events SET channels=? WHERE id=?", (json.dumps(merged, ensure_ascii=False), event_id))

    def get(self, event_id: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        return self._decode(row) if row is not None else None

    def recent(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        unread_only: bool = False,
        since: float | None = None,
    ) -> list[dict[str, Any]]:
        cap = max(1, min(int(limit), 200))
        clauses: list[str] = []
        params: list[Any] = []
        if kind:
            clauses.append("kind=?")
            params.append(kind)
        if unread_only:
            clauses.append("read_at IS NULL")
        if since is not None:
            clauses.append("received_at>=?")
            params.append(float(since))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM events{where} ORDER BY received_at DESC, rowid DESC LIMIT ?"
        params.append(cap)
        with self._db() as db:
            rows = db.execute(sql, params).fetchall()
        return [self._decode(r) for r in rows]

    def unread_count(self, *, kind: str | None = None) -> int:
        if kind:
            sql = "SELECT COUNT(*) FROM events WHERE read_at IS NULL AND kind=?"
            params: tuple[Any, ...] = (kind,)
        else:
            sql = "SELECT COUNT(*) FROM events WHERE read_at IS NULL"
            params = ()
        with self._db() as db:
            return int(db.execute(sql, params).fetchone()[0])

    def mark_read(self, event_id: str | None = None, *, at: str) -> int:
        with self._db() as db:
            if event_id is None:
                return db.execute("UPDATE events SET read_at=? WHERE read_at IS NULL", (at,)).rowcount
            return db.execute("UPDATE events SET read_at=? WHERE id=? AND read_at IS NULL", (at, event_id)).rowcount

    def prune(self, before: float) -> int:
        with self._db() as db:
            return db.execute("DELETE FROM events WHERE received_at < ?", (float(before),)).rowcount
