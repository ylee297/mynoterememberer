"""Tool-calling agent loop with a fixed-pipeline fallback."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

SYSTEM = (
    "당신은 사용자의 개인 메모를 바탕으로 질문에 답하는 비서입니다. 항상 한국어로 답하세요.\n"
    "규칙: 1) 먼저 get_summary나 semantic_search(kind='summary')로 요약을 확인하고, 필요할 때만 "
    "semantic_search(kind='chunk')나 get_note로 원문을 확인하세요. 2) 도구 결과에 없는 내용은 추측하지 말고 "
    "모른다고 말하세요. 3) 몇 년에 걸친 질문은 연·분기·월 요약을 활용해 시간 순서로 정리하세요."
)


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


def fallback_answer(question: str, toolbox, client) -> Answer:
    summaries = toolbox.semantic_search(question, k=4, kind="summary")
    chunks = toolbox.semantic_search(question, k=6, kind="chunk")
    ctx = "\n\n".join([f"[요약 {h['period']}] {h['text']}" for h in summaries] +
                      [f"[원문] {h['text']}" for h in chunks]) or "(관련 메모를 찾지 못했어요)"
    msg = client.chat([{"role": "system", "content": SYSTEM},
                       {"role": "user", "content": f"메모 발췌:\n{ctx}\n\n질문: {question}"}])
    return Answer(msg.get("content", "").strip(), _sources(toolbox), used_fallback=True)


def answer(question: str, toolbox, client, max_steps: int = 6) -> Answer:
    toolbox.reset_seen()
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    bad = 0
    for _ in range(max_steps):
        resp = client.chat(messages, tools=toolbox.schemas())
        calls = resp.get("tool_calls") or []
        if not calls:
            text = (resp.get("content") or "").strip()
            if not text:
                break
            return Answer(text, _sources(toolbox))
        if not all(_valid(tc, toolbox) for tc in calls):
            bad += 1
            if bad >= 2:
                break
            messages.append({"role": "assistant", "content": resp.get("content", "")})
            messages.append({"role": "user", "content": "도구 호출 형식이 잘못됐어요. 올바른 도구 이름과 인자로 다시 시도하세요."})
            continue
        bad = 0
        messages.append(resp)
        for tc in calls:
            f = tc["function"]
            messages.append({"role": "tool", "tool_name": f["name"],
                             "content": toolbox.call(f["name"], f["arguments"])})
    log.info("agent fell back to fixed pipeline")
    return fallback_answer(question, toolbox, client)
