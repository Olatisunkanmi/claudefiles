"""Intent detection for Bash commands, script files included (stdlib only)."""

import os
import re
from dataclasses import replace
from pathlib import Path

from pm_pr_guard_lib.shell import (
    SHELLS, SHELL_C_FLAG, PRIntent, expand_segments, extract_route,
    has_pr_token, looks_like_pr_write, mentions_pr_create, split_command,
)

SHELL_ARG_OPTS = {"-o", "+o", "-O", "+O", "--rcfile", "--init-file"}
SOURCE_CMDS = {"source", "."}
SCRIPT_CAP = 256 * 1024
SCRIPT_SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
# Cheap prefilter for "may run a script file". A bare `/` anywhere is NOT enough
# (`cat /etc/hosts`): only a path-like FIRST token of a segment (after env/sudo
# style prefixes), a shell/source invocation, or a `.sh` file name counts.
_SEG = r"(?:^|[;&|(){\n])\s*[\"']?"
_PREFIX = (r"(?:(?:[A-Za-z_]\w*=\S*|sudo|env|command|exec|time|nohup|nice|xargs)\s+"
           r"(?:-\S+\s+(?:[A-Za-z_]\w*\s+)?)*)*")
_PATH = r"(?:\./|\.\./|/|~/|\$\{?PWD\}?/|[\w.\-]+/)\S"
_SHELL_RUN = r"(?:(?:ba|z|da|k|fi)?sh|source|\.)(?:\s|$|<)"
SCRIPT_RUN = re.compile(r"\.sh\b|" + _SEG + _PREFIX + "(?:" + _PATH + "|" + _SHELL_RUN + ")")
NOT_RECOGNISED = "PR command not recognised; use gh pr create --title '<KEY>: …'."
STDIN_SHELL = "A shell reading commands from stdin may open a PR."


def shell_reads_stdin(seg: list[str]) -> bool:
    """`sh`, `bash <<< ...`, `... | bash`: a shell run without -c."""
    if os.path.basename(seg[0]) not in SHELLS:
        return False
    args = seg[1:]
    if any(SHELL_C_FLAG.match(t) for t in args):
        return False
    if any(t.startswith("<") for t in args):
        return True
    # A positional argument is a script file (scanned separately), unless -s.
    return "-s" in args or script_target(seg) is None
def script_target(seg: list[str]) -> "str | None":
    """File run by `bash|sh|zsh [opts] <file>`, `source|. <file>` or a path-like command."""
    head = seg[0]
    if os.path.basename(head) in SCRIPT_SHELLS:
        i = 1
        while i < len(seg):
            if seg[i] in SHELL_ARG_OPTS:
                i += 2
            elif seg[i].startswith(("-", "+")):
                i += 1
            else:
                return seg[i]
        return None
    if head in SOURCE_CMDS:
        return seg[1] if len(seg) > 1 else None
    return head if "/" in head or head.endswith(".sh") else None


def scan_script(path: str, cwd: str) -> "list[PRIntent]":
    """Intents for PR routes inside a script file. Reads it, never runs it.

    One level only; unreadable, non-regular or >256 KB files are ignored.
    A route without a title is unresolved (the script may switch branches).
    """
    path = re.sub(r"^\$(?:PWD|\{PWD\})", cwd, path)
    full = os.path.join(cwd, os.path.expanduser(path))
    try:
        if not os.path.isfile(full) or os.path.getsize(full) > SCRIPT_CAP:
            return []
        text = Path(full).read_text(errors="replace")
    except OSError:
        return []
    text = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    if not has_pr_token(text):
        return []
    return [i if i.title else replace(i, unresolved=True)
            for i in command_intents(text, cwd, scan=False)]


def segment_intents(seg: list[str], cwd: str, scan: bool, fed: bool) -> "list[PRIntent]":
    """Intents for one segment; fed = the command text mentions a PR route (raw)."""
    intent = extract_route(seg)
    if intent is None and seg[0] == "eval" and has_pr_token(" ".join(seg)):
        intent = PRIntent(unresolved=True)
    if intent is not None:
        found = [intent]
    elif looks_like_pr_write(seg) or mentions_pr_create(seg):
        found = [PRIntent(unresolved=True, note=NOT_RECOGNISED)]
    elif fed and shell_reads_stdin(seg):
        found = [PRIntent(unresolved=True, note=STDIN_SHELL)]
    else:
        target = script_target(seg) if scan else None
        found = scan_script(target, cwd) if target else []
    return [replace(i, cwd=i.cwd or cwd) for i in found if not i.help]


def command_intents(command: str, cwd: str, scan: bool) -> "list[PRIntent]":
    try:
        segments = split_command(command)
    except ValueError:
        return [PRIntent(unresolved=True, note="Unparseable PR command.", cwd=cwd)]
    fed = has_pr_token(command, raw=True)
    out: list[PRIntent] = []
    current = cwd
    for seg, env in expand_segments(segments, 0, None):
        if seg[0] == "cd" and len(seg) > 1:
            current = os.path.join(current, os.path.expanduser(seg[1]))
            continue
        out.extend(replace(i, repo=i.repo or env) for i in segment_intents(seg, current, scan, fed))
    return out


def detect_intents(command: str, cwd: str) -> "list[PRIntent]":
    """Every PR-creating intent in a Bash command, scripts included (one level)."""
    return command_intents(command, cwd, scan=True)
