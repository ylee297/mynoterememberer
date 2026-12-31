"""Thin wrapper over the local Ollama server."""
from __future__ import annotations

import ollama


class OllamaDown(Exception):
    pass


DOWN_MSG = "Ollama에 연결할 수 없어요. `ollama serve`로 실행하거나 Ollama 앱을 켠 뒤 다시 시도하세요."


class OllamaClient:
    def __init__(self, host: str, embed_model: str, chat_model: str, num_ctx: int = 16384):
        self._c = ollama.Client(host=host)
        self.embed_model = embed_model
        self.chat_model = chat_model
        self.num_ctx = num_ctx

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            return [list(v) for v in self._c.embed(model=self.embed_model, input=texts)["embeddings"]]
        except (ConnectionError, OSError) as e:
            raise OllamaDown(DOWN_MSG) from e
        except Exception as e:  # httpx.ConnectError etc.
            if "connect" in type(e).__name__.lower() or "Connection" in str(e):
                raise OllamaDown(DOWN_MSG) from e
            raise

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        try:
            r = self._c.chat(model=self.chat_model, messages=messages, tools=tools,
                              options={"num_ctx": self.num_ctx})
        except (ConnectionError, OSError) as e:
            raise OllamaDown(DOWN_MSG) from e
        except Exception as e:
            if "connect" in type(e).__name__.lower() or "Connection" in str(e):
                raise OllamaDown(DOWN_MSG) from e
            raise
        m = r["message"]
        out = {"role": "assistant", "content": m.get("content") or ""}
        if m.get("tool_calls"):
            out["tool_calls"] = [{"function": {"name": t["function"]["name"],
                                               "arguments": dict(t["function"]["arguments"])}}
                                 for t in m["tool_calls"]]
        return out
