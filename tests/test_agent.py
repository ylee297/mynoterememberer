import pytest

from noterem import agent, db
from noterem.index import VectorIndex
from noterem.tools import Toolbox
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
