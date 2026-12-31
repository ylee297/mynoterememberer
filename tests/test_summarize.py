import json
from datetime import datetime, timezone

from noterem import summarize
from noterem.store import db
from noterem.ingest import sync
from noterem.store.index import VectorIndex


def mk(id, body, y, m, d=5):
    t = datetime(y, m, d, 3, tzinfo=timezone.utc)
    return db.Note(id, "t" + id, "F", t, t, body, db.hash_note("t" + id, body))


def setup(tmp_path, fo, notes):
    conn = db.connect(tmp_path / "a.db")
    ix = VectorIndex(tmp_path / "v", fo)
    sync.sync(conn, ix, read=lambda: (notes, "t"), tz="Asia/Seoul")
    return conn, ix


def test_period_of_kst_boundary():
    dt = datetime(2023, 12, 31, 15, 30, tzinfo=timezone.utc)  # 00:30 KST Jan 1
    assert summarize.period_of(dt, "month", "Asia/Seoul") == "2024-01"
    assert summarize.period_of(dt, "year", "Asia/Seoul") == "2024"
    assert summarize.period_of(dt, "quarter", "Asia/Seoul") == "2024-Q1"
    assert summarize.period_of(dt, "month", "UTC") == "2023-12"


def test_hierarchy_and_sources(tmp_path, fake_ollama):
    notes = [mk("1", "a", 2024, 1), mk("2", "b", 2024, 1), mk("3", "c", 2024, 2)]
    conn, ix = setup(tmp_path, fake_ollama, notes)
    rep = summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    assert (rep.notes, rep.months, rep.quarters, rep.years) == (3, 2, 1, 1)
    q = conn.execute("SELECT * FROM summaries WHERE id='quarter:2024-Q1'").fetchone()
    assert json.loads(q["source_note_ids"]) == ["1", "2", "3"]
    assert conn.execute("SELECT COUNT(*) c FROM summaries WHERE stale=1").fetchone()["c"] == 0
    assert len(ix.search("요약", k=20, kind="summary")) == 7


def test_empty_body_no_summary(tmp_path, fake_ollama):
    conn, ix = setup(tmp_path, fake_ollama, [mk("1", "  ", 2024, 1)])
    rep = summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    assert rep.notes == 0 and fake_ollama.chat_calls == []


def test_only_affected_regenerated(tmp_path, fake_ollama):
    notes = [mk("1", "a", 2024, 1), mk("2", "b", 2024, 1), mk("3", "c", 2024, 5)]
    conn, ix = setup(tmp_path, fake_ollama, notes)
    summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    before = len(fake_ollama.chat_calls)
    notes[0] = mk("1", "CHANGED", 2024, 1)
    sync.sync(conn, ix, read=lambda: (notes, "t"), tz="Asia/Seoul")
    rep = summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    # note:1, month 2024-01, quarter 2024-Q1, year 2024  (month 05 / note 2,3 untouched)
    assert len(fake_ollama.chat_calls) - before == 4
    assert (rep.notes, rep.months, rep.quarters, rep.years) == (1, 1, 1, 1)


def test_resume_after_interrupt(tmp_path, fake_ollama):
    notes = [mk("1", "a", 2024, 1), mk("2", "b", 2024, 2)]
    conn, ix = setup(tmp_path, fake_ollama, notes)
    real = fake_ollama.chat
    n = {"c": 0}

    def flaky(messages, tools=None):
        n["c"] += 1
        if n["c"] == 2:
            raise RuntimeError("boom")
        return real(messages, tools)

    fake_ollama.chat = flaky
    try:
        summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    except RuntimeError:
        pass
    fake_ollama.chat = real
    done = conn.execute("SELECT COUNT(*) c FROM summaries").fetchone()["c"]
    assert done == 1
    before = len(fake_ollama.chat_calls)
    rep = summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    assert rep.notes == 1  # only the missing note, not the finished one
    assert len(fake_ollama.chat_calls) - before == 1 + 2 + 1 + 1


def test_cluster_topics(tmp_path, fake_ollama):
    notes = [mk(str(i), f"body {i}", 2024, 1 + i % 3) for i in range(6)]
    conn, ix = setup(tmp_path, fake_ollama, notes)
    summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    assert 1 <= summarize.cluster_topics(conn, ix, fake_ollama, k=2) <= 2
