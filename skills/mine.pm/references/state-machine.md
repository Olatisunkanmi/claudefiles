# State machine, comments, ledger

This file is the sole definition of statuses, transitions, comment tags, Blocked reasons and ledger events. Other files link here and must not restate or extend them.

## Transitions

| From -> To | Who | Guard checked before writing | Comment / ledger |
|---|---|---|---|
| todo -> in_progress | PM for a PM-spawned worker (before dispatch); the owner's session for `work` | won the claim | `CLAIMED` / `claimed` |
| in_progress -> in_review | PM | complete verification record for the current PR commit | `VERIFIED sha=` / `verified` |
| in_progress -> in_progress | PM | first failure (send-back) | `SENT-BACK` / `sent_back` |
| todo -> blocked | PM | PM-spawned worker stuck before winning the claim, or conflict found before work starts | `BLOCKED:<reason>` / `blocked` |
| in_progress, in_review -> blocked | PM | second failure, or stuck, unverifiable or conflict | `BLOCKED:<reason>` / `blocked` |
| blocked -> in_progress, todo | PM | owner's decision (send back, reassign, drop) | `DECISION` / `status_set` |
| in_progress -> todo | PM | owner chose Re-dispatch right after requesting changes (`/mine.pm changes <KEY>`) | `DECISION reassign` / `status_set` |
| in_review -> in_progress | PM | owner requested changes (`/mine.pm changes <KEY>`), or PR commit differs from verified commit | `DECISION request-changes` or `REVERIFY` / `status_set` |
| in_review -> in_progress | PM | first failure on a re-verification (send-back) | `SENT-BACK` / `sent_back` |
| in_review -> done | PM | PR merged and owner confirmed | `DONE` / `done_confirmed` |
| todo, in_progress, blocked -> done | PM | PR merged while the ticket is not In Review, and owner confirmed (check-in; also flagged as a rule violation) | `DECISION` then `DONE` / `status_set` and `done_confirmed` |

No other transition is allowed. Never write a status without its guard. **Every PM status move gets a ledger line**, even a move that only completes an earlier one (a resumed move, a repair): the event is the one in the last column (`status_set` where none is named), so the rule-violation scan finds no move without one.

## Comments

Every comment starts with a signature `[<actor>@<ISO-time>]`, where actor is `pm` or `worker:<agent-type>` and the time is UTC ISO-8601. The first word after it is a tag. For a PM-spawned worker (which has no board tools) the PM writes its `CLAIMED`, `BACKED-OFF`, `EVIDENCE` and `PR` comments **on the worker's behalf**, signed `worker:<agent-type>`, from the worker's returned object; for an owner-started `work` the owner's session signs as `worker:owner` and writes its own. Comments signed `pm` are the PM's own words.

| Tag | Meaning |
|---|---|
| `CLAIMED session=<id>` | a claim on the ticket |
| `BACKED-OFF session=<id>` | ends that session's claim: the session lost the claim and stopped, or the PM/owner releases the claim of a worker that has returned or been abandoned before a rework. The id matches its `CLAIMED` |
| `PR <url>` | the ticket's pull request. There is no `BRANCH` tag: the branch is recorded in the ledger (`dispatched`, `claimed`, `worktree_created`, `pr_linked`) |
| `EVIDENCE` | one line per acceptance criterion: criterion -> evidence |
| `VERIFIED sha=<sha>` | PM verification passed at that commit |
| `SENT-BACK` | first failed check, with findings |
| `BLOCKED:<reason>` | PM blocked the ticket |
| `DECISION` | PM or owner decision, with a one-line reason (agent choice, reassignment). Fixed markers that other steps match on: `DECISION resume`, `DECISION reassign`, `DECISION re-verify`, `DECISION request-changes` |
| `REVERIFY` | PR commit changed after verification |
| `DONE` | merged and confirmed |

Example: `[pm@2026-01-05T10:00:00Z] VERIFIED sha=abc1234`.

## Blocked reasons

Exactly four:

- `check-failed`: second verification failure, or no PR / several PRs for the ticket.
- `stuck`: no progress within `stale_after_hours` and the owner has not resumed it.
- `unverifiable`: required test infrastructure is missing (no test command, a `requires` service is down, the repo's `setup` failed, or dependencies are not installed). Name the missing piece. Never a send-back.
- `conflict`: merge conflict, overlapping owned paths, or two live claims.

## Live claim

There are no claim rounds and no clock expiry. A claim is live from its `CLAIMED session=<s>` until the first later comment that ends it:

- `BACKED-OFF session=<s>`,
- `DECISION reassign`,
- `DECISION request-changes` (owner asked for changes on an `in_review` ticket),
- any `BLOCKED:<reason>`.

Nothing else ends a claim: not time, not `SENT-BACK`, not a status change. Order claims by the comment's board `createdAt` as `list_comments` returns it, never by the time written in the signature. The earliest live `CLAIMED` wins; equal `createdAt`: the lowest session id (plain string comparison). If it carries your session id you won. Assignment and `work` refuse a ticket with a live claim of another session. Rework after a `SENT-BACK` first releases the finished worker's claim with a `BACKED-OFF` (`worker-packet.md#3-claim-protocol`).

Abandoned claims are found by `resync.md` (time since the ticket's last activity against `stale_after_hours`), not by expiry here; a stale `in_progress` ticket is first moved to `blocked` (which ends the claim), and a `DECISION reassign` ends the claim of a ticket that never started (the PM posts `BACKED-OFF session=<id>` first, `resync.md` step 12).

## Ledger

Path: `<pm-dir>/<project>/ledger.jsonl`, where `<pm-dir>` is `<claude-home>/pm` (`settings-schema.md#base-directory`). **Append-only. The `pm-ledger` helper (`bin/pm-ledger`) is the only tool that touches the file**: never read, write, edit or `printf >>` it by hand. Reads go through `fold`, `events` and `correlate`.

```
pm-ledger append --project <project> --event <event> [--ticket <KEY>] [--set key=value ...] [--reason-file <path>]
pm-ledger fold --project <project> [--ticket <KEY>]
pm-ledger events --project <project> [--ticket <KEY>] [--since <ISO>]
pm-ledger correlate --project <project> --changes-file <path>
```

The helper stamps `ts` and builds the JSON line. It validates `--project`, `--ticket` and `--set` and exits 2 on bad input; a reason is capped at 2000 characters. `--set` takes machine-safe values only (keys, SHAs, URLs, branch names, paths). Free text (a reason, a message) is first written with the Write tool to a file in the `get-skill-tmpdir mine-pm` directory and passed with `--reason-file`; never put it on the command line. Typical fields: `ticket_id`, `actor`, `repo`, `branch`, `worktree`, `pr`, `sha`, `reason`; they are included only when known. `checked_in` is project-level (no `--ticket`) and carries `--set scan_complete=true|false` and `--set scan_started=<ISO>`. `worktree_created` carries `--set kind=verify` for a verify worktree and `kind=owner` for an owner-started one.

`fold` prints JSON: per ticket `branch`, `pr`, `agent` (the `reason` of the newest `dispatched`; cleared by a `claimed` with `actor=worker:owner`, so an owner takeover is not mistaken for a PM-spawned worker), `verified_sha`, `sent_back_count`, `first_ts`, `last_ts`, `worktrees` (`[{path, kind, open}]`, one per worktree path) and `worktree` / `worktree_open` (the newest **owner** worktree); plus `cutoff` and `unparsable_lines` (report a non-zero count; never ignore it silently). `cutoff` is the `scan_started` (else `ts`) of the newest `checked_in` with `scan_complete` true, else 14 days ago.

`events` prints a JSON array of ledger entries (optionally one ticket, optionally newer than `--since`). `correlate` takes a file holding a JSON array `[{"ticket":K,"ts":ISO,"to":status}]` (board status changes; `to` is required, timestamps may carry fractions or offsets) and prints `{"violations":[...],"unparsable":[...]}`. A change is matched within +-600 s by an event suited to its target status: `in_progress` by `claimed`, `status_set` or `sent_back`; `in_review` by `verified` or `status_set`; `blocked` by `blocked`; `done` by `done_confirmed` or `status_set`; `todo` by `status_set` or `planned`. A change with no such event is a **violation** (a board status moved with no matching ledger line). A row the helper cannot parse is listed in `unparsable`: report it ("could not check: <ticket> <ts>"), never fail the scan on it. Both commands exist so that no skill step reads the file or re-derives the time window.

**Untrusted values.** A value that comes from a worker's return object, a PR, a branch name or comment text is never pasted into a Bash command (including `--set`) until it matches its pattern:

```
pr_url   ^https://[A-Za-z0-9._~:/%@+-]+/pull/[0-9]+$
head_sha ^[0-9a-f]{7,40}$
branch   ^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$   (also a PR's headRefName and any branch the PM computes or reads from a comment; reject any value containing ".."; a computed branch that fails: ask the owner)
ticket   in a worker object: must equal the PM's own key, never taken from the object
```

A mismatch: the worker is treated as stuck (`modes.md#assign` step 8, as if it had returned no finish contract); in resync and verify the repair or write that needed the value is skipped and reported.

**Branch for a dispatch.** Every dispatch of a worker (assign, resync Resume/Reassign, verify re-dispatch, changes Re-dispatch) uses one branch, chosen in this order: the newest `branch` for the ticket from `pm-ledger fold --project <project> --ticket <KEY>`; else the newest branch named in a `DECISION` comment; else one computed from `branch_pattern`. Whatever the source, it must match the `branch` pattern above before any command or packet uses it; otherwise ask the owner. (`work` prefers a branch named in a newest resume or reassign `DECISION`: `modes.md#work` step 5.)

**Board-call failure.** A board call (`move_ticket`, `add_comment`, `update_ticket` and so on) that fails is retried once. Still failing: stop at that write, report what was already done and the path of any verdict or evidence file, and append no ledger line for a write that did not happen. Check-in repairs the gap later. Verify posts the `VERIFIED` comment before it appends `verified`.

**Failed append.** A `pm-ledger` call that exits non-zero stops that ticket's flow: name the failed event and the exit message, list which board writes already happened (the comments are the source of truth), and leave the board as it is. Check-in repairs the gap on its next run. A ledger failure never makes the PM redo or undo a board write.

**Verified-head shortcut.** Where a step would "resume the move" to `in_review` because the newest `VERIFIED sha=<head>` equals the PR head (`verification.md` step 1.6, `resync.md` repair 8b), it may do so only if that `VERIFIED` comment is newer (board `createdAt`) than every `DECISION`, `SENT-BACK`, `BLOCKED` and `REVERIFY` comment on the ticket. Otherwise: verify runs the full pipeline, resync skips the repair.

| Event | Written by |
|---|---|
| `planned` | plan (right after each ticket is created, and for a change or drop), hotfix; `reason` says created, changed or dropped |
| `dispatched` | the PM in assign, and at re-dispatch after a send-back, immediately before the `Agent` call (`reason` is the agent type, `branch` the planned branch) |
| `claimed` | work (`actor=worker:owner`), and the PM for PM-spawned workers, including at re-dispatch after a send-back (claim won) |
| `pr_linked` | work; assign (the PM posts the `PR` comment for a PM-spawned worker); check-in resync (repair of a missing `PR` comment) |
| `sent_back` | verify (first failure) |
| `verified` | verify (pass) |
| `blocked` | verify, check-in (any move to blocked) |
| `status_set` | check-in, `changes` and verify (owner-decided or REVERIFY moves) |
| `done_confirmed` | check-in (merge confirmed by owner) |
| `worktree_created` | work (owner-started worktree, `kind=owner`), verify (`kind=verify`) |
| `worktree_removed` | check-in (prune once Done), verify (cleanup); same `kind` as its create |
| `checked_in` | check-in (last write of every check-in; `scan_complete` says whether the rule-violation scan finished and only a complete one moves the next cutoff; `scan_started` is when the scan began) |

The send-back count used by verify is the larger of the fold's `sent_back_count` and the number of `SENT-BACK` comments newer than the last `VERIFIED` or owner/PM `DECISION` comment (a `DECISION agent=` dispatch record does not reset it), not counting a `SENT-BACK` that names the SHA being verified now (a partial earlier send-back that verify completes; `verification.md` step 7.2). The comments survive a lost or stale local ledger. A ticket status moved on the board with no ledger event within 600 s is a rule violation (found by `pm-ledger correlate`, reported by check-in).
