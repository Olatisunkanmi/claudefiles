"""Tests for scripts/hooks/pm-pr-guard.py (PreToolUse PR guard)."""

import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_HOOK = Path(__file__).resolve().parent.parent / "scripts" / "hooks" / "pm-pr-guard.py"
_spec = importlib.util.spec_from_file_location("pm_pr_guard", str(_HOOK))
assert _spec and _spec.loader
guard = importlib.util.module_from_spec(_spec)
sys.modules["pm_pr_guard"] = guard
_spec.loader.exec_module(guard)

import pm_pr_guard_lib.shell as guard_shell  # noqa: E402  (sys.path set by the hook import)

REGEX = r"\bABC-\d+\b"
KEY = "git@github.com:acme/web"


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false",
         "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True, capture_output=True,
    )


@pytest.fixture
def tmp_home(tmp_path):
    home = tmp_path / "home"
    pm = home / ".claude" / "pm"
    pm.mkdir(parents=True)
    registry = {KEY: {"project": "acme", "ticket_regex": REGEX, "settings": "~/.claude/pm/acme/settings.yaml"}}
    (pm / "registry.json").write_text(json.dumps(registry))
    return home


@pytest.fixture
def tmp_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    _git(repo, "remote", "add", "origin", "https://github.com/Acme/web.git")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "init")
    return repo


@pytest.fixture
def other_dir(tmp_path):
    d = tmp_path / "other"
    d.mkdir()
    return d


@pytest.fixture(autouse=True)
def _no_claude_home(monkeypatch):
    monkeypatch.delenv("CLAUDE_HOME", raising=False)


def run_hook(home, payload, env_extra=None, python=None):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_HOME"}
    env["HOME"] = str(home)
    env.update(env_extra or {})
    proc = subprocess.run(
        [python or sys.executable, str(_HOOK)],
        input=json.dumps(payload), capture_output=True, text=True, env=env,
    )
    return proc.returncode, proc.stdout


def bash(cmd, cwd):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd)}


def assert_allowed(rc_out):
    rc, out = rc_out
    assert rc == 0
    assert out == ""


def assert_denied(rc_out):
    rc, out = rc_out
    assert rc == 0
    data = json.loads(out)
    assert data["hookSpecificOutput"]["permissionDecision"] == "deny"
    return data["hookSpecificOutput"]["permissionDecisionReason"]


def test_normalize_remote_variants():
    forms = [
        "git@github.com:acme/web.git",
        "https://github.com/Acme/web.git",
        "ssh://git@github.com/acme/web",
        "ssh://git@github.com:22/acme/web.git",
        "https://github.com/acme/web/",
        "HTTPS://GitHub.com/ACME/web",
    ]
    assert {guard.normalize_remote(f) for f in forms} == {KEY}


def test_load_registry_missing_is_empty_but_unparsable_raises(tmp_path):
    # Challenge F4: only ENOENT means "nothing managed"; a registry that exists
    # but cannot be parsed is a fault (RegistryError), not an allow.
    assert guard.load_registry(tmp_path) == {}
    pm = tmp_path / ".claude" / "pm"
    pm.mkdir(parents=True)
    for bad in ("{not json", "[1, 2]", ""):
        (pm / "registry.json").write_text(bad)
        with pytest.raises(guard.RegistryError):
            guard.load_registry(tmp_path)
    (pm / "registry.json").write_text("{}")
    assert guard.load_registry(tmp_path) == {}


def test_load_registry_normalises_keys(tmp_path):
    pm = tmp_path / ".claude" / "pm"
    pm.mkdir(parents=True)
    (pm / "registry.json").write_text(
        json.dumps({"https://github.com/Acme/Web.git": {"ticket_regex": REGEX}})
    )
    assert list(guard.load_registry(tmp_path)) == [KEY]


def test_gh_pr_create_with_key_allowed(tmp_home, tmp_repo):
    assert_allowed(run_hook(tmp_home, bash('gh pr create --title "ABC-42: add export"', tmp_repo)))


def test_gh_pr_create_without_key_denied(tmp_home, tmp_repo):
    reason = assert_denied(run_hook(tmp_home, bash('gh pr create --title "add export"', tmp_repo)))
    assert REGEX in reason
    assert "/mine.pm" in reason


def test_gh_pr_create_equals_form_title(tmp_home, tmp_repo):
    assert_allowed(run_hook(tmp_home, bash("gh pr create --title='ABC-1: x'", tmp_repo)))
    assert_denied(run_hook(tmp_home, bash("gh pr create --title=nokey", tmp_repo)))


def test_gh_pr_create_key_in_head_branch_allowed(tmp_home, tmp_repo):
    cmd = 'gh pr create --title "add export" --head ABC-7-export'
    assert_allowed(run_hook(tmp_home, bash(cmd, tmp_repo)))


def test_gh_pr_create_key_in_current_branch_allowed(tmp_home, tmp_repo):
    _git(tmp_repo, "checkout", "-q", "-b", "ABC-9-feature")
    assert_allowed(run_hook(tmp_home, bash('gh pr create --title "add export"', tmp_repo)))


def test_wrapper_gh_pr_create_checked(tmp_home, tmp_repo):
    ok = 'gh-pr-create --draft --title "ABC-9: x" --body-file x'
    bad = 'gh-pr-create --draft --title "x" --body-file x'
    assert_allowed(run_hook(tmp_home, bash(ok, tmp_repo)))
    assert_denied(run_hook(tmp_home, bash(bad, tmp_repo)))


def test_fill_denied(tmp_home, tmp_repo):
    assert_denied(run_hook(tmp_home, bash("gh pr create --fill", tmp_repo)))
    assert_denied(run_hook(tmp_home, bash('gh pr create --fill-first --title "ABC-1: x"', tmp_repo)))


def test_command_substitution_title_denied(tmp_home, tmp_repo):
    cmd = 'gh pr create --title "$(git log -1 --format=%s)"'
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))
    assert_denied(run_hook(tmp_home, bash('gh pr create --title "$TITLE"', tmp_repo)))


def test_chained_command_segment_detected(tmp_home, tmp_repo):
    cmd = 'git push && gh pr create --title "x"'
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))
    assert_allowed(run_hook(tmp_home, bash('git push && gh pr create --title "ABC-2: x"', tmp_repo)))


def test_mcp_create_pull_request_with_key_allowed(tmp_home, tmp_repo):
    payload = {
        "tool_name": "mcp__github__create_pull_request",
        "tool_input": {"title": "ABC-3: x", "head": "feat"},
        "cwd": str(tmp_repo),
    }
    assert_allowed(run_hook(tmp_home, payload))


def test_mcp_create_pull_request_without_key_denied(tmp_home, tmp_repo):
    payload = {
        "tool_name": "mcp__github__create_pull_request",
        "tool_input": {"title": "x", "head": "feat"},
        "cwd": str(tmp_repo),
    }
    assert "/mine.pm" in assert_denied(run_hook(tmp_home, payload))
    payload["tool_input"]["head"] = "ABC-3-feat"
    assert_allowed(run_hook(tmp_home, payload))


def test_unregistered_repo_allowed(tmp_home, tmp_path):
    repo = tmp_path / "unreg"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    _git(repo, "remote", "add", "origin", "https://github.com/acme/other.git")
    assert_allowed(run_hook(tmp_home, bash('gh pr create --title "x"', repo)))


def test_no_registry_allowed(tmp_path, tmp_repo):
    empty_home = tmp_path / "emptyhome"
    empty_home.mkdir()
    assert_allowed(run_hook(empty_home, bash('gh pr create --title "x"', tmp_repo)))


def test_non_pr_command_does_not_call_git(tmp_home, tmp_repo, tmp_path, monkeypatch):
    nogit = tmp_path / "nogit"
    nogit.mkdir()
    assert_allowed(run_hook(tmp_home, bash("ls -la", tmp_repo), {"PATH": str(nogit)}))

    calls = []
    monkeypatch.setattr(guard, "run_git", lambda *a, **k: calls.append(a))
    monkeypatch.setenv("HOME", str(tmp_home))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bash("echo hi && git status", tmp_repo))))
    assert guard.main() == 0
    assert calls == []


def test_bash_dash_c_wrapped_denied(tmp_home, tmp_repo):
    assert_denied(run_hook(tmp_home, bash('bash -c "gh pr create --title x"', tmp_repo)))
    assert_allowed(run_hook(tmp_home, bash('sh -c "gh pr create --title ABC-5:x"', tmp_repo)))


def test_env_and_sudo_prefix_unwrapped(tmp_home, tmp_repo):
    cmd = 'GH_TOKEN=abc sudo -u bob env FOO=1 gh pr create --title "x"'
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))
    assert_denied(run_hook(tmp_home, bash('command gh pr create --title "x"', tmp_repo)))


def test_eval_with_pr_token_denied(tmp_home, tmp_repo):
    cmd = 'eval "gh pr create --title ABC-1:x"'
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))


def test_cd_into_registered_repo_then_create_checked(tmp_home, tmp_repo, other_dir):
    cmd = f'cd {tmp_repo} && gh pr create --title "x"'
    assert_denied(run_hook(tmp_home, bash(cmd, other_dir)))
    cmd_ok = f'cd {tmp_repo} && gh pr create --title "ABC-1: x"'
    assert_allowed(run_hook(tmp_home, bash(cmd_ok, other_dir)))


def test_gh_repo_flag_resolves_registered_project(tmp_home, other_dir):
    assert_denied(run_hook(tmp_home, bash('gh pr create --repo acme/web --title "x"', other_dir)))
    assert_allowed(run_hook(tmp_home, bash('gh pr create -R acme/web --title "ABC-1: x"', other_dir)))
    assert_allowed(run_hook(tmp_home, bash('gh pr create --repo acme/else --title "x"', other_dir)))


def test_unrecognised_pr_like_command_denied_in_registered_repo(tmp_home, tmp_repo):
    wget = "wget --method=POST --body-data='{\"title\":\"x\"}' https://api.github.com/repos/acme/web/pulls"
    reason = assert_denied(run_hook(tmp_home, bash(wget, tmp_repo)))
    assert "not recognised" in reason
    assert_denied(run_hook(tmp_home, bash("gh api repos/acme/web/pulls -f title=x", tmp_repo)))
    assert_allowed(run_hook(tmp_home, bash("gh api repos/acme/web/pulls/3/comments", tmp_repo)))


def test_unexpected_exception_after_detection_denies(tmp_home, tmp_repo, monkeypatch, capsys):
    def boom(_seg):
        raise RuntimeError("boom")

    # extract_intent moved to the helper package (hook split for the 800-line cap).
    monkeypatch.setattr(guard_shell, "extract_intent", boom)
    monkeypatch.setenv("HOME", str(tmp_home))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bash('gh pr create --title "x"', tmp_repo))))
    assert guard.main() == 0
    data = json.loads(capsys.readouterr().out)
    assert data["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "unparseable" in data["hookSpecificOutput"]["permissionDecisionReason"].lower()


def test_unexpected_exception_before_detection_allows(tmp_home, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_home))
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert guard.main() == 0
    assert capsys.readouterr().out == ""


def test_output_schema_deny(tmp_home, tmp_repo):
    _, out = run_hook(tmp_home, bash('gh pr create --title "x"', tmp_repo))
    data = json.loads(out)
    assert set(data) == {"hookSpecificOutput"}
    assert set(data["hookSpecificOutput"]) == {
        "hookEventName", "permissionDecision", "permissionDecisionReason",
    }
    assert data["hookSpecificOutput"]["hookEventName"] == "PreToolUse"


SYSTEM_PY = Path("/usr/bin/python3")
needs_system_py = pytest.mark.skipif(not SYSTEM_PY.exists(), reason="no system python3")


@needs_system_py
def test_system_python_allows_plain_command(tmp_home, other_dir):
    assert_allowed(run_hook(tmp_home, bash("ls -la", other_dir), python=str(SYSTEM_PY)))


@needs_system_py
def test_system_python_still_denies_unkeyed_pr(tmp_home, tmp_repo):
    reason = assert_denied(
        run_hook(tmp_home, bash('gh pr create --title "add x" --body ""', tmp_repo),
                 python=str(SYSTEM_PY))
    )
    assert "ABC" in reason


@pytest.mark.parametrize("cmd", [
    "gh pr  create --title 'add x' --body ''",
    "gh pr \"create\" --title 'add x' --body ''",
    "gh pr \\\n create --title 'add x' --body ''",
    "gh pr new --title 'add x' --body ''",
])
def test_spacing_quoting_and_alias_variants_denied(tmp_home, tmp_repo, cmd):
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))


def test_pr_new_alias_with_key_allowed(tmp_home, tmp_repo):
    assert_allowed(run_hook(tmp_home, bash("gh pr new --title 'ABC-42: add x' --body ''", tmp_repo)))


def test_quoted_mention_of_pr_create_allowed(tmp_home, tmp_repo):
    assert_allowed(run_hook(tmp_home, bash("git commit -m 'gh pr create docs'", tmp_repo)))


@pytest.mark.parametrize("cmd", [
    "git push\ngh pr create -t x",
    "git add .\ngit commit -m a\ngh pr create --title wip",
    "gh pr create\\\n -t x",
    "{ gh pr create -t x; }",
    "if true; then gh pr create -t x; fi",
    "! gh pr create -t x",
    "nice gh pr create -t x",
    "timeout 5 gh pr create -t x",
    "/usr/bin/env gh pr create -t x",
    "2>/dev/null gh pr create -t x",
    "GH=gh; \"$GH\" pr create -t x",
    "dash -c 'gh pr create -t x'",
    "echo 'gh pr create -t x' | sh",
    "bash <<< 'gh pr create -t x'",
    "builtin eval 'gh pr create -t x'",
])
def test_multiline_wrapper_and_dynamic_variants_denied(tmp_home, tmp_repo, cmd):
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))


@pytest.mark.parametrize("cmd", [
    "git push\ngh pr create --title 'ABC-42: add x' --body 'line one\nline two'",
    "nice gh pr create -t 'ABC-42: add x'",
    "{ gh pr create -t 'ABC-42: add x'; }",
])
def test_keyed_variants_allowed(tmp_home, tmp_repo, cmd):
    assert_allowed(run_hook(tmp_home, bash(cmd, tmp_repo)))


def test_backslash_newline_mid_word_denied(tmp_home, tmp_repo):
    assert_denied(run_hook(tmp_home, bash("gh pr cre\\\nate --title x", tmp_repo)))


def test_keyed_pr_with_heredoc_body_apostrophe_allowed(tmp_home, tmp_repo):
    cmd = "gh pr create --title 'ABC-1: x' --body-file - <<'EOF'\nit's the body\nEOF"
    assert_allowed(run_hook(tmp_home, bash(cmd, tmp_repo)))


def test_heredoc_text_mentioning_pr_create_allowed(tmp_home, tmp_repo):
    cmd = "cat > notes.md <<EOF\nrun gh pr create when ready\nEOF"
    assert_allowed(run_hook(tmp_home, bash(cmd, tmp_repo)))


def test_unkeyed_pr_after_heredoc_still_denied(tmp_home, tmp_repo):
    cmd = "cat > notes.md <<EOF\nsome text\nEOF\ngh pr create --title wip"
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))


# --- WP02: remaining routes -------------------------------------------------


def _allow(tmp_home, cmd, cwd):
    assert_allowed(run_hook(tmp_home, bash(cmd, cwd)))


def _deny(tmp_home, cmd, cwd):
    return assert_denied(run_hook(tmp_home, bash(cmd, cwd)))


def test_gh_api_post_pulls_with_key_allowed(tmp_home, tmp_repo):
    cmd = "gh api repos/acme/web/pulls -X POST -f title='ABC-1: x' -f head=feat -f base=main"
    _allow(tmp_home, cmd, tmp_repo)
    _allow(tmp_home, "gh api --method=POST repos/acme/web/pulls -f title='ABC-1: x' -f head=feat", tmp_repo)
    _allow(tmp_home, "gh api repos/acme/web/pulls -f title=x -f head=ABC-3-feat", tmp_repo)


def test_gh_api_post_pulls_without_key_denied(tmp_home, tmp_repo):
    _deny(tmp_home, "gh api repos/acme/web/pulls -X POST -f title=x -f head=feat -f base=main", tmp_repo)
    _deny(tmp_home, "gh api --method POST /repos/acme/web/pulls -f title=x", tmp_repo)
    _deny(tmp_home, "gh api repos/acme/web/pulls -X POST -f title=\"$T\" -f head=feat", tmp_repo)
    _deny(tmp_home, "gh api repos/acme/web/pulls -X POST --input body.json", tmp_repo)


def test_gh_api_implied_post_via_field(tmp_home, tmp_repo):
    _deny(tmp_home, "gh api repos/acme/web/pulls -f title=x -f head=feat", tmp_repo)
    _deny(tmp_home, "gh api repos/acme/web/pulls -F title=x -F head=feat", tmp_repo)
    _allow(tmp_home, "gh api repos/acme/web/pulls --raw-field title='ABC-2: x' -f head=feat", tmp_repo)


def test_gh_api_get_pulls_not_treated_as_create(tmp_home, tmp_repo):
    _allow(tmp_home, "gh api repos/acme/web/pulls", tmp_repo)
    _allow(tmp_home, "gh api repos/acme/web/pulls?state=open --jq '.[].title'", tmp_repo)
    _allow(tmp_home, "gh api -X GET repos/acme/web/pulls -f state=open", tmp_repo)
    _allow(tmp_home, "gh api --method GET repos/acme/web/pulls -f state=open", tmp_repo)
    _allow(tmp_home, "gh api repos/acme/web/pulls/3 -X PATCH -f title=x", tmp_repo)


def test_gh_api_repo_slug_resolves_registered_project(tmp_home, other_dir):
    _deny(tmp_home, "gh api repos/acme/web/pulls -f title=x -f head=feat", other_dir)
    _allow(tmp_home, "gh api repos/acme/else/pulls -f title=x -f head=feat", other_dir)


GRAPHQL = (
    "gh api graphql -f query='mutation { createPullRequest(input: {repositoryId: \"R\", "
    "baseRefName: \"main\", headRefName: \"feat\", title: \"%s\"}) { pullRequest { url } } }'"
)


def test_gh_graphql_create_pull_request_without_key_denied(tmp_home, tmp_repo):
    _deny(tmp_home, GRAPHQL % "add export", tmp_repo)
    var = "gh api graphql -f query='mutation($t: String!) { createPullRequest(input: {title: $t}) { id } }' -f t=x"
    _deny(tmp_home, var, tmp_repo)
    _deny(tmp_home, "gh api graphql -f query='mutation { createPullRequest(input: $i) { id } }'", tmp_repo)


def test_gh_graphql_create_pull_request_with_key_allowed(tmp_home, tmp_repo):
    _allow(tmp_home, GRAPHQL % "ABC-1: add export", tmp_repo)
    var = "gh api graphql -f query='mutation($t: String!) { createPullRequest(input: {title: $t}) { id } }' -f t='ABC-1: x'"
    _allow(tmp_home, var, tmp_repo)


CURL_URL = "https://api.github.com/repos/acme/web/pulls"


def test_curl_post_pulls_json_title_with_key_allowed(tmp_home, tmp_repo):
    body = "'{\"title\":\"ABC-1: x\",\"head\":\"feat\",\"base\":\"main\"}'"
    _allow(tmp_home, f"curl -X POST -H 'Authorization: token t' {CURL_URL} -d {body}", tmp_repo)
    _allow(tmp_home, f"curl -s --request POST {CURL_URL} --data {body}", tmp_repo)
    _allow(tmp_home, f"curl -s {CURL_URL} -d {body}", tmp_repo)


def test_curl_post_pulls_json_title_without_key_denied(tmp_home, tmp_repo):
    body = "'{\"title\":\"add x\",\"head\":\"feat\"}'"
    _deny(tmp_home, f"curl -X POST {CURL_URL} -d {body}", tmp_repo)
    _deny(tmp_home, f"curl -s {CURL_URL} -d {body}", tmp_repo)
    _deny(tmp_home, f"curl -sXPOST {CURL_URL}", tmp_repo)


def test_curl_invalid_json_payload_denied(tmp_home, tmp_repo):
    reason = _deny(tmp_home, f"curl -X POST {CURL_URL} -d 'title=ABC-1: x'", tmp_repo)
    assert "resolved" in reason
    _deny(tmp_home, f"curl -X POST {CURL_URL} -d @body.json", tmp_repo)


def test_curl_get_pulls_allowed(tmp_home, tmp_repo):
    _allow(tmp_home, f"curl -s -H 'Accept: application/json' {CURL_URL}", tmp_repo)
    _allow(tmp_home, f"curl -s '{CURL_URL}?state=open'", tmp_repo)
    _allow(tmp_home, f"curl -G {CURL_URL} -d state=open", tmp_repo)


def test_hub_pull_request_message_checked(tmp_home, tmp_repo):
    _allow(tmp_home, "hub pull-request -m 'ABC-1: x' -h feat", tmp_repo)
    _allow(tmp_home, "hub pull-request --message='ABC-1: x'", tmp_repo)
    _deny(tmp_home, "hub pull-request -m 'add x' -h feat", tmp_repo)
    _deny(tmp_home, "hub pull-request -F msg.txt", tmp_repo)


def test_az_repos_pr_create_checked(tmp_home, tmp_repo):
    _allow(tmp_home, "az repos pr create --title 'ABC-1: x' --source-branch feat", tmp_repo)
    _allow(tmp_home, "az repos pr create --title x --source-branch refs/heads/ABC-4-feat", tmp_repo)
    _deny(tmp_home, "az repos pr create --title 'add x' --source-branch feat", tmp_repo)
    _allow(tmp_home, "az repos pr list --status active", tmp_repo)


def test_gh_repo_env_resolves_registered_project(tmp_home, other_dir):
    _deny(tmp_home, "GH_REPO=acme/web gh pr create --title x", other_dir)
    _allow(tmp_home, "GH_REPO=acme/web gh pr create --title 'ABC-1: x'", other_dir)
    _allow(tmp_home, "GH_REPO=acme/else gh pr create --title x", other_dir)
    _deny(tmp_home, "bash -c 'GH_REPO=acme/web gh pr create --title x'", other_dir)


def test_script_file_with_gh_pr_create_denied(tmp_home, tmp_repo):
    (tmp_repo / "open.sh").write_text("#!/bin/sh\ngit push\ngh pr create --title 'add x'\n")
    for cmd in ("bash open.sh", "sh open.sh", "zsh -e open.sh", "./open.sh", "sudo ./open.sh",
                "bash -c './open.sh'"):
        _deny(tmp_home, cmd, tmp_repo)
    for route in ("curl -X POST " + CURL_URL + " -d '{\"title\":\"x\"}'",
                  "hub pull-request -m x", "az repos pr create --title x",
                  "gh api repos/acme/web/pulls -f title=x"):
        (tmp_repo / "open.sh").write_text(route + "\n")
        _deny(tmp_home, "bash open.sh", tmp_repo)


def test_script_file_keyed_route_allowed_and_not_executed(tmp_home, tmp_repo):
    (tmp_repo / "ok.sh").write_text("gh pr create --title 'ABC-1: x'\n")
    _allow(tmp_home, "bash ok.sh", tmp_repo)
    (tmp_repo / "bad.sh").write_text("touch ran.marker\ngh pr create --title x\n")
    _deny(tmp_home, "bash bad.sh", tmp_repo)
    assert not (tmp_repo / "ran.marker").exists()


def test_script_file_route_without_title_denied_even_on_keyed_branch(tmp_home, tmp_repo):
    _git(tmp_repo, "checkout", "-q", "-b", "ABC-9-feature")
    (tmp_repo / "open.sh").write_text("gh pr create --body x\n")
    _deny(tmp_home, "bash open.sh", tmp_repo)


def test_script_file_resolved_against_cd(tmp_home, tmp_repo, other_dir):
    (tmp_repo / "open.sh").write_text("gh pr create --title x\n")
    _deny(tmp_home, f"cd {tmp_repo} && ./open.sh", other_dir)


def test_script_file_without_pr_routes_allowed(tmp_home, tmp_repo):
    (tmp_repo / "build.sh").write_text("# gh pr create later\necho hi\nmake test\n")
    _allow(tmp_home, "bash build.sh", tmp_repo)
    _allow(tmp_home, "./build.sh && git status", tmp_repo)
    _allow(tmp_home, "bash missing.sh", tmp_repo)


def test_script_file_too_large_or_unreadable_ignored(tmp_home, tmp_repo):
    big = tmp_repo / "big.sh"
    big.write_text("gh pr create --title x\n" + "echo pad\n" * 40000)
    assert big.stat().st_size > guard.SCRIPT_CAP
    _allow(tmp_home, "bash big.sh", tmp_repo)
    (tmp_repo / "dir.sh").mkdir()
    _allow(tmp_home, "bash dir.sh", tmp_repo)
    locked = tmp_repo / "locked.sh"
    locked.write_text("gh pr create --title x\n")
    locked.chmod(0)
    try:
        if os.geteuid() != 0:
            _allow(tmp_home, "bash locked.sh", tmp_repo)
    finally:
        locked.chmod(0o644)


def test_shell_running_script_file_not_treated_as_stdin(tmp_home, tmp_repo):
    (tmp_repo / "x.sh").write_text("echo hi\n")
    _allow(tmp_home, "bash x.sh && gh pr create --title 'ABC-1: x'", tmp_repo)
    _deny(tmp_home, "echo 'gh pr create -t x' | bash -s", tmp_repo)


def test_detect_intents_returns_one_intent_per_route(tmp_repo):
    intents = guard.detect_intents(
        "gh pr create --title 'ABC-1: a' && gh api repos/acme/web/pulls -f title=b", str(tmp_repo)
    )
    assert [i.title for i in intents] == ["ABC-1: a", "b"]


def test_settings_json_registers_hook():
    settings = json.loads((Path(__file__).resolve().parent.parent / "settings.json").read_text())
    command = "${CLAUDE_HOME:-$HOME/.claude}/scripts/hooks/pm-pr-guard.py"
    found = {}
    for entry in settings["hooks"]["PreToolUse"]:
        for hook in entry["hooks"]:
            if hook["command"] == command:
                found[entry["matcher"]] = hook
    assert set(found) == {"Bash", "mcp__.*__create_pull_request"}
    for hook in found.values():
        assert hook["type"] == "command"
        assert hook["timeout"] == 10
        # Challenge F2: "block" bricked every Bash call when the hook itself broke.
        # The in-script fail-closed-after-detection logic is the guarantee instead.
        assert hook["onFailure"] == "continue"


# --- WP02 retry: review findings -------------------------------------------


@pytest.mark.parametrize("cmd", [
    "GH_REPO=acme/web; gh pr create -t x",
    "export GH_REPO=acme/web && gh pr create -t x",
    "GH_REPO=acme/web\ngh pr create -t x",
    "env GH_REPO=acme/web gh pr create -t x",
])
def test_h1_gh_repo_assignment_forms_denied(tmp_home, other_dir, cmd):
    _deny(tmp_home, cmd, other_dir)


def test_h1_gh_repo_mention_does_not_retarget(tmp_home, other_dir):
    _allow(tmp_home, "echo GH_REPO=acme/web; gh pr create -t x", other_dir)
    _allow(tmp_home, "gh pr create -t x --body GH_REPO=acme/web", other_dir)


def test_h1_gh_repo_prefix_only_applies_to_its_segment(tmp_home, other_dir):
    _allow(tmp_home, "GH_REPO=acme/web gh pr list; gh pr create -t x", other_dir)


@pytest.mark.parametrize("flags", ["-o pipefail", "-e -o pipefail", "--rcfile rc", "-O extglob"])
def test_h2_shell_option_values_skipped_when_finding_script(tmp_home, tmp_repo, flags):
    (tmp_repo / "o.sh").write_text("gh pr create --title x\n")
    (tmp_repo / "rc").write_text("true\n")
    _deny(tmp_home, f"bash {flags} o.sh", tmp_repo)


@pytest.mark.parametrize("cmd", [
    "bash sub/s.sh", "$PWD/sub/s.sh", "source sub/s.sh", ". sub/s.sh", "sub/s.sh", "./sub/s.sh",
])
def test_m2_script_run_forms_scanned(tmp_home, tmp_repo, cmd):
    (tmp_repo / "sub").mkdir()
    (tmp_repo / "sub" / "s.sh").write_text("gh pr create --title x\n")
    _deny(tmp_home, cmd, tmp_repo)


def test_m2_absolute_path_script_scanned(tmp_home, tmp_repo):
    (tmp_repo / "abs.sh").write_text("gh pr create --title x\n")
    _deny(tmp_home, f"bash {tmp_repo}/abs.sh", tmp_repo)
    _deny(tmp_home, f"{tmp_repo}/abs.sh", tmp_repo)


@pytest.mark.parametrize("cmd", [
    "http POST api.github.com/repos/acme/web/pulls title=x head=feat",
    "http api.github.com/repos/acme/web/pulls title=x",
    "https POST https://api.github.com/repos/acme/web/pulls title=x",
    "wget --post-data='{\"title\":\"x\"}' https://api.github.com/repos/acme/web/pulls",
    "wget --method=POST https://api.github.com/repos/acme/web/pulls",
])
def test_m3_httpie_and_wget_pulls_writes_denied(tmp_home, tmp_repo, cmd):
    _deny(tmp_home, cmd, tmp_repo)


def test_m3_httpie_wget_reads_allowed(tmp_home, tmp_repo):
    _allow(tmp_home, "http GET api.github.com/repos/acme/web/pulls", tmp_repo)
    _allow(tmp_home, "wget -qO- https://api.github.com/repos/acme/web/pulls", tmp_repo)


@pytest.mark.parametrize("cmd", [
    "bash --version", "bash -l", "sh", "curl -s example.com/x | sh", "echo hi | bash",
])
def test_m4_stdin_shell_without_pr_token_allowed_without_git(tmp_home, tmp_repo, monkeypatch, cmd):
    calls = []
    monkeypatch.setattr(guard, "run_git", lambda *a, **k: calls.append(a))
    monkeypatch.setenv("HOME", str(tmp_home))
    monkeypatch.setattr(guard.Path, "home", classmethod(lambda cls: tmp_home))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bash(cmd, tmp_repo))))
    assert guard.main() == 0
    assert calls == []
    _allow(tmp_home, cmd, tmp_repo)


def test_m4_stdin_shell_with_pr_token_still_denied(tmp_home, tmp_repo):
    _deny(tmp_home, "bash <<EOF\ngh pr create -t x\nEOF", tmp_repo)
    _deny(tmp_home, "bash <<< 'gh pr create -t x'", tmp_repo)


def test_m5_curl_fragment_tail_denied(tmp_home, tmp_repo):
    _deny(tmp_home, "curl -X POST -d '{\"title\":\"x\"}' \"https://api.github.com/repos/acme/web/pulls#a\"", tmp_repo)


def test_m1_many_chained_intents_fast_and_fail_open_unregistered(tmp_home, other_dir):
    import time
    cmd = " && ".join(["gh pr create -t x"] * 3000)
    start = time.monotonic()
    _allow(tmp_home, cmd, other_dir)
    assert time.monotonic() - start < 8


def test_m1_many_distinct_cds_in_registered_repo_denied_fast(tmp_home, tmp_repo):
    import time
    cmd = " && ".join(f"cd d{i} && gh pr create -t x" for i in range(300))
    start = time.monotonic()
    _deny(tmp_home, cmd, tmp_repo)
    assert time.monotonic() - start < 8


def test_m1_many_distinct_cds_unregistered_allowed_fast(tmp_home, other_dir):
    import time
    cmd = " && ".join(f"cd d{i} && gh pr create -t x" for i in range(300))
    start = time.monotonic()
    _allow(tmp_home, cmd, other_dir)
    assert time.monotonic() - start < 8


def test_m1_git_results_cached_per_cwd(tmp_home, tmp_repo, monkeypatch):
    calls = []
    real = guard.subprocess.run

    def counting(*a, **k):
        calls.append(a)
        return real(*a, **k)

    monkeypatch.setattr(guard.subprocess, "run", counting)
    registry = guard.load_registry(tmp_home)
    intents = guard.detect_intents(" && ".join(["gh pr create -t 'ABC-1: x'"] * 40), str(tmp_repo))
    assert guard.evaluate_intents(intents, str(tmp_repo), registry) is None
    assert len(calls) <= 2


def test_low_invalid_ticket_regex_reason_names_regex(tmp_home, tmp_repo):
    reg = tmp_home / ".claude" / "pm" / "registry.json"
    reg.write_text(json.dumps({KEY: {"project": "acme", "ticket_regex": "ABC-(\\d+"}}))
    reason = _deny(tmp_home, "gh pr create -t 'ABC-1: x'", tmp_repo)
    assert "ticket_regex" in reason and "invalid" in reason


@pytest.mark.parametrize("cmd", [
    "bash<<EOF\ngh pr create --title nope\nEOF",
    "echo 'gh pr create --title x' | bash -o pipefail",
])
def test_review2_stdin_shell_variants_denied(tmp_home, tmp_repo, cmd):
    assert_denied(run_hook(tmp_home, bash(cmd, tmp_repo)))


def test_review2_httpie_query_param_read_allowed(tmp_home, tmp_repo):
    cmd = "http api.github.com/repos/acme/web/pulls state==open"
    assert_allowed(run_hook(tmp_home, bash(cmd, tmp_repo)))
