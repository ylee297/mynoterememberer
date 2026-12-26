import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_data_dir_is_gitignored():
    r = subprocess.run(["git", "check-ignore", "data/x.db"], cwd=REPO)
    assert r.returncode == 0


def test_repo_has_no_personal_paths():
    needle = "/Users" + "/"
    bad = []
    for sub in ("src", "tests", "scripts"):
        for f in (REPO / sub).rglob("*"):
            if f.is_file() and f.suffix in {".py", ".md", ".toml", ".template", ".sh"}:
                if needle in f.read_text(errors="ignore"):
                    bad.append(str(f))
    assert not bad, bad
