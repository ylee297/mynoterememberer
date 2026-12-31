from datetime import datetime, timezone

import pytest

from noterem.store import db
from noterem.ingest import sync
from noterem.store.index import VectorIndex
from noterem.store.ollama_client import OllamaDown


def mk(id, body, month=3):
    t = datetime(2024, month, 5, 3, tzinfo=timezone.utc)
    return db.Note(id, "t" + id, "F", t, t, body, db.hash_note("t" + id, body))


@pytest.fixture
def env(tmp_path, fake_ollama):
    return db.connect(tmp_path / "a.db"), VectorIndex(tmp_path / "v", fake_ollama), fake_ollama


def test_first_all_new_second_all_same(env):
    conn, ix, fo = env
    notes = [mk("1", "하나"), mk("2", "둘")]
    r1 = sync.sync(conn, ix, read=lambda: (notes, "t"))
    assert (r1.new, r1.skipped) == (2, 0)
    calls = fo.embed_calls
    r2 = sync.sync(conn, ix, read=lambda: (notes, "t"))
    assert (r2.new, r2.changed, r2.skipped) == (0, 0, 2) and fo.embed_calls == calls


def test_change_reindexes_one_and_marks_stale(env):
    conn, ix, fo = env
    sync.sync(conn, ix, read=lambda: ([mk("1", "a"), mk("2", "b")], "t"))
    for sid in ("note:1", "note:2", "month:2024-03"):
        conn.execute("INSERT INTO summaries VALUES(?,?,?,?,?,?,0)", (sid, "x", "p", "s", "[]", "now"))
    conn.commit()
    r = sync.sync(conn, ix, read=lambda: ([mk("1", "CHANGED"), mk("2", "b")], "t"))
    assert r.changed == 1 and r.skipped == 1
    stale = {x["id"]: x["stale"] for x in conn.execute("SELECT id, stale FROM summaries")}
    assert stale == {"note:1": 1, "note:2": 0, "month:2024-03": 1}


def test_deleted_removed_from_vectors(env):
    conn, ix, _ = env
    sync.sync(conn, ix, read=lambda: ([mk("1", "alpha"), mk("2", "beta")], "t"))
    r = sync.sync(conn, ix, read=lambda: ([mk("2", "beta")], "t"))
    assert r.deleted == 1
    assert [h.note_ids[0] for h in ix.search("alpha", k=5)] == ["2"]


def test_ollama_down_midway_resumes(env):
    conn, ix, fo = env
    notes = [mk("1", "a"), mk("2", "b"), mk("3", "c")]
    real = fo.embed
    state = {"n": 0}

    def flaky(texts):
        state["n"] += 1
        if state["n"] == 2:
            raise OllamaDown("down")
        return real(texts)

    fo.embed = flaky
    with pytest.raises(OllamaDown):
        sync.sync(conn, ix, read=lambda: (notes, "t"))
    fo.embed = real
    r = sync.sync(conn, ix, read=lambda: (notes, "t"))
    assert r.new + r.changed == 2 and r.skipped == 1
    assert len(ix.search("a b c", k=10)) == 3


def test_empty_read_does_not_wipe_existing_notes(env):
    conn, ix, _ = env
    sync.sync(conn, ix, read=lambda: ([mk("1", "alpha"), mk("2", "beta")], "t"))
    with pytest.raises(RuntimeError):
        sync.sync(conn, ix, read=lambda: ([], "jxa"))
    assert len(db.list_notes(conn)) == 2
    assert len(ix.search("alpha beta", k=5)) == 2
