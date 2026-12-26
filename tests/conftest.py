import hashlib

import pytest


class FakeOllama:
    """Deterministic stand-in for OllamaClient. Queue chat replies with .queue(msg)."""

    def __init__(self):
        self._replies: list[dict] = []
        self.chat_calls: list[dict] = []
        self.embed_calls = 0

    def queue(self, *messages: dict):
        self._replies.extend(messages)

    def embed(self, texts):
        self.embed_calls += 1
        out = []
        for t in texts:
            h = hashlib.sha256(t.encode()).digest()
            out.append([b / 255 for b in h[:8]])
        return out

    def chat(self, messages, tools=None):
        self.chat_calls.append({"messages": messages, "tools": tools})
        if self._replies:
            return self._replies.pop(0)
        return {"role": "assistant", "content": "요약: " + (messages[-1].get("content") or "")[:40]}


@pytest.fixture
def fake_ollama():
    return FakeOllama()
