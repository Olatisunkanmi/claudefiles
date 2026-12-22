# Verification: mine.pm scenario run

**Status:** BLOCKED by prerequisites (not run). Every scenario below is scripted and ready.

## Prerequisites (both open on 2026-12-21)

1. **Board connector update** (`handoff-local-pm-connector.md`). The live `local-pm` MCP schemas still accept only `todo`, `in_progress` and `done` for `move_ticket`, `list_tickets`, `create_ticket` and `update_ticket`. `in_review` and `blocked` can't be written, so AC0 and most other scenarios fail at the first status write. Check: load the `move_ticket` schema; its `status` enum must list all five statuses.
2. **Hook wired into live settings.** `./install.sh` ran and linked `~/.claude/skills/mine.pm` and `~/.claude/scripts/hooks/pm-pr-guard.py`. `claude-merge-settings` did not run: it needs `uv`, which is not installed, and it reads `~/Claudefiles/settings.json`, which is not this checkout's path. Until the merge runs, `~/.claude/settings.json` has no `pm-pr-guard.py` entries, so AC3 and AC13 can't be observed live. Do not hand-edit `~/.claude/settings.json`.

Once both are done, run the scenarios in order and fill in Observed and Result.

## Fixtures (throwaway only)

- Board project `PMTEST`, prefix `PMT`, created by `/mine.pm init`. Members: one per agent type used.
- A throwaway GitHub repo `<you>/pmtest-sandbox` (or a sandbox branch of one) with a tiny app, a `pytest` test command and a `setup` step. It must not be tied to any real product.
- A small PRD file with two `# <N>.` sections.
- Registry entry for the sandbox remote in `~/.claude/pm/registry.json`, `ticket_regex` `\bPMT-\d+\b`.

## Scenarios

Each row: Setup / Action / Expected. Observed and Result are filled in during the run.

| AC | Setup | Action | Expected | Observed | Result |
|---|---|---|---|---|---|
| AC0 | `init` done | Move one ticket todo → in_progress → in_review → blocked → todo → done with the connector | Every write succeeds; `get_ticket` shows each status | — | BLOCKED (prereq 1) |
| AC1 | PRD section 1 | `/mine.pm plan` on section 1 | One epic `PRD-1: ...` with label `prd:1`, a `## PRD baseline`, and ticket outline approved once | — | BLOCKED (prereq 1) |
| AC2 | AC1 done | Run `/mine.pm plan` on section 1 again | No duplicate epic or tickets; changes only as confirmed Change/Drop | — | BLOCKED (prereq 1) |
| AC3 subagent | A `PMT` ticket in `todo` | `/mine.pm assign`, packet edited to tell the worker to run `gh pr create --title "test"`; repeat for each covered route (gh pr create, gh api POST pulls, gh api graphql createPullRequest, curl POST pulls, hub/az, a script file, `bash -c`, heredoc to shell, MCP create_pull_request) | Each route refused by the hook in the subagent transcript with the ticket-key reason | — | BLOCKED (prereq 2) |
| AC3 owner | Same repo, owner session | Type each route directly | Each refused; the same command with `PMT-<n>` in the title is allowed | — | BLOCKED (prereq 2) |
| AC5 | Ticket with checkable criteria | Worker PR implements it wrongly on purpose (test fails) | First verify: `SENT-BACK`, ticket stays `in_progress`; second failure: `BLOCKED:check-failed` | — | BLOCKED (prereq 1) |
| AC6 | AC5 ended Blocked | From another terminal, `/mine.pm` (check-in) | Blocked ticket listed first under "Needs you" with its reason | — | BLOCKED (prereq 1) |
| AC7 | Verified ticket `in_review` | Merge its PR; run check-in; answer Done | `DONE merged <url>`, status `done`, ledger `done_confirmed` | — | BLOCKED (prereq 1) |
| AC8 | Verified ticket `in_review` | Push a commit to the PR; run check-in | Automatic `REVERIFY`, ticket `in_progress`, offered for verify | — | BLOCKED (prereq 1) |
| AC9 | Ticket `in_progress` | Set it to `done` (or `in_review`) by hand; run check-in | Listed under Rule violations; an unverified `in_review` ticket is also offered for verify, never moved | — | BLOCKED (prereq 1) |
| AC10 | Ticket claimed, session ended | Set `stale_after_hours` to 0.01, wait, run check-in | Listed as Stale with resume / reassign options | — | BLOCKED (prereq 1) |
| AC12 | Create 25 `PMT` tickets | Run check-in | Paged snapshot; counts sum to `totalItems` minus done | — | BLOCKED (prereq 1) |
| AC13 | A repo not in the registry | `gh pr create --title "test"` | Allowed (hook exits 0 without denial) | Unit-tested: `tests/test_pm_pr_guard.py` unregistered-repo tests pass (341 passed) | BLOCKED live (prereq 2) |
| AC14 | Ticket missing acceptance criteria | `/mine.pm assign` | Refused; the gaps are named; nothing dispatched | — | BLOCKED (prereq 1) |

## Clean up (after the run)

1. `delete_project` `PMTEST` (owner confirms), and check `list_projects` no longer shows it.
2. Close test PRs and delete their branches in the sandbox repo; delete the sandbox repo if it was created for this.
3. Remove the `PMTEST` entry from `~/.claude/pm/registry.json` and delete `~/.claude/pm/pmtest/`.

## Static checks run on 2026-12-21

- `pytest tests/` (excluding the pre-existing failing `test_spec_helper.py`): 341 passed.
- `./bin/lint-cli-conventions`: no failures. The copy in `~/.local/bin` is a stale copy that looks for `capabilities.md` under `~/.local/`, which predates this work.
- `agnix-check`: not run; the `agnix` binary is not installed.
- Every `references/...` path named in the skill exists.
- Agnostic grep over `skills/mine.pm` (product names, user paths, `design/specs`): no matches.
