"""Hierarchical summaries: note -> month -> quarter -> year (+ optional topics)."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

from noterem.store import db

log = logging.getLogger(__name__)

NOTE_PROMPT = (
    "다음은 사용자가 쓴 개인 메모입니다. 사용자가 무엇을 생각하고 느꼈는지, 핵심 주제와 결정·감정을 "
    "3~5문장으로 요약하세요. 원문에 없는 내용을 추가하지 마세요. 원문 언어로 답하세요."
)
PERIOD_PROMPT = (
    "다음은 같은 기간({period}) 메모들의 요약입니다. 이 기간 동안 사용자가 어떤 생각을 반복했고 "
    "무엇이 바뀌었는지 5~8문장으로 정리하세요. 요약에 없는 내용을 추가하지 마세요. 한국어로 답하세요."
)
TOPIC_PROMPT = (
    "다음은 비슷한 주제의 메모 요약들입니다. 공통 주제를 한 줄 제목으로 먼저 쓰고, 이어서 시간에 따른 "
    "생각의 흐름을 5문장 이내로 정리하세요. 요약에 없는 내용을 추가하지 마세요. 한국어로 답하세요."
)
LEVELS = ("month", "quarter", "year")


def period_of(dt: datetime, level: str, tz: str = "Asia/Seoul") -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    d = dt.astimezone(ZoneInfo(tz))
    if level == "day":
        return f"{d.year}-{d.month:02d}-{d.day:02d}"
    if level == "month":
        return f"{d.year}-{d.month:02d}"
    if level == "quarter":
        return f"{d.year}-Q{(d.month - 1) // 3 + 1}"
    if level == "year":
        return f"{d.year}"
    raise ValueError(level)


def summary_id(level: str, key: str) -> str:
    return f"{level}:{key}"


def affected_summary_ids(note_id: str, created: datetime, tz: str) -> list[str]:
    return [summary_id("note", note_id)] + [summary_id(lv, period_of(created, lv, tz)) for lv in LEVELS]


def mark_stale(conn, ids: list[str]) -> None:
    for i in ids:
        conn.execute("UPDATE summaries SET stale=1 WHERE id=?", (i,))
    conn.commit()


@dataclass
class SummaryReport:
    notes: int = 0
    months: int = 0
    quarters: int = 0
    years: int = 0


def _needs(conn, sid: str) -> bool:
    r = conn.execute("SELECT stale FROM summaries WHERE id=?", (sid,)).fetchone()
    return r is None or bool(r["stale"])


def _save(conn, index, sid, level, period, text, source_ids):
    now = datetime.now(timezone.utc).isoformat()
    conn.execute("INSERT OR REPLACE INTO summaries(id,level,period,text,source_note_ids,updated,stale) "
                 "VALUES(?,?,?,?,?,?,0)", (sid, level, period, text, json.dumps(sorted(source_ids)), now))
    conn.commit()  # commit per summary so an interrupted run resumes
    index.upsert_summary(sid, text, level, period, sorted(source_ids))


def _ask(client, system: str, user: str) -> str:
    return (client.chat([{"role": "system", "content": system}, {"role": "user", "content": user}])
            .get("content") or "").strip()


def summarize_pending(conn, index, client, tz: str = "Asia/Seoul") -> SummaryReport:
    rep = SummaryReport()
    notes = [n for n in db.list_notes(conn) if n.body.strip()]
    live = {summary_id("note", n.id) for n in notes}
    # drop summaries of notes that no longer exist
    for r in conn.execute("SELECT id FROM summaries WHERE level='note'").fetchall():
        if r["id"] not in live:
            conn.execute("DELETE FROM summaries WHERE id=?", (r["id"],))
    conn.commit()

    for n in notes:
        sid = summary_id("note", n.id)
        if not _needs(conn, sid):
            continue
        text = _ask(client, NOTE_PROMPT, f"제목: {n.title}\n날짜: {period_of(n.created, 'day', tz)}\n\n{n.body[:6000]}")
        _save(conn, index, sid, "note", period_of(n.created, "day", tz), text, [n.id])
        mark_stale(conn, affected_summary_ids(n.id, n.created, tz)[1:])
        rep.notes += 1

    # group note summaries by period at each level
    for lvl, child_level, attr in (("month", "note", "months"), ("quarter", "month", "quarters"),
                                   ("year", "quarter", "years")):
        groups: dict[str, list[str]] = {}
        for n in notes:
            groups.setdefault(period_of(n.created, lvl, tz), []).append(n.id)
        for period in sorted(groups):
            sid = summary_id(lvl, period)
            if not _needs(conn, sid):
                continue
            if child_level == "note":
                rows = [conn.execute("SELECT text, source_note_ids FROM summaries WHERE id=?",
                                     (summary_id("note", i),)).fetchone() for i in groups[period]]
            else:
                kids = sorted({period_of(n.created, child_level, tz) for n in notes
                               if period_of(n.created, lvl, tz) == period})
                rows = [conn.execute("SELECT text, source_note_ids FROM summaries WHERE id=?",
                                     (summary_id(child_level, k),)).fetchone() for k in kids]
            rows = [r for r in rows if r]
            if not rows:
                continue
            text = _ask(client, PERIOD_PROMPT.format(period=period), "\n\n".join(r["text"] for r in rows))
            src = {i for r in rows for i in json.loads(r["source_note_ids"])}
            _save(conn, index, sid, lvl, period, text, src)
            setattr(rep, attr, getattr(rep, attr) + 1)
            up = {"month": ["quarter", "year"], "quarter": ["year"], "year": []}[lvl]
            anchor = next(n for n in notes if n.id in groups[period])
            mark_stale(conn, [summary_id(u, period_of(anchor.created, u, tz)) for u in up])
    return rep


def _kmeans(x: np.ndarray, k: int, iters: int = 25) -> np.ndarray:
    rng = np.random.default_rng(0)
    centers = x[rng.choice(len(x), size=k, replace=False)]
    labels = np.zeros(len(x), dtype=int)
    for _ in range(iters):
        labels = np.argmin(((x[:, None, :] - centers[None]) ** 2).sum(-1), axis=1)
        for j in range(k):
            if (labels == j).any():
                centers[j] = x[labels == j].mean(0)
    return labels


def cluster_topics(conn, index, client, k: int = 12) -> int:
    rows = conn.execute("SELECT id, text, source_note_ids FROM summaries WHERE level='note' ORDER BY id").fetchall()
    if len(rows) < 2:
        return 0
    k = min(k, len(rows))
    x = np.array(client.embed([r["text"] for r in rows]), dtype=float)
    labels = _kmeans(x, k)
    made = 0
    for j in range(k):
        members = [rows[i] for i in range(len(rows)) if labels[i] == j]
        if not members:
            continue
        text = _ask(client, TOPIC_PROMPT, "\n\n".join(m["text"] for m in members))
        src = {i for m in members for i in json.loads(m["source_note_ids"])}
        _save(conn, index, f"topic:{j}", "topic", f"topic-{j}", text, src)
        made += 1
    return made
