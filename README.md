# Claude Code Files

A complete, portable [Claude Code](https://claude.com/claude-code) setup: specialist agents, skills, slash commands, always-on rules, hooks, sounds, helper scripts, and settings. One script installs it on a new computer.

**Contents:** [Quick start](#quick-start) · [Agents](#agents) · [Skills](#skills) · [Commands](#commands) · [Rules](#rules) · [Hooks and sounds](#hooks-and-sounds) · [Helper scripts](#helper-scripts) · [Settings and plugins](#settings-and-plugins) · [Customizing](#customizing) · [Troubleshooting](#troubleshooting) · [Sources and licenses](#sources-and-licenses)

## Quick start

You need macOS or Linux with Claude Code, `git`, `node`, and `jq`. The installer has only been tested on macOS so far.

```bash
git clone https://github.com/Olatisunkanmi/claudefiles.git ~/claudefiles
~/claudefiles/install.sh
```

Then restart Claude Code.

- **Keep the folder.** Files are symlinked to it, so `git -C ~/claudefiles pull` updates everything. Re-run `install.sh` when files are added.
- **Nothing is deleted.** Existing files that are in the way move to `~/.claude/backups/`, and your existing settings win over the repo's.

Not included: logins, MCP connections, chat history, and memory.

### Optional tools

| Tool | Needed for |
|---|---|
| [`uv`](https://docs.astral.sh/uv/), then `./install.sh --with-tools` | Installs `claude-memory` (the `cm-*` memory features) and `spec-helper` (the `mine.*` spec workflow) |
| [`gh`](https://cli.github.com/) | GitHub issues and pull requests |
| `az` (Azure CLI) | Azure DevOps builds and pull requests |
| Playwright MCP server | Agents and skills that open a live app in a browser |
| `tmux` | Session naming and reading other panes |

### What goes where

| In this repo | Installed to |
|---|---|
| `agents/`, `skills/`, `commands/`, `hooks/`, `sounds/`, `scripts/hooks/`, `rules/common/` | The same path under `~/.claude/` |
| `CLAUDE.md` | `~/.claude/CLAUDE.md` |
| `bin/` | `~/.local/bin/` |
| `settings.json` | Merged into `~/.claude/settings.json` |
| `packages/` | Installed as command-line tools by `--with-tools` |

## Agents

Specialists that Claude hands work to. Ask in plain words; [`rules/common/agents.md`](rules/common/agents.md) decides who gets it. [`how-to-trigger-agents.md`](how-to-trigger-agents.md) has example phrases for some of them.

### Build

| Agent | What it does |
|---|---|
| `engineering-frontend-developer` | React, Vue, Angular, and Svelte interfaces |
| `engineering-nestjs-developer` | NestJS and TypeScript APIs, queues, and migrations |
| `engineering-backend-developer` | Python and FastAPI services |
| `engineering-data-engineer` | PySpark, Delta Lake, Databricks, and dbt pipelines |
| `engineering-payments-billing` | Payment providers, webhooks, subscriptions, and reconciliation |
| `engineering-identity-access` | Login, OAuth, SSO, sessions, roles, and tenant isolation |
| `engineering-privacy` | Personal data, consent, deletion, and retention |
| `engineering-sre` | SLOs, error budgets, and observability |
| `engineering-technical-writer` | Developer docs, API references, and tutorials |

### Review and test

| Agent | What it does |
|---|---|
| `code-reviewer` | Correctness, security, and house rules; runs before every commit |
| `integration-reviewer` | Duplication, misplaced code, and drift from the repo's conventions |
| `ai-code-security-auditor` | Leaked secrets, broken row-level security, and prompt injection |
| `codebase-archaeologist` | Conflicting logic, dead code, and docs that no longer match the code |
| `db-auditor` | Slow queries, missing indexes, and ORM misuse |
| `dep-auditor` | Vulnerable, outdated, or unused dependencies |
| `qa-specialist` | Hunts for defects where tests are thin |
| `ui-auditor` | Accessibility, consistency, and forms |
| `browser-qa-agent` | Tests a running app in a browser |
| `visual-diff` | Before and after screenshots |
| `testing-reality-checker` | Final check before shipping; assumes "needs work" until shown otherwise |

### Plan and research

| Agent | What it does |
|---|---|
| `planner` | Quick feature plans |
| `architect` | Architecture docs and diagrams |
| `researcher` | Feasibility research across code and the web |
| `ai-researcher` | Guidance on a chosen AI framework, from its official docs |
| `issue-refiner` | Adds acceptance criteria and edge cases to GitHub issues |
| `cm-memory-auditor` | Finds saved memories that are out of date |
| `cm-signal-discoverer` | Finds lessons worth saving from recent sessions |

### House rules

The frontend, NestJS, and Python backend agents each have a `## House Rules` section with the standards every project should meet. The reviewers check code against them. For example:

- Password fields have a show/hide icon. New passwords need at least 8 characters with 1 capital letter, 1 number, and 1 symbol, and the page shows this up front.
- Functions stay under 80 lines, and controllers never query the database.
- Emails and notifications go out only after the data is saved.

A project's own `CLAUDE.md` wins where it differs.

## Skills

Longer workflows. Ask in plain words or type the name, such as `/mine.ship`. [`rules/common/capabilities.md`](rules/common/capabilities.md) lists the phrases that trigger most of them.

### From idea to code

| Skill | What it does |
|---|---|
| `mine.build` | Starting point for any change; picks a light or full process |
| `brainstorming` | Explores what you want before anything is built |
| `mine.brainstorm` | Generates and ranks many options |
| `mine.grill` | Questions your idea from several angles |
| `mine.research` | Feasibility study in your codebase |
| `mine.prior-art` | How others solve the same problem |
| `mine.eval-repo` | Whether a third-party repo is worth using |
| `mine.specify` | Interviews you and writes a spec |
| `mine.design` | Writes a design doc |
| `mine.draft-plan` | Splits a design into work packages |
| `mine.plan-review` | Checks the plan |
| `mine.orchestrate` | Carries out the plan, reviewing each step |
| `mine.implementation-review` | Final review, run by `mine.orchestrate` |
| `mine.wp` | Moves and lists work packages |
| `mine.pm` | Runs delivery through a ticket board: plans features into tickets, dispatches agents with full context, verifies their PRs, and resyncs the board |

### Review and ship

| Skill | What it does |
|---|---|
| `mine.challenge` | Critics argue against a design or code |
| `mine.mutation-test` | Breaks code on purpose to see if the tests notice |
| `mine.visual-qa` | Reviews screenshots of a live app |
| `mine.commit-push` | Commits and pushes |
| `mine.create-pr` | Opens a pull request |
| `mine.ship` | Commits, pushes, and opens a pull request |
| `mine.address-pr-issues` | Fixes review comments, failing CI, and conflicts |
| `mine.worktree-rebase` | Rebases a worktree onto its parent branch |
| `commit-message`, `pr-summary` | Write just the text |

### Interface design

| Skill | What it does |
|---|---|
| `i-teach-impeccable` | Start here: records the project's design direction for the other `i-*` skills |
| `i-frontend-design`, `frontend` | Build distinctive interfaces |
| `mine.mockup` | HTML mockups |
| `i-audit`, `i-critique` | Check quality and design |
| `audit-design`, `audit-design-live` | Check that the design suits what the app does, from code or in the running app |
| `i-arrange`, `i-typeset`, `i-colorize` | Layout, type, and color |
| `i-bolder`, `i-quieter`, `i-distill` | Turn the design up, down, or simplify it |
| `i-animate`, `i-delight` | Motion and small touches |
| `i-clarify`, `i-onboard` | Wording, empty states, and first use |
| `i-adapt`, `i-harden`, `i-optimize` | Screen sizes, edge cases, and speed |
| `i-extract`, `i-normalize`, `i-polish` | Shared components, consistency, and the final pass |

### Memory and tools

| Skill | What it does |
|---|---|
| `cm-recall-conversations` | Searches past conversations |
| `cm-extract-learnings` | Saves lessons for next time |
| `cm-get-token-insights` | Token use and cost |
| `context-manager` | Keeps a work log in each project |
| `nestjs-best-practices` | NestJS rules with examples |
| `xlsx` | Reads and writes spreadsheets |
| `mine.tool-gaps` | Finds repeated work worth scripting |
| `mine.write-skill` | Helps write a new skill |

## Commands

| Command | What it does |
|---|---|
| `/setup` | Runs `install.sh` again |
| `/mine.status` | Branch, tasks, and last commit at a glance |
| `/mine.review` | Runs `code-reviewer` and `integration-reviewer` on the current branch |
| `/mine.issues` | Looks into one or more issues |
| `/mine.issues-scan` | Sorts open issues by effort |
| `/mine.permissions-audit` | Suggests ways to cut permission prompts |
| `/mine.pre-compact` | Prepares a long session for `/compact` |
| `/cm-manage-memory` | Manages the conversation memory database |
| `/bug-fix` | Investigates and fixes a misbehaving API endpoint |
| `/onboard` | Reads a codebase and writes its `CLAUDE.md` |
| `/restore-db` | Creates or restores a PostgreSQL database in Docker |
| `/interview` | Writes software engineering interview scripts for video |

`/brag-sheet`, `/feature-request`, and the `mine-pr-summary` skill are empty placeholders and do nothing yet.

## Rules

Files in `rules/common/` load in every session.

| Topic | Files |
|---|---|
| Who does what | `agents`, `capabilities`, `performance` (which model each agent uses) |
| Code | `coding-style`, `python`, `testing`, `frontend-workflow` |
| Git and review | `git-workflow`, `worktrees`, `receiving-code-review` |
| Working style | `interaction`, `research-escalation`, `error-tracking` |
| Terminal | `bash-tools`, `command-output`, `sudo`, `tmux` |

## Hooks and sounds

Hooks run by themselves at set moments.

| When | What happens |
|---|---|
| Session starts | Plays a sound, loads recent memory\*, and reminds you of a pending retrospective† |
| You send a message | Plays a random sound |
| Claude finishes | Plays a random sound and saves the conversation to memory\* |
| A file is written | Reminds Claude to read the file first, and to keep linked sections of shaping documents in step |
| A tool finishes | Warns when the session is running out of room; prompts for a retrospective at milestones† |
| Before a PR is created | `pm-pr-guard.py` refuses it without a ticket key in repos registered with `mine.pm`; if the hook breaks it lets the call through and logs to `~/.claude/pm/hook.log` |
| Always | The status line shows the project, branch, and number of changes |

\* Needs `--with-tools`. † Only in projects with a `.claude/retrospective.config.json`.

Three more hooks (`gsd-session-state`, `gsd-phase-boundary`, `gsd-validate-commit`) stay off until a project sets `"hooks": {"community": true}` in `.planning/config.json`.

**Installed but not active:** `sudo-poll.sh`, `tmux-remind.sh`, `gsd-check-update.js`, `gst-read-guard.js`, and `gsd-workflow-guard.js` are not switched on in `settings.json`. `gsd-prompt-guard.js` runs but is a stub that checks nothing, so don't rely on it for protection.

## Helper scripts

Installed to `~/.local/bin/`. Most explain themselves with `--help`.

| Area | Scripts |
|---|---|
| GitHub | `gh-issue`, `gh-pr-create`, `gh-pr-threads`, `gh-pr-reply`, `gh-pr-resolve-thread` |
| Azure DevOps | `ado-builds`, `ado-logs`, `ado-pr`, `ado-pr-threads` (sharing `ado-common.sh`) |
| Git | `git-default-branch`, `git-platform`, `git-branch-base`, `git-branch-log`, `git-branch-diff-stat`, `git-branch-diff-files` |
| Claude Code | `claude-log`, `claude-tmux`, `claude-merge-settings` |
| For skills and this repo | `pm-ledger` (the `mine.pm` ledger), `get-skill-tmpdir`, `get-tmp-filename`, `edit-manifest`, `agnix-check`, `lint-cli-conventions` |

## Settings and plugins

`settings.json` sets Opus as the default model with thinking on, the hooks and status line above, and two plugins: `feature-dev` and `ralph-loop`.

**Check the permissions before installing.** It starts Claude in `auto` mode and lets all `git`, `gh`, and `uv` commands run without asking, including pushes. Edit `permissions` in `settings.json` if you want more prompts.

## Customizing

- **House rules:** add a bullet under `## House Rules` in the matching file in `agents/`. The reviewers read that section, but the password checks are also written into `code-reviewer.md` and `ui-auditor.md`, so change those too.
- **New agent:** add `agents/<name>.md`, then a row in `rules/common/agents.md` so requests reach it.
- **New skill:** add `skills/<name>/SKILL.md`, then its trigger phrases in `rules/common/capabilities.md`. `/mine.write-skill` can help.
- **New command:** add `commands/<name>.md`.
- **Hooks:** edit the `hooks` section of `settings.json`.

Agents and skills start with a short header:

```yaml
---
name: my-skill
description: What it does and when to use it
---
```

Afterwards, re-run `install.sh` and update the tables above. To test without touching your own setup:

```bash
tmp=$(mktemp -d) && HOME="$tmp" ./install.sh
```

Project-specific rules belong in that project's `CLAUDE.md`. This repo is public, so keep secrets and client details out.

## Troubleshooting

- **Settings didn't change:** values already on your machine win, including whole lists. Compare `~/.claude/settings.json` with `settings.json` here.
- **Helper scripts not found:** add `export PATH="$HOME/.local/bin:$PATH"` to your shell profile.
- **No sound:** macOS uses `afplay` (built in) and Linux uses `aplay`.
- **Broken links:** if you moved this folder, re-run `install.sh` from its new location.

## Sources and licenses

- Most `mine.*`, `i-*`, and `cm-*` skills, the `bin/` scripts, `packages/`, and many agents and rules come from [NodeJSmith/Claudefiles](https://github.com/NodeJSmith/Claudefiles) (at `2ae9d36`), which has no license file.
- The `i-*` skills are the [Impeccable](https://impeccable.style/) design skills.
- Five agents are adapted from [msitarzewski/agency-agents](https://github.com/msitarzewski/agency-agents) (MIT). Each names its source file.
- `nestjs-best-practices` is MIT. `xlsx` is Anthropic's and proprietary; see [its license](skills/xlsx/LICENSE.txt).

This repo has no license of its own, and each part keeps its original terms.
