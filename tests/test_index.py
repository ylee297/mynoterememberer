import re
from datetime import datetime, timezone

from noterem.store import db
from noterem.store.index import VectorIndex, chunk_note


def mk(id, body, created=None, folder="Notes", title=None):
    t = created or datetime(2024, 3, 1, tzinfo=timezone.utc)
    ti = title or "t" + id
    return db.Note(id, ti, folder, t, t, body, db.hash_note(ti, body))


def test_chunk_empty():
    assert chunk_note(mk("1", "")) == [] and chunk_note(mk("1", "  \n ")) == []


def test_chunk_long_bounded_and_preserved():
    body = "\n".join(("문장입니다. " * 40) for _ in range(12))  # ~ 3000+ chars
    chunks = chunk_note(mk("1", body), max_chars=1200)
    assert len(chunks) > 1 and all(len(c) <= 1200 for c in chunks)
    strip = lambda s: re.sub(r"\s", "", s)  # noqa: E731
    assert strip("".join(chunks)) == strip(body)


def test_no_duplicates_filters_and_delete(tmp_path, fake_ollama):
    ix = VectorIndex(tmp_path / "v", fake_ollama)
    n1 = mk("1", "alpha beta", datetime(2023, 5, 1, tzinfo=timezone.utc))
    n2 = mk("2", "gamma delta", datetime(2024, 5, 1, tzinfo=timezone.utc), folder="B")
    for n in (n1, n1, n2):
        ix.upsert_note_chunks(n)
    hits = ix.search("alpha", k=10)
    assert sorted(h.note_ids[0] for h in hits) == ["1", "2"]
    only24 = ix.search("alpha", k=10, start=datetime(2024, 1, 1, tzinfo=timezone.utc))
    assert [h.note_ids[0] for h in only24] == ["2"]
    assert [h.note_ids[0] for h in ix.search("x", k=10, folder="B")] == ["2"]
    ix.delete_notes(["1"])
    assert [h.note_ids[0] for h in ix.search("alpha", k=10)] == ["2"]


def test_hybrid_exact_term_surfaces(tmp_path, fake_ollama):
    ix = VectorIndex(tmp_path / "v", fake_ollama)
    for i in range(12):
        ix.upsert_note_chunks(mk(str(i), f"평범한 메모 번호 {i} 오늘 날씨"))
    ix.upsert_note_chunks(mk("rare", "쿠키몬스터 프로젝트 회고"))
    top3 = [h.note_ids[0] for h in ix.search("쿠키몬스터", k=3)]
    assert "rare" in top3


def test_summaries_kind_and_period(tmp_path, fake_ollama):
    ix = VectorIndex(tmp_path / "v", fake_ollama)
    ix.upsert_summary("m:2024-03", "3월 요약", "month", "2024-03", ["1", "2"])
    ix.upsert_note_chunks(mk("1", "본문"))
    hs = ix.search("요약", k=5, kind="summary")
    assert len(hs) == 1 and hs[0].level == "month" and hs[0].note_ids == ["1", "2"]
    assert ix.search("요약", k=5, kind="summary", start=datetime(2024, 4, 1, tzinfo=timezone.utc)) == []
