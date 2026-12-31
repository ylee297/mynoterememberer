"""noterem command line."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from noterem import config, summarize
from noterem.store import db
from noterem.ops import doctor, schedule
from noterem.ingest import sync
from noterem.agent.agent import answer
from noterem.store.index import VectorIndex
from noterem.store.ollama_client import OllamaClient, OllamaDown
from noterem.agent.tools import Toolbox


@dataclass
class Ctx:
    cfg: config.Config
    conn: object
    index: VectorIndex
    client: object
    toolbox: Toolbox


def make_context(cfg: config.Config | None = None, data_dir: Path | None = None) -> Ctx:
    cfg = cfg or config.load()
    d = Path(data_dir or cfg.data_dir)
    client = OllamaClient(cfg.ollama_host, cfg.embed_model, cfg.chat_model, cfg.num_ctx)
    conn = db.connect(d / "noterem.db")
    index = VectorIndex(d / "vectors", client)
    return Ctx(cfg, conn, index, client, Toolbox(conn, index, cfg.tz))


def _print_sources(a) -> None:
    if a.sources:
        print("\n근거:")
        for s in a.sources:
            print(f"  - {s.title} ({s.created})")


def cmd_sync(ctx: Ctx, read=sync.read_all) -> int:
    r = sync.sync(ctx.conn, ctx.index, read=read, tz=ctx.cfg.tz)
    print(f"동기화({r.source}): 새 노트 {r.new}, 수정 {r.changed}, 삭제 {r.deleted}, 변경 없음 {r.skipped}")
    s = summarize.summarize_pending(ctx.conn, ctx.index, ctx.client, ctx.cfg.tz)
    print(f"요약 생성: 노트 {s.notes}, 월 {s.months}, 분기 {s.quarters}, 연 {s.years}")
    return 0


def cmd_search(ctx: Ctx, query: str) -> int:
    hits = ctx.index.search(query, k=8)
    if not hits:
        print("결과가 없어요. 먼저 `noterem sync`를 실행했는지 확인하세요.")
    for h in hits:
        tag = f"요약 {h.level} {h.period}" if h.kind == "summary" else "원문"
        print(f"[{tag}] {h.text[:200].replace(chr(10), ' ')}")
    return 0


def cmd_chat(ctx: Ctx, input_fn=input) -> int:
    print("질문을 입력하세요. 끝내려면 빈 줄 또는 exit.")
    while True:
        try:
            q = input_fn("> ").strip()
        except EOFError:
            break
        if not q or q.lower() in {"exit", "quit"}:
            break
        a = answer(q, ctx.toolbox, ctx.client)
        print(a.text)
        _print_sources(a)
    return 0


def cmd_doctor(cfg: config.Config, env=None) -> int:
    checks = doctor.run_checks(env or doctor.real_env(cfg))
    for c in checks:
        print(("✓ " if c.ok else "✗ ") + c.name + ("" if c.ok else f"\n    → {c.fix}"))
    return 0 if all(c.ok for c in checks) else 1


def cmd_init(cfg: config.Config, env=None, input_fn=input, run=subprocess.run) -> int:
    path = config.config_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'# noterem 설정 (환경변수 NOTEREM_* 가 우선)\n# data_dir = "{cfg.data_dir}"\n'
                        f'# embed_model = "{cfg.embed_model}"\n# chat_model = "{cfg.chat_model}"\n# tz = "{cfg.tz}"\n')
        print(f"설정 파일 생성: {path}")
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    checks = doctor.run_checks(env or doctor.real_env(cfg))
    for c in checks:
        if not c.ok and c.fix.startswith("ollama pull "):
            if input_fn(f"`{c.fix}` 을(를) 실행할까요? [Y/n] ").strip().lower() in ("", "y", "yes"):
                run(c.fix.split(), check=True)
    return cmd_doctor(cfg, env)


def cmd_demo(cfg: config.Config) -> int:
    from noterem.ops import demo
    tmp = Path(tempfile.mkdtemp(prefix="noterem-demo-"))
    try:
        ctx = make_context(cfg, data_dir=tmp)
        notes = demo.synthetic_notes()
        r = sync.sync(ctx.conn, ctx.index, read=lambda: (notes, "demo"), tz=cfg.tz)
        s = summarize.summarize_pending(ctx.conn, ctx.index, ctx.client, cfg.tz)
        print(f"데모 노트 {r.new}건, 요약 {s.notes + s.months + s.quarters + s.years}건 생성 (임시 폴더, 실제 노트와 무관)")
        a = answer("2022년에 내가 가장 자주 고민한 주제는 뭐였지?", ctx.toolbox, ctx.client)
        print("\nQ. 2022년에 내가 가장 자주 고민한 주제는 뭐였지?\n" + a.text)
        _print_sources(a)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


def main(argv: list[str] | None = None, input_fn=input) -> int:
    p = argparse.ArgumentParser(prog="noterem", description="Apple Notes 로컬 기억 에이전트")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("sync", "chat", "topics", "doctor", "init", "mcp", "demo"):
        sub.add_parser(name)
    sp = sub.add_parser("search")
    sp.add_argument("query")
    sc = sub.add_parser("schedule")
    sc.add_argument("action", choices=["install", "uninstall", "status"])
    sc.add_argument("--interval", type=int, default=3600, help="초 단위 (기본 3600)")
    args = p.parse_args(argv)
    cfg = config.load()
    try:
        if args.cmd == "doctor":
            return cmd_doctor(cfg)
        if args.cmd == "init":
            return cmd_init(cfg, input_fn=input_fn)
        if args.cmd == "demo":
            return cmd_demo(cfg)
        if args.cmd == "schedule":
            if args.action == "install":
                print("설치됨:", schedule.install(sys.executable, cfg.data_dir / "logs", args.interval))
            elif args.action == "uninstall":
                schedule.uninstall()
                print("제거됨")
            else:
                print(schedule.status())
            return 0
        ctx = make_context(cfg)
        if args.cmd == "sync":
            return cmd_sync(ctx)
        if args.cmd == "search":
            return cmd_search(ctx, args.query)
        if args.cmd == "chat":
            return cmd_chat(ctx, input_fn)
        if args.cmd == "topics":
            n = summarize.cluster_topics(ctx.conn, ctx.index, ctx.client)
            print(f"주제 요약 {n}개 생성")
            return 0
        if args.cmd == "mcp":
            from noterem.interfaces.mcp_server import build_server
            build_server(ctx.toolbox).run()
            return 0
    except OllamaDown as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0
