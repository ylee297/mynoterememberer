import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
import make_fake_notestore as fx  # noqa: E402

from noterem.extract.notestore import parse_note_text, read_notes  # noqa: E402

CORE_EPOCH = 978307200


def test_parse_note_text_korean_emoji():
    assert parse_note_text(fx.make_zdata("오늘은 맑음 ☀️\n두번째 줄")) == "오늘은 맑음 ☀️\n두번째 줄"


def test_read_notes_fields_and_exclusions(tmp_path):
    t = 700000000.0  # core data seconds
    db = fx.build(tmp_path / "NoteStore.sqlite", [
        {"id": "A", "title": "일기", "folder": "개인", "created": t, "modified": t + 10, "text": "본문 하나"},
        {"id": "B", "title": "잠김", "created": t, "modified": t, "text": "비밀", "locked": 1},
        {"id": "C", "title": "휴지통", "created": t, "modified": t, "text": "x", "trashed": 1},
        {"id": "D", "title": "깨짐", "created": t, "modified": t, "zdata": b"not-gzip"},
        {"id": "E", "title": "정상2", "created": t, "modified": t, "text": "ok"},
    ])
    notes = {n.id: n for n in read_notes(db)}
    assert set(notes) == {"A", "E"}
    a = notes["A"]
    assert a.title == "일기" and a.folder == "개인" and a.body == "본문 하나"
    assert a.created == datetime.fromtimestamp(t + CORE_EPOCH, tz=timezone.utc)
