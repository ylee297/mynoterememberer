from datetime import datetime, timezone

from noterem.store import db


def mk(id="1", body="hello", folder="Notes", created=None):
    t = created or datetime(2024, 3, 1, tzinfo=timezone.utc)
    return db.Note(id=id, title="t" + id, folder=folder, created=t, modified=t, body=body,
                   content_hash=db.hash_note("t" + id, body))


def test_upsert_states(tmp_path):
    c = db.connect(tmp_path / "a.db")
    assert db.upsert_note(c, mk()) == "new"
    assert db.upsert_note(c, mk()) == "same"
    assert db.upsert_note(c, mk(body="changed")) == "changed"


def test_mark_deleted_and_list_filters(tmp_path):
    c = db.connect(tmp_path / "a.db")
    db.upsert_note(c, mk("1", folder="A", created=datetime(2023, 1, 5, tzinfo=timezone.utc)))
    db.upsert_note(c, mk("2", folder="B", created=datetime(2024, 6, 5, tzinfo=timezone.utc)))
    assert db.mark_deleted_except(c, {"1"}) == ["2"]
    assert [n.id for n in db.list_notes(c)] == ["1"]
    db.upsert_note(c, mk("3", folder="B", created=datetime(2024, 7, 1, tzinfo=timezone.utc)))
    got = db.list_notes(c, start=datetime(2024, 1, 1, tzinfo=timezone.utc), folder="B")
    assert [n.id for n in got] == ["3"]
    assert db.get_note(c, "1").folder == "A"
    assert db.get_note(c, "zzz") is None
