# Database design

Revision `0001` enables pgvector if needed. Downgrades retain the extension because other schemas may use it. The current migration head is `0009`. Use the owner for migrations and `pm_runtime` for API and worker queries. The runtime role has read-only access to the Alembic revision and cannot edit or delete audit history.

Tenant-scoped queries use transaction-local settings. Membership discovery allows a user to read their own memberships before choosing an organization. Writes require the active organization. The readiness check verifies that [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) is active on projects and memberships.

The `job_outbox` table holds routing IDs, job kind, delivery count and the next eligible time. A composite foreign key ties each row to the corresponding organization and job. See [job delivery](ARCHITECTURE.md#job-delivery).

## Relationships and migration boundaries

```mermaid
erDiagram
 users ||--o{ refresh_tokens : authenticates
 users ||--o{ memberships : joins
 organisations ||--o{ memberships : includes
 organisations ||--o{ invitations : issues
 organisations ||--o{ projects : owns
 projects ||--o{ project_members : includes
 memberships ||--o{ project_members : participates
 projects ||--o{ tasks : contains
 tasks ||--o{ task_dependencies : predecessor
 tasks ||--o{ task_dependencies : successor
 tasks ||--o{ assignments : receives
 project_members ||--o{ assignments : accepts
 organisations ||--o{ audit_logs : records
 projects ||--o{ activity_logs : records
 organisations ||--o{ background_jobs : queues
 background_jobs ||--o{ llm_calls : attempts
 organisations ||--o{ skills : defines
 skills ||--o{ user_skills : identifies
 memberships ||--o{ user_skills : has
 tasks ||--o{ task_skills : requires
 skills ||--o{ task_skills : identifies
 memberships ||--o{ availability : works
 memberships ||--o{ leaves : takes
 organisations ||--o| allocation_weights : configures
 tasks ||--o{ recommendations : receives
 project_members ||--o{ recommendations : candidate
 recommendations ||--o| recommendation_decisions : reviewed
 projects ||--o{ schedules : versions
 schedules ||--o{ schedule_entries : contains
 assignments ||--o{ schedule_entries : reserves
 organisations ||--o{ github_installations : connects
 github_installations ||--o{ github_repositories : selects
 github_installations ||--o{ github_events : delivers
 github_repositories ||--o{ github_items : synchronizes
 projects ||--o{ github_repositories : links
 schedules ||--o{ simulations : compares
 projects ||--o{ risk_alerts : triggers
```

- Phase 1 adds identity, organisations, invitations, memberships, projects, project access, tasks, dependency edges, manual assignments and logs. Introduce RLS with the first tenant tables.
- Phase 2A adds durable jobs and model call metadata. Draft storage awaits product approval.
- Phase 2B adds skills, embeddings, availability, leave, weights, recommendations and decision history.
- Phase 2C adds schedule versions and entries linked to approved assignments.
- Phase 3 adds installation, repository, event and issue or pull request records.
- Phase 4 adds isolated scenario changes and risk alerts. Derive metrics from existing records where practical.

## Proposed constraints

Use UUID primary keys, UTC instants and preserved IANA timezone names. Users and identity sessions are global. Organisations are tenant roots. Every owned row carries org_id with a foreign key to organisations. Use unique (org_id, id) parent keys and matching composite foreign keys, adding project_id on project-bound edges. Index foreign keys and tenant-first list queries. Restrict deletion of referenced records and retain decision history. Define retention and table-specific indexes before each migration.

Unique pairs prevent duplicate memberships, skill links and project memberships. Forbid self-dependencies and duplicate edges. Check cycles under a project lock. Validate positive estimates, ordered intervals and nonnegative weights totaling one. Deduplicate GitHub delivery IDs and job keys. Use version checks on assignments and schedule approval to reject stale changes.
