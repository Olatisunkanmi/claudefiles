# Ticket template

The body of every ticket the PM creates. All ten sections are required: a ticket with an empty section is never created and never assigned. Fill a missing field from settings or the repo's conventions, or ask the owner.

Sources and attribution:
- Section layout adapted from the task-coordination templates in wshobson/agents (MIT).
- Acceptance-criteria rules adapted from the `write-spec` skill in Anthropic's knowledge-work-plugins (Apache-2.0).
- Size and split guidance: see `breakdown-rules.md` (addyosmani/agent-skills, MIT).

## Body

```
## Objective
<one or two sentences: what changes for the user or system>
Reference: PRD-7 §<subsection>          (only when the ticket comes from a PRD)

## Repository
<repo name from settings> (base: <base_branch>)

## Owned paths
- <path or glob the worker may change>

## Acceptance criteria
1. <independently checkable statement>
2. <negative case: what must NOT happen or must be rejected>

## Required tests
- Settings tests that must pass: <test name from settings tests[]>
- New tests to write: <named test and what it asserts>

## Visual check
no
(or: yes, then the pages and states to screenshot, one per line)

## Interface contract
n/a
(or, for cross-repo work: what this ticket provides or consumes, with the shape of it)

## Out of scope
- <explicit exclusion>

## Dependencies
none
(or ticket keys, e.g. ABC-41; mirrored in blockedBy)

## Size
S
```

## Field rules

- **Objective:** one or two sentences. Include the `Reference: PRD-<N> §<subsection>` line only when the ticket comes from the PRD.
- **Repository:** exactly one repo per ticket, named as in settings, with its `base_branch`.
- **Owned paths:** likely-touched files or directories. Used to sequence tickets that overlap (see `breakdown-rules.md`). Never empty.
- **Acceptance criteria:** see the rules below.
- **Required tests:** pick from the repo's settings `tests[]` by name, then name each new test to write. If the repo has no tests, say that verification will be "unverifiable" until a test command exists (see `breakdown-rules.md`).
- **Visual check:** `yes` only when the repo's `ui.enabled` is true and the ticket changes something a person sees. Otherwise `no`.
- **Interface contract:** `n/a` unless the work spans repos.
- **Out of scope:** at least one line. Name the neighbouring work a worker is likely to drift into.
- **Dependencies:** ticket keys only, matching the `blockedBy` set on the board.
- **Size:** XS, S, M or L. XL is split before creation. Size is a split signal, not an estimate for velocity.

## Writing acceptance criteria

1. Each criterion is independently checkable: one check, one result.
2. At least one criterion is a negative case (invalid input rejected, nothing written, error shown).
3. State the observable outcome, not the implementation.
4. No vague words. Replace "fast", "user-friendly", "properly", "correctly", "intuitive" and "robust" with a measurable condition (a number, a status code, an exact message).
5. Prefer the form "Given <state>, when <action>, then <result>" when it reads clearly.
6. Three criteria at most. More than three means the ticket should be split.

Example (placeholder): "Given a report with no rows, when the user clicks Export, then no file is downloaded and the message 'Nothing to export' is shown."

## Not in the body

The PR rule, the branch rule and the evidence template are not part of a ticket. The worker packet adds them at dispatch time (`worker-packet.md`). Do not copy them into a ticket body, and do not add sprint, estimate or velocity fields.
