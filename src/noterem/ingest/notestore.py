"""Read Apple Notes straight from NoteStore.sqlite (a read-only copy)."""
from __future__ import annotations

import gzip
import logging
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from noterem.store.db import Note, hash_note

log = logging.getLogger(__name__)

CORE_DATA_EPOCH = 978307200
DEFAULT_DB = Path.home() / "Library/Group Containers/group.com.apple.notes/NoteStore.sqlite"


def _read_varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = result = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7


def _field(buf: bytes, wanted: int) -> bytes | None:
    """Return the first length-delimited field `wanted` of a protobuf message."""
    i = 0
    while i < len(buf):
        key, i = _read_varint(buf, i)
        field, wire = key >> 3, key & 7
        if wire == 0:
            _, i = _read_varint(buf, i)
        elif wire == 2:
            n, i = _read_varint(buf, i)
            if field == wanted:
                return buf[i:i + n]
            i += n
        elif wire == 1:
            i += 8
        elif wire == 5:
            i += 4
        else:
            raise ValueError(f"unsupported wire type {wire}")
    return None


def parse_note_text(zdata: bytes) -> str:
    """gunzip -> root.document(2) -> document.note(3) -> note.note_text(2)."""
    root = gzip.decompress(zdata)
    doc = _field(root, 2)
    note = _field(doc, 3) if doc is not None else None
    text = _field(note, 2) if note is not None else None
    if text is None:
        raise ValueError("note text not found")
    return text.decode("utf-8", errors="replace")


def _dt(core_seconds: float | None) -> datetime:
    return datetime.fromtimestamp((core_seconds or 0) + CORE_DATA_EPOCH, tz=timezone.utc)


QUERY = """
SELECT o.ZIDENTIFIER AS ident, o.ZTITLE1 AS title, f.ZTITLE2 AS folder,
       o.ZCREATIONDATE3 AS created, o.ZMODIFICATIONDATE1 AS modified, d.ZDATA AS data
FROM ZICCLOUDSYNCINGOBJECT o
JOIN ZICNOTEDATA d ON d.ZNOTE = o.Z_PK
LEFT JOIN ZICCLOUDSYNCINGOBJECT f ON f.Z_PK = o.ZFOLDER
WHERE COALESCE(o.ZMARKEDFORDELETION,0)=0 AND COALESCE(o.ZISPASSWORDPROTECTED,0)=0
"""


def read_notes(db_path: Path = DEFAULT_DB) -> Iterator[Note]:
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "copy.sqlite"
        shutil.copy2(db_path, dst)
        for suffix in ("-wal", "-shm"):  # include uncheckpointed writes
            side = Path(str(db_path) + suffix)
            if side.exists():
                shutil.copy2(side, Path(str(dst) + suffix))
        conn = sqlite3.connect(f"file:{dst}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            for r in conn.execute(QUERY):
                try:
                    body = parse_note_text(r["data"])
                except Exception as e:
                    log.warning("skip note %s: %s", r["ident"], e)
                    continue
                title = r["title"] or ""
                yield Note(r["ident"], title, r["folder"] or "", _dt(r["created"]), _dt(r["modified"]),
                           body, hash_note(title, body))
        finally:
            conn.close()
