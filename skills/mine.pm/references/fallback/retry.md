# Retry / send-back findings (fallback)

Used by `verify` only when `~/.claude/skills/mine.orchestrate/retry-prompt.md` is absent. Adapted from mine.orchestrate's `retry-prompt.md` (same claudefiles repo), in ticket terms. **Sync:** when that prompt changes materially, review this copy.

The orchestrate original is written for the reworking worker. The PM uses it to word the `SENT-BACK` comment, so the worker gets findings it can check instead of orders it must obey.

## What the SENT-BACK comment must hold

1. The PR head SHA that failed.
2. Each finding on its own numbered line: severity (CRITICAL, HIGH, FAIL), the criterion or check it breaks, the evidence (`file:line`, test name, command and exit code, or screenshot path) and the fix asked for.
3. A closing line: "Verify each finding against the code before changing anything. If a finding is wrong, say so in the PR and cite the code that contradicts it. Fix what is broken; do not expand scope or add abstractions nobody calls."

## Stance for the reworking worker (include in the dispatch prompt)

- Read every finding in full first. For each: READ it, VERIFY it against the actual code, EVALUATE the suggested fix, then IMPLEMENT or PUSH BACK with a reason.
- Do not accept a finding as correct without checking, and do not answer with agreement before checking.
- YAGNI: grep for any suggested helper or abstraction; skip it if nothing else would call it.
- Order: CRITICAL and HIGH before the rest; small and local before cross-cutting.
- Do not redo passing work. Push new commits to the same branch; never force-push.
- If a finding cannot be resolved (architecture, missing dependency), stop and say so plainly; do not produce the same broken result.
