# Architecture

The API and worker share one Python codebase. The current API exposes only health checks. Dotted arrows show future work.

```mermaid
flowchart LR
 Browser --> Vite --> FastAPI
 FastAPI --> PostgreSQL[(PostgreSQL and pgvector)]
 FastAPI --> Redis
 Redis --> Celery
 Alembic --> PostgreSQL
 Celery -.-> PostgreSQL
 Celery -.-> Groq
 Celery -.-> Embeddings
 Celery -.-> CP-SAT
 Celery -.-> GitHub
```

For future product modules the router validates HTTP input, the service controls authorization and transactions, and repositories issue scoped queries. Create those layers when business logic exists. The health probe needs no domain repository.

Validate membership before selecting an organisation. Use a user-scoped membership lookup for bootstrap. Set the verified organisation locally within every tenant transaction, including worker transactions. Deny access without context. Test pooled connection reuse across tenants and failed transactions. Scope cache keys by organisation. Use persisted job IDs, bounded retries and unique idempotency keys.

## Proposed access matrix awaiting approval

| Action | Owner | Admin | Manager | Member |
|---|---|---|---|---|
| Transfer ownership or close organisation | Yes | No | No | No |
| Organisation settings | Yes | Yes | No | No |
| Manage admins | Yes | No | No | No |
| Invite and manage managers and members | Yes | Yes | No | No |
| Create projects | Yes | Yes | Yes | No |
| View project | All | All | Joined | Joined |
| Create and edit tasks | All | All | Managed | Assigned status only |
| Assign tasks, generate and approve AI drafts | All | All | Managed | No |
| Approve schedules and simulations | All | All | Managed | No |
| Connect GitHub | Yes | Yes | No | No |
| Billing if introduced | Yes | No | No | No |

All permissions are confined to the active organisation. Confirm private project visibility and manager scope before enforcing this proposal. No permissions are implemented yet.

## Open product decisions

- Clarify whether short-lived AI drafts can be persisted before approval. Default to transient previews and persist permanent tasks only on approval.
- Define how actual effort is reported before using estimate accuracy. Avoid individual rankings.
- Confirm zero-capacity behavior, working calendars, time slots, task splitting, multiple assignees and how to handle conflicting pins before planning algorithms.
- Decide GitHub synchronization direction and conflict handling before connecting repositories.
