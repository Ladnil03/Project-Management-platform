# Architecture

The React browser client calls FastAPI through a same-origin proxy. The API and worker share one Python codebase.

![System design](system-design.svg)

### Job delivery

The API validates requests and inserts a tenant-scoped background job. A PostgreSQL trigger writes the outbox record in that transaction. A rollback cancels both. A relay takes short leases with `FOR UPDATE SKIP LOCKED`. Its transaction-local relay setting exposes routing metadata across organizations without granting access to job contents. It commits before contacting Redis. Broker failures back off up to 64 seconds.

The three queues are `ai`, `scheduling` and `integrations`. The integration worker uses stored signed webhook events. GitHub installation setup and revocation remain synchronous. Workers lock the job, recheck project permissions or installation ownership and write the result in the same transaction as the domain changes. Successful and terminal failed jobs remove their outbox rows. Unexpected errors roll back the domain operation to a savepoint. The third failed execution marks the job failed.

Delivery is at least once. An unacknowledged job becomes eligible again after five minutes. Duplicate deliveries encounter a locked or terminal job. A crash after an external request can still cause a repeated provider call. A running operation may appear queued until commit.

### Live updates

Redis Pub/Sub sends an organization-scoped refresh signal after commits. The authenticated SSE connection renews every minute. The browser refetches authorized queries on receipt or reconnection. No private task or job contents travel on that channel. Pending jobs have a five-second polling fallback.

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
