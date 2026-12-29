"""Configuration: env vars (NOTEREM_*) > ~/.config/noterem/config.toml > defaults."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


def _system_tz() -> str:
    try:
        link = os.readlink("/etc/localtime")
        if "zoneinfo/" in link:
            return link.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    return "UTC"


@dataclass(frozen=True)
class Config:
    data_dir: Path
    embed_model: str = "bge-m3"
    chat_model: str = "qwen3:8b"
    tz: str = "UTC"
    ollama_host: str = "http://localhost:11434"
    num_ctx: int = 16384


def config_path() -> Path:
    return Path(os.environ.get("NOTEREM_CONFIG", Path.home() / ".config" / "noterem" / "config.toml"))


def load() -> Config:
    file_vals: dict = {}
    p = config_path()
    if p.exists():
        file_vals = tomllib.loads(p.read_text())
    defaults = {
        "data_dir": str(Path.home() / "Library" / "Application Support" / "noterem"),
        "embed_model": "bge-m3",
        "chat_model": "qwen3:8b",
        "tz": _system_tz(),
        "ollama_host": "http://localhost:11434",
        "num_ctx": 16384,
    }
    vals = {**defaults, **file_vals}
    for key in defaults:
        env = os.environ.get(f"NOTEREM_{key.upper()}")
        if env:
            vals[key] = env
    vals["data_dir"] = Path(vals["data_dir"]).expanduser()
    vals["num_ctx"] = int(vals["num_ctx"])
    return Config(**{k: vals[k] for k in defaults})
