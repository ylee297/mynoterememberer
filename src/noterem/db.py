"""App SQLite: notes, summaries, sync_state."""
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes(
  id TEXT PRIMARY KEY, title TEXT, folder TEXT, created TEXT, modified TEXT,
  body TEXT, content_hash TEXT, deleted INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS summaries(
  id TEXT PRIMARY KEY, level TEXT, period TEXT, text TEXT,
  source_note_ids TEXT, updated TEXT, stale INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sync_state(key TEXT PRIMARY KEY, value TEXT);
"""


@dataclass
class Note:
    id: str
    title: str
    folder: str
    created: datetime
    modified: datetime
    body: str
    content_hash: str
    deleted: bool = False


def hash_note(title: str, body: str) -> str:
    return hashlib.sha256((title + "\x00" + body).encode()).hexdigest()


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _row_to_note(r: sqlite3.Row) -> Note:
    return Note(r["id"], r["title"], r["folder"], _dt(r["created"]), _dt(r["modified"]),
                r["body"], r["content_hash"], bool(r["deleted"]))


def upsert_note(conn: sqlite3.Connection, note: Note) -> Literal["new", "changed", "same"]:
    row = conn.execute("SELECT content_hash, deleted FROM notes WHERE id=?", (note.id,)).fetchone()
    vals = (note.title, note.folder, _iso(note.created), _iso(note.modified), note.body, note.content_hash)
    if row is None:
        conn.execute("INSERT INTO notes(title,folder,created,modified,body,content_hash,id,deleted) "
                     "VALUES(?,?,?,?,?,?,?,0)", vals + (note.id,))
        conn.commit()
        return "new"
    if row["content_hash"] == note.content_hash and not row["deleted"]:
        return "same"
    conn.execute("UPDATE notes SET title=?,folder=?,created=?,modified=?,body=?,content_hash=?,deleted=0 "
                 "WHERE id=?", vals + (note.id,))
    conn.commit()
    return "changed"


def mark_deleted_except(conn: sqlite3.Connection, live_ids: set[str]) -> list[str]:
    rows = conn.execute("SELECT id FROM notes WHERE deleted=0").fetchall()
    gone = [r["id"] for r in rows if r["id"] not in live_ids]
    for i in gone:
        conn.execute("UPDATE notes SET deleted=1 WHERE id=?", (i,))
    conn.commit()
    return gone


def get_note(conn: sqlite3.Connection, note_id: str) -> Note | None:
    r = conn.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
    return _row_to_note(r) if r else None


def list_notes(conn: sqlite3.Connection, start: datetime | None = None, end: datetime | None = None,
               folder: str | None = None) -> list[Note]:
    q, args = "SELECT * FROM notes WHERE deleted=0", []
    if start:
        q += " AND created>=?"; args.append(_iso(start))
    if end:
        q += " AND created<?"; args.append(_iso(end))
    if folder:
        q += " AND folder=?"; args.append(folder)
    q += " ORDER BY created"
    return [_row_to_note(r) for r in conn.execute(q, args)]
