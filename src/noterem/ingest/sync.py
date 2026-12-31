"""Incremental pipeline: read notes -> app DB -> vector index; invalidate summaries."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from noterem import summarize
from noterem.store import db
from noterem.ingest import jxa, notestore

log = logging.getLogger(__name__)


@dataclass
class SyncReport:
    new: int = 0
    changed: int = 0
    deleted: int = 0
    skipped: int = 0
    source: str = ""


def read_all():
    try:
        return list(notestore.read_notes()), "notestore"
    except Exception as e:
        log.warning("NoteStore read failed (%s); falling back to Notes.app via JXA", e)
        return list(jxa.read_notes_jxa()), "jxa"


def _indexed_key(note_id: str) -> str:
    return f"indexed:{note_id}"


def sync(conn, index, read=read_all, tz: str = "Asia/Seoul") -> SyncReport:
    notes, source = read()
    rep = SyncReport(source=source)
    if not notes and db.list_notes(conn):
        raise RuntimeError("노트를 하나도 읽지 못했어요(권한 또는 Notes 앱 문제). 기존 데이터를 지우지 않고 중단합니다.")
    live: set[str] = set()
    for n in notes:
        live.add(n.id)
        status = db.upsert_note(conn, n)
        if status in ("new", "changed"):
            summarize.mark_stale(conn, summarize.affected_summary_ids(n.id, n.created, tz))
        row = conn.execute("SELECT value FROM sync_state WHERE key=?", (_indexed_key(n.id),)).fetchone()
        if row is None or row["value"] != n.content_hash:
            index.upsert_note_chunks(n)  # may raise OllamaDown; state below is only set on success
            conn.execute("INSERT OR REPLACE INTO sync_state(key,value) VALUES(?,?)",
                         (_indexed_key(n.id), n.content_hash))
            conn.commit()
            if status == "new":
                rep.new += 1
            else:
                rep.changed += 1
        else:
            rep.skipped += 1
    gone = db.mark_deleted_except(conn, live)
    if gone:
        index.delete_notes(gone)
        for gid in gone:
            note = db.get_note(conn, gid)
            if note:
                summarize.mark_stale(conn, summarize.affected_summary_ids(gid, note.created, tz))
            conn.execute("DELETE FROM sync_state WHERE key=?", (_indexed_key(gid),))
        conn.commit()
    rep.deleted = len(gone)
    return rep
