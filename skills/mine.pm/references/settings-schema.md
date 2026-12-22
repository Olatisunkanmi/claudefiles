# Settings and registry schema

All values below are placeholders. `init` generates the real file; nothing here is product-specific.

## Base directory

All PM state lives under `<pm-dir>` = `<claude-home>/pm`, where `<claude-home>` is `$CLAUDE_HOME` when set, else `~/.claude`. The ledger helper and the PR hook resolve it the same way (registry, `hook.log`, ledger, settings). To resolve it in a skill run, call `printenv CLAUDE_HOME` once: empty output means `~/.claude` (expand to the absolute home path); use the resulting absolute path literally from then on. This is the only place the rule is stated; other files say `<pm-dir>`.

## Settings file

Path: `<pm-dir>/<project>/settings.yaml`.

```yaml
project: acme                       # slug; also the directory name under <pm-dir>/
board:
  url: "https://board.example"      # board base URL, used in hook messages and reports
  mcp_server: "local-pm"            # MCP server name providing the board tools
  project_name: "Acme"              # board project name
  prefix: "ABC"                     # 2-6 uppercase letters; ticket keys are <PREFIX>-<n>
ticket_regex: '\bABC-\d+\b'         # must match every key of this project; copied into the registry
branch_pattern: "{ticket}-{slug}"   # e.g. ABC-42-report-export
stale_after_hours: 24               # stale-ticket threshold (no activity for this long); claims do not expire
prd:                                # optional
  path: "docs/prd.md"               # PRD markdown file
  feature_key: "section"            # features are numbered sections, identified as PRD-<N>
repos:                              # one entry per repository the product spans (1..n)
  - name: web
    path: /abs/path/to/web          # absolute local path
    remote: git@host:acme/web.git   # origin URL; normalised when written to the registry
    base_branch: main               # integration branch; PRs target it
    setup: { cwd: ".", command: "", timeout: 570 }   # optional: install command run in the verify worktree before tests, e.g. "npm ci"; timeout in seconds (default 570, max 570); a failure, a timeout or a missing exit line Blocks as "unverifiable"
    tests:                          # empty list: tickets for this repo Block as "unverifiable"
      - { name: unit, cwd: ".", command: "<test command>", requires: [], timeout: 600 }   # requires: services needed, e.g. [docker]; timeout: optional seconds, default 570, capped at 570 (the Bash tool call is capped at 600 s); a run past it is "unverifiable"
    lint:
      - { cwd: ".", command: "<lint command>" }
    conventions:                    # rules added to every worker packet for this repo
      - "<repo rule, e.g. regenerate generated files>"
    ui:
      enabled: false                # true enables the visual check for tickets marked Visual check: yes
      launch: { cwd: ".", command: "<dev command>", url: "http://localhost:3000", ready_check: "http://localhost:3000/" }
agents:
  members: auto                     # one board member per agent type, created on first use
  preferred: {}                     # optional overrides, e.g. { frontend: engineering-frontend-developer }
  max_parallel: 3                   # most PM-spawned workers in_progress at once (whole number, default 3; below 1 or invalid: 3); assign counts those already running plus the batch, extra tickets stay todo ("queued")
evidence_template: default          # rendered from references/worker-packet.md
```

Which mode reads what:

| Field | Read by |
|---|---|
| `board.*` | preflight (every mode), init, plan, check-in |
| `ticket_regex`, `branch_pattern` | plan (ticket text), work, verify, check-in matching; the PR hook (via registry) |
| `stale_after_hours` | check-in (stale `in_progress` tickets) |
| `prd.*` | plan (`PRD-<N>`), check-in (next feature) |
| `repos[].path`, `remote`, `base_branch` | work, assign, verify, check-in |
| `repos[].setup` (incl. `timeout`) | verify (before tests) |
| `repos[].tests` (incl. `timeout`), `lint` | plan (Required tests), verify (`timeout` bounds each test run) |
| `repos[].conventions` | worker packet (work, assign) |
| `repos[].ui` | plan (Visual check), verify |
| `agents.*` (incl. `max_parallel`) | assign, init (drafts it) |
| `evidence_template` | worker packet |

Changing the board server or URL is a settings change (`board.mcp_server`, `board.url`), never a skill change.

## Registry

Path: `<pm-dir>/registry.json`. JSON, so the PR hook needs no YAML library. One entry per repo remote, keys already normalised:

```json
{
  "git@host:acme/web": { "project": "acme", "ticket_regex": "\\bABC-\\d+\\b", "settings": "<pm-dir>/acme/settings.yaml" },
  "git@host:acme/api": { "project": "acme", "ticket_regex": "\\bABC-\\d+\\b", "settings": "<pm-dir>/acme/settings.yaml" }
}
```

`init` writes the registry **last** (after settings, the board project and the round trip): it reads the file, adds or replaces the entries for this project, writes the full new content to `registry.json.tmp` and renames it over `registry.json`, so a reader never sees a half-written file. Never remove another project's entries. A registry that exists but is not valid JSON is a fault, not "no projects": preflight stops and names the path ("repair or delete it by hand, then `/mine.pm init`"), and `init` offers to move it aside to `registry.json.corrupt-<time>` after the owner confirms; neither overwrites it. While it is corrupt the PR hook refuses PR creation in every repo. The `ticket_regex` here must equal the settings value; preflight stops on a mismatch ("re-run `/mine.pm init`").

## Trust assumption

`verify` executes PR-controlled code on the owner's machine with the owner's credentials: `repos[].setup` (for example `npm ci` and its lifecycle scripts), the tests in `repos[].tests` and the `ui.launch` dev server. Only register agents and repositories you control; there is no sandbox.

## Remote normalisation

Identical to `normalize_remote` in `scripts/hooks/pm-pr-guard.py`. Apply, in order, to the remote URL:

1. Trim whitespace, lowercase the whole string and drop a trailing `/`.
2. Strip a trailing `.git`.
3. A URL with a scheme (`https://`, `http://`, `ssh://` or `git://`) becomes `git@<host>:<owner>/<repo>`. Any user part (`git@`, `deploy@`, `user@`) and any port (`:2222`) is dropped.
4. Anything else (already `git@<host>:<owner>/<repo>`) is kept as is.

Examples: `https://Host/Acme/Web.git`, `ssh://git@host/acme/web` and `git@host:acme/web.git` all normalise to `git@host:acme/web`. Use the normalised value both as the registry key and for lookup.
