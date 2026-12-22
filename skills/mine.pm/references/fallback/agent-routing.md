# Agent routing (fallback)

Used by `assign` only when `~/.claude/skills/mine.orchestrate/agent-routing.md` is absent. Copy of the table in mine.orchestrate's `agent-routing.md` (same claudefiles repo). **Sync:** when that table changes, copy it here. The `assign` report records which copy was used as `routing=orchestrate|fallback`. **First match wins.** Match the ticket's Objective, Owned paths and Required tests against the signals.

| Ticket signals | Use `subagent_type` |
|---|---|
| FastAPI endpoint reading from Databricks via `databricks-sql-connector` | `engineering-backend-developer` |
| React, Vue, Angular, CSS, frontend components, UI implementation | `engineering-frontend-developer` |
| PySpark, Delta Lake, DeltaTable, cloudFiles/Auto Loader, medallion layers (raw/bronze/silver/gold), dbt models, Databricks workflows | `engineering-data-engineer` |
| FastAPI, REST API endpoints, Pydantic request/response models, async backend service | `engineering-backend-developer` |
| API docs, README, tutorials, developer documentation | `engineering-technical-writer` |
| Database schema, migrations, query optimization, ORM setup | `general-purpose` |

No clear match: `general-purpose`. When in doubt prefer `general-purpose`; a wrong specialist is worse than a capable generalist. `settings.agents.preferred` overrides this table (see `modes.md#assign`).
