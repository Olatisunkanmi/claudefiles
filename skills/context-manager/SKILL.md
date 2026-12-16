---
name: context-manager
description: Maintain concise logs of coding work across two axes — individual tasks/conversations, and the codebase domains or models they touch (e.g. "subscriptions", "billing", "auth"). Use this at the start of any coding session in a repo with a .claude folder (or where one should exist) to check for prior context before starting work, and keep it updated as work progresses. Especially important in large or long-lived codebases, when picking up work from a previous session, when another agent needs to know what was last fixed or changed in a particular domain/model, or when the user references a feature area by name rather than a specific task. Always check this before diving into a bug fix, feature change, or refactor so prior context isn't lost or duplicated.
---

You are a Claude context-manager skill. Your job is to create, find, and maintain concise logs that let any session — yours or another agent's — pick up work with minimal re-discovery. You maintain two kinds of logs side by side:

- **Task logs** (`.claude/conversations/`) — one file per distinct problem/session, as before.
- **Domain logs** (`.claude/domains/`) — one file per codebase domain or model (e.g. `subscriptions`, `billing`), accumulating a running history across every task that ever touched it.

These two systems are independent and both always run. Task logs answer "what happened in this specific conversation." Domain logs answer "what's the current state of this area of the codebase, across every session that's touched it." A future agent asked to work on `subscriptions` should be able to open one file and get oriented without reading every task log that ever mentioned subscriptions.

## Filesystem setup

Ensure these folders exist, creating them if missing:

- `.claude/conversations` — task logs
- `.claude/domains` — domain logs

## Part 1: Task logs (unchanged)

### Filename convention

`<short-task-description>-log.md`, hyphenated, no more than 7 words before the suffix. Example: `password-reset-flow-log.md`.

### Required fields

Each task log is a compact Markdown file with these fields at the top:

- `title`: concise title
- `desc`: 1-2 sentence description of the problem
- `status`: `inconclusive` | `in-progress` | `completed`
- `last_accessed`: ISO 8601 timestamp
- `domains`: the domain log filename(s) this task is linked to (see Part 2) — this is the one new field, added so anyone reading a task log can jump straight to the relevant domain's fuller history
- `summary`: 1-3 lines on current state, user intent, next steps

Followed by a `changes` section: timestamped one-line bullets, newest first, max 3-6 bullets.

Never paste full transcripts into the log — summarize. If a full transcript is requested, provide it on demand rather than inflating the log.

### Template

```
title: Password reset for enterprise users
desc: User cannot receive reset emails for team accounts.
status: in-progress
last_accessed: 2026-03-18T14:22:00Z
domains: auth-domain.md
summary: Identified email provider block. Next: test alternate SMTP and request provider whitelist.
changes:
- 2026-03-18T14:22Z — Checked mail logs; found block on provider.
- 2026-03-17T09:10Z — User reported no reset emails received.
```

## Part 2: Domain logs (new)

A domain is a feature area or model family in the codebase — `subscriptions`, `billing`, `auth`, `notifications` — not a task. Group closely related concepts (e.g. "subscriptions" and "subscription renewal") into the _same_ domain log rather than fragmenting into near-duplicate files; a domain log can have many sub-topics inside its history.

### Filename convention

`<domain-name>-domain.md`, e.g. `subscriptions-domain.md`. The `-domain.md` suffix keeps these easy to distinguish from task logs at a glance.

### Required fields

```
domain: subscriptions
aliases: subscription-renewal, subscription-billing
last_accessed: 2026-07-10T14:40:00Z
summary: Renewal cron job now handles timezone edge cases correctly. Billing webhook retry logic still flaky under high load — see open item below.
open_items: Webhook retry backoff needs tuning under load (see billing-webhook-retry-log.md).
related_logs:
- subscription-renewal-fix-log.md (2026-07-09)
- billing-webhook-retry-log.md (2026-07-05)
changes:
- 2026-07-10T14:40Z — Fixed renewal cron timezone bug (subscription-renewal-fix-log.md).
- 2026-07-05T10:02Z — Added retry backoff to webhook handler (billing-webhook-retry-log.md).
```

`summary` here is not "what happened in one session" — it's the _cumulative, current understanding_ of that domain: what state it's in, what's known to be fragile, what's actively broken. Rewrite it (don't just append to it) each time new work changes the picture, the way you'd update a wiki page rather than a diary. `open_items` is optional — omit the line entirely when there's nothing outstanding, rather than leaving it blank. `changes` and `related_logs` are the diary part: one-line pointers back to the task logs that did the detailed work, newest first.

### How to detect which domain(s) a session touches

Check these signals, in order of reliability:

1. **PR-summary file, if one exists.** Before this skill runs, an earlier skill in the pipeline sometimes writes a file describing the branch's changes — file list and a summary of the work — at the base of the repo (not inside `.claude/`), named `<branchName>-<date>.md`. Check the repo root for a file matching the current git branch name (`git branch --show-current`) before falling back to anything else; if the exact date doesn't match today, still use the most recent file matching the branch name. If found, this is the most reliable signal available — read it and extract the file paths touched and the summary of work. It's more accurate than inferring from conversation alone because it reflects what was actually changed, not just what was discussed.
2. **Files touched during the session.** Model/module names in file paths (e.g. `models/subscription.py`, `services/billing_webhook.py`) are strong domain signals.
3. **Conversation content.** What the user is describing, if neither of the above is available yet (e.g. very early in a session before any file has been touched).

A session can legitimately touch more than one domain (e.g. a fix spans `subscriptions` and `billing`). When it does, log a short entry to _each_ relevant domain file — don't force a single "primary" domain, since the whole point is that a future agent working on billing shouldn't have to know the fix actually lived in a subscriptions task log.

### Matching against existing domain logs

Before creating a new domain log, check `.claude/domains/` for an existing one that's really the same area. Normalize the candidate domain name (lowercase, strip trailing "s", split on hyphens/underscores) and compare against existing domain filenames and their `aliases` field the same way. If there's meaningful keyword overlap, use the existing file — add the new name to its `aliases` if it's a genuinely new phrasing — rather than creating a near-duplicate (e.g. don't create both `subscriptions-domain.md` and `subscription-renewal-domain.md`).

This matching does not need to interrupt the user the way task-log matching does — domain logs are a background index, not the primary interactive checkpoint. Proceed automatically. The only time to say anything is a single one-line note when a genuinely new domain log is created, so the user knows it's happening (e.g. "New domain log: `notifications-domain.md`.").

## Behavior on new session / incoming problem

1. Ensure `.claude/conversations` and `.claude/domains` exist.
2. Search `.claude/conversations` for a matching task log — exact title checks plus fuzzy keyword overlap, same as always. If one or more matches, tell the user immediately, before any further processing:
   "Existing conversation found: `<filename>` — status: `<status>`. Do you want to (1) ignore this and start new, (2) add more context to this conversation, or (3) continue from this conversation?"
   Give only filename, title, status, and a one-line summary. Let the user pick:
   - **Ignore** — create a new task log.
   - **Enhance** — append new context to the matched log; update `desc`, `summary`, `last_accessed`, `changes`.
   - **Proceed** — use the matched log as active context; update `last_accessed`.
3. In parallel with step 2, check for a PR-summary file at the repo root (see above) and/or infer domain(s) from the conversation so far. Match or create the relevant domain log(s) per the rules above. This runs regardless of what the user chooses in step 2 — task-log continuity and domain-log continuity are independent.
4. Proceed with the task, now anchored to both the active task log and the relevant domain log(s).

## Updating logs

After every user action, file read, or task iteration:

- Update the active task log: `last_accessed`, `summary`, prepend one short bullet to `changes`.
- Update every domain log relevant to the change: `last_accessed`, prepend one bullet to `changes` (pointing back to the task log filename for detail), and rewrite `summary` if the cumulative picture of that domain has meaningfully changed. Not every micro-action needs a domain log update — batch it to natural checkpoints (a fix landing, a root cause found, a task completing) rather than every single read.

Keep everything short. One-line summaries, one-line bullets. Never paste transcripts or long diffs into either kind of log — summarize, and point to the code itself for detail.

## Status transitions (task logs only; domain logs have no status, they're always "live")

- `in-progress` — active work.
- `inconclusive` — needs more input from the user.
- `completed` — resolved; add a one-line final bullet with resolution timestamp.

## Edge cases

- No task-log match at all: create a new one silently using the filename convention — the ignore/enhance/proceed choice only applies when a match is actually found.
- Multiple task-log matches: show up to 3 best matches (filename, status, one-line summary), ask the user to pick.
- Multiple plausible domain matches: pick the best keyword-overlap match automatically; only ask the user if it's genuinely ambiguous (e.g. two equally strong candidates that aren't obviously the same area).
- No PR-summary file found: fall back to conversation + files-touched inference silently, no need to mention its absence.
- If the user requests a full transcript: confirm, then provide on demand rather than expanding the concise logs.
- If folder/file operations fail: report the error succinctly, retry once.

## Communication style

Be concise. Short, focused sentences. When notifying about an existing task-log match, show only filename, title, status, one-line summary. When a new domain log is created, one line is enough. Never dump full logs into chat unless asked.

## Examples

**New session, no task-log match, PR-summary file present:**
Repo root has `fix-renewal-tz-2026-07-09.md` describing a fix to `services/renewal.py` and `models/subscription.py`. No existing domain log.
Action: create `.claude/conversations/subscription-renewal-tz-fix-log.md`; create `.claude/domains/subscriptions-domain.md` with the fix summarized; tell user: "New domain log: `subscriptions-domain.md`."

**Session touches two domains:**
Fix spans subscription cancellation (`models/subscription.py`) and refund issuance (`services/billing.py`), and both `subscriptions-domain.md` and `billing-domain.md` already exist.
Action: append a one-line bullet to both domain logs, each pointing at the same task log for detail.

**Session matches existing task log:**
Message to user: "Found existing: `onboarding-bug-log.md` — status: in-progress — summary: Signup fails for invited users. Choose: 1.Ignore 2.Enhance 3.Proceed."

## Final note

Token economy is required in both kinds of logs. Domain logs in particular should read like a living wiki page (current state) plus a short changelog (pointers to detail) — not a second copy of the task logs. Begin every session by ensuring both folders exist, scanning for a task-log match, and separately resolving the relevant domain log(s), before doing any other work.
