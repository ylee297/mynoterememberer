import json
from datetime import datetime, timezone

import pytest

from noterem.store import db
from noterem.store.index import VectorIndex
from noterem.agent.tools import Toolbox


@pytest.fixture
def tb(tmp_path, fake_ollama):
    conn = db.connect(tmp_path / "a.db")
    ix = VectorIndex(tmp_path / "v", fake_ollama)
    for i in range(60):
        t = datetime(2024, 3, 1 + i % 28, 3, tzinfo=timezone.utc)
        n = db.Note(f"n{i}", f"제목{i}", "개인" if i % 2 else "업무", t, t, f"본문 {i} 쿠키", db.hash_note(f"제목{i}", f"본문 {i} 쿠키"))
        db.upsert_note(conn, n)
        ix.upsert_note_chunks(n)
    conn.execute("INSERT INTO summaries VALUES('month:2024-03','month','2024-03','3월에는 쿠키를 구웠다','[\"n1\",\"n2\"]','now',0)")
    conn.commit()
    ix.upsert_summary("month:2024-03", "3월에는 쿠키를 구웠다", "month", "2024-03", ["n1", "n2"])
    return Toolbox(conn, ix, "Asia/Seoul")


def test_tools_return_expected_fields(tb):
    assert tb.get_summary("month", "2024-03")["source_note_ids"] == ["n1", "n2"]
    assert tb.get_summary("month", "1999-01") is None
    assert tb.get_note("n5")["body"].startswith("본문 5")
    hits = tb.semantic_search("쿠키", k=3, kind="summary")
    assert hits[0]["level"] == "month"
    assert {"id", "title", "created", "folder"} == set(tb.filter_notes(folder="개인", limit=3)[0])


def test_filter_notes_limit_and_dates(tb):
    assert len(tb.filter_notes(limit=1000)) == 50
    assert tb.filter_notes(start="2030-01-01") == []


def test_call_errors_do_not_raise(tb):
    assert "error" in json.loads(tb.call("nope", {}))
    assert "error" in json.loads(tb.call("get_note", {}))
    assert "error" in json.loads(tb.call("filter_notes", {"start": "not-a-date"}))
    assert json.loads(tb.call("get_note", {"note_id": "n3"}))["id"] == "n3"
