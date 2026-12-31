from datetime import datetime, timezone

import pytest

from noterem import cli, config, summarize
from noterem.store import db
from noterem.ingest import sync
from noterem.store.index import VectorIndex
from noterem.store.ollama_client import OllamaDown
from noterem.agent.tools import Toolbox


@pytest.fixture
def ctx(tmp_path, fake_ollama):
    cfg = config.Config(data_dir=tmp_path, tz="Asia/Seoul")
    conn = db.connect(tmp_path / "a.db")
    ix = VectorIndex(tmp_path / "v", fake_ollama)
    t = datetime(2024, 3, 5, 3, tzinfo=timezone.utc)
    notes = [db.Note("n1", "쿠키 일기", "F", t, t, "쿠키 굽기 레시피", db.hash_note("쿠키 일기", "쿠키 굽기 레시피"))]
    sync.sync(conn, ix, read=lambda: (notes, "t"), tz="Asia/Seoul")
    summarize.summarize_pending(conn, ix, fake_ollama, "Asia/Seoul")
    return cli.Ctx(cfg, conn, ix, fake_ollama, Toolbox(conn, ix, "Asia/Seoul"))


def test_search_prints_hits(ctx, capsys):
    cli.cmd_search(ctx, "쿠키")
    assert "쿠키" in capsys.readouterr().out


def test_chat_prints_sources(ctx, capsys, fake_ollama):
    fake_ollama.queue({"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "get_note", "arguments": {"note_id": "n1"}}}]},
        {"role": "assistant", "content": "쿠키를 구웠어요."})
    answers = iter(["쿠키 뭐였지?", ""])
    cli.cmd_chat(ctx, input_fn=lambda _: next(answers))
    out = capsys.readouterr().out
    assert "쿠키를 구웠어요." in out and "근거:" in out and "쿠키 일기" in out


def test_ollama_down_exit_code_2(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("NOTEREM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NOTEREM_CONFIG", str(tmp_path / "c.toml"))

    def boom(*a, **k):
        raise OllamaDown("Ollama에 연결할 수 없어요. ollama serve")

    monkeypatch.setattr(cli, "cmd_search", boom)
    assert cli.main(["search", "x"]) == 2
    assert "ollama serve" in capsys.readouterr().err
