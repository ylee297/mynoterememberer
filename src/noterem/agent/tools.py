"""The four agent tools (also exposed through MCP)."""
from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from noterem.store import db

MAX_BODY = 4000
MAX_SNIPPET = 600


class Toolbox:
    def __init__(self, conn, index, tz: str = "Asia/Seoul"):
        self.conn, self.index, self.tz = conn, index, tz
        self.seen: list[str] = []

    # ---- helpers
    def _date(self, s: str | None) -> datetime | None:
        if not s:
            return None
        return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=ZoneInfo(self.tz))

    def _see(self, ids) -> None:
        for i in ids:
            if i and i not in self.seen:
                self.seen.append(i)

    def reset_seen(self) -> None:
        self.seen = []

    def note_ref(self, note_id: str) -> dict | None:
        n = db.get_note(self.conn, note_id)
        return {"id": n.id, "title": n.title, "created": n.created.astimezone(ZoneInfo(self.tz)).date().isoformat()} if n else None

    # ---- tools
    def semantic_search(self, query: str, k: int = 6, start: str | None = None, end: str | None = None,
                        kind: str | None = None) -> list[dict]:
        hits = self.index.search(query, k=min(int(k), 10), kind=kind, start=self._date(start), end=self._date(end))
        out = []
        for h in hits:
            self._see(h.note_ids)
            out.append({"kind": h.kind, "level": h.level, "period": h.period, "note_ids": h.note_ids[:20],
                        "text": h.text[:MAX_SNIPPET]})
        return out

    def filter_notes(self, start: str | None = None, end: str | None = None, folder: str | None = None,
                     limit: int = 50) -> list[dict]:
        notes = db.list_notes(self.conn, self._date(start), self._date(end), folder)[:min(int(limit), 50)]
        self._see([n.id for n in notes])
        return [{"id": n.id, "title": n.title, "created": n.created.astimezone(ZoneInfo(self.tz)).date().isoformat(),
                 "folder": n.folder} for n in notes]

    def get_summary(self, level: str, period: str) -> dict | None:
        r = self.conn.execute("SELECT * FROM summaries WHERE level=? AND period=?", (level, period)).fetchone()
        if not r:
            return None
        ids = json.loads(r["source_note_ids"])
        self._see(ids)
        return {"level": r["level"], "period": r["period"], "text": r["text"], "source_note_ids": ids[:50]}

    def get_note(self, note_id: str) -> dict | None:
        n = db.get_note(self.conn, note_id)
        if not n:
            return None
        self._see([n.id])
        return {"id": n.id, "title": n.title, "folder": n.folder, "created": n.created.isoformat(),
                "body": n.body[:MAX_BODY]}

    # ---- plumbing
    def schemas(self) -> list[dict]:
        def fn(name, desc, props, req=()):
            return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
                "type": "object", "properties": props, "required": list(req)}}}
        s, i = {"type": "string"}, {"type": "integer"}
        date = {"type": "string", "description": "YYYY-MM-DD"}
        return [
            fn("semantic_search", "Hybrid (meaning + keyword) search over the user's notes. "
               "kind='summary' searches period summaries only, kind='chunk' searches original note text only. "
               "Use start/end to limit the time range.",
               {"query": s, "k": i, "start": date, "end": date, "kind": {"type": "string", "enum": ["summary", "chunk"]}},
               ["query"]),
            fn("filter_notes", "List notes (id, title, date, folder) in a date range and/or folder. No text.",
               {"start": date, "end": date, "folder": s, "limit": i}),
            fn("get_summary", "Get the stored summary of a period. level is one of note|month|quarter|year|topic; "
               "period looks like 2024-03, 2024-Q1 or 2024.",
               {"level": s, "period": s}, ["level", "period"]),
            fn("get_note", "Get the full original text of one note by id.", {"note_id": s}, ["note_id"]),
        ]

    NAMES = ("semantic_search", "filter_notes", "get_summary", "get_note")

    def call(self, name: str, args: dict) -> str:
        if name not in self.NAMES:
            return json.dumps({"error": f"unknown tool: {name}"}, ensure_ascii=False)
        try:
            result = getattr(self, name)(**(args or {}))
        except Exception as e:  # bad args, bad dates, etc.
            return json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False)
        return json.dumps(result, ensure_ascii=False)
