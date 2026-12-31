"""Compare local chat models on tool selection using synthetic demo notes.

Usage: uv run python scripts/bench_models.py qwen3:8b gemma3:12b
Prints, per model, whether the right first tool was chosen and whether the answer is Korean.
"""
import re
import sys
import tempfile
from pathlib import Path

from noterem import cli, config, summarize
from noterem.ops import demo
from noterem.ingest import sync
from noterem.agent.agent import build_system
from noterem.store.ollama_client import OllamaClient

CASES = [
    ("2022년에 내가 가장 자주 고민한 주제는?", {"get_summary", "semantic_search"}),
    ("2023년 3월에 뭘 했는지 정리해줘", {"get_summary", "semantic_search", "filter_notes"}),
    ("러닝에 대해 쓴 메모를 찾아줘", {"semantic_search"}),
    ("2024년 1월에 쓴 노트 목록 보여줘", {"filter_notes"}),
    ("내 side project에 대해 어떤 생각을 했지?", {"semantic_search", "get_summary"}),
]


def main(models: list[str]) -> None:
    cfg = config.load()
    tmp = Path(tempfile.mkdtemp(prefix="noterem-bench-"))
    ctx = cli.make_context(cfg, data_dir=tmp)
    notes = demo.synthetic_notes()
    sync.sync(ctx.conn, ctx.index, read=lambda: (notes, "demo"), tz=cfg.tz)
    summarize.summarize_pending(ctx.conn, ctx.index, ctx.client, cfg.tz)
    for m in models:
        client = OllamaClient(cfg.ollama_host, cfg.embed_model, m, cfg.num_ctx)
        ok_tool = ok_ko = 0
        for q, expected in CASES:
            r = client.chat([{"role": "system", "content": build_system(ctx.toolbox)}, {"role": "user", "content": q}],
                            tools=ctx.toolbox.schemas())
            calls = r.get("tool_calls") or []
            ok_tool += bool(calls) and calls[0]["function"]["name"] in expected
            text = r.get("content") or ""
            ok_ko += bool(calls) or bool(re.search(r"[가-힣]", text))
        print(f"{m:20s} 올바른 첫 도구 {ok_tool}/{len(CASES)}  한국어 {ok_ko}/{len(CASES)}")


if __name__ == "__main__":
    main(sys.argv[1:] or [config.load().chat_model])
