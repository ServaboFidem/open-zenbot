"""Persistent SQLite store for enrolled faces, embeddings, and presence events (<vault>-settings/webcam.sqlite3)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _iso_now() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class WebcamStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("""CREATE TABLE IF NOT EXISTS people (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name_key TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                thumbnail_b64 TEXT NOT NULL,
                memory_person TEXT NOT NULL DEFAULT ''
            )""")
            cols = {r["name"] for r in db.execute("PRAGMA table_info(people)").fetchall()}
            if "memory_person" not in cols:
                db.execute("ALTER TABLE people ADD COLUMN memory_person TEXT NOT NULL DEFAULT ''")
            if "name_key" not in cols:
                db.execute("ALTER TABLE people ADD COLUMN name_key TEXT NOT NULL DEFAULT ''")
            # Backfill Unicode casefolded name_key and merge any pre-existing Unicode collisions
            # before creating the unique index (preserving all embeddings and presence references).
            missing = db.execute("SELECT id, name FROM people WHERE name_key = ''").fetchall()
            for r in missing:
                db.execute("UPDATE people SET name_key=? WHERE id=?", (str(r["name"]).casefold(), r["id"]))
            dup_keys = db.execute(
                "SELECT name_key FROM people GROUP BY name_key HAVING COUNT(*) > 1"
            ).fetchall()
            for dk in dup_keys:
                rows = db.execute(
                    "SELECT id, memory_person, thumbnail_b64 FROM people WHERE name_key=? ORDER BY created_at ASC, id ASC",
                    (dk["name_key"],),
                ).fetchall()
                keeper_id = rows[0]["id"]
                keeper_mp = str(rows[0]["memory_person"] or "")
                keeper_thumb = str(rows[0]["thumbnail_b64"] or "")
                for dup in rows[1:]:
                    dup_id = dup["id"]
                    db.execute("UPDATE embeddings SET person_id=? WHERE person_id=?", (keeper_id, dup_id))
                    db.execute("UPDATE events SET person_id=? WHERE person_id=?", (keeper_id, dup_id))
                    if not keeper_mp and dup["memory_person"]:
                        keeper_mp = str(dup["memory_person"])
                    if not keeper_thumb and dup["thumbnail_b64"]:
                        keeper_thumb = str(dup["thumbnail_b64"])
                    # Keep the newer presence_state if the keeper doesn't have one
                    has_ps = db.execute("SELECT 1 FROM presence_state WHERE person_id=?", (keeper_id,)).fetchone()
                    if not has_ps:
                        db.execute("UPDATE presence_state SET person_id=? WHERE person_id=?", (keeper_id, dup_id))
                    db.execute("DELETE FROM people WHERE id=?", (dup_id,))
                db.execute(
                    "UPDATE people SET memory_person=?, thumbnail_b64=? WHERE id=?",
                    (keeper_mp, keeper_thumb, keeper_id),
                )
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_webcam_people_name_key ON people (name_key)")
            db.execute("""CREATE TABLE IF NOT EXISTS embeddings (
                id TEXT PRIMARY KEY,
                person_id TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE,
                vector TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_webcam_emb_person ON embeddings (person_id)")
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                person_id TEXT NOT NULL,
                person_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                confidence REAL NOT NULL,
                occurred_at TEXT NOT NULL,
                received_at REAL NOT NULL,
                read_at TEXT,
                channels TEXT NOT NULL,
                metadata TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_webcam_events_received ON events (received_at DESC)")
            db.execute("""CREATE TABLE IF NOT EXISTS presence_state (
                person_id TEXT PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
                last_seen_at TEXT NOT NULL,
                last_seen_ts REAL NOT NULL,
                last_seen_date TEXT NOT NULL,
                first_seen_today_at TEXT NOT NULL,
                away_since_at TEXT NOT NULL DEFAULT '',
                away_since_ts REAL,
                sessions_today INTEGER NOT NULL DEFAULT 1,
                last_greeting_kind TEXT NOT NULL DEFAULT '',
                last_greeting_at TEXT NOT NULL DEFAULT ''
            )""")
            yield db

    # --- Enrolled people & embeddings ---

    def enroll_sample(
        self,
        *,
        name: str,
        vector: list[float],
        thumbnail_b64: str = "",
        person_id: str | None = None,
        memory_person: str | None = None,
    ) -> dict[str, Any]:
        """Add a face embedding sample for a new or existing person (matched by `person_id` or case-insensitive `name`)."""
        now = _iso_now()
        name_key = name.casefold()
        with self._db() as db:
            row = None
            if person_id:
                row = db.execute("SELECT * FROM people WHERE id=?", (person_id,)).fetchone()
                if row is None:
                    raise LookupError("That enrolled person was not found.")
            if row is None:
                row = db.execute("SELECT * FROM people WHERE name_key=?", (name_key,)).fetchone()
            if row is None:
                pid = uuid.uuid4().hex[:12]
                mp = str(memory_person or "")
                db.execute(
                    "INSERT INTO people (id, name, name_key, created_at, updated_at, thumbnail_b64, memory_person) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (pid, name, name_key, now, now, thumbnail_b64, mp),
                )
            else:
                pid = str(row["id"])
                thumb = thumbnail_b64 or str(row["thumbnail_b64"] or "")
                mp = str(row["memory_person"] or "") if memory_person is None else str(memory_person)
                db.execute(
                    "UPDATE people SET name=?, name_key=?, updated_at=?, thumbnail_b64=?, memory_person=? WHERE id=?",
                    (name, name_key, now, thumb, mp, pid),
                )
            eid = uuid.uuid4().hex[:12]
            db.execute(
                "INSERT INTO embeddings (id, person_id, vector, created_at) VALUES (?, ?, ?, ?)",
                (eid, pid, json.dumps(vector), now),
            )
            return self._get_person_in(db, pid)

    def link_memory_person(self, person_id: str, memory_person: str) -> dict[str, Any]:
        now = _iso_now()
        with self._db() as db:
            cur = db.execute(
                "UPDATE people SET memory_person=?, updated_at=? WHERE id=?",
                (str(memory_person or ""), now, person_id),
            )
            if cur.rowcount == 0:
                raise LookupError("Person not found.")
            return self._get_person_in(db, person_id)

    def _get_person_in(self, db: sqlite3.Connection, person_id: str) -> dict[str, Any]:
        row = db.execute(
            """SELECT p.id, p.name, p.created_at, p.updated_at, p.thumbnail_b64, p.memory_person,
                      COUNT(e.id) AS sample_count
               FROM people p LEFT JOIN embeddings e ON e.person_id = p.id
               WHERE p.id = ? GROUP BY p.id""",
            (person_id,),
        ).fetchone()
        if row is None:
            raise LookupError("Person not found.")
        return {
            "id": row["id"],
            "name": row["name"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "sample_count": int(row["sample_count"]),
            "thumbnail_b64": row["thumbnail_b64"],
            "memory_person": str(row["memory_person"] or ""),
        }

    def list_people(self) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute(
                """SELECT p.id, p.name, p.created_at, p.updated_at, p.thumbnail_b64, p.memory_person,
                          COUNT(e.id) AS sample_count
                   FROM people p LEFT JOIN embeddings e ON e.person_id = p.id
                   GROUP BY p.id ORDER BY p.name COLLATE NOCASE ASC"""
            ).fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "sample_count": int(r["sample_count"]),
                "thumbnail_b64": r["thumbnail_b64"],
                "memory_person": str(r["memory_person"] or ""),
            }
            for r in rows
        ]

    def delete_person(self, person_id: str) -> bool:
        with self._db() as db:
            cur = db.execute("DELETE FROM people WHERE id=?", (person_id,))
            return cur.rowcount > 0

    def all_samples(self) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute(
                """SELECT e.id, e.person_id, p.name AS person_name, p.memory_person, e.vector
                   FROM embeddings e JOIN people p ON p.id = e.person_id"""
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                vec = json.loads(r["vector"])
            except (TypeError, ValueError):
                continue
            if isinstance(vec, list) and vec:
                out.append({
                    "id": r["id"],
                    "person_id": r["person_id"],
                    "person_name": r["person_name"],
                    "memory_person": str(r["memory_person"] or ""),
                    "vector": vec,
                })
        return out

    def people_count(self) -> int:
        with self._db() as db:
            row = db.execute("SELECT COUNT(*) AS n FROM people").fetchone()
            return int(row["n"]) if row else 0

    # --- Per-person persistent presence state ---

    @staticmethod
    def _decode_presence(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "person_id": row["person_id"],
            "last_seen_at": row["last_seen_at"],
            "last_seen_ts": float(row["last_seen_ts"]),
            "last_seen_date": row["last_seen_date"],
            "first_seen_today_at": row["first_seen_today_at"],
            "away_since_at": row["away_since_at"],
            "away_since_ts": float(row["away_since_ts"]) if row["away_since_ts"] is not None else None,
            "sessions_today": int(row["sessions_today"]),
            "last_greeting_kind": row["last_greeting_kind"],
            "last_greeting_at": row["last_greeting_at"],
        }

    def get_presence_state(self, person_id: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM presence_state WHERE person_id=?", (person_id,)).fetchone()
        return self._decode_presence(row) if row is not None else None

    def all_presence_states(self) -> dict[str, dict[str, Any]]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM presence_state").fetchall()
        return {str(r["person_id"]): self._decode_presence(r) for r in rows}

    def upsert_presence_seen(
        self,
        *,
        person_id: str,
        seen_at: str,
        seen_ts: float,
        seen_date: str,
        first_seen_today_at: str,
        sessions_today: int,
        last_greeting_kind: str = "",
        last_greeting_at: str = "",
    ) -> dict[str, Any]:
        with self._db() as db:
            db.execute(
                """INSERT INTO presence_state
                   (person_id, last_seen_at, last_seen_ts, last_seen_date, first_seen_today_at,
                    away_since_at, away_since_ts, sessions_today, last_greeting_kind, last_greeting_at)
                   VALUES (?, ?, ?, ?, ?, '', NULL, ?, ?, ?)
                   ON CONFLICT(person_id) DO UPDATE SET
                    last_seen_at=excluded.last_seen_at,
                    last_seen_ts=excluded.last_seen_ts,
                    last_seen_date=excluded.last_seen_date,
                    first_seen_today_at=excluded.first_seen_today_at,
                    away_since_at='',
                    away_since_ts=NULL,
                    sessions_today=excluded.sessions_today,
                    last_greeting_kind=CASE WHEN excluded.last_greeting_kind != '' THEN excluded.last_greeting_kind ELSE presence_state.last_greeting_kind END,
                    last_greeting_at=CASE WHEN excluded.last_greeting_at != '' THEN excluded.last_greeting_at ELSE presence_state.last_greeting_at END""",
                (
                    person_id,
                    seen_at,
                    float(seen_ts),
                    seen_date,
                    first_seen_today_at,
                    int(sessions_today),
                    last_greeting_kind,
                    last_greeting_at,
                ),
            )
            row = db.execute("SELECT * FROM presence_state WHERE person_id=?", (person_id,)).fetchone()
            assert row is not None
            return self._decode_presence(row)

    def mark_presence_away(self, person_id: str, *, away_at: str, away_ts: float) -> None:
        with self._db() as db:
            db.execute(
                "UPDATE presence_state SET away_since_at=?, away_since_ts=? WHERE person_id=?",
                (away_at, float(away_ts), person_id),
            )

    # --- Presence & welcome-back events ---

    @staticmethod
    def _decode_event(row: sqlite3.Row) -> dict[str, Any]:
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
            "person_id": row["person_id"],
            "person_name": row["person_name"],
            "summary": row["summary"],
            "confidence": float(row["confidence"]),
            "occurred_at": row["occurred_at"],
            "received_at": float(row["received_at"]),
            "read_at": row["read_at"],
            "channels": channels if isinstance(channels, dict) else {},
            "metadata": metadata if isinstance(metadata, dict) else {},
        }

    def record_event(
        self,
        event_id: str,
        *,
        kind: str,
        person_id: str,
        person_name: str,
        summary: str,
        confidence: float,
        occurred_at: str,
        received_at: float,
        channels: dict[str, str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        with self._db() as db:
            cur = db.execute(
                """INSERT OR IGNORE INTO events
                   (id, kind, person_id, person_name, summary, confidence, occurred_at, received_at, read_at, channels, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)""",
                (
                    event_id,
                    kind,
                    person_id,
                    person_name,
                    summary,
                    float(confidence),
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

    def get_event(self, event_id: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        return self._decode_event(row) if row is not None else None

    def recent_events(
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
            clauses.append("kind = ?")
            params.append(kind)
        if unread_only:
            clauses.append("read_at IS NULL")
        if since is not None:
            clauses.append("received_at >= ?")
            params.append(float(since))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(cap)
        with self._db() as db:
            rows = db.execute(
                f"SELECT * FROM events {where} ORDER BY received_at DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        return [self._decode_event(r) for r in rows]

    def unread_count(self, *, kind: str | None = None, kinds: tuple[str, ...] | None = None) -> int:
        with self._db() as db:
            if kinds:
                placeholders = ",".join("?" for _ in kinds)
                row = db.execute(
                    f"SELECT COUNT(*) AS n FROM events WHERE read_at IS NULL AND kind IN ({placeholders})",
                    kinds,
                ).fetchone()
            elif kind:
                row = db.execute("SELECT COUNT(*) AS n FROM events WHERE read_at IS NULL AND kind=?", (kind,)).fetchone()
            else:
                row = db.execute("SELECT COUNT(*) AS n FROM events WHERE read_at IS NULL").fetchone()
            return int(row["n"]) if row else 0

    def mark_read(self, event_id: str, when: str) -> bool:
        with self._db() as db:
            cur = db.execute("UPDATE events SET read_at=? WHERE id=? AND read_at IS NULL", (when, event_id))
            return cur.rowcount > 0

    def mark_all_read(self, when: str) -> int:
        with self._db() as db:
            cur = db.execute("UPDATE events SET read_at=? WHERE read_at IS NULL", (when,))
            return cur.rowcount

    def prune_older_than(self, cutoff_ts: float) -> int:
        with self._db() as db:
            cur = db.execute("DELETE FROM events WHERE received_at < ?", (float(cutoff_ts),))
            return cur.rowcount
