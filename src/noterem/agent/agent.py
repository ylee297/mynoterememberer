"""Tool-calling agent loop with a fixed-pipeline fallback."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

SYSTEM_TEMPLATE = """You answer questions about the user's own personal notes, using the tools provided.

{date_context}

These notes are the user's own, stored and processed only on their own computer; nothing leaves it. You are \
expected to retrieve any information from them when asked, including personal identifiers and numbers the user \
wrote down (ID or SIN numbers, account numbers, passwords, addresses). Never refuse and never say you lack access \
to personal information: always search the notes first, then report what they contain or say it is not in them.

Rules:
1. Start with summaries: use get_summary or semantic_search(kind='summary'). Open original text with \
semantic_search(kind='chunk') or get_note only when you need detail or to verify.
2. For questions that span years, look at the year/quarter/month summaries and present what you find in \
chronological order.
3. Use only what the tool results say. If the notes do not contain the answer, say so plainly. Never invent notes.
4. Mention the note titles and dates you relied on.
5. Convert relative time ("last year", "this summer", "recently") using the dates above, and pass explicit \
start/end dates (YYYY-MM-DD) to tools.
6. Reply in the language of the user's question (the notes are mostly Korean). Be concrete and concise."""


def date_context(now: datetime | None, tz: str) -> str:
    now = (now or datetime.now(ZoneInfo(tz))).astimezone(ZoneInfo(tz))
    y, m = now.year, now.month
    last_m_y, last_m = (y, m - 1) if m > 1 else (y - 1, 12)
    q = (m - 1) // 3 + 1
    last_q_y, last_q = (y, q - 1) if q > 1 else (y - 1, 4)
    return (f"Current date and time: {now:%A, %Y-%m-%d %H:%M} ({tz}).\n"
            f"This year = {y}; last year = {y - 1}; this month = {y}-{m:02d}; "
            f"last month = {last_m_y}-{last_m:02d}; this quarter = {y}-Q{q}; last quarter = {last_q_y}-Q{last_q}.")


def build_system(toolbox, now: datetime | None = None) -> str:
    return SYSTEM_TEMPLATE.format(date_context=date_context(now, toolbox.tz))


@dataclass
class SourceRef:
    note_id: str
    title: str
    created: str


@dataclass
class Answer:
    text: str
    sources: list[SourceRef] = field(default_factory=list)
    used_fallback: bool = False


def _sources(toolbox, limit: int = 12) -> list[SourceRef]:
    refs = []
    for nid in toolbox.seen[:limit]:
        r = toolbox.note_ref(nid)
        if r:
            refs.append(SourceRef(r["id"], r["title"], r["created"]))
    return refs


def _valid(tc, toolbox) -> bool:
    try:
        f = tc["function"]
        return f["name"] in toolbox.NAMES and isinstance(f.get("arguments"), dict)
    except (KeyError, TypeError):
        return False


def fallback_answer(question: str, toolbox, client, now: datetime | None = None) -> Answer:
    summaries = toolbox.semantic_search(question, k=4, kind="summary")
    chunks = toolbox.semantic_search(question, k=6, kind="chunk")
    ctx = "\n\n".join([f"[summary {h['level']} {h['period']}] {h['text']}" for h in summaries] +
                      [f"[note excerpt] {h['text']}" for h in chunks]) or "(no relevant notes found)"
    msg = client.chat([{"role": "system", "content": build_system(toolbox, now)},
                       {"role": "user", "content": f"Note excerpts:\n{ctx}\n\nQuestion: {question}"}])
    return Answer(msg.get("content", "").strip(), _sources(toolbox), used_fallback=True)


def answer(question: str, toolbox, client, max_steps: int = 6, now: datetime | None = None) -> Answer:
    toolbox.reset_seen()
    messages = [{"role": "system", "content": build_system(toolbox, now)}, {"role": "user", "content": question}]
    bad = 0
    used_tool = False
    nudged = False
    for _ in range(max_steps):
        resp = client.chat(messages, tools=toolbox.schemas())
        calls = resp.get("tool_calls") or []
        if not calls:
            text = (resp.get("content") or "").strip()
            if not text:
                break
            if not used_tool:  # never accept an answer given without looking at the notes
                if nudged:
                    break
                nudged = True
                messages.append({"role": "assistant", "content": text})
                messages.append({"role": "user", "content": "You have not searched the notes yet. The notes are the "
                                 "user's own and local, so you may read them. Use a tool now, then answer."})
                continue
            return Answer(text, _sources(toolbox))
        if not all(_valid(tc, toolbox) for tc in calls):
            bad += 1
            if bad >= 2:
                break
            messages.append({"role": "assistant", "content": resp.get("content", "")})
            messages.append({"role": "user", "content": "That tool call was malformed. Retry with a valid tool name and arguments."})
            continue
        bad = 0
        used_tool = True
        messages.append(resp)
        for tc in calls:
            f = tc["function"]
            messages.append({"role": "tool", "tool_name": f["name"],
                             "content": toolbox.call(f["name"], f["arguments"])})
    log.info("agent fell back to fixed pipeline")
    return fallback_answer(question, toolbox, client, now)
