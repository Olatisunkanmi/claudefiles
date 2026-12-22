"""PR guard hook tests for the challenge fixes: F4 (fail-closed registry + log) and F5 (narrow candidates)."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from test_pm_pr_guard import (  # noqa: F401  (fixtures are used by name)
    KEY,
    _HOOK,
    _allow,
    _deny,
    _no_claude_home,
    assert_denied,
    bash,
    guard,
    run_hook,
    tmp_home,
    tmp_repo,
)


# --- Challenge fixes: F4 (fail-closed registry + log), F5 (narrow candidates) ---


def _registry(home, text):
    (home / ".claude" / "pm" / "registry.json").write_text(text)


def _log(home):
    path = home / ".claude" / "pm" / "hook.log"
    return path.read_text() if path.exists() else ""


@pytest.mark.parametrize("bad", ["{not json", "[1, 2]", ""])
def test_f4_unparsable_registry_denies_pr_routes(tmp_home, tmp_repo, bad):
    _registry(tmp_home, bad)
    reason = _deny(tmp_home, "gh pr create --title 'ABC-1: x'", tmp_repo)
    assert "registry" in reason.lower()
    assert "registry" in _log(tmp_home).lower()


def test_f4_unparsable_registry_denies_mcp_but_not_other_commands(tmp_home, tmp_repo):
    _registry(tmp_home, "{not json")
    mcp = {"tool_name": "mcp__github__create_pull_request",
           "tool_input": {"owner": "x", "repo": "y", "title": "t"}, "cwd": str(tmp_repo)}
    assert_denied(run_hook(tmp_home, mcp))
    (tmp_repo / "build.sh").write_text("echo hi\n")
    _allow(tmp_home, "./build.sh", tmp_repo)
    _allow(tmp_home, "git status", tmp_repo)


def test_f4_empty_object_registry_still_allows(tmp_home, tmp_repo):
    _registry(tmp_home, "{}")
    _allow(tmp_home, "gh pr create --title x", tmp_repo)


def test_f4_unreadable_registry_denies(tmp_home, tmp_repo):
    if os.geteuid() == 0:
        pytest.skip("root ignores file modes")
    reg = tmp_home / ".claude" / "pm" / "registry.json"
    reg.chmod(0)
    try:
        _deny(tmp_home, "gh pr create --title 'ABC-1: x'", tmp_repo)
    finally:
        reg.chmod(0o644)


def test_f4_deny_is_logged_one_line(tmp_home, tmp_repo):
    _deny(tmp_home, "gh pr create --title x", tmp_repo)
    lines = _log(tmp_home).splitlines()
    assert len(lines) == 2 and " route " in lines[0] and "deny" in lines[1]


def test_f4_invalid_ticket_regex_logged_on_read(tmp_home, tmp_repo):
    _registry(tmp_home, json.dumps({KEY: {"project": "acme", "ticket_regex": "ABC-(\\d+"}}))
    _deny(tmp_home, "gh pr create -t 'ABC-1: x'", tmp_repo)
    assert "ticket_regex" in _log(tmp_home)


def test_f4_swallowed_exception_logged(tmp_home, monkeypatch):
    monkeypatch.setattr(guard.Path, "home", classmethod(lambda cls: tmp_home))
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert guard.main() == 0
    assert "exception" in _log(tmp_home)


def test_f4_log_is_size_capped(tmp_home, tmp_repo):
    log = tmp_home / ".claude" / "pm" / "hook.log"
    log.write_text("x" * (guard.LOG_CAP + 1000))
    _deny(tmp_home, "gh pr create --title x", tmp_repo)
    assert log.stat().st_size <= guard.LOG_CAP
    assert "deny" in log.read_text()


def test_f4_log_failure_never_breaks_the_hook(tmp_home, tmp_repo):
    (tmp_home / ".claude" / "pm" / "hook.log").mkdir()
    _deny(tmp_home, "gh pr create --title x", tmp_repo)
    guard.log_event(tmp_home / "does" / "not" / "exist", "x")  # must not raise


def _no_git_main(tmp_home, tmp_repo, monkeypatch, cmd):
    calls = []
    monkeypatch.setattr(guard.subprocess, "run", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(guard.Path, "home", classmethod(lambda cls: tmp_home))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bash(cmd, tmp_repo))))
    assert guard.main() == 0
    return calls


@pytest.mark.parametrize("cmd", ["cat /etc/hosts", "/usr/bin/env true", "ls /tmp/x",
                                 "grep -r foo src/", "git -C /tmp/x status"])
def test_f5_ordinary_commands_run_no_git(tmp_home, tmp_repo, monkeypatch, capsys, cmd):
    assert _no_git_main(tmp_home, tmp_repo, monkeypatch, cmd) == []
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("cmd", ["cat /etc/hosts", "ls /tmp/x", "grep -r foo src/",
                                 "git -C /tmp/x status", "echo hi"])
def test_f5_bare_slash_is_not_a_candidate(cmd):
    assert not guard.is_candidate({"tool_name": "Bash", "tool_input": {"command": cmd}})


@pytest.mark.parametrize("cmd", [
    "./x", "cd a && ./x", "sudo ./x", "sudo -u bob ./x", "bash x", "source x", ". x", "sub/s.sh",
    "/usr/bin/env true", "cat foo.sh", "FOO=1 ./x", "bash -c '/opt/run'", "(./x)", "~/bin/x",
])
def test_f5_script_forms_are_candidates(cmd):
    assert guard.is_candidate({"tool_name": "Bash", "tool_input": {"command": cmd}})


@pytest.mark.parametrize("cmd", ["gh pr create --help", "gh pr create -h", "gh pr new --help"])
def test_f5_gh_pr_create_help_allowed(tmp_home, tmp_repo, cmd):
    _allow(tmp_home, cmd, tmp_repo)


def test_f5_help_as_flag_value_is_not_help(tmp_home, tmp_repo):
    _deny(tmp_home, "gh pr create --title --help", tmp_repo)
    _deny(tmp_home, "gh pr create --help && gh pr create --title x", tmp_repo)


def test_f5_git_timeout_bounded_by_remaining_budget(tmp_repo, monkeypatch):
    seen = []
    monkeypatch.setattr(guard.subprocess, "run",
                        lambda *a, **k: seen.append(k["timeout"]) or (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(guard, "_HARD_END", guard.time.monotonic() + 0.5)
    guard._GIT_CACHE.clear()
    assert guard.run_git(str(tmp_repo), "status") is None
    assert seen and seen[0] <= 0.5
    seen.clear()
    monkeypatch.setattr(guard, "_HARD_END", guard.time.monotonic() - 1)
    guard._GIT_CACHE.clear()
    assert guard.run_git(str(tmp_repo), "status") is None
    assert seen == []  # no budget left: git is not even started


def test_f5_helper_modules_stay_under_cap():
    hooks = _HOOK.parent
    for path in [_HOOK, *(hooks / "pm_pr_guard_lib").glob("*.py")]:
        assert len(path.read_text().splitlines()) <= 800, path


def test_f5_hook_runs_via_symlink(tmp_home, tmp_repo, tmp_path):
    link = tmp_path / "linked-guard.py"
    link.symlink_to(_HOOK)
    proc = subprocess.run([sys.executable, str(link)], capture_output=True, text=True,
                          input=json.dumps(bash("gh pr create --title x", tmp_repo)),
                          env={**os.environ, "HOME": str(tmp_home)})
    assert json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


# --- Challenge round 2: F8 base dir, F9 version guard, F19 deny text, F20 log, F2 selftest ---

import re  # noqa: E402
import shutil  # noqa: E402

_STAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ ")


def test_f8_claude_home_holds_registry_and_log(tmp_path, tmp_repo):
    ch = tmp_path / "chome"
    (ch / "pm").mkdir(parents=True)
    reg = {KEY: {"project": "acme", "ticket_regex": r"\bABC-\d+\b"}}
    (ch / "pm" / "registry.json").write_text(json.dumps(reg))
    empty_home = tmp_path / "nohome"
    empty_home.mkdir()
    rc, out = run_hook(empty_home, bash("gh pr create --title x", tmp_repo), {"CLAUDE_HOME": str(ch)})
    assert rc == 0 and "deny" in out
    assert "deny" in (ch / "pm" / "hook.log").read_text()
    assert not (empty_home / ".claude").exists()


def test_f9_entry_parses_on_python36():
    import ast
    ast.parse(_HOOK.read_text(), feature_version=(3, 6))


def test_f9_broken_lib_exits_zero_and_logs(tmp_home, tmp_repo, tmp_path):
    copy = tmp_path / "copy"
    shutil.copytree(_HOOK.parent / "pm_pr_guard_lib", copy / "pm_pr_guard_lib",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(_HOOK, copy / "pm-pr-guard.py")
    (copy / "pm_pr_guard_lib" / "shell.py").write_text("def broken(:\n")
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_HOME"}
    env["HOME"] = str(tmp_home)
    proc = subprocess.run([sys.executable, str(copy / "pm-pr-guard.py")], input=json.dumps(
        bash("gh pr create --title x", tmp_repo)), capture_output=True, text=True, env=env)
    assert proc.returncode == 0 and proc.stdout == ""
    log = _log(tmp_home)
    assert "import" in log.lower() and _STAMP.match(log)


def test_f19_corrupt_registry_deny_text(tmp_home, tmp_repo):
    _registry(tmp_home, "{not json")
    reason = _deny(tmp_home, "gh pr create --title x", tmp_repo)
    path = tmp_home / ".claude" / "pm" / "registry.json"
    assert reason == (f"PR guard registry {path} is unreadable: repair or delete it by hand, "
                      "then run /mine.pm init.")


def test_f20_log_utc_route_then_outcome(tmp_home, tmp_repo):
    cmd = "gh pr create --title 'ABC-1: " + "y" * 200 + "'"
    run_hook(tmp_home, bash(cmd, tmp_repo))
    lines = _log(tmp_home).splitlines()
    assert len(lines) == 2
    assert all(_STAMP.match(x) for x in lines)
    assert " route bash-pr pid=" in lines[0] and len(lines[0]) < 20 + 40
    assert " outcome allow pid=" in lines[1]


def test_f2_selftest_shape_and_no_stdin(tmp_home):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_HOME"}
    env["HOME"] = str(tmp_home)
    proc = subprocess.run([sys.executable, str(_HOOK), "--selftest"], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, env=env, timeout=20)
    data = json.loads(proc.stdout)
    assert proc.returncode == 0
    assert list(data) == ["ok", "python", "registry", "registry_state"]
    assert data["ok"] is True and data["registry_state"] == "ok"
    assert data["registry"] == str(tmp_home / ".claude" / "pm" / "registry.json")
    assert re.match(r"^3\.\d+\.\d+$", data["python"])


@pytest.mark.parametrize("text,state", [(None, "missing"), ("{bad", "invalid"), ("{}", "ok")])
def test_f2_selftest_registry_states(tmp_home, text, state):
    reg = tmp_home / ".claude" / "pm" / "registry.json"
    reg.unlink()
    if text is not None:
        reg.write_text(text)
    proc = subprocess.run([sys.executable, str(_HOOK), "--selftest"], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, env={**os.environ, "HOME": str(tmp_home)})
    assert json.loads(proc.stdout)["registry_state"] == state
