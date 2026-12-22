# Board API cheat sheet

Tools come from the MCP server named in `board.mcp_server` (default `local-pm`). Written for the updated connector (statuses, `ticketId` in lists, lookup by key). Features that depend on that update are marked **[connector]**.

## Statuses

Keys: `todo`, `in_progress`, `in_review`, `blocked`, `done`. Five-status support is **[connector]**: the old schema accepts only `todo`, `in_progress`, `done`.

## Keys and ids

A ticket has an internal `id` and a key `<PREFIX>-<n>` (`ticketId`). The PM talks in keys.

- **[connector]** `list_tickets` and `get_board` return `ticketId` by default.
- **[connector]** Tools taking a ticket id (`get_ticket`, `update_ticket`, `move_ticket`, `add_comment`, `list_comments`, `add_subtask`, `toggle_subtask`, `delete_ticket`, `list_activity`) also accept the key.
- Until the connector update lands, keys cannot be resolved. Preflight step 4 stops in that case.
- Epic `epic` / `epicId` / `blockedBy` values are internal ids: take them from a listing, not from text.

## Actions

| PM action | Tool | Arguments |
|---|---|---|
| List projects | `list_projects` | `limit`, `page` |
| Create project | `create_project` | `name`, `prefix` (required) |
| List tickets | `list_tickets` | `projectId`, `status`, `assigneeId`, `epicId`, `isEpic`, `limit`, `page`, `include` |
| Read a ticket | `get_ticket` | `id` (key after connector update) |
| Create ticket | `create_ticket` | `title`, `project` (required); `description`, `assignee`, `status`, `labels`, `subtasks`, `blockedBy`, `isEpic`, `epic` |
| Update ticket | `update_ticket` | `id` plus the fields to change |
| Move ticket | `move_ticket` | `id`, `status` |
| Delete ticket | `delete_ticket` | `id` (init round trip, and plan Drop after the owner confirms and a fresh `get_ticket`/`list_comments` shows `todo` with no live claim; never a ticket that has left `todo`) |
| Comment | `add_comment` | `ticketId`, `body` |
| Read comments | `list_comments` | `ticketId`, `limit`, `page` |
| Subtasks | `add_subtask`, `toggle_subtask` | `ticketId`, `title` / `subtaskIndex` |
| Members | `list_members`, `create_member` | `create_member` requires `name` |
| Activity | `list_activity` | `ticketId`, `field` (e.g. `status`), `action`, `limit`, `page` |
| Epic with children | `get_epic` | `id` of the epic |

## Fields on lists

`list_tickets` and `get_board` return only `ticketId` (connector), `id`, `title`, `status`, `project` by default. Everything else must be requested through the `include` array:

`description`, `team`, `assignee`, `cycle`, `priority`, `startDate`, `dueDate`, `labels`, `subtasks`, `blockedBy`, `epic`, `isEpic`, `sortOrder`, `createdAt`, `updatedAt`.

Resync needs `include: ["assignee","labels","blockedBy","epic","isEpic","updatedAt"]`. Relationships come back slim (`assignee` as `{id, name}`, `blockedBy` as ticket ids).

## Paging

Default `limit` is 20. Always page:

1. Call with an explicit `limit` (e.g. 100) and `page: 1`.
2. Repeat with `page + 1` until `hasNextPage` is false.
3. Check the collected count equals `totalItems`. A mismatch is an error: report it, do not act on a partial snapshot.

Comments are paged the same way; the claim protocol reads all pages and orders claims by each comment's board `createdAt` (`state-machine.md#live-claim`).

## Epics

There is no create-epic tool.

- Create an epic with `create_ticket` and `isEpic: true`.
- A child sets `epic: <epic internal id>` on `create_ticket` / `update_ticket`. The epic must be `isEpic` and in the same project. Epics cannot belong to an epic.
- Turning `isEpic` off fails while children exist.
- List an epic's children with `list_tickets` `epicId`, or read progress with `get_epic`.
- List only epics with `isEpic: true`; only non-epics with `isEpic: false`.

## Write ownership (read-modify-write)

The connector replaces `labels`, `subtasks` and `blockedBy` wholesale, so a stale write erases someone else's change.

- **Subtasks:** an owner-started worker (which has board tools) writes them itself, after a fresh `get_ticket`. For a PM-spawned worker (no board tools) the PM does it on its behalf: fresh `get_ticket`, then `toggle_subtask` for each subtask the worker's returned `evidence` cites (`modes.md#assign` step 7). No one else writes subtasks.
- **Labels, `blockedBy`, `epic`, status:** only the PM writes them, except the `todo` to `in_progress` move after a won claim, which the PM makes for a PM-spawned worker and the owner's session makes for `work`.
- **Everyone else:** appends comments. Comments are never edited or deleted.
- Before any wholesale write, `get_ticket` first and send the merged value.
