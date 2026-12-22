#!/usr/bin/env python3
"""PreToolUse hook: refuse PR creation without a ticket key in PM-managed repos.

What it does:
  When a Bash command or an MCP create_pull_request call would open a pull
  request, the hook checks the PR title (then the head branch) against the
  project's `ticket_regex`. No match -> deny with guidance. The check only
  applies to repositories registered with the PM; everything else is allowed.

Registry (`$CLAUDE_HOME/pm/registry.json`, default `~/.claude/pm/`), keyed by normalised origin remote:
  {
    "git@github.com:acme/web": {
      "project": "acme",
      "ticket_regex": "\\bABC-\\d+\\b",
      "settings": "~/.claude/pm/acme/settings.yaml"
    }
  }
  Remotes are normalised to `git@host:owner/repo` (lowercase, no `.git`), so
  https, ssh:// and scp-style URLs all map to the same key. A MISSING
  registry (ENOENT) means "nothing is managed": every call is allowed. A registry
  that exists but cannot be read or parsed denies PR-route calls (not other
  commands) until fixed; an entry with an invalid ticket_regex denies PR calls
  targeting that repo. Each such read is logged (see hook.log).

Routes covered: gh pr create/new, gh-pr-create, MCP create_pull_request,
  gh api (REST POST to repos/<o>/<r>/pulls, and graphql createPullRequest),
  curl POST to api.github.com/.../pulls, hub pull-request, az repos pr create,
  httpie/wget writes to .../pulls, and script files run as `bash|sh|zsh
  [opts] <file>`, `source|. <file>` or a path-like FIRST token of a segment
  (read, never executed; one level deep, files over 256 KB or unreadable are
  ignored). A bare `/` elsewhere (`cat /etc/hosts`) is not a candidate.
  GH_REPO=<owner/repo> selects the target repo only as an env prefix of the
  gh segment or a standalone/`export` assignment earlier in the command.
  Known gaps: PR creation hidden in python/node/make scripts is not scanned;
  nor are scripts run behind a wrapper (`timeout 5 ./x.sh`, `nice -n 5 ./x`,
  `xargs ./x`) or fed on stdin from a file (`bash<x.sh`, `cat x.sh | bash`).
  The guard targets careless agents; check-in's unlinked-PR report is the backstop.

Behaviour notes:
  - Bash commands without a PR-route token exit 0 without running git.
  - Denials use hookSpecificOutput.permissionDecision = "deny" on stdout.
  - Allowed calls exit 0 with no output.
  - A shell reading stdin is denied only when the command text feeding it
    mentions a PR route. Many distinct targets or a >6s run: deny only if
    the cwd repo is registered. Git results are cached per cwd.
  - `gh pr create --help|-h` only prints help and is allowed.
  - Unsure (--fill, $VAR/$(...) titles, eval, unparseable) -> deny with guidance.
  - What actually guarantees fail-closed behaviour is THIS script: once a call
    is detected as a PR route (or the registry is unreadable), any exception
    denies when the cwd repo is registered (fallback_reason). `onFailure` is
    deliberately "continue": "block" would refuse every Bash command in every
    repo whenever python3 or this file is broken, and it is not verified against
    the installed Claude Code. A harness-level crash/timeout therefore fails
    OPEN; the hook.log (below) is the only trace, and resync's unlinked-PR check
    is the net.
  - Logging: <pm dir>/hook.log (UTC `...Z` stamps, mode 0600) gets `route bash-pr|mcp-pr pid=<n>`
    only when a real PR-create intent is recognised (never command text), before any git
    work, then `outcome allow|deny pid=<n>[: reason]` (a route with no outcome = killed run), plus
    one line per swallowed
    exception and per invalid-registry read. Capped (~256 KB, rotated once to
    hook.log.1); logging never raises. Git calls share a 7 s budget.
  - Helper modules live in pm_pr_guard_lib/ next to this script (shell.py:
    tokenising + extractors, intents.py: script scanning); found via
    sys.path from this file's real path, so symlinked installs work.
  - `--selftest` prints {ok, python, registry, registry_state} and exits 0 without reading stdin.
  - Entry file stays 3.6-parseable; on Python < 3.9 or a failed lib import it logs and exits 0.
  - Python 3 standard library only; Python 3.9 compatible.

Hook wiring (settings.json):
  "PreToolUse": [
    {"matcher": "Bash", "hooks": [{
      "type": "command",
      "command": "${CLAUDE_HOME:-$HOME/.claude}/scripts/hooks/pm-pr-guard.py",
      "timeout": 10, "onFailure": "continue"}]},
    {"matcher": "mcp__.*__create_pull_request", "hooks": [{
      "type": "command",
      "command": "${CLAUDE_HOME:-$HOME/.claude}/scripts/hooks/pm-pr-guard.py",
      "timeout": 10, "onFailure": "continue"}]}
  ]
"""

import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

LOG_CAP = 256 * 1024


def pm_dir(home) -> Path:
    """Base dir of registry + log: $CLAUDE_HOME/pm, else <home>/.claude/pm (same rule as pm-ledger)."""
    base = os.environ.get("CLAUDE_HOME")
    return Path(base) / "pm" if base else Path(home) / ".claude" / "pm"


def log_event(home, message: str) -> None:
    """Append one UTC-stamped line to <pm dir>/hook.log (capped, rotated once). Never raises."""
    try:
        path = pm_dir(home) / "hook.log"
        try:
            if path.stat().st_size > LOG_CAP // 2:
                os.replace(path, str(path) + ".1")
        except FileNotFoundError:
            pass
        line = time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + " ".join(str(message).split())[:300] + "\n"
        fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            if stat.S_IMODE(os.fstat(fd).st_mode) != 0o600:
                os.fchmod(fd, 0o600)
            os.write(fd, line.encode("utf-8", "replace"))
        finally:
            os.close(fd)
    except Exception:  # noqa: BLE001 - logging must never break the hook
        pass


# Version guard. Everything above and below this block must stay parseable by
# Python 3.6 syntax (annotations quoted, no walrus/positional-only), so an old
# interpreter reaches this line and lets the call through instead of dying.
if sys.version_info < (3, 9):
    if "--selftest" in sys.argv:
        print(json.dumps({"ok": False, "python": "%d.%d" % sys.version_info[:2]}))
    else:
        log_event(Path.home(), "python %d.%d is older than 3.9: guard disabled" % sys.version_info[:2])
    sys.exit(0)

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

# Guarded import (the one allowed non-top-level exception to the no-lazy-imports
# rule): a broken or half-installed lib must fail OPEN with a log line, not
# crash every Bash call with a traceback.
try:
    from pm_pr_guard_lib.intents import SCRIPT_CAP, SCRIPT_RUN, detect_intents  # noqa: E402,F401
    from pm_pr_guard_lib.shell import PRIntent, has_pr_token  # noqa: E402,F401
except Exception as _exc:  # noqa: BLE001 - any lib fault must fail open
    if "--selftest" in sys.argv:
        print(json.dumps({"ok": False, "python": "%d.%d.%d" % sys.version_info[:3]}))
    else:
        log_event(Path.home(), "import failure, guard disabled: %s: %s" % (type(_exc).__name__, _exc))
    sys.exit(0)

MCP_TOOL = re.compile(r"mcp__.*__create_pull_request")
MAX_TARGETS = 50
DEADLINE_SECS = 3.0  # + up to 3 git calls x 2 s stays under the 10 s hook timeout
HARD_SECS = 7.0  # all git calls in one evaluation share this budget (hook timeout is 10 s)
INVALID_REGEX = "The project's ticket_regex is invalid ({regex!r}); fix it in the PM registry."
REGISTRY_FAULT = ("PR guard registry {path} is unreadable: repair or delete it by hand, "
                  "then run /mine.pm init.")
_HARD_END: "float | None" = None


class RegistryError(Exception):
    """registry.json exists but is unreadable or not a JSON object."""


def start_budget(secs: float = HARD_SECS) -> None:
    global _HARD_END
    _HARD_END = time.monotonic() + secs


def normalize_remote(url: str) -> str:
    """Normalise a git remote URL to `git@host:owner/repo` (lowercase, no .git)."""
    value = url.strip().lower().rstrip("/")
    if value.endswith(".git"):
        value = value[: -len(".git")]
    match = re.match(r"^(?:https?|ssh|git)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)$", value)
    if match:
        return f"git@{match.group(1)}:{match.group(2)}"
    return value.rstrip("/")


def _read_registry(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text())
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (OSError, ValueError) as exc:
        raise RegistryError(type(exc).__name__)
    if not isinstance(raw, dict):
        raise RegistryError("top level is not a JSON object")
    return raw


def load_registry(home) -> dict:
    """Read <home>/.claude/pm/registry.json.

    Missing file -> {} (nothing is managed). Present but unparsable ->
    RegistryError (logged); the caller denies PR routes. Entries that are not
    objects, or carry an invalid ticket_regex, are logged.
    """
    path = pm_dir(home) / "registry.json"
    try:
        raw = _read_registry(path)
    except RegistryError as exc:
        log_event(home, f"invalid registry {path}: {exc}")
        raise
    for key, value in raw.items():
        if not isinstance(value, dict):
            log_event(home, f"invalid registry entry {key!r}: not an object")
        elif not _regex_ok(value.get("ticket_regex")):
            log_event(home, f"invalid registry entry {key!r}: bad ticket_regex")
    return {normalize_remote(k): v for k, v in raw.items() if isinstance(v, dict)}


def _regex_ok(regex) -> bool:
    if not regex:
        return True
    try:
        re.compile(regex)
    except (re.error, TypeError):
        return False
    return True


_GIT_CACHE: dict = {}


def run_git(cwd, *args) -> "str | None":
    """Run git -C <cwd> <args> (2s timeout, cached per evaluation); None on failure."""
    key = (str(cwd), args)
    if key not in _GIT_CACHE:
        _GIT_CACHE[key] = _run_git(cwd, *args)
    return _GIT_CACHE[key]


def _run_git(cwd, *args) -> "str | None":
    timeout = 2.0
    if _HARD_END is not None:
        timeout = min(2.0, _HARD_END - time.monotonic())
        if timeout <= 0:
            return None
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def resolve_project(cwd, registry: dict) -> "dict | None":
    """Registry entry for the repo at cwd (via origin remote), or None."""
    remote = run_git(cwd, "remote", "get-url", "origin")
    if not remote:
        return None
    return registry.get(normalize_remote(remote))


def lookup_slug(slug: str, registry: dict) -> "dict | None":
    """Registry entry whose remote ends in owner/repo for the given slug."""
    parts = slug.lower().strip("/").removesuffix(".git").split("/")
    if len(parts) < 2:
        return None
    tail = "/".join(parts[-2:])
    for key, entry in registry.items():
        if key.endswith(":" + tail):
            return entry
    return None


def current_branch(cwd) -> "str | None":
    return run_git(cwd, "rev-parse", "--abbrev-ref", "HEAD")


def deny_reason(entry: dict, problem: str, with_regex: bool = True) -> str:
    regex = entry.get("ticket_regex", "")
    if not with_regex:
        return f"This repo is managed by /mine.pm (project: {entry.get('project', '?')}). {problem}"
    return (
        f"This repo is managed by /mine.pm (project: {entry.get('project', '?')}). "
        f"{problem} PR titles (or the head branch) must contain a ticket key matching "
        f"{regex}, e.g. '<KEY>: short summary'. Find your ticket on the board or run /mine.pm."
    )


def decide(intent: PRIntent, entry: dict, cwd) -> "tuple[bool, str]":
    """Allow when title or head matches the project's ticket regex."""
    regex = entry.get("ticket_regex")
    if not regex:
        return True, ""
    if intent.note:
        return False, deny_reason(entry, intent.note)
    if intent.fill:
        return False, deny_reason(entry, "--fill/--fill-first would build the title from commits.")
    if intent.unresolved:
        return False, deny_reason(entry, "The PR title could not be resolved statically.")
    try:
        pattern = re.compile(regex)
    except re.error:
        return False, deny_reason(entry, INVALID_REGEX.format(regex=regex), with_regex=False)
    if intent.title and pattern.search(intent.title):
        return True, ""
    head = intent.head or current_branch(cwd)
    if head and pattern.search(head):
        return True, ""
    return False, deny_reason(entry, "No ticket key found in the PR title or branch.")


def target_project(intent: PRIntent, cwd, registry: dict) -> "dict | None":
    """Project for the PR's target repo: --repo/owner+repo slug wins over cwd."""
    if intent.repo:
        return lookup_slug(intent.repo, registry)
    return resolve_project(cwd, registry)


def evaluate_intents(intents: "list[PRIntent]", cwd, registry: dict) -> "str | None":
    """First deny reason among intents that target a registered project.

    Too many distinct targets, or running past the deadline, is treated as
    unresolved: denied only when the cwd repo is registered.
    """
    _GIT_CACHE.clear()
    start_budget()
    targets = {(i.repo, i.cwd or cwd) for i in intents}
    over = len(targets) > MAX_TARGETS
    deadline = time.monotonic() + DEADLINE_SECS
    for intent in ([] if over else intents):
        if time.monotonic() > deadline:
            over = True
            break
        where = intent.cwd or cwd
        entry = target_project(intent, where, registry)
        if entry is None:
            continue
        allowed, reason = decide(intent, entry, where)
        if not allowed:
            return reason
    entry = resolve_project(cwd, registry) if over else None
    return deny_reason(entry, "Too many PR routes to check.") if entry else None


def evaluate_bash(command: str, cwd: str, registry: dict) -> "str | None":
    return evaluate_intents(detect_intents(command, cwd), cwd, registry)


def evaluate_mcp(tool_input: dict, cwd: str, registry: dict) -> "str | None":
    owner, repo = tool_input.get("owner"), tool_input.get("repo")
    slug = f"{owner}/{repo}" if owner and repo else None
    intent = PRIntent(title=tool_input.get("title"), head=tool_input.get("head"), repo=slug)
    return evaluate_intents([intent], cwd, registry)


def evaluate(data: dict, home) -> "str | None":
    """Deny reason, or None to allow."""
    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()
    try:
        registry = load_registry(home)
    except RegistryError as exc:
        return registry_fault(tool, tool_input, cwd, home, exc)
    if not registry:
        return None
    if tool == "Bash":
        return evaluate_bash(tool_input.get("command", ""), cwd, registry)
    return evaluate_mcp(tool_input, cwd, registry)


def registry_fault(tool: str, tool_input: dict, cwd, home, exc) -> "str | None":
    """Unreadable registry: deny PR-route calls (no git needed), allow other commands."""
    if tool == "Bash" and not detect_intents(tool_input.get("command", ""), cwd):
        return None
    return REGISTRY_FAULT.format(path=pm_dir(home) / "registry.json")


def is_candidate(data: dict) -> bool:
    """Cheap detection: MCP PR tool, or Bash command with a PR-route token or a
    script-run form (see SCRIPT_RUN). Ordinary commands exit before any I/O."""
    tool = data.get("tool_name") or ""
    if MCP_TOOL.fullmatch(tool):
        return True
    if tool == "Bash":
        command = (data.get("tool_input") or {}).get("command", "")
        return has_pr_token(command) or bool(SCRIPT_RUN.search(command))
    return False


def fallback_reason(data: dict, home) -> "str | None":
    """After an unexpected error: deny only when cwd is a registered repo."""
    try:
        start_budget(3.0)
        cwd = data.get("cwd") or os.getcwd()
        entry = resolve_project(cwd, load_registry(home))
    except RegistryError as exc:
        return REGISTRY_FAULT.format(path=pm_dir(home) / "registry.json")
    except Exception as exc:  # noqa: BLE001 - fail-open outside registered repos
        log_event(home, f"swallowed exception in fallback: {type(exc).__name__}: {exc}")
        return None
    return deny_reason(entry, "Unparseable PR command.") if entry else None


def emit_deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}))


def route_kind(data: dict) -> "str | None":
    """`mcp-pr` / `bash-pr` when a real PR-create intent is recognised, else None."""
    if (data.get("tool_name") or "") != "Bash":
        return "mcp-pr"
    command = (data.get("tool_input") or {}).get("command", "")
    return "bash-pr" if detect_intents(command, data.get("cwd") or os.getcwd()) else None


def selftest(home) -> int:
    """Print liveness JSON (never reads stdin): interpreter, registry path and state."""
    path = pm_dir(home) / "registry.json"
    try:
        load_registry(home)
        state = "ok" if path.exists() else "missing"
    except RegistryError:
        state = "invalid"
    print(json.dumps({"ok": True, "python": "%d.%d.%d" % sys.version_info[:3],
                      "registry": str(path), "registry_state": state}))
    return 0


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        return selftest(Path.home())
    try:
        data = json.loads(sys.stdin.read())
        if not isinstance(data, dict) or not is_candidate(data):
            return 0
    except Exception as exc:  # noqa: BLE001 - before detection: allow
        log_event(Path.home(), f"swallowed exception before detection: {type(exc).__name__}: {exc}")
        return 0
    home = Path.home()
    try:
        kind = route_kind(data)
    except Exception:  # noqa: BLE001 - unsure: treat as a route so evaluation still runs
        kind = "bash-pr"
    if kind is None:
        return 0
    pid = os.getpid()
    log_event(home, "route %s pid=%d" % (kind, pid))
    try:
        reason = evaluate(data, home)
    except Exception as exc:  # noqa: BLE001 - after detection: deny when registered
        log_event(home, f"swallowed exception after detection: {type(exc).__name__}: {exc}")
        reason = fallback_reason(data, home)
    if reason:
        log_event(home, f"outcome deny pid={pid}: {reason}")
        emit_deny(reason)
    else:
        log_event(home, f"outcome allow pid={pid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
