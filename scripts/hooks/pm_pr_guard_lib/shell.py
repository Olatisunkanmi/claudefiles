"""Shell tokenising and PR-route extractors for pm-pr-guard.py (stdlib only)."""

import json
import os
import re
import shlex
from dataclasses import dataclass, replace

PR_TOKENS = ("pr create", "pr new", "gh-pr-create", "pull-request", "/pulls", "createpullrequest")
# Punctuation runs made only of these characters end a segment (newline included,
# so multi-line commands are checked line by line).
SEPARATOR_CHARS = set(";&|\n")
SIMPLE_WRAPPERS = {"command", "builtin", "exec", "time", "nohup"}
SUDO_ARG_FLAGS = {"-u", "-g", "-h", "-p", "-C", "-U", "-D", "-R", "-T"}
ENV_ARG_FLAGS = {"-u", "-C", "-S"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
FILL_FLAGS = {"--fill", "--fill-first", "--fill-verbose"}
ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
DYNAMIC = re.compile(r"\$\(|`|\$\{?[A-Za-z_]")
SHELL_C_FLAG = re.compile(r"^-[a-zA-Z]*c$")
# Quotes and backslashes are dropped before the prefilter so that
# `gh pr "create"` or `gh pr \\\n create` still count as PR routes.
PREFILTER_NOISE = re.compile(r"[\"'\\\\]")
CREATE_VERBS = {"create", "new"}
# `<<EOF`, `<<-EOF`, `<<'EOF'`, `<<"EOF"` (not the `<<<` here-string).
HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
MCP_TOOL = re.compile(r"mcp__.*__create_pull_request")
WRITE_HINT = re.compile(
    r"(?:^|\s)(?:-[a-z]*x\s*post|--(?:method|request)[ =]post|-f|--field|--raw-field|-d|--data\S*|--json)(?:\s|=|$)"
)
# httpie / wget have no extractor: a method word, --post-*, or a data item is a write.
LOOSE_WRITE = re.compile(
    r"(?:^|\s)(?:post|put|patch|--post-(?:data|file)\S*|--method[ =](?:post|put|patch)|[\w.\-]+:?=(?!=)\S*)(?:\s|$)"
)
LOOSE_CLIENTS = {"http", "https", "wget"}
API_CLIENTS = {"gh", "curl", "wget", "http", "https", "hub"}
GH_REPO_ASSIGN = re.compile(r"^GH_REPO=([\w.\-]+(?:/[\w.\-]+){1,2})$")
PREFIX_WRAPPERS = SIMPLE_WRAPPERS | {"export"}
GET_HINT = re.compile(r"(?:^|\s)(?:(?:-x|--method|--request)[ =]*(?:get|head)|-g|--get)(?:\s|$)")
PULLS_PATH = re.compile(r"/pulls/?(?:[?#]\S*)?(?:\s|$)")
GH_PULLS = re.compile(r"^(?:https?://[^/]+/)?/?(?:api/v3/)?repos/([^/\s]+)/([^/\s]+)/pulls/?(?:[?#].*)?$", re.I)
CURL_PULLS = re.compile(
    r"(?:api\.github\.com|/api/v3)/repos/([^/\s]+)/([^/\s]+)/pulls/?(?:[?#].*)?$", re.I)
NOT_RECOGNISED = "PR command not recognised; use gh pr create --title '<KEY>: …'."
STDIN_SHELL = "A shell reading commands from stdin may open a PR."
GH_API_SPEC = {
    "-X": "method", "--method": "method", "-f": "field", "--raw-field": "field",
    "-F": "field", "--field": "field", "--input": "input",
    **{f: "skip" for f in ("-H", "--header", "-q", "--jq", "--hostname", "-t",
                           "--template", "--cache", "-p", "--preview")},
}
CURL_SPEC = {
    "-X": "method", "--request": "method", "--url": "url",
    **{f: "data" for f in ("-d", "--data", "--data-raw", "--data-binary",
                           "--data-ascii", "--data-urlencode", "--json")},
    **{f: "skip" for f in ("-H", "--header", "-u", "--user", "-o", "--output")},
}
CURL_BOOLS = {"-G": "get", "--get": "get"}
HUB_SPEC = {
    "-m": "title", "--message": "title", "-h": "head", "--head": "head",
    "-F": "file", "--file": "file", "-i": "issue", "--issue": "issue",
    **{f: "skip" for f in ("-b", "--base", "-a", "--assign", "-l", "--labels",
                           "-M", "--milestone", "-r", "--reviewer")},
}
AZ_SPEC = {
    "--title": "title", "--source-branch": "head", "-s": "head",
    **{f: "skip" for f in ("--repository", "-r", "--description", "-d",
                           "--target-branch", "-t", "--project", "--organization")},
}

@dataclass(frozen=True)
class PRIntent:
    title: "str | None" = None
    head: "str | None" = None
    repo: "str | None" = None
    fill: bool = False
    unresolved: bool = False
    cwd: "str | None" = None
    note: "str | None" = None
    help: bool = False

def strip_heredocs(command: str) -> str:
    """Join backslash-newline (as the shell does) and drop heredoc bodies.

    Heredoc text is data, not commands: a PR body with an apostrophe, or a
    doc that mentions `gh pr create`, must not be parsed as shell.
    """
    lines = command.replace("\\\n", "").split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for match in HEREDOC.finditer(line):
            strip_tabs, delim = bool(match.group(1)), match.group(3)
            while i < len(lines):
                body = lines[i].lstrip("\t") if strip_tabs else lines[i]
                i += 1
                if body == delim:
                    break
    return "\n".join(out)


def has_pr_token(command: str, raw: bool = False) -> bool:
    """Cheap substring prefilter: does the command mention a PR-creating route?

    raw=True keeps heredoc bodies (text that may feed a stdin-reading shell).
    """
    lowered = PREFILTER_NOISE.sub("", (command if raw else strip_heredocs(command)).lower())
    lowered = re.sub(r"\s+", " ", lowered)
    return any(token in lowered for token in PR_TOKENS)


def split_command(command: str) -> list[list[str]]:
    """Split on ; && || | & and newlines, tokenise each segment.

    Raises ValueError if quoting is unbalanced. Backslash-newline is a line
    continuation and is joined first.
    """
    lex = shlex.shlex(strip_heredocs(command), posix=True,
                      punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""
    segments: list[list[str]] = [[]]
    for token in lex:
        if set(token) <= SEPARATOR_CHARS:
            segments.append([])
        elif token not in ("(", ")"):
            segments[-1].append(token)
    return [seg for seg in segments if seg]


def strip_flags(rest: list[str], arg_flags: set[str]) -> list[str]:
    """Drop leading -flags (and the value of those in arg_flags)."""
    i = 0
    while i < len(rest) and rest[i].startswith("-") and rest[i] != "-":
        i += 2 if rest[i] in arg_flags else 1
    return rest[i:]


def strip_prefix(tokens: list[str]) -> "tuple[list[str], str | None]":
    """Drop env/sudo/export/command... prefixes; also return a GH_REPO=<slug> found there."""
    rest, repo = list(tokens), None
    while rest:
        head = rest[0]
        if ENV_ASSIGN.match(head):
            found = GH_REPO_ASSIGN.match(head)
            repo = found.group(1) if found else repo
            rest = rest[1:]
        elif head in PREFIX_WRAPPERS:
            rest = rest[1:]
        elif head == "env":
            rest = strip_flags(rest[1:], ENV_ARG_FLAGS)
        elif head == "sudo":
            rest = strip_flags(rest[1:], SUDO_ARG_FLAGS)
        else:
            break
    return rest, repo


Seg = "tuple[list[str], str | None]"


def unwrap_segment(tokens: list[str], depth: int = 0, env: "str | None" = None) -> "list[Seg]":
    """(segment, GH_REPO) pairs after prefix stripping; recurses into `bash -c "..."`."""
    rest, repo = strip_prefix(tokens)
    env = repo or env
    if not rest:
        return []
    if os.path.basename(rest[0]) in SHELLS and depth < 3:
        for i, token in enumerate(rest[1:], 1):
            if SHELL_C_FLAG.match(token) and i + 1 < len(rest):
                return unwrap_inner(rest[i + 1], depth, env)
    return [(rest, env)]


def expand_segments(segments: list[list[str]], depth: int, env: "str | None") -> "list[Seg]":
    """unwrap_segment over a command; a standalone `[export] GH_REPO=x` sticks for later ones."""
    out: "list[Seg]" = []
    for seg in segments:
        rest, repo = strip_prefix(seg)
        if repo and not rest:
            env = repo
        out.extend(unwrap_segment(seg, depth, env))
    return out


def unwrap_inner(inner: str, depth: int, env: "str | None" = None) -> "list[Seg]":
    """Unwrap the string argument of `<shell> -c`; unparseable -> eval marker."""
    try:
        segments = split_command(inner)
    except ValueError:
        return [(["eval", inner], env)]
    return expand_segments(segments, depth + 1, env)


def parse_pr_args(args: list[str]) -> PRIntent:
    """Read --title/-t, --head/-H, --repo/-R and --fill* from `gh pr create` args."""
    values: dict[str, str] = {}
    help_seen = False
    flag_map = {"--title": "title", "-t": "title", "--head": "head",
                "-H": "head", "--repo": "repo", "-R": "repo"}
    i = 0
    while i < len(args):
        arg = args[i]
        name, eq, inline = arg.partition("=")
        if arg in flag_map and i + 1 < len(args):
            values[flag_map[arg]] = args[i + 1]
            i += 1
        elif eq and name in ("--title", "--head", "--repo"):
            values[name[2:]] = inline
        elif arg in ("--help", "-h"):
            help_seen = True
        i += 1
    intent = build_intent(values.get("title"), values.get("head"), values.get("repo"), at_file=False)
    return replace(intent, fill=any(a in FILL_FLAGS for a in args), help=help_seen)


def extract_intent(seg: list[str]) -> "PRIntent | None":
    """PRIntent for `gh pr create` / `gh-pr-create` segments, else None."""
    if not seg:
        return None
    # Scan for the program anywhere in the segment, so prefixes such as
    # `nice`, `timeout 5`, `xargs`, `{`, `then` or `/usr/bin/env` do not hide it.
    for start, token in enumerate(seg):
        name = os.path.basename(token)
        if name == "gh-pr-create":
            return parse_pr_args(seg[start + 1:])
        if name != "gh":
            continue
        for i in range(start + 1, len(seg) - 1):
            if seg[i] == "pr" and seg[i + 1] in CREATE_VERBS:
                return parse_pr_args(seg[i + 2:])
    return None


def mentions_pr_create(seg: list[str]) -> bool:
    """Fail-closed check: `pr create|new` adjacent tokens, or a dynamic head
    (`$GH pr create`), in a segment no extractor could read."""
    for i in range(len(seg) - 1):
        if seg[i] == "pr" and seg[i + 1] in CREATE_VERBS:
            return True
    return any(os.path.basename(t) == "gh-pr-create" for t in seg)




def looks_like_pr_write(seg: list[str]) -> bool:
    """Unclaimed segment that still looks like a PR-creating route (catch-all)."""
    name = os.path.basename(seg[0])
    joined = " ".join(seg).lower()
    if name == "gh-pr-create" or (name == "gh" and "pr" in seg and CREATE_VERBS & set(seg)):
        return True
    if name == "hub" and "pull-request" in seg:
        return True
    if name not in API_CLIENTS:
        return False
    if "createpullrequest" in joined:
        return True
    if GET_HINT.search(joined) or re.search(r"(?:^|\s)(?:get|head)(?:\s|$)", joined):
        return False
    hint = LOOSE_WRITE if name in LOOSE_CLIENTS else WRITE_HINT
    return bool(PULLS_PATH.search(joined)) and bool(hint.search(joined))


def collect_flags(args: list[str], spec: dict, bools: "dict | None" = None):
    """Parse `--flag v`, `--flag=v`, `-fv` and `-f v` per spec.

    Returns ({key: [values]}, positionals). Unknown flags are skipped.
    """
    bools = bools or {}
    found: dict[str, list[str]] = {}
    rest: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        flag, eq, inline = arg.partition("=") if arg.startswith("--") else (arg, "", "")
        if arg in bools:
            found.setdefault(bools[arg], []).append("")
        elif flag in spec:
            if not eq and i + 1 < len(args):
                inline, i = args[i + 1], i + 1
            found.setdefault(spec[flag], []).append(inline)
        elif not arg.startswith("--") and arg[:2] in spec and len(arg) > 2:
            found.setdefault(spec[arg[:2]], []).append(arg[2:])
        elif not arg.startswith("-"):
            rest.append(arg)
        i += 1
    return found, rest


def program_args(seg: list[str], name: str) -> "list[str] | None":
    """Tokens after the first `name` program token in seg, else None."""
    for start, token in enumerate(seg):
        if os.path.basename(token) == name:
            return seg[start + 1:]
    return None


def build_intent(title, head, repo=None, unresolved=False, at_file=True) -> PRIntent:
    """PRIntent with $VAR/$(...) handling: dynamic title -> unresolved, head -> None."""
    if head is not None and DYNAMIC.search(head):
        head = None
    if title is not None and (DYNAMIC.search(title) or (at_file and title.startswith("@"))):
        unresolved = True
    return PRIntent(title=title, head=head, repo=repo, unresolved=unresolved)


def slug_of(owner: str, repo: str) -> "str | None":
    """owner/repo, or None when it is a {placeholder} or $VAR."""
    value = f"{owner}/{repo}"
    return None if re.search(r"[{$`]", value) else value


def last(found: dict, key: str) -> str:
    return (found.get(key) or [""])[-1]


def field_map(values: list[str]) -> dict:
    return {v.partition("=")[0]: v.partition("=")[2] for v in values}


def extract_gh_api(seg: list[str]) -> "PRIntent | None":
    """`gh api` REST POST to repos/<o>/<r>/pulls (or graphql createPullRequest)."""
    after = program_args(seg, "gh")
    if after is None or "api" not in after:
        return None
    args = after[after.index("api") + 1:]
    found, rest = collect_flags(args, GH_API_SPEC)
    if rest and rest[0] == "graphql":
        return extract_gh_graphql(args)
    match = GH_PULLS.match(rest[0]) if rest else None
    if not match:
        return None
    method = last(found, "method").upper()
    implied = bool(found.get("field") or found.get("input"))
    if (method and method != "POST") or not (method or implied):
        return None
    fields = field_map(found.get("field", []))
    return build_intent(fields.get("title"), fields.get("head"), slug_of(*match.groups()),
                        unresolved="input" in found)


def extract_gh_graphql(args: list[str]) -> "PRIntent | None":
    """`gh api graphql` whose query contains createPullRequest."""
    if "createpullrequest" not in " ".join(args).lower():
        return None
    found, _ = collect_flags(args, GH_API_SPEC)
    fields = field_map(found.get("field", []))
    query = fields.get("query", "")
    values: dict[str, "str | None"] = {}
    for key, name in (("title", "title"), ("head", "headRefName")):
        m = re.search(rf'\b{name}:\s*(?:"((?:[^"\\]|\\.)*)"|\$(\w+))', query)
        if m:
            values[key] = m.group(1) if m.group(1) is not None else fields.get(m.group(2))
    return build_intent(values.get("title"), values.get("head"),
                        unresolved=values.get("title") is None)


def parse_json_object(blob: str) -> "dict | None":
    if blob.startswith("@"):
        return None
    try:
        parsed = json.loads(blob)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def extract_curl(seg: list[str]) -> "PRIntent | None":
    """curl POST to api.github.com/repos/<o>/<r>/pulls; title from the JSON body."""
    args = program_args(seg, "curl")
    if args is None:
        return None
    found, rest = collect_flags(args, CURL_SPEC, CURL_BOOLS)
    match = next((m for u in found.get("url", []) + rest if (m := CURL_PULLS.search(u))), None)
    if not match:
        return None
    method, data = last(found, "method").upper(), found.get("data", [])
    if "get" in found or (method and method != "POST") or not (method or data):
        return None
    title = head = None
    unresolved = not data
    for blob in data:
        parsed = parse_json_object(blob)
        if parsed is None or not isinstance(parsed.get("title", ""), str):
            unresolved = True
            continue
        title, head = parsed.get("title", title), parsed.get("head", head)
    return build_intent(title, head, slug_of(*match.groups()), unresolved)


def extract_hub(seg: list[str]) -> "PRIntent | None":
    """`hub pull-request`: title from -m/--message, head from -h."""
    args = program_args(seg, "hub")
    if args is None or "pull-request" not in args:
        return None
    found, _ = collect_flags(args[args.index("pull-request") + 1:], HUB_SPEC)
    title = last(found, "title").split("\n")[0] if found.get("title") else None
    unresolved = "issue" in found or ("file" in found and title is None)
    return build_intent(title, last(found, "head") or None, unresolved=unresolved)


def extract_az(seg: list[str]) -> "PRIntent | None":
    """`az repos pr create`: --title, --source-branch."""
    args = program_args(seg, "az")
    if args is None:
        return None
    for i in range(len(args) - 2):
        if args[i:i + 3] == ["repos", "pr", "create"]:
            found, _ = collect_flags(args[i + 3:], AZ_SPEC)
            head = last(found, "head").removeprefix("refs/heads/") or None
            return build_intent(last(found, "title") or None, head)
    return None


def extract_route(seg: list[str]) -> "PRIntent | None":
    """First extractor that recognises the segment as a PR-creating call."""
    return (extract_intent(seg) or extract_gh_api(seg) or extract_curl(seg)
            or extract_hub(seg) or extract_az(seg))
