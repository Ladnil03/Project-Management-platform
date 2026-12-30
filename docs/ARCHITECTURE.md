# Architecture

The React browser client calls FastAPI through a same-origin proxy. The API and worker share one Python codebase.

```mermaid
flowchart LR
 Browser --> Proxy --> FastAPI
 FastAPI --> PostgreSQL[(Neon PostgreSQL and pgvector)]
 FastAPI --> Redis[(Upstash Redis)]
 Redis --> Celery
 Alembic --> PostgreSQL
 Celery --> PostgreSQL
 Celery --> Groq
 FastAPI --> CP-SAT
 FastAPI --> GitHub
 GitHub --> FastAPI
```

Routers validate input, services authorize changes and repositories scope queries. The [FastAPI dependency scope](https://fastapi.tiangolo.com/advanced/advanced-dependencies/) is set to `function` for tenant transactions so a failed commit can be reported before the response is sent.

Validate membership before selecting an organisation. Use a user-scoped membership lookup for bootstrap. Set the verified organisation locally within every tenant transaction, including worker transactions. Deny access without context. Test pooled connection reuse across tenants and failed transactions. Scope cache keys by organisation. Use persisted job IDs, bounded retries and unique idempotency keys.

## Access matrix

| Action | Owner | Admin | Manager | Member |
|---|---|---|---|---|
| Manage admins | Yes | No | No | No |
| Invite and manage managers and members | Yes | Yes | No | No |
| Create projects | Yes | Yes | Yes | No |
| View project | All | All | Org-visible or joined | Org-visible or joined |
| Create and edit tasks | All | All | Managed | Assigned status only |
| Assign tasks, generate and approve AI drafts | All | All | Managed | No |
| Approve schedules and simulations | All | All | Managed | No |
| Connect GitHub | Yes | Yes | No | No |

All permissions are confined to the active organization. A manager can manage projects they have joined. GitHub installation access also requires an operator-approved installation mapping. AI drafts persist as job results until the project is removed. Permanent tasks require explicit approval.
