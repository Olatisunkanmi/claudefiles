# Task: Make the local-pm MCP connector usable by the PM skill

**For:** another agent, working outside the PM skill design.
**Blocks:** spec FR0 / AC0 of `design/specs/016-pm-delivery-orchestrator/spec.md`. The `/pm` skill can't move tickets to In Review or Blocked, or address tickets by key, until this is done.
**Repo:** `~/.local/share/local-pm`. Next.js and Payload app; upstream `github.com/anaskasmi/local-pm`. The connector is `mcp-server/src/index.ts`, built to `mcp-server/dist/index.js`.
**Live board:** https://pm.theproductlabhq.com. Reachable only on the home network, no login. The homelab copy lives at `/home/olatisun/homelab/projects/local-pm` and may be newer than the Mac copy, so compare them first.

## Context (verified 2026-12-21)

- **Statuses are database rows.** The live board already has five workspace-wide statuses:
  - `todo` (order 1000)
  - `in_progress` (2000)
  - `blocked` (2250)
  - `in_review` (2500)
  - `done` (3000)
- **Only the connector's tool schemas restrict status to three values.** `enum: ['todo','in_progress','done']` appears at `index.ts:1375` (list_tickets), `:1467` (create_ticket), `:1560` (update_ticket) and `:1625` (move_ticket). The handlers already resolve any key through `resolveStatusId` (`index.ts:75-91`).
- **Ticket keys look like `TS-42`** (`ticketId`, `Tickets.ts:57-65`). Every tool takes the internal Payload `id` instead:
  - `list_tickets` and `get_board` never return `ticketId` (`index.ts:2349-2350`, `:2458-2459`).
  - No tool looks a ticket up by `ticketId`, though the REST API supports `?where[ticketId][equals]=TS-42`.
- **Latent bug:** `update_ticket` (`:2416`) and `move_ticket` (`:2432-2434`) call `resolveStatusId(status)` without a projectId. Statuses scoped to one project would then fail to resolve.

## Requirements

1. **All five statuses accepted.** Every status argument accepts `todo`, `in_progress`, `in_review`, `blocked` and `done`. Prefer building the allowed list or the description from `GET /statuses` over hard-coding.
2. **Ticket keys returned.** `list_tickets` and `get_board` include `ticketId` in their default fields.
3. **Lookup by key.** Every tool that takes a ticket `id` also accepts a ticket key (`TS-42`): `get_ticket`, `update_ticket`, `move_ticket`, `add_comment`, `list_comments`, `add_subtask`, `toggle_subtask`, `delete_ticket` and `list_activity`. Either detect the `^[A-Z]{2,6}-\d+$` shape and resolve it via `where[ticketId][equals]`, or add an explicit `ticketKey` argument.
4. **Project-scoped status lookup.** `update_ticket` and `move_ticket` pass the ticket's project to `resolveStatusId`.
5. **Rebuild.** Run `npm run build` in `mcp-server/`. Then restart Claude Code, or reconnect the `local-pm` MCP server, so the new schema loads.

## Acceptance criteria

- **AC1.** In a throwaway project on the live board, one ticket is created and moved `todo → in_progress → blocked → in_progress → in_review → done` through the MCP tools. Each move succeeds, and the board UI shows the matching column.
- **AC2.** `list_tickets` output includes `ticketId` for each ticket.
- **AC3.** `get_ticket` with `TS-1` (or the throwaway project's key) returns the same ticket as `get_ticket` with its internal id. `move_ticket` and `add_comment` also work by key.
- **AC4.** A nonexistent key (`ZZ-999`) returns a clear "ticket not found" error. It must not crash or return the wrong ticket.
- **AC5.** The throwaway project is deleted afterwards. The board ends with no leftover test data.

## Notes

- **Your local changes are a patch on upstream.** Keep them on a branch, or as a patch file, so a future `git pull` doesn't lose them. This is in addition to the existing homelab patches: the Node 22 base image and `force-dynamic` in `layout.tsx`.
- **Don't change the board app's screens.** This task covers the MCP connector only.
