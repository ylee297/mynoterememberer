import pytest

from noterem.agent import agent
from noterem.store import db
from noterem.store.index import VectorIndex
from noterem.agent.tools import Toolbox
from datetime import datetime, timezone


@pytest.fixture
def tb(tmp_path, fake_ollama):
    conn = db.connect(tmp_path / "a.db")
    ix = VectorIndex(tmp_path / "v", fake_ollama)
    t = datetime(2024, 3, 5, 3, tzinfo=timezone.utc)
    for i in ("n1", "n2"):
        n = db.Note(i, "제목" + i, "F", t, t, "쿠키 굽기", db.hash_note("제목" + i, "쿠키 굽기"))
        db.upsert_note(conn, n)
        ix.upsert_note_chunks(n)
    conn.execute("INSERT INTO summaries VALUES('month:2024-03','month','2024-03','3월 요약','[\"n1\",\"n2\"]','now',0)")
    conn.commit()
    ix.upsert_summary("month:2024-03", "3월 요약", "month", "2024-03", ["n1", "n2"])
    return Toolbox(conn, ix, "Asia/Seoul")


def call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def test_tool_then_final_answer_with_sources(tb, fake_ollama):
    fake_ollama.queue(call("get_summary", level="month", period="2024-03"),
                      {"role": "assistant", "content": "3월엔 쿠키를 구웠어요."})
    a = agent.answer("3월에 뭐 했지?", tb, fake_ollama)
    assert a.text == "3월엔 쿠키를 구웠어요." and not a.used_fallback
    assert [s.note_id for s in a.sources] == ["n1", "n2"] and a.sources[0].title == "제목n1"
    assert fake_ollama.chat_calls[1]["messages"][-1]["role"] == "tool"


def test_two_broken_calls_fall_back(tb, fake_ollama):
    bad = call("does_not_exist")
    fake_ollama.queue(bad, bad, {"role": "assistant", "content": "폴백 답변"})
    a = agent.answer("질문", tb, fake_ollama)
    assert a.used_fallback and a.text == "폴백 답변"
    assert fake_ollama.chat_calls[-1]["tools"] is None


def test_max_steps_falls_back(tb, fake_ollama):
    for _ in range(3):
        fake_ollama.queue(call("get_note", note_id="n1"))
    fake_ollama.queue({"role": "assistant", "content": "최종"})
    a = agent.answer("질문", tb, fake_ollama, max_steps=3)
    assert a.used_fallback and a.text == "최종"


def test_system_prompt_contains_current_date_and_relative_periods(tb, fake_ollama):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime(2026, 1, 15, 10, 42, tzinfo=ZoneInfo("Asia/Seoul"))
    fake_ollama.queue({"role": "assistant", "content": "ok"})
    agent.answer("작년에 뭐 했지?", tb, fake_ollama, now=now)
    sys_msg = fake_ollama.chat_calls[0]["messages"][0]["content"]
    assert "2026-01-15 10:42" in sys_msg and "Asia/Seoul" in sys_msg
    assert "last year = 2025" in sys_msg and "last month = 2025-12" in sys_msg
    assert "last quarter = 2025-Q4" in sys_msg and "this quarter = 2026-Q1" in sys_msg


def test_tool_schemas_are_english_and_results_are_short(tb):
    descs = " ".join(t["function"]["description"] for t in tb.schemas())
    assert "Hybrid" in descs and not any("가" <= ch <= "힣" for ch in descs)
    long = "가" * 5000
    tb.index.upsert_summary("x:1", long, "month", "2024-04", ["n1"])
    assert all(len(h["text"]) <= 600 for h in tb.semantic_search("가", k=10))


def test_refusal_without_search_is_nudged_then_answers_from_tools(tb, fake_ollama):
    fake_ollama.queue({"role": "assistant", "content": "I don't have access to personal information."},
                      call("get_note", note_id="n1"),
                      {"role": "assistant", "content": "It is in note 제목n1."})
    a = agent.answer("What is my SIN number?", tb, fake_ollama)
    assert a.text == "It is in note 제목n1." and not a.used_fallback
    assert any("not searched" in (m.get("content") or "") for m in fake_ollama.chat_calls[-1]["messages"])


def test_repeated_refusal_without_search_falls_back_to_retrieval(tb, fake_ollama):
    refuse = {"role": "assistant", "content": "I can't help with that."}
    fake_ollama.queue(refuse, refuse, {"role": "assistant", "content": "from retrieval"})
    a = agent.answer("What is my SIN number?", tb, fake_ollama)
    assert a.used_fallback and a.text == "from retrieval"
    assert "Note excerpts" in fake_ollama.chat_calls[-1]["messages"][-1]["content"]


def test_system_prompt_says_notes_are_the_users_own(tb, fake_ollama):
    fake_ollama.queue({"role": "assistant", "content": "x"})
    agent.answer("q", tb, fake_ollama)
    sys_msg = fake_ollama.chat_calls[0]["messages"][0]["content"]
    assert "Never refuse" in sys_msg and "SIN" in sys_msg
