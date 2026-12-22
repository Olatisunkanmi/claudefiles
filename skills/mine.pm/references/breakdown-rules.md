# Breakdown rules

How `plan` turns a feature into tickets. Fields of each ticket: `ticket-template.md`.

Sources and attribution:
- Vertical slicing, sizing table and split heuristics adapted from the planning-and-task-breakdown skill in addyosmani/agent-skills (MIT).
- Owned paths and interface-contract tickets adapted from the task-coordination-strategies skill in wshobson/agents (MIT).
- Acceptance-criteria rules adapted from the `write-spec` skill in Anthropic's knowledge-work-plugins (Apache-2.0).

## Vertical slices

Cut by user-visible behaviour, not by layer. Each ticket delivers a thin working path through every layer it needs (data, logic, interface), so it can be verified on its own.

- Right: "Export a report as CSV" (storage query, endpoint, button).
- Wrong: "Add export table", then "Add export endpoint", then "Add export button".

A horizontal ticket is acceptable only for a shared prerequisite that several slices consume (a contract, a migration, test setup). Mark it as a dependency of those slices.

## Sizing

| Size | Meaning | Action |
|---|---|---|
| XS | One file, a few lines | Keep; consider folding into a neighbour |
| S | One component or endpoint, 1-2 files | Keep |
| M | One feature slice, 3-5 files | Keep |
| L | Several files, one subsystem | Keep only if it passes the split checks below |
| XL | More than that, or several subsystems | **Split before creating** |

Size is a signal about how much to split. It is not an estimate and feeds nothing else.

## Split heuristics

Split a ticket when any of these is true:

- It needs more than 3 acceptance criteria.
- Its title contains "and" joining two outcomes.
- It touches more than one subsystem.
- Its owned paths cannot be listed in a few lines.
- Two parts could be verified separately.

## Cross-repo features

A feature spanning repositories becomes one ticket per repository.

1. Name the shared contract (an API shape, an event, a schema, a file format).
2. If the contract does not exist, create a contract ticket first, in the repo that owns it. Its acceptance criteria are the contract itself, written with exact field names and types.
3. Each consuming ticket sets `## Interface contract` to what it provides or consumes, and lists the contract ticket under `## Dependencies`.
4. A ticket never changes two repos.

## Owned paths and sequencing

Every ticket lists its owned paths. Compare them across all tickets in the plan and across open tickets on the board in the same repo.

- Paths that overlap: sequence the tickets with `blockedBy`, so only one worker touches those paths at a time. The later ticket waits on the earlier one.
- Disjoint paths: leave the tickets independent so they can run in parallel.
- Keep the dependency graph wide and shallow. Prefer many independent slices over one long chain. If a chain is longer than three, check whether a contract ticket could break it.
- Overlap found after tickets exist is a `conflict` Block (see `state-machine.md`), not something to fix silently.

## Required tests

For each ticket, choose from the repo's settings `tests[]`:

1. Name every settings test the change could affect. Honour each test's `requires`: note it in the ticket if a service must be running.
2. Add named new tests for each acceptance criterion, including the negative case.
3. Repo with `tests: []`: the ticket must say that verification will be "unverifiable" until a test command exists. Propose a setup-tests ticket for that repo first, and make the feature's tickets depend on it. Tell the owner; do not hide it.

## Visual check

Set `Visual check: yes` only if the repo's `ui.enabled` is true and the ticket changes a visible state. List each page and state to capture. Otherwise `no`.

## Checks before the outline

Before showing the outline, every ticket must pass:

- All ten template sections filled.
- At most 3 acceptance criteria, including a negative case, with no vague words.
- One repo, one subsystem, size XS-L.
- Dependencies consistent with owned paths.
