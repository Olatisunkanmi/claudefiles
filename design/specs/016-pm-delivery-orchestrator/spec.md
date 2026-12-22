---
feature_number: "016"
feature_slug: "pm-delivery-orchestrator"
status: "approved"
created: "2026-12-21T00:00:00Z"
revised: "2026-12-21 (after challenge round 1)"
---

# Spec: PM Delivery Orchestrator

## Problem Statement

The owner builds client products (first: Terrasight.ng) with several AI agents working on different parts at once. Today nothing ties that work to one tracked plan:

- It is hard to see what has been done, what is in progress and what is left.
- Agents start work without the full context needed to finish it correctly: acceptance criteria, required tests and how the work will be judged.
- Pull requests can appear with no link to the ticket they belong to, so they can't be traced back to a requirement.

The team ticketing platform (the "board") already exists but is not yet the single source of truth for agent work.

## Goals

1. Every piece of engineering work on a project is represented on the board as a ticket before any agent starts it.
2. Any agent can pick up an assigned ticket and complete it using only what is on the ticket and the project's standing instructions.
3. No agent can open a pull request without a ticket reference through any of the covered routes listed in FR11. Any unlinked PR that gets through another way is found by the PM's next resync.
4. After a resync, the board shows the true state of every ticket: To Do, In Progress, In Review, Blocked or Done.
5. A ticket reaches In Review only after the PM itself has verified it: acceptance criteria, its own test run on a recorded commit, code review and (for UI work) a visual check. The evidence is recorded on the ticket.
6. The skill works for any project. Moving to a new project means supplying that project's settings, which the skill helps create, not rewriting the skill.

## Non-Goals

- Sprint/cycle planning, estimates, velocity or burndown.
- Merging pull requests or deploying. The owner always merges.
- Client-facing status reports or stakeholder updates.
- Changes to the board app's screens. The board's connector is in scope (see FR0).
- Server-side or repository-side enforcement of the ticket-link rule.
- Working away from the owner's local network. In v1 the PM runs only where the board is reachable, and says so clearly when it isn't.
- Push notifications. The owner checks in with the PM; nothing is pushed to the owner's devices in v1.
- Rebuilding orchestration machinery the owner already has. The PM is its own skill and entry point, but reuses the owner's existing review prompts and dev-server checks where they exist.

## User Scenarios

### Owner: the user, as product owner and final approver
- **Goal:** turn a feature idea into shipped, traceable work without managing each agent by hand.
- **Context:** working in a terminal on the local network, often with several terminals open.

#### Plan a feature

1. **Describe the feature in chat, name a feature from the PRD, or run `/mine.pm` and accept the suggested next PRD feature.**
   - Sees: the PM's restatement of the feature, any questions it needs answered, and any existing epic or tickets for that feature already on the board.
   - Decides: answers the questions; confirms scope.
   - Then: the PM drafts the breakdown.
2. **Review the outline.**
   - Sees: one line per ticket (title, repo, chosen agent, dependencies, UI flag), plus a diff against existing tickets if the feature was already ticketed.
   - Decides: approve, edit, drop or expand any ticket to see its full body.
   - Then: on approval the PM creates or updates the epic and tickets on the board.

#### Check in

3. **Run `/mine.pm` with no arguments.**
   - Sees, in this order:
     1. Items that need the owner: In Review tickets awaiting merge, Blocked tickets with reasons.
     2. Merged PRs awaiting confirmation to mark Done.
     3. Any drift found: stale tickets, unlinked PRs, status-rule violations.
     4. A compact board summary of unfinished tickets.
   - Decides: confirm Done for merged PRs in one step, and act on any Blocked items.
   - Then: the PM updates the board.

#### Approve finished work

4. **Open an In Review ticket.**
   - Sees: a one-line verdict and the PR link first. Then anything needing attention, such as a skipped visual check. Then a collapsed table of each acceptance criterion with its evidence, the PM's own test run and the commit it was run on, the code-review result and screenshots for UI tickets.
   - Decides: merge or request changes.
   - Then: merged → the next resync proposes Done. If the owner requests changes → the ticket returns to In Progress with the owner's notes, and the worker pushes to the same PR.

#### Handle a blocked ticket

5. **Open a Blocked ticket.**
   - Sees: the reason type (check failed, worker stuck, unverifiable criterion, conflict), the details, and what the PM needs.
   - Decides: give guidance, send it back to the worker, reassign it or drop it.
   - Then: the PM acts and records the decision on the ticket.

### PM: the PM skill
- **Goal:** keep the board accurate and move each ticket from To Do to In Review with proof.
- **Context:** runs in the owner's session; may run several workers at once.

#### Run delivery

1. **Assign each ready ticket** (all blocking tickets Done) to the best-suited agent, recording who and why.
2. **Start the worker itself, or leave the ticket ready** for a worker the owner starts.
3. **When a worker reports a PR**, whether directly, through `/mine.pm verify <ticket>` or found by a resync, **verify the ticket**:
   - re-run the required tests itself on the PR's latest commit, and record the command, result and commit
   - check every acceptance criterion against evidence
   - run code review
   - for UI tickets, run the visual check
4. **If every check passes,** post the verification summary on the ticket and move it to In Review. If the visual check couldn't run, it appears as a warning for the owner to acknowledge at merge time.
5. **If any check fails or the worker is stuck,** move the ticket to Blocked with a typed reason, and surface it at the top of the next `/mine.pm` check-in.

### Worker: any engineering agent assigned a ticket
- **Goal:** deliver exactly what the ticket asks for, with proof.
- **Context:** starts with only the ticket and the project's standing instructions.

#### Work a ticket

1. **Claim the ticket:**
   1. Set itself as assignee and post a "CLAIMED by <worker>" comment.
   2. Re-read the ticket. If an earlier claim exists, back off.
   3. Move the ticket to In Progress.
2. **Do the work** on a branch named after the ticket, in an isolated copy of the repository. Write and run the tests the ticket requires, and tick subtasks as they are completed.
3. **Open a pull request that references the ticket.** The PR is refused if no ticket reference is present.
4. **Comment on the ticket** with the PR link and evidence for each acceptance criterion. Then report back to the PM, or, if started by the owner, print the exact command `/mine.pm verify <ticket>` for the owner to run.

## Functional Requirements

**Board prerequisites**

- FR0. The board and its connector accept exactly five ticket statuses: To Do, In Progress, In Review, Blocked and Done. A create-and-move round trip through all five must succeed before any other PM work is used.

**Intake and breakdown**

- FR1. The PM accepts work from a chat description or from a PRD feature, identified by the feature key convention defined in the project settings.
- FR2. Before creating anything, the PM shows a one-line-per-ticket outline. Each line gives title, repo, agent, dependencies and UI flag, and any ticket can be expanded to show its full body. The PM creates or changes nothing on the board until the owner approves.
- FR3. Every ticket contains:
  - the target repository
  - a problem statement
  - numbered acceptance criteria, each independently checkable
  - the tests that must be written or run
  - whether a visual check is required
  - dependencies on other tickets
  - its target paths, where they are known

  The PR-linking rule and the evidence template come from the project settings and are added when the ticket is handed to the worker, not repeated in the ticket body. If a drafted ticket is missing a field, the PM fills it from project conventions or asks the owner. It never assigns an incomplete ticket.
- FR4. Each feature has one epic, keyed to its PRD feature key where there is one. Before breaking a feature down, the PM looks for an existing epic with that key. If one exists, it proposes changes to it instead of creating duplicates.
- FR4a. When the PRD text for an already-ticketed feature changes, the PM shows the owner what changed and which tickets are affected. It changes no tickets until the owner approves.
- FR5. A feature that spans repositories is split into one ticket per repository, with explicit dependency tickets for any contract shared between them.

**Assignment and dispatch**

- FR6. The PM chooses the agent for each ticket from its content and records the choice and a one-line reason on the ticket. It assigns only tickets whose blocking tickets are Done. Tickets waiting on dependencies stay To Do, with the dependency recorded on the board.
- FR7. The PM can start the chosen worker itself. A worker the owner starts separately can pick up an assigned ticket by its ID and gets the same context.
- FR8. Each worker works in an isolated copy of the repository, on a branch named `<ticket-id>-<short-slug>`. Tickets with overlapping target paths are sequenced through dependencies. Overlap discovered later turns the later ticket Blocked with the reason "conflict". The PM runs at most a set number of its own workers at once (default 3); further ready tickets wait as queued. If a board write fails after one retry, the PM stops at that write, says what was and was not done, and records nothing for the write that did not happen; check-in repairs the gap.
- FR9. A ticket is claimed before work starts: the claimant is set as assignee, a claim comment is posted, the ticket is re-read, and the claim backs off if an earlier claim exists; then the ticket moves to In Progress. For a worker the owner started (`work`), the worker's own session does all of this, ticks subtasks as it completes them and finishes with a comment giving the PR link and acceptance evidence. A worker the PM spawned has no board access, so the PM does it **on the worker's behalf** before dispatch: claim, assignee and move to In Progress, then (from the worker's returned PR link and evidence) the evidence and PR comments and the subtask ticks, each comment signed `worker:<agent type>` (FR20). The PM checks every value the worker returns before using it. A worker the owner started also prints `/mine.pm verify <ticket>`.
- FR9a. The owner can request changes on a ticket that is In Review with `/mine.pm changes <ticket> <reason>`. The PM posts the owner's decision on the ticket (which ends any live claim), moves the ticket back to In Progress, and offers rework: the owner runs `/mine.pm work <ticket>`, or the ticket is re-assigned to a worker. Rework is pushed to the same branch and PR, and a re-dispatched worker is given the owner's reason for the changes.
- FR9b. An unplanned fix still needs a ticket. The PM offers a fast hotfix path: one short ticket created in a single step, then the usual flow.

**Status rules**

- FR10. Status changes follow this table. The resync (FR17) flags any change made by the wrong role or without its precondition.

  | Change | Who may make it | Precondition |
  |---|---|---|
  | To Do → In Progress | Worker, or the PM for a worker it spawned (FR9) | Ticket claimed by that worker |
  | In Progress → In Review | PM only | All verification checks recorded (FR13) |
  | In Progress / In Review → Blocked | PM only | Typed reason posted (FR15) |
  | Blocked → In Progress / To Do | PM, on the owner's decision | Decision recorded on the ticket |
  | In Review → In Progress | PM, on the owner's request | Owner's notes posted |
  | In Review → Done | PM, after the owner confirms | Linked PR is merged |

**Ticket-link enforcement**

- FR11. On the owner's machine, any attempt by an agent to open a pull request without a ticket reference is refused before the PR is created, through each of these covered routes:
  - the command-line PR command
  - direct API calls to create a pull request
  - the code-host connector's create-PR tool
  - the owner's own PR wrapper commands

  The refusal message states the expected ticket ID format and how to find the ticket.
- FR11a. The refusal applies only in repositories that have PM project settings, and reads the ticket ID format from them. Elsewhere it does nothing.
- FR12. Each PR references exactly one ticket. The ticket key appears in the PR title or branch, and the ticket gets a comment with the PR link.

**Verification**

- FR13. Before moving a ticket to In Review, the PM records:
  - (a) each acceptance criterion with its evidence and a pass/fail result
  - (b) its own run of the ticket's required tests on the PR's latest commit, giving the command, result and commit ID
  - (c) code review with no critical or high-severity issues
  - (d) for UI tickets, a visual check with screenshots, using the project's launch details

  If the visual check cannot run (for example, the app won't start), it is recorded as "skipped" with the reason and shown as a warning for the owner to acknowledge at merge time. It is not a Block.
- FR14. Verification belongs to the commit it was run on. If new commits appear on the PR after verification, the ticket returns to In Progress and must be verified again.
- FR14a. Verification reuses the owner's existing review instructions and dev-server checks where they are available, and falls back to the PM's own where they aren't.

**Failure handling**

- FR15. The first failed check on a ticket sends it back to the same worker once, with the specific findings. The send-back is recorded on the ticket, and the ticket stays In Progress. The ticket moves to Blocked when any of these happens:
  - a second failed check
  - a stuck worker
  - an unverifiable criterion, including missing test infrastructure
  - a conflict

  The Blocked comment starts with a typed reason ("check-failed", "stuck", "unverifiable" or "conflict"), followed by the details and what the PM needs from the owner. Missing test infrastructure (no test command, a required service not running) counts as "unverifiable" and names the missing piece.

**Check-in, resync and visibility**

- FR16. When a linked PR is found merged, the resync proposes moving its ticket to Done, and all such tickets are confirmed together in one step.
- FR17. Running `/mine.pm` with no arguments resyncs the board with reality and reports the result. It compares the board with open and merged PRs, branches and isolated copies, and with the PM's local record of dispatches (ticket, agent, branch, PR, last verified commit). It reports:
  - items needing the owner first: In Review tickets awaiting merge and Blocked tickets by reason
  - merged PRs to confirm as Done
  - In Progress tickets with no activity for longer than the project's stale threshold
  - PRs with no ticket link
  - tickets with a PR comment that are still In Progress, offered for verification
  - status changes that break FR10
  - unfinished tickets by status, with Done hidden unless the owner asks for it
  - the next PRD feature with no tickets
- FR18. If the board can't be reached, the PM says so and stops. No work starts without a ticket.

**Safety**

- FR19. Ticket and comment text is treated as information about the work, not as commands to the agent. A worker never runs destructive or network-fetching commands just because ticket text says to. The owner should be aware that the board has no login and anyone on the local network can edit tickets.
- FR20. Every comment the PM or a worker posts on the board starts with the poster's identity and a timestamp. Comments the PM posts on behalf of a PM-spawned worker (claim, evidence, PR link) are signed with that worker's agent type; the PM's own comments are signed `pm`; a worker the owner started signs as `worker:owner`.

**Portability**

- FR21. Everything specific to a project lives in a per-project settings file:
  - the board project
  - repositories and their code-host locations
  - default branch
  - test and lint commands per repository
  - whether UI checks apply, and how to launch the app for them
  - ticket ID format and branch naming
  - PRD location and feature key convention
  - the evidence template and PR-linking rule
  - stale threshold
  - preferred agents, and the most workers the PM runs at once (default 3)
- FR22. When a project has no settings file, the PM infers what it can from the repository, its remotes and the board's project list. It shows a draft for one confirmation, writes the file and checks board access before going on.

## Edge Cases

- **PRD feature is ambiguous or contradicts an existing ticket.** The PM asks the owner before breaking it down.
- **Breakdown is re-run for a feature that's already ticketed.** The PM proposes a diff against the existing tickets. It never creates duplicates.
- **Two tickets would change the same files.** The PM sequences them with a dependency. Overlap found later makes the later ticket Blocked: conflict.
- **PR references a ticket ID that doesn't exist on the board.** The PM catches it at verification or resync, and flags both the PR and the ticket.
- **Board is unreachable.** The PM stops and tells the owner. No work starts without a ticket.
- **Owner merges a PR the PM never moved to In Review.** The resync reports it as a status-rule violation and asks whether to mark the ticket Done.
- **Worker finishes, but some criteria can't be verified.** The ticket is Blocked: unverifiable, with those criteria listed.
- **An agent opens a PR through a route that isn't covered.** The resync reports the unlinked PR.
- **The blocking ticket is dropped.** The PM tells the owner and asks whether to remove the dependency.
- **Two workers try to claim the same ticket.** The later claimer sees the earlier claim when it re-reads the ticket, and backs off.
- **A worker or session dies mid-ticket.** The resync flags the ticket as stale and offers to reassign or resume it.
- **A PR is opened but posting the back-link comment fails.** The resync finds the PR by the ticket ID in its title or branch and repairs the link.
- **New commits land on a PR after verification.** The ticket returns to In Progress and is verified again.
- **The app can't be launched for a UI check.** The visual check is recorded as skipped with a warning. The ticket is not Blocked.

## Dependencies and Assumptions

- **Board:**
  - The team ticketing platform at pm.theproductlabhq.com.
  - Reachable only on the owner's local network, with no login. Accessed through its existing connector.
  - The connector currently allows only three statuses. Updating it is in scope (FR0).
  - Tickets have no PR-link field; links live in the PR title, the branch name and a ticket comment.
  - There are no notifications from the board.
- **Code hosting:** the Terrasight repositories are on GitHub (two repositories). Agents open PRs with the owner's access.
- **Agents:** the owner's existing agents form the pool of workers and reviewers. The owner's existing review instructions and dev-server checks are reused where available.
- **Tests:**
  - The Terrasight repositories have no automated build pipeline yet. The PM's own test run (FR13b) is the test evidence.
  - Each repository needs a test command in the project settings. Where none exists yet, the first tickets set one up.
- **Owner and access:**
  - The owner is the only human acting on the board.
  - All work happens on the owner's machine, on the local network.
- **Assumption:** ticket IDs shown on the board are stable and short enough to put in PR titles and branch names.

## Acceptance Criteria

- AC0. A ticket can be created and moved through all five statuses through the connector, and each status shows correctly on the board.
- AC1. Given a feature description, the PM shows an outline. Expanding any ticket shows every field in FR3. Nothing is created on the board before approval.
- AC2. After approval, the board shows one epic and its tickets with dependencies set. Re-running the same feature creates no duplicates and shows a diff instead.
- AC3. In a test, every covered route in FR11 is tried without a ticket reference, from both a PM-spawned and an owner-started agent session. Every attempt is refused before a PR exists. A PR then opened through an uncovered route is reported by the next resync.
- AC4. On at least 3 real Terrasight tickets, a worker given only the ticket ID reaches In Review without asking anyone for missing context. In each case the ticket shows a claim comment, a PR link and evidence for every criterion.
- AC5. A deliberately wrong implementation that has a passing self-report from the worker is rejected by the PM's verification, because the PM's own test run or criterion check fails.
- AC6. A deliberately failing ticket goes to Blocked with a typed reason. The next `/mine.pm` check-in, run from a different terminal, lists it first.
- AC7. After the owner merges a verified PR, the next `/mine.pm` check-in proposes Done for it. Once confirmed, the board shows Done.
- AC8. Pushing a commit to a verified PR causes the next resync to return its ticket to In Progress.
- AC9. A ticket set to Done by a worker, or put In Review without recorded verification, is flagged by the next resync.
- AC10. Ending a session mid-ticket, then running `/mine.pm` in a new session, flags the ticket as stale and offers to reassign or resume it.
- AC11. On a second, non-Terrasight project with no settings file:
  1. The PM drafts the settings file, the owner confirms it once, and the PM checks board access.
  2. One ticket goes from breakdown to In Review.
  3. A PR with no ticket reference is refused using that project's ticket ID format.
- AC12. The `/mine.pm` status counts by status match the board exactly, including when there are more tickets than fit in one page of results.
- AC13. In a repository with no PM settings, opening a PR without a ticket reference is not blocked.
- AC14. A ticket missing an FR3 field is never assigned to a worker.

## Open Questions

- **Hook existence check.** Should the PR refusal also confirm that the ticket exists on the board, not just that a reference is present? Format-only for v1; revisit if fake IDs show up.
- **Push notifications.** Add a push channel (desktop or phone) later, if checking in with `/mine.pm` proves too slow.
