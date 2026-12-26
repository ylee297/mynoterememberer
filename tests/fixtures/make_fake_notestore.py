"""Build a fake NoteStore.sqlite with synthetic data for tests."""
import gzip
import sqlite3
from pathlib import Path


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _ld(field: int, payload: bytes) -> bytes:
    return _varint((field << 3) | 2) + _varint(len(payload)) + payload


def make_zdata(text: str) -> bytes:
    note = _ld(2, text.encode())
    doc = _varint((1 << 3) | 0) + _varint(0) + _ld(3, note)
    root = _varint((1 << 3) | 0) + _varint(0) + _ld(2, doc)
    return gzip.compress(root)


def build(path: Path, notes: list[dict]) -> Path:
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE ZICCLOUDSYNCINGOBJECT(Z_PK INTEGER PRIMARY KEY, ZIDENTIFIER TEXT, ZTITLE1 TEXT,
      ZTITLE2 TEXT, ZFOLDER INTEGER, ZNOTEDATA INTEGER, ZCREATIONDATE3 REAL, ZMODIFICATIONDATE1 REAL,
      ZMARKEDFORDELETION INTEGER, ZISPASSWORDPROTECTED INTEGER);
    CREATE TABLE ZICNOTEDATA(Z_PK INTEGER PRIMARY KEY, ZNOTE INTEGER, ZDATA BLOB);
    """)
    folders: dict[str, int] = {}
    pk = 1
    for n in notes:
        f = n.get("folder", "Notes")
        if f not in folders:
            c.execute("INSERT INTO ZICCLOUDSYNCINGOBJECT(Z_PK,ZTITLE2) VALUES(?,?)", (pk, f))
            folders[f] = pk
            pk += 1
    for n in notes:
        note_pk, data_pk = pk, pk + 1
        pk += 2
        c.execute("INSERT INTO ZICCLOUDSYNCINGOBJECT VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (note_pk, n["id"], n["title"], None, folders[n.get("folder", "Notes")], data_pk,
                   n["created"], n["modified"], n.get("trashed", 0), n.get("locked", 0)))
        z = n["zdata"] if "zdata" in n else make_zdata(n["text"])
        c.execute("INSERT INTO ZICNOTEDATA VALUES(?,?,?)", (data_pk, note_pk, z))
    c.commit()
    c.close()
    return path
