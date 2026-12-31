import plistlib
import shutil
import subprocess

import pytest

from noterem.ops import schedule


def test_render_has_no_hardcoded_home_and_logs_under_dir(tmp_path):
    x = schedule.render_plist("/opt/py/bin/python", 1800, tmp_path / "logs")
    d = plistlib.loads(x.encode())
    assert d["ProgramArguments"] == ["/opt/py/bin/python", "-m", "noterem", "sync"]
    assert d["StartInterval"] == 1800 and d["StandardOutPath"].startswith(str(tmp_path / "logs"))


@pytest.mark.skipif(shutil.which("plutil") is None, reason="plutil is macOS only")
def test_plutil_lint(tmp_path):
    p = tmp_path / "x.plist"
    p.write_text(schedule.render_plist("/p/python", 60, tmp_path))
    assert subprocess.run(["plutil", "-lint", str(p)], capture_output=True).returncode == 0


def test_install_calls_bootstrap(tmp_path):
    calls = []
    path = schedule.install("/p/python", tmp_path / "logs", 600, run=lambda cmd, **k: calls.append(cmd),
                            path=tmp_path / "x.plist")
    assert path.exists()
    assert calls[-1][:2] == ["launchctl", "bootstrap"] and calls[-1][-1] == str(path)
    schedule.uninstall(run=lambda cmd, **k: calls.append(cmd), path=path)
    assert not path.exists() and calls[-1][1] == "bootout"
