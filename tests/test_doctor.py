from noterem import cli, config
from noterem.ops import doctor


def env(**kw):
    base = dict(system="Darwin", python=(3, 13), notes_db_readable=lambda: True,
                ollama_models=lambda: ["bge-m3:latest", "qwen3:8b"], embed_model="bge-m3", chat_model="qwen3:8b")
    base.update(kw)
    return doctor.Env(**base)


def test_all_ok():
    assert all(c.ok for c in doctor.run_checks(env()))


def test_missing_ollama_and_models_have_fixes():
    def down():
        raise ConnectionError

    cs = {c.name: c for c in doctor.run_checks(env(ollama_models=down))}
    assert not cs["Ollama 실행 중"].ok and "ollama serve" in cs["Ollama 실행 중"].fix
    assert cs["임베딩 모델 (bge-m3)"].fix == "ollama pull bge-m3"
    cs2 = {c.name: c for c in doctor.run_checks(env(ollama_models=lambda: ["bge-m3:latest"]))}
    assert cs2["생성 모델 (qwen3:8b)"].fix == "ollama pull qwen3:8b" and not cs2["생성 모델 (qwen3:8b)"].ok


def test_non_macos_and_exit_code(capsys, tmp_path):
    assert doctor.run_checks(env(system="Linux"))[0].ok is False
    cfg = config.Config(data_dir=tmp_path)
    assert cli.cmd_doctor(cfg, env()) == 0
    assert cli.cmd_doctor(cfg, env(system="Linux")) == 1


def test_init_pulls_missing_model_after_confirm(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTEREM_CONFIG", str(tmp_path / "cfg" / "c.toml"))
    cfg = config.Config(data_dir=tmp_path / "d")
    pulled = []
    cli.cmd_init(cfg, env(ollama_models=lambda: ["qwen3:8b"]), input_fn=lambda _: "y",
                 run=lambda cmd, **k: pulled.append(cmd))
    assert pulled == [["ollama", "pull", "bge-m3"]] and (tmp_path / "cfg" / "c.toml").exists()
