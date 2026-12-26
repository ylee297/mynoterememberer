import pytest

from noterem.ollama_client import OllamaClient, OllamaDown


def test_connection_refused_raises_ollama_down():
    c = OllamaClient(host="http://127.0.0.1:9", embed_model="x", chat_model="y")
    with pytest.raises(OllamaDown) as e:
        c.embed(["a"])
    assert "ollama serve" in str(e.value)


def test_fake_embed_deterministic(fake_ollama):
    a, b = fake_ollama.embed(["가나다", "가나다"])
    assert a == b and len(a) == 8
