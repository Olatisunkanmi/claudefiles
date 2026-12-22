"""Hook logging: route lines only for real PR-create intents, no command text, 0600 log, fail-open import."""

import json
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from test_pm_pr_guard import _HOOK, bash, run_hook, tmp_home, tmp_repo  # noqa: F401


def _log(home):
    path = home / ".claude" / "pm" / "hook.log"
    return path.read_text().splitlines() if path.exists() else []


def test_route_line_has_kind_and_pid_only(tmp_home, tmp_repo):
    run_hook(tmp_home, bash("gh pr create --title 'ABC-1: secret-token-xyz'", tmp_repo))
    lines = _log(tmp_home)
    assert len(lines) == 2
    assert re.search(r"Z route bash-pr pid=\d+$", lines[0])
    assert re.search(r"Z outcome allow pid=\d+$", lines[1])
    assert "secret-token-xyz" not in "\n".join(lines)


def test_deny_outcome_carries_reason(tmp_home, tmp_repo):
    run_hook(tmp_home, bash("gh pr create --title x", tmp_repo))
    assert re.search(r"outcome deny pid=\d+: ", _log(tmp_home)[1])


def test_mcp_route_kind(tmp_home, tmp_repo):
    payload = {"tool_name": "mcp__gh__create_pull_request", "cwd": str(tmp_repo),
               "tool_input": {"title": "ABC-1: x", "head": "f"}}
    run_hook(tmp_home, payload)
    assert re.search(r"route mcp-pr pid=\d+$", _log(tmp_home)[0])


def test_script_path_without_pr_create_logs_nothing(tmp_home, tmp_repo):
    (tmp_repo / "build.sh").write_text("echo hi\n")
    run_hook(tmp_home, bash("./build.sh", tmp_repo))
    run_hook(tmp_home, bash("bash build.sh", tmp_repo))
    assert _log(tmp_home) == []


def test_scanned_script_with_pr_create_logs_route(tmp_home, tmp_repo):
    (tmp_repo / "open.sh").write_text("gh pr create --title 'ABC-1: x'\n")
    run_hook(tmp_home, bash("./open.sh", tmp_repo))
    assert re.search(r"route bash-pr pid=\d+$", _log(tmp_home)[0])


def test_log_created_0600_and_existing_chmodded(tmp_home, tmp_repo):
    log = tmp_home / ".claude" / "pm" / "hook.log"
    run_hook(tmp_home, bash("gh pr create --title 'ABC-1: x'", tmp_repo))
    assert stat.S_IMODE(log.stat().st_mode) == 0o600
    log.chmod(0o644)
    run_hook(tmp_home, bash("gh pr create --title 'ABC-1: x'", tmp_repo))
    assert stat.S_IMODE(log.stat().st_mode) == 0o600


def test_import_failure_of_any_kind_logs_and_exits_0(tmp_path):
    hooks = tmp_path / "hooks"
    lib = hooks / "pm_pr_guard_lib"
    lib.mkdir(parents=True)
    shutil.copy(str(_HOOK), str(hooks / "pm-pr-guard.py"))
    (lib / "__init__.py").write_text("")
    (lib / "intents.py").write_text("raise RuntimeError('boom')\n")
    (lib / "shell.py").write_text("")
    home = tmp_path / "home"
    (home / ".claude" / "pm").mkdir(parents=True)
    proc = subprocess.run(
        [sys.executable, str(hooks / "pm-pr-guard.py")], input=json.dumps({"tool_name": "Bash"}),
        capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
    )
    assert proc.returncode == 0 and proc.stdout == ""
    assert "import failure, guard disabled: RuntimeError: boom" in "\n".join(_log(home))
