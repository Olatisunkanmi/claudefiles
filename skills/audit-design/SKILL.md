---
name: audit-design
description: 'Use when the user says: "audit the design against what the app does", "does this UI actually serve the product", "correlate design with the app''s purpose", "business-fit design audit", "does the design match what this app is for". Runs i-audit''s UI-quality scan, then adds a task-fit layer that checks whether design decisions actually serve the app''s real users and workflows.'
user-invocable: true
---

Two different questions get asked about a UI: "is this well-built?" and "is this the right thing to have built?" `/i-audit` answers the first — accessibility, performance, theming, responsive, AI-slop. This skill answers the second: does the design, screen by screen, actually serve what this specific application does for its specific users? A pixel-perfect, WCAG-AA, beautifully-themed screen can still be the wrong screen if it buries the one action a user needs mid-crisis, or applies a domain metaphor inconsistently, or merges concerns the business context says are separate.

Run both. The UI-quality layer catches craftsmanship defects. The task-fit layer catches design decisions that are polished but wrong.

## MANDATORY PREPARATION

1. **Business/user context** — read `design/context.md`, `.impeccable.md`, or `design/direction.md`, in that order. This is the load-bearing input for the whole task-fit layer: it should describe who uses the app, what they're trying to do, the aesthetic direction, and concrete constraints.
   - **If none exists**: don't block. Fall back to reading `README.md`, `package.json` (name/description), and the top-level app entry/routes to infer purpose and user flows from the code itself. Mark every task-fit finding in the report as **lower-confidence — inferred from code, not authored context** and recommend running `/i-teach-impeccable` to establish real context.
2. **What the app does** — read `README.md` and skim the route/page structure (or equivalent entry points) to build a concrete list of the app's core user tasks and personas, distinct from what's in design/context.md if that file is thin on this. You need a task list before you can evaluate fit against it.
3. **Anti-pattern reference** — read `~/.claude/skills/i-frontend-design/SKILL.md` and its [anti-patterns reference](../i-frontend-design/reference/anti-patterns.md).
4. **Visual/live evidence** — check `.claude/audits/product-grounding.md` and `.claude/audits/screenshots/current/`. If both exist and are recent, use them as ground truth for task-fit judgments (hierarchy, reachability, "can this be done in one glance") instead of inferring from code. If missing or stale, don't drive Playwright yourself here — invoke the `audit-design-live` skill (Skill tool, `skill: audit-design-live`) to produce them in a token-budgeted subagent run, then continue. If the user explicitly wants a code-only pass (e.g. no dev server available), proceed without it and mark task-fit findings **lower-confidence — inferred from code, not observed live**.

This is a read-only diagnostic. Never fix issues here — document them and route to the modification skill that fixes them.

---

## Layer 1 — UI Quality

Invoke the `i-audit` skill (Skill tool, `skill: i-audit`) to produce the baseline diagnostic: accessibility, performance, theming, responsive design, and the anti-patterns verdict. Carry its findings forward into this report's UI Quality section rather than re-deriving them — don't duplicate that scan by hand.

## Layer 2 — Task Fit (the correlation layer)

For each core task/persona identified in preparation, walk the actual screen(s) that serve it and evaluate:

1. **Reachability vs. urgency** — does the design put time-critical or high-frequency actions within the number of steps/glances the context implies? A task described as "needs to happen fast, customer is on the phone" that requires four clicks and a scroll is a task-fit failure, independent of how clean those four screens are.
2. **Concern separation** — if the context describes multiple distinct jobs-to-be-done through the same surface (e.g., different roles, different urgency tiers, different mental modes), check whether the IA actually separates them (distinct menu sections, distinct views) or silently stacks them into one long page/flow.
3. **Domain-metaphor fidelity** — if the context defines an aesthetic direction or domain metaphor (a named visual movement, a signature component, specific data-type-to-treatment rules), spot-check whether the screens that matter most for the core tasks actually execute it, or whether the direction was applied to some screens and drifted/reverted on others.
4. **Constraint adherence** — cross-check the "Concrete Constraints" (or equivalent) section of the context file against the real screens: token usage, component reuse (e.g., a signature status component used everywhere status appears, not reinvented), typography rules for specific data types, spacing/radius rules, scoping rules (which surfaces are in scope for a themed treatment and which are deliberately left alone).
5. **Hierarchy vs. task priority** — does what's visually loudest on each screen match what that persona actually needs first, per the context? A KPI glanced at occasionally shouldn't out-compete the search box used every call.

Where the design gets this right, say so explicitly — a task-fit audit that only lists failures is as useless as one that only lists successes. Note when a specific decision (a component, a layout choice, a scoping boundary) is clearly there *because* of a named business need — that's a positive finding worth preserving through future redesigns.

For each finding, capture: the task/persona it affects, the screen(s)/file(s) involved, fit assessment (Strong / Partial / Weak), the evidence (what you saw, quoting the relevant context.md line if there is a direct contradiction), impact, and a recommendation. Route the recommendation to a modification skill using the same table `/i-audit` uses (`/i-arrange` for hierarchy/IA, `/i-colorize` for palette, `/i-normalize` for drift from documented tokens/constraints, `/i-onboard` for first-run gaps, etc.) — task-fit findings usually route to `/i-arrange` or `/i-normalize` more often than the others, since they're about structure and constraint adherence rather than raw polish.

---

## Generate Report

Write to `.claude/audits/design-audit-YYYY-MM-DD.md`:

### Verdict
One line: does this design serve what the application actually does? Lead with this, not with the UI-quality score — a technically-excellent UI that fails its core tasks is still a failing audit.

### Business Context Summary
Recap the personas/tasks/direction this audit correlated against, and where they came from (authored `design/context.md` vs. inferred from code — flag confidence accordingly).

### Task-Fit Findings (primary section)
One subsection per core task/persona: Task → Relevant Screens → Fit (Strong/Partial/Weak) → Evidence → Recommendation → Suggested command.

### UI Quality Findings
Carried from the `i-audit` layer, same severity structure it produces (Critical/High/Medium/Low), condensed — link back to running `/i-audit` directly for full detail rather than re-printing everything.

### Anti-Patterns Verdict
Carried from the `i-audit` layer.

### Systemic Patterns
Recurring issues that span both layers — e.g., "the ink-stamp component is used correctly in Admin but reinvented as a colored pill in three MyAccount screens" is both a constraint-adherence and a normalize-worthy finding.

### Positive Findings
Both layers — craftsmanship wins and task-fit wins, called out separately since they route to different audiences (design system vs. product).

### Recommendations by Priority
1. **Immediate** — task-fit Weak findings on high-frequency/high-urgency tasks, and any Critical from the UI-quality layer. These are equally urgent: a broken core task and a WCAG-A violation both block real usage.
2. **Short-term** — task-fit Partial findings, High-severity UI issues.
3. **Medium-term** — constraint/drift cleanup, Medium UI issues.
4. **Long-term** — Low-severity polish.

### Suggested Commands for Fixes
Group by skill, merging both layers' routing.

## Completion

After writing the report, summarize in conversation:
1. **Verdict** — does the design serve what the app does, one line
2. **Top task-fit findings** — the 2-3 most important mismatches between design and actual use
3. **Top UI-quality findings** — from the i-audit layer
4. **Suggested next step** — which modification skill to run first, and why that one before the others
