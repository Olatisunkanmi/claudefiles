---
name: audit-design-live
description: 'Use when the user says: "audit the live app", "ground this in the running product", "playwright audit design", "mcp audit design", "does the live app actually match the design", "walk the running app and check design fit", "refresh the product grounding". Drives the running app via Playwright MCP to produce a real, observed grounding of the product — screenshots plus a distilled facts doc — that `/audit-design` and other skills read instead of inferring everything from code. Token-budgeted: the entire browser walkthrough runs inside one subagent so raw snapshots/screenshots never enter the main conversation.'
user-invocable: true
---

`/audit-design` correlates design against *documented* intent (`design/context.md`, README) and code. That's an inference, not an observation — the running app can drift from both without anyone noticing. This skill closes that gap: it actually drives the app with Playwright MCP and writes down what's really there, so this skill and every skill after it has a grounded, observed understanding of the product instead of a code-inferred one.

**This is the expensive tool in the toolbox.** Playwright MCP responses (accessibility snapshots, screenshots) are large and cost real tokens. Every rule below exists to keep that cost bounded. Do not skip the budget section.

## Step 0 — Reuse before you re-drive the browser

Check `.claude/audits/product-grounding.md` for its `updated_at`. If it exists and the user hasn't said the app changed or asked to refresh, **stop here** — tell the user you're reusing the existing grounding from that date, show them the path, and skip straight to whatever downstream task needed grounding (e.g. hand it to `/audit-design`). Re-driving the browser for facts you already wrote down is the single most avoidable token cost in this skill. Only proceed past this step on first run, on explicit refresh request, or if the file is missing/clearly stale (app code changed since `updated_at`).

## Step 1 — Build the task list (no browser yet)

Same extraction `/audit-design` does, done here so the walkthrough has a fixed, minimal itinerary instead of open-ended crawling:

1. Read `design/context.md` (or `.impeccable.md` / `design/direction.md`) for personas and their core tasks. Fall back to `README.md` / routes if none exists.
2. For each core task, resolve: task name, persona, the entry route/URL, and the minimum interaction needed to reach the screen that matters (e.g. "log in as admin, open pending payments" — not "explore the whole admin console").
3. Resolve the base URL: check `.env`/`.env.example`/`vite.config`/README dev command. If it's not discoverable, ask the user rather than guessing.
4. Resolve test credentials the same way (`.env.example`, README setup steps, seed data). **Never fabricate credentials or use anything that looks like a real secret.** If a flow needs auth and no test credentials are discoverable, ask the user, or skip that task and say so in the report — don't invent a login.

This produces a short, fixed itinerary: N tasks, each with one route and one minimal interaction path. That itinerary is the token budget's scope boundary — nothing outside it gets visited.

## Step 2 — Token Budget (hard rules for the walkthrough)

1. **One subagent, one browser session, everything isolated there.** Dispatch a single foreground `general-purpose` Agent to run the entire walkthrough. Its prompt must include: the base URL, the itinerary from Step 1, credentials, and this whole budget section verbatim. Raw Playwright output (accessibility trees, base64 screenshots) must never be returned to the parent conversation — the subagent writes them to disk and returns only a short summary (<300 words) plus the file paths.
2. **Snapshot for structure, screenshot for evidence — not both by default.** Use `browser_snapshot` (text accessibility tree) to confirm a task's critical element exists and is reachable — it's cheap. Reserve `browser_take_screenshot` for the one "hero" view per task that will actually anchor a design/task-fit finding. Do not screenshot every route "just in case."
3. **Cap: one screenshot per task, not per route.** If a task spans multiple screens, screenshot only the one screen where the task's success or failure is visible.
4. **No exhaustive breakpoint sweeps.** Resize to a single mobile width (375px) only for the one screen most likely to have responsive issues (densest table/form, or one already flagged by a prior `/i-audit` run) — not every screen at every breakpoint.
5. **No console/network inspection by default.** Only call `browser_console_messages` or `browser_network_requests` if something visibly broke during the walkthrough and needs a root cause — not as a blanket health check (that's `browser-qa-agent`'s job, not this skill's).
6. **No exploratory clicking.** Follow the minimal interaction path from Step 1 exactly. Don't wander into settings, footers, or unrelated routes because they're there.
7. **Close the browser** (`browser_close`) when the itinerary is done, before writing the report.

If the itinerary has more than ~8 tasks, tell the user the walkthrough will be split into batches (separate subagent calls) rather than silently running one very long session — long sessions are where token cost actually blows up.

## Step 3 — Dispatch the subagent

Launch one `general-purpose` Agent (foreground — the parent needs its result before writing anything) with a self-contained prompt covering:
- The base URL and how to reach the dev server (start it first if it's not already running, per the project's dev command — check, don't assume it's up).
- The full itinerary from Step 1, one line per task: task name, persona, route, minimal interaction, and what "success" looks like for that task.
- The token budget rules from Step 2, verbatim.
- The exact Playwright MCP tool names available in this environment (look them up via `ToolSearch` if not already loaded — names are typically `mcp__playwright__browser_navigate`, `browser_snapshot`, `browser_take_screenshot`, `browser_click`, `browser_type`, `browser_fill_form`, `browser_resize`, `browser_close`, etc., but confirm the actual prefix rather than assuming).
- The required output: for each task, one entry in `.claude/audits/product-grounding.md` with — Task, Route, **Observed** (what the snapshot actually showed: real copy, real states, real structure — not what the code says it should show), Screenshot path (if one was taken), and any obvious defect noticed in passing (broken layout, error state, console error visible on screen). Save screenshots to `.claude/audits/screenshots/current/<task-slug>.png`.
- Instruction to overwrite `.claude/audits/product-grounding.md` with an `updated_at` timestamp at the top, and to return only a short summary + file paths as its final message — not the raw walkthrough transcript.

## Step 4 — Merge into a report

Read the (small) `product-grounding.md` the subagent wrote — don't re-run any Playwright tools in the parent context. Using it, write `.claude/audits/design-audit-live-YYYY-MM-DD.md`:

### Verdict
Does the live app match what `design/context.md`/README claim it does, one line.

### Grounding Summary
Table: Task → Route → Observed vs. Documented → Match (Confirmed / Drifted / Broken).

### Drift Findings
For every task where the live app didn't match the documented design or the code's apparent intent — this is the reason this skill exists. Route each to the relevant modification skill (`/i-arrange`, `/i-colorize`, `/i-normalize`, etc.) same as `/audit-design`.

### Defects Noticed
Anything visibly broken during the walkthrough, even if outside a specific task (report it, don't chase it further — that's `browser-qa-agent`'s job if it needs a full QA pass).

### Suggested Next Step
If a full task-fit + UI-quality audit hasn't been run yet, point to `/audit-design` — it will find and use `product-grounding.md` and the fresh screenshots instead of re-inferring from code, since both are now grounded in what actually renders.

## Completion

Summarize in conversation: verdict, top 2-3 drift findings, where the grounding doc and screenshots live, and confirmation that this was a single-subagent run (i.e. the walkthrough's raw output stayed out of the main context).
