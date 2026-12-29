from pathlib import Path

from noterem import config


def test_env_overrides_file(tmp_path, monkeypatch):
    f = tmp_path / "c.toml"
    f.write_text('chat_model = "from-file"\nembed_model = "file-embed"\n')
    monkeypatch.setenv("NOTEREM_CONFIG", str(f))
    monkeypatch.setenv("NOTEREM_CHAT_MODEL", "from-env")
    cfg = config.load()
    assert cfg.chat_model == "from-env"
    assert cfg.embed_model == "file-embed"


def test_default_data_dir_outside_repo(monkeypatch, tmp_path):
    monkeypatch.setenv("NOTEREM_CONFIG", str(tmp_path / "none.toml"))
    monkeypatch.delenv("NOTEREM_DATA_DIR", raising=False)
    repo = Path(__file__).resolve().parents[1]
    assert repo not in config.load().data_dir.resolve().parents


def test_num_ctx_default_and_env(monkeypatch, tmp_path):
    monkeypatch.setenv("NOTEREM_CONFIG", str(tmp_path / "none.toml"))
    monkeypatch.delenv("NOTEREM_NUM_CTX", raising=False)
    assert config.load().num_ctx == 16384
    monkeypatch.setenv("NOTEREM_NUM_CTX", "32768")
    assert config.load().num_ctx == 32768
