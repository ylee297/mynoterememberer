import json
import subprocess

from noterem.extract.jxa import read_notes_jxa


def test_jxa_parses_json_and_strips_html():
    payload = [{"id": "x-1", "name": "제목", "body": "<div>안녕 <b>세상</b></div><br>둘째 줄",
                "folder": "개인", "created": "2024-03-01T01:00:00.000Z",
                "modified": "2024-03-02T01:00:00.000Z", "locked": False},
               {"id": "x-2", "name": "잠김", "body": "", "folder": "n", "created": "2024-03-01T01:00:00.000Z",
                "modified": "2024-03-01T01:00:00.000Z", "locked": True}]

    def run(cmd, **kw):
        assert cmd[0] == "osascript" and "JavaScript" in cmd
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")

    notes = list(read_notes_jxa(run=run))
    assert [n.id for n in notes] == ["x-1"]
    assert "<" not in notes[0].body and "안녕 세상" in notes[0].body and "둘째 줄" in notes[0].body
    assert notes[0].created.year == 2024
