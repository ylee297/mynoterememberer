from noterem import cli, config, summarize
from noterem.ops import demo
from noterem.ingest import sync


def test_demo_notes_cover_years_and_languages():
    notes = demo.synthetic_notes()
    assert len(notes) == 30 and len({n.created.year for n in notes}) == 3
    assert any("side project" in n.body.lower() for n in notes) and any("러닝" in n.body for n in notes)


def test_demo_runs_without_touching_real_data_dir(tmp_path, fake_ollama, monkeypatch):
    real = tmp_path / "real"
    cfg = config.Config(data_dir=real, tz="Asia/Seoul")
    monkeypatch.setattr(cli, "OllamaClient", lambda *a, **k: fake_ollama)
    assert cli.cmd_demo(cfg) == 0
    assert not real.exists()
