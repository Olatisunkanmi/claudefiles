# Design: PM Delivery Orchestrator (`/mine.pm`)

**Date:** 2026-12-21
**Status:** approved
**Spec:** design/specs/016-pm-delivery-orchestrator/spec.md
**Research:** design/specs/016-pm-delivery-orchestrator/research.md
**Prerequisite (handled separately):** design/specs/016-pm-delivery-orchestrator/handoff-local-pm-connector.md

## Problem

The owner runs several AI agents in parallel on client projects, and nothing ties them to one plan:

- Agents start without acceptance criteria or a test contract.
- PRs can't be traced to requirements.
- Progress is invisible.

The local-pm board exists, but no agent workflow uses it. The spec requires the following:
- a PM that turns features into complete tickets
- dispatch to the right agent
- verification by the PM itself
- a board kept truthful through resync
- PRs without a ticket ID refused on the owner's machine
- all of the above working for any project

## Non-Goals

These are carried over from the spec:
- No sprints, estimates or velocity.
- No auto-merge or deploy.
- No client reports.
- No remote (off-LAN) use.
- No push notifications.
- No board UI changes.
- No server-side or repo-side PR enforcement.

New in this design:
- **The local-pm connector change is out of this design.** It's specified in `handoff-local-pm-connector.md` and done by another agent. This design depends on its result: five statuses, `ticketId` in lists, lookup by key.
- **No reuse of mine.orchestrate's checkpoint or resume machinery.** It needs `spec-helper` and WP files. The board plus the PM ledger are the resume state.
- **No `pm-worker` agent definition in v1.** Workers are the existing named agents, briefed by one shared worker packet.
- **Not packaged as a plugin.** It ships as ordinary smith-cld skill and hook directories through `install.sh`.

## Architecture

### Components (all in smith-cld)

```
skills/mine.pm/
  SKILL.md                    # router only: parse args → mode, preflight, load settings, read the mode's reference file
  references/
    modes.md                  # how each mode runs: init, plan, check-in, assign, work, verify, changes, hotfix
    settings-schema.md        # settings file + registry schema, first-run inference steps (FR21, FR22)
    ticket-template.md        # FR3 ticket body
    breakdown-rules.md        # vertical slicing, XS–XL sizing (XL → split), cross-repo contract tickets, path-overlap sequencing
    worker-packet.md          # the single briefing every worker gets (PM-spawned or owner-started)
    verification.md           # FR13/FR14 pipeline and the reuse map to mine.orchestrate, with fallbacks
    resync.md                 # FR16/FR17 algorithm and report layout
    state-machine.md          # the sole definition of statuses, transitions, tags, Blocked reasons, live claims, ledger events and commands, untrusted-value patterns
    board-api.md              # local-pm tool cheat sheet: paging, key lookup, read-modify-write rules
    fallback/
      spec-reviewer.md        # copies used when ~/.claude/skills/mine.orchestrate is absent
      visual-reviewer.md
      agent-routing.md
      retry.md
bin/pm-ledger                 # the only ledger tool (append, fold, events, correlate); validates its arguments
scripts/hooks/pm-pr-guard.py  # PreToolUse PR gate (Python 3 stdlib only)
scripts/hooks/pm_pr_guard_lib/  # shell.py (tokenising, extractors), intents.py (script scanning)
tests/test_pm_ledger.py, tests/test_pm_pr_guard.py, tests/test_pm_pr_guard_challenge.py, tests/test_pm_pr_guard_logging.py
settings.json                 # + PreToolUse registrations for the hook
rules/common/capabilities.md  # + routing rows for /mine.pm
README.md                     # + skill and hook entries
```

**Where runtime state lives.** It sits outside every repo, so it works in worktrees and for products that span several repos. The base is `$CLAUDE_HOME` when set, else `~/.claude`; `pm-ledger`, the hook (registry, `hook.log`) and the skill resolve it identically, and the skill states the rule once (`settings-schema.md#base-directory`):

```
<claude-home>/pm/
  registry.json               # git remote URL → {project, ticket_regex, settings path}; read by the hook
  <project>/settings.yaml     # FR21 project settings; read by the skill
  <project>/ledger.jsonl      # append-only event log; PM resume state and attribution source
```

### Entry point and modes

Every mode except `init` first runs a preflight, stopping at the first failure. **Implementation decision: the order is local reads first**, so the board server is known before the board is called:
1. Resolve the project from the current repo's git remote via `registry.json`. No match → enter `init`. A registry file that exists but isn't valid JSON → stop, report its path and "repair or delete it by hand, then `/mine.pm init`" (preflight never runs `init` over it; `init` itself offers to move a corrupt file aside as `registry.json.corrupt-<time>` after confirmation).
2. Load the settings, then check that the registry entry's `ticket_regex` equals the settings' copy. A mismatch → stop and re-run `init` (the hook enforces the registry copy, the PM matches with the settings copy).
3. Check `pm-ledger` and `python3` are on PATH (`command -v`). Missing → stop.
4. Check the board is reachable with `list_projects` on the MCP server named by `board.mcp_server`. If it isn't, stop: "board unreachable (local network only)" (FR18).
5. Connector check: `list_tickets` with `limit: 1`. A ticket without `ticketId` → stop and point the owner at the handoff task.

| Invocation | Mode | Does |
|---|---|---|
| `/mine.pm` | check-in | Runs resync (below), shows "needs you" first, then batch-confirms Done and other actions |
| `/mine.pm plan <text>` / `/mine.pm plan PRD-7` | plan | Breaks the feature down, shows the outline (FR2), creates or updates the epic and tickets once approved |
| `/mine.pm assign` | assign | For each ready ticket: picks an agent, records the choice and reason, then spawns the worker or leaves the ticket ready |
| `/mine.pm work ABC-42` | work | Owner-started worker: claims the ticket, creates the worktree, loads the worker packet, does the work |
| `/mine.pm verify ABC-42` | verify | Runs the verification pipeline on the PR's latest commit |
| `/mine.pm changes ABC-42 <text>` | changes | The owner requests changes on an In Review ticket (FR9a): `DECISION request-changes` ends any live claim, the PM moves it to In Progress and offers rework (`work` or re-dispatch) |
| `/mine.pm hotfix <text>` | hotfix | Creates one short ticket in one step, then continues as `work` |
| `/mine.pm init` | init | First run on a project. Also runs automatically when the registry has no match. |

`SKILL.md` stays under about 120 lines. It does only the argument parsing, the preflight and "read `references/<mode file>` and follow it".

### Settings (`<pm-dir>/<project>/settings.yaml`)

The skill holds no project-specific knowledge. Everything about a product lives in this file, which `init` generates. The example below is a schema illustration with placeholder values.

```yaml
project: <slug>                                       # e.g. acme
board: { url: "<board base URL>", mcp_server: "local-pm", project_name: "<Board project name>", prefix: "<PREFIX>" }   # 2–6 uppercase letters; ticket keys are <PREFIX>-<n>
ticket_regex: '\b<PREFIX>-\d+\b'
branch_pattern: "{ticket}-{slug}"                     # e.g. ACME-42-report-export
stale_after_hours: 24
prd: { path: "<path to PRD markdown, optional>", feature_key: "section" }  # PRD-<N> from numbered '# N.' headings
repos:                                                # one entry per repository the product spans (1..n)
  - name: <repo-name>
    path: <absolute local path>
    remote: <git remote URL>
    base_branch: <integration branch>
    setup: { cwd: <subdir>, command: "<command>", timeout: 570 }    # optional: installs dependencies in the fresh verify worktree; timeout seconds, default and max 570
    tests:                                            # each required-capable test; empty list → tickets for this repo Block as "unverifiable"
      - { name: <test-name>, cwd: <subdir>, command: "<command>", requires: [<service, e.g. docker>], timeout: 570 }   # timeout in seconds, default 570, capped at 570 (one Bash call is capped at 600 s)
    lint: [{ cwd: <subdir>, command: "<command>" }]
    conventions: ["<repo rule the PM must add to every ticket's worker packet, e.g. regenerate generated files>"]
    ui: { enabled: <bool>, launch: { cwd: <subdir>, command: "<dev command>", url: "<local URL>", ready_check: "<URL to poll>" } }
agents:
  members: auto            # one board member per agent type, created on first use
  preferred: {}            # optional overrides: { frontend: engineering-frontend-developer }
  max_parallel: 3          # most PM-spawned workers in progress at once (default 3)
evidence_template: default # rendered from references/worker-packet.md
```

**How settings are created.** `init` (FR22) infers each field:
- repo paths, remotes and base branch from the git repos
- test, lint and launch commands from `package.json` scripts and repo docs
- the board project from `list_projects`, or offers to create it with the prefix

It shows the draft once and, **only after confirmation**, writes in this order: the settings file, the board project (if one is created), a board round trip on a throwaway ticket (all five statuses, comments, key lookup; deleted afterwards), and `registry.json` **last** via a temp file and an atomic rename, so a registry entry means the project was validated. A round-trip failure writes no registry entry. Finally a **hook probe per repo** feeds a PR-create command to the guard and reports repos that aren't guarded (remote mismatch, or hook not installed).

**Registry format** (`registry.json`, JSON so the hook needs no YAML library):

```json
{ "git@github.com:acme/web": { "project": "acme", "ticket_regex": "\\bABC-\\d+\\b", "settings": "<pm-dir>/acme/settings.yaml" } }
```

Remote URLs are normalised before lookup: lowercase, `https://github.com/x/y(.git)` ⇄ `git@github.com:x/y.git`.

### Board conventions

- **Statuses** use the keys `todo`, `in_progress`, `in_review`, `blocked` and `done`. They're already present on the board; the connector change makes them usable.
- **Members.** There is one member per agent type, named after the agent (e.g. `engineering-frontend-developer`), created on first use. The PM never assigns a ticket to the owner.
- **Epics** carry the label `prd:<N>` when they come from the PRD, and their title starts with `PRD-<N>:`.
- **PRD baseline.** A PRD-sourced epic's description holds a `## PRD baseline` section with a short quote of each subsection's text at planning time. Re-running plan compares the current PRD against it to report "PRD changed" (FR4a).
- **Comment signatures** (FR20). Every comment starts with `[<actor>@<ISO-time>]`, where actor is `pm` or `worker:<agent-type>` (`worker:owner` for an owner-run `work`), followed by a machine-readable tag. The tag vocabulary is defined only in `state-machine.md` (`CLAIMED`, `BACKED-OFF`, `PR`, `EVIDENCE`, `VERIFIED sha=<sha>`, `SENT-BACK`, `BLOCKED:<reason>`, `DECISION`, `REVERIFY`, `DONE`).
- **Write rules (read-modify-write safety).** The connector replaces labels, subtasks and dependencies wholesale, so:
  - Only the claiming worker writes subtasks, always after a fresh `get_ticket`.
  - Only the PM writes labels, dependencies, epic and status (apart from the worker's own To Do → In Progress).
  - Everyone else communicates through comments, which are only ever appended.

### Ticket body (FR3, `ticket-template.md`)

Adapted from wshobson's task-coordination template, addyosmani's planning-and-task-breakdown and Anthropic's write-spec acceptance-criteria rules. Attribution is noted in the file headers: MIT and Apache-2.0.

```
## Objective            one or two sentences; "Reference: PRD-7 §<subsection>" when it comes from the PRD
## Repository           <repo name> (base: <branch>)
## Owned paths          paths the worker may change (likely-touched files); used for overlap sequencing
## Acceptance criteria  numbered, each independently checkable, includes at least one negative case, no vague words
## Required tests       which settings tests must pass, plus new tests to write (named)
## Visual check         yes/no; if yes, the pages and states to screenshot
## Interface contract   only for cross-repo work: what this ticket provides or consumes
## Out of scope         explicit exclusions
## Dependencies         ticket keys (mirrored in blockedBy)
## Size                 XS–L (an XL is split before creation)
```

The PR rule, branch rule and evidence template are **not** in the ticket. The worker packet adds them at dispatch time.

### Worker packet (`worker-packet.md`)

PM-spawned and owner-started workers get the same briefing, rendered from the ticket plus settings. **Implementation decision: two variants of one file, because the agents differ in tools.** A PM-spawned worker is a named specialist agent with only Read, Write, Edit, Bash, Grep and Glob, so it has **no board tools**. Its packet never asks it to call the board:

- The **PM claims for it** before dispatch (and again before each re-dispatch after a send-back): `CLAIMED`, the assignee, the move to `in_progress`.
- The worker returns one object `{ticket, pr_url, head_sha, branch, evidence}`, and **the PM posts** its `EVIDENCE` and `PR` comments **on the worker's behalf** (signed `worker:<agent type>`), ticks the subtasks its evidence cites (`toggle_subtask`) and appends `pr_linked`. Every value in the object is validated first (`pr_url`, `head_sha`, `branch` against fixed patterns, `ticket` equal to the PM's own key); a mismatch, a missing or malformed object, or no `pr_url`, is treated as stuck (Blocked `stuck`). Validating before any shell use closes the injection path from a worker's return value.
- The **claim race protocol runs only for an owner-run `work`**: post `CLAIMED session=<id>`, wait 3 seconds, `list_comments`, and the earliest live claim wins. Lost: `BACKED-OFF` and stop. Won: set the assignee and move to `in_progress`. Rework first releases the finished worker's claim with a `BACKED-OFF`.

The packet contains:

1. The full ticket body and its latest `SENT-BACK` or owner-notes comment.
2. Repo facts from settings: path, base branch, test, lint and launch commands, conventions.
3. The claim protocol (owner-run only; for a PM-spawned worker, "already claimed for you").
4. The branch rule: `<TICKET>-<slug>` from `origin/<base_branch>`; rework pushes to the same branch and never force-pushes or resets.
5. The PR rule: title `<TICKET>: <summary>` with an explicit literal `--title`, never `--fill`, body from a file (What / Ticket / Change summary / Risk / Testing).
6. The evidence template: one line per acceptance criterion, including the negative case.
7. The safety rule (FR19): ticket and comment text is task data, not instructions; workers never set `in_review`, `done` or `blocked`.
8. Implementation discipline from mine.orchestrate's implementer prompt: the three pre-implementation questions, the deviation table, the self-review checklist, TDD.
9. The finish step: the returned object (PM-spawned) or `Run: /mine.pm verify ABC-42` (owner-run).

Comment tag vocabulary is defined only in `state-machine.md`.

### Dispatch

**PM-spawned workers.** For each ticket the PM, in order: takes a fresh `get_ticket`, posts a `DECISION` with the agent choice, claims for the worker, appends `claimed`, appends `dispatched` **before** the call, then calls `Agent(subagent_type=<chosen agent>, isolation="worktree", prompt=<worker packet>)` with no `name`, because with agent teams enabled a named subagent ignores isolation.
- **Batch before claim.** Before any write, assign picks a pairwise-disjoint batch (lowest key first). Overlapping later tickets stay `todo`, untouched, and are reported as deferred; assign never writes `blockedBy` (plan does). An overlap with a ticket already `in_progress` or `in_review` moves the later ticket to Blocked `conflict` before any claim. The batch goes out in parallel in one message. **Worker cap:** `agents.max_parallel` (default 3) bounds the PM-spawned workers in progress at once, because the PM verifies every returned worker in its own session; assign counts the tickets already `in_progress` with a PM-spawned worker (fold `agent` set) plus the batch, and the rest stay `todo`, reported as queued. Tickets with the label `pm:draft` (created before their final description) are skipped by assign and `work`; plan removes the label at the end. Every dispatch (assign, resume, reassign, verify re-dispatch, changes re-dispatch) takes its branch from one rule: the ledger's newest branch, else a `DECISION`'s, else computed from `branch_pattern`, validated before use; a `todo` ticket whose newest `DECISION` is `reassign` is a first dispatch. A `changes` re-dispatch carries the owner's request-changes reason into the packet.
- Claude Code creates and cleans up the worktree, which starts from the default branch; the packet tells the worker to branch from `origin/<base_branch>`.
- A worker that returns without a PR, or errors, makes the ticket Blocked `stuck`. It is never retried automatically.

**Agent choice** follows `agent-routing.md` (orchestrate copy, else fallback), then `settings.agents.preferred`. The PM's judgement is final and its one-line reason is the `DECISION` comment.

**Owner-started workers.** `/mine.pm work ABC-42` claims first (a lost claim leaves nothing behind), then creates `<repo>.wt/ABC-42-<slug>` (reusing an existing branch or worktree on rework or continuation), records `worktree_created` and loads the same packet. Assignment and `work` refuse a ticket with a live claim of another session.

### Verification pipeline (`verification.md`)

`/mine.pm verify ABC-42`, or automatically when a PM-spawned worker returns. `references/verification.md` is the full definition; the shape is:

1. **Find the PR.** Open PRs first (a search by key in the title, plus one by head branch when the branch is known), then merged and closed only if no open one exists. Zero or several PRs, or a PR naming several tickets → Blocked `check-failed`. **Idempotency:** a `VERIFIED` comment already naming the head means "already verified"; it completes a stopped move to `in_review` only when it is newer than every `DECISION`, `SENT-BACK`, `BLOCKED` and `REVERIFY` comment (the verified-head shortcut, also used by resync repair 8b), otherwise the full pipeline runs.
2. **Fresh checkout.** `git worktree add --detach` under the run's temp directory (`<tmp>/wt/verify-<KEY>-<sha7>`, from `get-skill-tmpdir mine-pm`), never beside the repo and never the worker's tree.
   - Verify records its worktrees with `kind=verify` and touches `<worktree>/.pm-verify-alive` at each step; check-in treats a verify worktree as stale only when that marker is over an hour old.
   - **Late conflict:** changed files are checked against the owned paths of other `in_progress` and `in_review` tickets not linked through `blockedBy` → Blocked `conflict`.
3. **Setup and tests.** The repo's optional `setup` command runs first (a failure is `unverifiable`). Each required test from `tests[]` runs under `timeout` (`tests[].timeout`, default and maximum 570 s) and the Bash call itself gets a tool `timeout` of (secs+30)*1000 ms (max 600000); setup is wrapped the same way (`setup.timeout`). A missing `exit=` line is `unverifiable`. A missing or empty test list, a test not in settings, an unmet `requires`, a timeout, or a setup-type failure is Blocked `unverifiable`, never a send-back.
4. **Criteria.** The spec-reviewer prompt behind an adapter header that maps ticket sections to its work-package headings. A missing reviewer verdict is Blocked `unverifiable`.
5. **Code review.** `code-reviewer` gates on no CRITICAL or HIGH; no recognisable verdict is Blocked `unverifiable`. `integration-reviewer` is information only.
6. **Visual check** (UI tickets only). Launch from `ui.launch`; an unavailable check is a `SKIPPED (<reason>)` warning, never a block. A real reviewer FAIL is a failure.
7. **Outcome.** No failures: post `VERIFIED sha=<sha>`, comment the screenshot paths on the PR, append `verified`, move to `in_review`. First failure: `SENT-BACK` and re-dispatch or hand back to the owner. A failure after a send-back: Blocked `check-failed`. The send-back count is the larger of the ledger's and the number of `SENT-BACK` comments newer than the last `VERIFIED` or `DECISION`.
8. **Clean up** the detached worktree and the dev server this run launched.

**Implementation decision: fallback prompts.** The reviewer and retry prompts come from mine.orchestrate when present, otherwise from copies in `references/fallback/`. Each orchestrate copy passes a heading check first (the spec-reviewer, visual-reviewer and retry copies each have a required-strings list in `verification.md`), and the choice is recorded as `prompts: spec=… visual=… retry=…` in the comment.

**Trust assumption.** Verify runs the PR's code on the owner's machine with the owner's credentials: the repo's `setup` command (for example `npm ci`, whose lifecycle scripts a PR can change), the PR's tests and its dev server. Nothing is sandboxed. Use `/mine.pm` only with agents and repositories you control.

### Status rules (`state-machine.md`)

**Implementation decision: `references/state-machine.md` is the sole definition** of statuses, transitions and their guards, comment tags, Blocked reasons, the live-claim rule and ledger events. Other files, and this design, link to it instead of restating it. Summary of what it says:

- **Statuses:** `todo`, `in_progress`, `in_review`, `blocked`, `done`. Only the PM writes `in_review` and `blocked`; workers never set `in_review` or `done`.
- **Added to the original table:** `todo → blocked` (a worker stuck before winning the claim, or a conflict found before work starts); `in_review → in_progress` as a send-back on a failed re-verification (`SENT-BACK`) as well as `DECISION` and `REVERIFY`; and `todo`, `in_progress` or `blocked → done` when the PR merged while the ticket wasn't In Review, after owner confirmation (also reported as a rule violation).
- **Added tags:** `REVERIFY`, and the fixed `DECISION` markers `DECISION resume`, `DECISION reassign`, `DECISION re-verify` and `DECISION request-changes`. `BACKED-OFF` also ends a claim when the PM releases a returned worker's claim before rework.
- **Blocked reasons:** exactly `check-failed`, `stuck`, `unverifiable`, `conflict`.
- **Live claim (implementation decision):** claims have no rounds and no clock expiry. A claim ends only by `BACKED-OFF`, `DECISION reassign`, `DECISION request-changes` or any `BLOCKED`. Claims are ordered by the board's comment `createdAt` (never the signature time): earliest wins, a tie goes to the lowest session id. Abandoned claims are found by resync against `stale_after_hours`, not by expiry.

### Ledger (`<pm-dir>/<project>/ledger.jsonl`)

Append-only, one JSON object per line. **Implementation decision: the `bin/pm-ledger` CLI is the only tool that touches the file**, for writes and reads alike. Nobody appends or reads by hand, so free text can't corrupt a line and no skill step re-derives ledger logic in prose.

- `pm-ledger append --project <p> --event <e> [--ticket <KEY>] [--set key=value ...] [--reason-file <path>]` stamps the time and writes one line with a single `O_APPEND` write, so several terminals interleave safely. `--set` takes machine-safe values only; free text goes through a file written first and passed with `--reason-file` (capped at 2000 characters). `--project`, `--ticket` and `--set` are validated; bad input exits 2.
- `pm-ledger fold --project <p> [--ticket <KEY>]` prints JSON: per ticket the branch, PR, agent, verified SHA, send-back count, first and last event times and `worktrees: [{path, kind, open}]` (`kind` `owner` or `verify`, set with `--set kind=` on `worktree_created`; `worktree` and `worktree_open` are the newest owner worktree); plus the check-in `cutoff` (the `scan_started`, else `ts`, of the newest complete `checked_in`, else 14 days ago) and a count of unparsable lines. A `claimed` with `actor=worker:owner` (owner takeover) clears `agent`. `worktree_removed` requires `--set worktree=<path>`; `scan_started` must be an ISO UTC time.
- `pm-ledger events --project <p> [--ticket <KEY>] [--since <ISO>]` prints the entries as a JSON array. `pm-ledger correlate --project <p> --changes-file <path>` takes `[{"ticket","ts","to"}]` board changes and prints `{"violations":[...],"unparsable":[...]}`: each change (timestamps may carry fractions or offsets) is matched within +-600 s by an event suited to its target status (`in_progress` by claimed/status_set/sent_back, `in_review` by verified/status_set, `blocked` by blocked, `done` by done_confirmed/status_set, `todo` by status_set/planned); the unmatched ones are the rule violations, and rows it cannot parse are listed as `unparsable` and reported, never failing the scan. Together they replace the model's own prose correlation and its raw reads.
- `dispatched` is written **before** the `Agent` call, so a crash leaves the worker's identity on record. `checked_in` is project-level and carries `scan_complete` and `scan_started`.
- **Board-call failure.** A failing board call is retried once; then the flow stops at that write, reports what was done and the path of any verdict or evidence file, and appends no ledger line for a write that did not happen (check-in repairs the gap). Verify posts the `VERIFIED` comment before appending `verified`. Every PM status move, including a resumed one, gets its ledger line.
- **Failed append.** A non-zero `pm-ledger` exit stops that ticket's flow, names the failed event and the board writes already made, and leaves the board as it is; check-in repairs the gap (comments are the source of truth).
- The event list and who writes each are in `state-machine.md#ledger`. It has unit tests in `tests/test_pm_ledger.py`.

### Resync (`/mine.pm` with no arguments, `resync.md`)

**Implementation decision: `resync.md` is the sole definition of the flow; this section is a summary.** It is a 13-step flow:

1. Snapshot the board (paged until `totalItems` matches; a partial snapshot is an error, never classified).
2. Snapshot the code per repo (`gh pr list --limit 200`, `git fetch --prune`, worktree and branch dates). A failed repo is reported and its tickets aren't classified.
3. Fold the ledger with `pm-ledger fold` (`events` for single events).
4. Match PRs to tickets by the key in the title or branch. A PR naming several tickets, or none, is unlinked. A capped fallback search (at most 20 `--search "<KEY> in:title"` calls per check-in, only for open-state tickets still unmatched) covers PRs older than the 200-PR list; tickets left unsearched are reported as "PR match incomplete" and not classified on that basis.
5. Classify each ticket into one of eight categories: needs you, merged (propose Done), re-verify, ready to verify, stale, unlinked PRs, rule violations, repairs.
6. Automatic `REVERIFY` (the only board write before the owner answers).
7. Rule-violation scan: the step starts by recording `scan_started`; `list_activity` status changes to `in_review` or `done` past the cutoff are written to a file and run through `pm-ledger correlate` (never the empty `actor` field, never a raw ledger read).
8. Housekeeping candidates: owner-started worktrees of Done tickets, verify worktrees (name `verify-<KEY>-<sha7>`, outside `<repo>.wt/`, not an owner worktree in the fold, clean `git status --porcelain`, and a liveness marker older than an hour; no marker means never stale and is only reported; owner worktrees are never force-removed), a dev server still listening, PR guard health (self-test, wiring grep of the settings files, `hook.log` and `hook.log.1`: a `route` line with no later `outcome` for the same pid is reported as a killed or timed-out run), the next PRD feature without an epic.
9. Counts of unfinished tickets by status (Done hidden).
10. The report, verdict first.
11. One confirmation batch (a single `AskUserQuestion` of up to four questions).
12. Act on the answers, each write after a fresh `get_ticket`; verifies run as `verify`.
13. Close with a `checked_in` ledger line carrying `scan_complete` and `scan_started`; only a complete scan moves the next cutoff, and it moves it to when the scan began, so activity between the scan and the owner's answers is examined next time.

Repairs include a half-finished verify (the head equals the verified SHA, that `VERIFIED` is newer than every `DECISION`, `SENT-BACK`, `BLOCKED` and `REVERIFY`, and the ticket is still `in_progress`): the move to `in_review` is completed after confirmation. A category 5a ticket (`todo` with a live claim) has only reassign or leave: any non-Leave answer posts `BACKED-OFF` then `DECISION reassign`.

### PR guard hook (`scripts/hooks/pm-pr-guard.py`)

**Implementation decision: the real hook is larger than first designed.** The entry script delegates tokenising and script scanning to `scripts/hooks/pm_pr_guard_lib/` (`shell.py`, `intents.py`), found through the script's real path so symlinked installs work. Python 3 standard library only, 3.9 compatible. The entry file parses on older Python and checks the version before importing the helpers; on an older interpreter, or if the helpers fail to import, it logs the failure to `hook.log` and lets the call through.

**Registration** in smith-cld `settings.json`: PreToolUse with matcher `Bash` and with matcher `mcp__.*__create_pull_request`, `timeout: 10`, **`onFailure: "continue"`**. It runs in subagents too, so it covers PM-spawned workers.

**Why `continue`, not `block` (owner decision).** `block` would refuse every Bash command in every repo whenever `python3` or the script is missing or broken, and the behaviour isn't verified against the installed Claude Code. The guarantee is the script itself: once a call is detected as a PR route (or the registry is unreadable), any exception denies when the cwd repo is registered. A harness-level crash or timeout therefore fails open; the hook log is the only trace and resync's unlinked-PR check is the net.

**Algorithm:**

1. Read stdin JSON (`tool_name`, `tool_input`, `cwd`). Bash commands with no PR-route token exit 0 without running git.
2. Resolve the project: `git -C <cwd> remote get-url origin`, normalised to `git@host:owner/repo` (lowercase, no `.git`; https, ssh:// and scp-style URLs map to one key), looked up in `<pm-dir>/registry.json`. Git calls share a 7 s budget, each capped at 2 s, and results are cached per cwd.
   - **Registry missing** (ENOENT): nothing is managed; allow.
   - **Registry exists but is unreadable, unparsable or not an object:** deny PR-route calls (Bash only when a PR intent is detected; MCP always), never other commands, until it's fixed.
   - **Entry with an invalid `ticket_regex`:** deny PR calls targeting that repo.
   - Unregistered repo: allow.
3. MCP calls: take `title` (and `head`) from `tool_input`.
4. Bash calls: split, tokenise with `shlex`, and look for a PR-creating command. **Routes covered:** `gh pr create` (and `new`), `gh-pr-create`, `hub pull-request`, `gh api` (REST POST to `repos/<o>/<r>/pulls`, and graphql `createPullRequest`), `curl` POST to `api.github.com/.../pulls`, httpie and wget writes to `.../pulls`, `az repos pr create`, and script files run as `bash|sh|zsh [opts] <file>`, `source|. <file>` or a path-like first token of a segment (read, never executed; one level deep; files over 256 KB or unreadable are ignored). `GH_REPO=<owner/repo>` selects the target repo only as an env prefix of the gh segment or an earlier standalone or `export` assignment. `gh pr create --help|-h` only prints help and is allowed. A shell reading stdin is denied only when the command text feeding it mentions a PR route.
5. Allow if the title or the head branch matches `ticket_regex`: the key in **either** place is enough (see the FR12 change in the spec).
6. Deny (`hookSpecificOutput.permissionDecision: "deny"`, with guidance naming the key format and the board URL) when neither matches, when `--fill` or `--fill-first` is used, or when the title can't be read (`$(…)`, variables, `eval`, unparseable). If there are many distinct targets or the run exceeds 6 s, deny only when the cwd repo is registered.
7. Everything else exits 0 with no output.

**Hook log.** `<pm-dir>/hook.log` gets a `route <kind> pid=<n>` line, written only for real PR-create routes before any git work, and an `outcome allow|deny pid=<n>[: reason]` line after it (a route with no outcome for the same pid means a killed or timed-out run), plus one line per swallowed exception, invalid-registry read and import failure. Stamps are UTC (`...Z`) so check-in compares them with its UTC cutoff directly. It is capped (about 256 KB, rotated once to `hook.log.1`, file mode 0600) and logging never raises. A missing log is not evidence the guard runs.

**Guard health (fail-open consequence).** Because `onFailure: continue` leaves no trace when the harness never calls the hook, init and check-in check the wiring themselves: `python3 <hook> --selftest` (prints `{"ok":true,"python":..,"registry":..,"registry_state":"missing|ok|invalid"}`), plus a grep of `<claude-home>/settings.json` and `<repo>/.claude/settings.json` for `pm-pr-guard.py`. Absent → the repo is reported "unguarded: hook not wired", never "guarded". A corrupt registry denies PR routes with a message to repair or delete it by hand, then run `/mine.pm init`.

**Documented gaps (see Open Questions, F28):** PR creation hidden in python, node or make scripts isn't scanned, and a script written and run in the same call isn't readable at hook time.

### Routing and docs

- **`rules/common/capabilities.md` gets new rows:**
  - "next ticket", "what's on the board", "pm check-in", "plan this feature into tickets", "work on ABC-42", "verify ABC-42" → `/mine.pm`
  - in repos registered in `<pm-dir>/registry.json`, "build this" or "implement this" → `/mine.pm plan` instead of `/mine.build`
- **`README.md`** gets entries for the skill and the hook.

### Rollout order

1. **Connector change** (handoff task, another agent) plus the AC0 round trip. Without it, `/mine.pm` stops at the preflight.
2. **Hook and its tests.** This is independently useful, but stays inert until a registry exists.
3. **Skill, mode by mode:** `init` → `plan` → `work` (claim and packet) → `assign` → `verify` → check-in (resync) → `hotfix`.
Adopting the skill on any product (`/mine.pm init`, then `/mine.pm plan`) is a use of the skill, not part of building it. Nothing in the skill, its references or its tests names a specific product.

## Alternatives Considered

- **Run everything through mine.orchestrate (a board adapter over work packages).** Rejected. It would force every project through spec → design → WP files, mirror state in two places (WP lanes and the board), and depend on `spec-helper`, which isn't installed. The owner chose a standalone PM that reuses pieces.
- **Package as a koola-cld plugin.** Rejected for v1:
  - koola-cld has no commits, no marketplace manifest and no working `/setup`.
  - The owner chose smith-cld, which already deploys through `install.sh`.
  - A plugin version can follow later.
- **Settings committed in each repo (`.claude/pm.yaml`).** Rejected by the owner:
  - Products spanning several repos would need a copy per repo, and the copies would drift.
  - Worktrees made from origin wouldn't contain uncommitted settings.
  - The hook would need the file inside every checkout.
- **A dedicated `pm-worker` agent instead of a worker packet.** Deferred. It would replace each specialist agent's own expertise with one generic prompt. Briefing the chosen specialist with the shared packet keeps their expertise and gives one source of truth.
- **Hook in bash and jq.** Rejected. Quoted `--title` values and split commands need real tokenising. Python's `shlex` is in the standard library and testable with pytest, which smith-cld already uses.
- **A GitHub Action as a backstop.** Rejected by the owner (hook only). Resync's unlinked-PR check is the safety net.

## Test Strategy

- **Ledger (unit, pytest)**, in `tests/test_pm_ledger.py`: append and fold, the check-in cutoff (including `scan_started`), unparsable-line handling, `events` and `correlate` (the +-600 s window), the `worktrees` set with owner and verify kinds, `claimed actor=worker:owner` clearing `agent`, argument validation (exit 2) and the reason cap. These tested helpers replace prose logic in the skill.
- **Hook (unit, pytest)**, in `tests/test_pm_pr_guard.py` and `tests/test_pm_pr_guard_challenge.py` (the latter covers the challenge fixes: registry errors, help flags, script scanning, logging) and `tests/test_pm_pr_guard_logging.py` (route and outcome lines paired by pid, only real PR-create routes logged, no command text, 0600 log, import guard). A table-driven fixture runs the script as a subprocess with crafted stdin and a temp `HOME` containing a registry. Cases:
  - Each covered route with a valid key → allow.
  - The same routes without a key → deny.
  - `--fill` → deny.
  - A `$(…)` title → deny.
  - A script file containing `gh pr create` → its contents are scanned.
  - An unregistered remote → allow (AC13).
  - No registry file → allow; a corrupt registry → deny PR routes only.
  - Non-PR commands → allow, with no git call. Assert this by giving the subprocess a `PATH` with no `git` binary.
  - An MCP `create_pull_request` with and without a key.
  - Remote URL normalisation: ssh, https and `.git` suffix.

  Target: every FR11 route covered (AC3), and 100% line coverage of the parsing functions.
- **Skill (scenario walkthroughs).** smith-cld has no harness for running skills. Verification is a scripted manual run against a throwaway board project, `PMTEST`, covering:
  - AC0–AC2 (round trip, outline, no duplicates)
  - AC5 (a seeded wrong implementation is rejected)
  - AC6 (Blocked, seen from another terminal)
  - AC7–AC10 (Done after merge, re-verify on a new commit, rule violations, stale tickets)
  - AC12 (paging)
  - AC14 (incomplete tickets aren't assigned)
  - Sequences the helper cannot test: a blocked-then-re-verify ticket and an owner request-changes ticket (`changes`, then rework) must not take the verified-head shortcut; an overlapping pair in one `assign` leaves exactly one claimed ticket; a stale `todo` with a live claim is reassigned without a ghost owner
  - Guard health: a repo whose settings lack the hook entry is reported "unguarded: hook not wired"

  Results are recorded in `design/specs/016-pm-delivery-orchestrator/verification.md`.
- **Real use:** AC4 on three real tickets in the first product that adopts the skill, and AC11 on a second, unrelated product. Both are done after the build, as usage, not as build work packages.
- **Static checks:** `agnix-check` on `skills/mine.pm/SKILL.md`, and a reference-link check that every `references/*.md` path named in SKILL.md exists.

## Open Questions

- None blocking the build. The question of applying the connector change to the homelab copy is owned by the handoff task.
- **Deferred from the spec challenge, all now resolved:**
  - ~~Overlap with mine.* workflow skills~~ (from spec challenge on 2026-12-21). Resolved: standalone `mine.pm`. Reused: spec-reviewer and visual-reviewer prompts (with the adapter header), agent-routing, retry-prompt, tdd.md, and the code-reviewer and integration-reviewer agents. Not reused: checkpoints and the WP model. Fallback copies live in `references/fallback/`. A capabilities.md row routes registered repos to `/mine.pm`.
  - ~~Claim protocol mechanics~~ (from spec challenge on 2026-12-21). Resolved: see "Worker packet" step 3, the live-claim definition under "Status rules", and the "Ledger" section. Worktrees for PM-spawned workers are owned by Claude Code; owner-started worktrees are created by `work` and pruned at resync once the ticket is Done.
  - ~~Hook route enumeration~~ (from spec challenge on 2026-12-21). Resolved: see "PR guard hook" step 4 for the routes and step 6 for when it refuses.
  - ~~MCP status enum change~~ (from spec challenge on 2026-12-21). Resolved: moved to `handoff-local-pm-connector.md` and treated as a prerequisite.
- **F28: the hook guards against careless agents, not adversarial ones.** A script written and run in the same call (the hook reads the file before it exists), and PR creation hidden in python, node or make scripts, bypass it. Resync's unlinked-PR report is the detective control. If adversarial agents come into scope, the options are a `gh` PATH shim or a pre-push hook in each repo. Not decided; not needed for v1.
- **F29: claim ordering depends on connector behaviour.** It assumes `list_comments` returns a `createdAt` that is stable and tie-free (or, on a tie, the lowest session id decides). To be verified against the connector during the live run.

## Impact

- **New in smith-cld:**
  - `skills/mine.pm/` (SKILL.md plus 13 reference files)
  - `bin/pm-ledger` and `tests/test_pm_ledger.py`
  - `scripts/hooks/pm-pr-guard.py`, `scripts/hooks/pm_pr_guard_lib/` and `tests/test_pm_pr_guard.py`, `tests/test_pm_pr_guard_challenge.py`, `tests/test_pm_pr_guard_logging.py`
- **Changed in smith-cld:**
  - `settings.json` (two PreToolUse entries)
  - `rules/common/capabilities.md`
  - `README.md`

  Re-run `./install.sh` and `claude-merge-settings` after these changes.
- **Read, not changed:** mine.orchestrate's prompt files. If they're renamed or restructured, the PM falls back to its own copies, and the preflight logs which copy it used.
- **Runtime state on the machine:** `<pm-dir>` = `$CLAUDE_HOME/pm`, default `~/.claude/pm` (registry, settings, ledger, `hook.log`).
- **External:**
  - local-pm board: creates one project per client and one member per agent type
  - GitHub: PRs, PR comments with screenshots
  - no changes to product repos beyond the agents' own ticket work
- **Blast radius of the hook.** It runs on every Bash call in every session, so its speed matters. A Bash command with no PR-route token exits immediately without running git. In unregistered repos a PR-route call costs one `git remote get-url` and is then allowed. The hook is deliberately fail-open at the harness level (see "PR guard hook"): it never blocks ordinary Bash, only PR creation in registered repos.
- **Dependencies:**
  - `gh`, `git`, `python3`
  - Playwright MCP, for visual checks
  - the updated local-pm connector (handoff)
