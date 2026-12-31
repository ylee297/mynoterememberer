"""Chunking + LanceDB storage + hybrid (vector + BM25, RRF) search."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import lancedb
import numpy as np
from rank_bm25 import BM25Okapi

from noterem.store.db import Note

TABLE = "items"
RRF_K = 60


def chunk_note(note: Note, max_chars: int = 1200) -> list[str]:
    body = note.body.strip()
    if not body:
        return []
    pieces: list[str] = []
    for para in body.split("\n"):
        para = para.strip()
        if not para:
            continue
        if len(para) <= max_chars:
            pieces.append(para)
            continue
        sentences = re.split(r"(?<=[.!?。])\s+", para)
        for s in sentences:
            while len(s) > max_chars:
                pieces.append(s[:max_chars])
                s = s[max_chars:]
            if s:
                pieces.append(s)
    chunks, cur = [], ""
    for p in pieces:
        if cur and len(cur) + 1 + len(p) > max_chars:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur}\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return chunks


def _tokens(text: str) -> list[str]:
    toks = re.findall(r"\w+", text.lower())
    out = list(toks)
    for t in toks:  # Hangul bigrams so partial Korean words still match
        if re.search(r"[가-힣]", t) and len(t) > 1:
            out += [t[i:i + 2] for i in range(len(t) - 1)]
    return out


def _period_start(period: str) -> datetime:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", period)
    if m:
        return datetime(int(m[1]), int(m[2]), int(m[3]), tzinfo=timezone.utc)
    m = re.fullmatch(r"(\d{4})-(\d{2})", period)
    if m:
        return datetime(int(m[1]), int(m[2]), 1, tzinfo=timezone.utc)
    m = re.fullmatch(r"(\d{4})-Q([1-4])", period)
    if m:
        return datetime(int(m[1]), (int(m[2]) - 1) * 3 + 1, 1, tzinfo=timezone.utc)
    m = re.fullmatch(r"(\d{4})", period)
    if m:
        return datetime(int(m[1]), 1, 1, tzinfo=timezone.utc)
    return datetime(1970, 1, 1, tzinfo=timezone.utc)


@dataclass
class Hit:
    kind: str
    text: str
    note_ids: list[str]
    level: str
    period: str
    score: float


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


class VectorIndex:
    def __init__(self, path: Path, client):
        Path(path).mkdir(parents=True, exist_ok=True)
        self._db = lancedb.connect(str(path))
        self._client = client

    def _tbl(self):
        return self._db.open_table(TABLE) if self._db.table_exists([TABLE]) else None

    def _add(self, rows: list[dict]):
        if not rows:
            return
        t = self._tbl()
        if t is None:
            self._db.create_table(TABLE, data=rows)
        else:
            t.add(rows)

    @staticmethod
    def _q(s: str) -> str:
        return s.replace("'", "''")

    def _delete_where(self, cond: str):
        t = self._tbl()
        if t is not None:
            t.delete(cond)

    def upsert_note_chunks(self, note: Note) -> None:
        self._delete_where(f"kind = 'chunk' AND note_id = '{self._q(note.id)}'")
        chunks = chunk_note(note)
        if not chunks:
            return
        vecs = self._client.embed([f"{note.title}\n{c}" for c in chunks])
        self._add([{"id": f"{note.id}#{i}", "vector": v, "kind": "chunk", "level": "", "period": "",
                    "note_ids": json.dumps([note.id]), "note_id": note.id, "folder": note.folder,
                    "created": _iso(note.created), "text": c} for i, (c, v) in enumerate(zip(chunks, vecs))])

    def upsert_summary(self, summary_id: str, text: str, level: str, period: str, note_ids: list[str]) -> None:
        self._delete_where(f"id = '{self._q(summary_id)}'")
        v = self._client.embed([text])[0]
        self._add([{"id": summary_id, "vector": v, "kind": "summary", "level": level, "period": period,
                    "note_ids": json.dumps(note_ids), "note_id": "", "folder": "",
                    "created": _iso(_period_start(period)), "text": text}])

    def delete_notes(self, ids: list[str]) -> None:
        if ids:
            lst = ",".join(f"'{self._q(i)}'" for i in ids)
            self._delete_where(f"kind = 'chunk' AND note_id IN ({lst})")

    def search(self, query: str, k: int = 8, kind: str | None = None, start: datetime | None = None,
               end: datetime | None = None, folder: str | None = None) -> list[Hit]:
        t = self._tbl()
        if t is None:
            return []
        rows = t.to_arrow().to_pylist()
        s, e = (_iso(start) if start else None), (_iso(end) if end else None)
        rows = [r for r in rows
                if (kind is None or r["kind"] == kind) and (s is None or r["created"] >= s)
                and (e is None or r["created"] < e) and (folder is None or r["folder"] == folder)]
        if not rows:
            return []
        q = np.array(self._client.embed([query])[0], dtype=float)
        mat = np.array([r["vector"] for r in rows], dtype=float)
        sims = mat @ q / (np.linalg.norm(mat, axis=1) * np.linalg.norm(q) + 1e-12)
        vec_rank = list(np.argsort(-sims))
        bm = BM25Okapi([_tokens(r["text"]) or ["_"] for r in rows])
        scores = bm.get_scores(_tokens(query) or ["_"])
        bm_rank = [i for i in np.argsort(-scores) if scores[i] > 0]
        fused: dict[int, float] = {}
        for ranking in (vec_rank, bm_rank):
            for rank, i in enumerate(ranking, 1):
                fused[int(i)] = fused.get(int(i), 0.0) + 1.0 / (RRF_K + rank)
        best = sorted(fused, key=fused.get, reverse=True)[:k]
        return [Hit(rows[i]["kind"], rows[i]["text"], json.loads(rows[i]["note_ids"]), rows[i]["level"],
                    rows[i]["period"], fused[i]) for i in best]
