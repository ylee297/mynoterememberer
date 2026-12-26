"""Environment checks with copy-pasteable fixes."""
from __future__ import annotations

import platform
import sqlite3
import sys
from dataclasses import dataclass
from typing import Callable

from noterem.extract.notestore import DEFAULT_DB


@dataclass
class Check:
    name: str
    ok: bool
    fix: str = ""


@dataclass
class Env:
    system: str
    python: tuple[int, int]
    notes_db_readable: Callable[[], bool]
    ollama_models: Callable[[], list[str]]  # raises if Ollama is not running
    embed_model: str
    chat_model: str


def _has(models: list[str], want: str) -> bool:
    return any(m == want or m.split(":")[0] == want or m.startswith(want + ":") for m in models)


def run_checks(env: Env) -> list[Check]:
    out = [Check("macOS", env.system == "Darwin", "noterem은 Apple Notes를 읽기 때문에 macOS에서만 동작해요.")]
    out.append(Check("Python ≥ 3.11", env.python >= (3, 11), "uv python install 3.13  (그리고 uv tool install . --python 3.13)"))
    out.append(Check("Notes 데이터 읽기 권한", env.notes_db_readable(),
                     "시스템 설정 → 개인정보 보호 및 보안 → 전체 디스크 접근 권한에 사용하는 터미널을 추가한 뒤 터미널을 재시작하세요."))
    try:
        models = env.ollama_models()
        running = True
    except Exception:
        models, running = [], False
    out.append(Check("Ollama 실행 중", running, "brew install ollama && ollama serve  (또는 Ollama 앱 실행)"))
    out.append(Check(f"임베딩 모델 ({env.embed_model})", running and _has(models, env.embed_model),
                     f"ollama pull {env.embed_model}"))
    out.append(Check(f"생성 모델 ({env.chat_model})", running and _has(models, env.chat_model),
                     f"ollama pull {env.chat_model}"))
    return out


def real_env(cfg) -> Env:
    import ollama

    def readable() -> bool:
        try:
            with open(DEFAULT_DB, "rb") as f:
                f.read(16)
            sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True).execute("SELECT 1 FROM ZICNOTEDATA LIMIT 1")
            return True
        except Exception:
            return False

    def models() -> list[str]:
        return [m.model for m in ollama.Client(host=cfg.ollama_host).list().models]

    return Env(platform.system(), sys.version_info[:2], readable, models, cfg.embed_model, cfg.chat_model)
