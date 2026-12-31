"""launchd integration: periodic `noterem sync`."""
from __future__ import annotations

import os
import plistlib
import subprocess
from pathlib import Path

LABEL = "com.noterem.sync"


def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def render_plist(python: str, interval_sec: int, log_dir: Path) -> str:
    d = {
        "Label": LABEL,
        "ProgramArguments": [python, "-m", "noterem", "sync"],
        "StartInterval": int(interval_sec),
        "RunAtLoad": False,
        "StandardOutPath": str(Path(log_dir) / "sync.log"),
        "StandardErrorPath": str(Path(log_dir) / "sync.err.log"),
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
    }
    return plistlib.dumps(d).decode()


def _domain() -> str:
    return f"gui/{os.getuid()}"


def install(python: str, log_dir: Path, interval_sec: int = 3600, run=subprocess.run, path: Path | None = None) -> Path:
    path = path or plist_path()
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_plist(python, interval_sec, log_dir))
    run(["launchctl", "bootout", f"{_domain()}/{LABEL}"], capture_output=True)  # ignore if absent
    run(["launchctl", "bootstrap", _domain(), str(path)], check=True)
    return path


def uninstall(run=subprocess.run, path: Path | None = None) -> None:
    path = path or plist_path()
    run(["launchctl", "bootout", f"{_domain()}/{LABEL}"], capture_output=True)
    path.unlink(missing_ok=True)


def status(run=subprocess.run) -> str:
    r = run(["launchctl", "print", f"{_domain()}/{LABEL}"], capture_output=True, text=True)
    return "installed" if r.returncode == 0 else "not installed"
