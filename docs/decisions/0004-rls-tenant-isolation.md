# PostgreSQL Row-Level Security and Tenant Context

**Status:** Accepted for Phase 1

**Context:** Service-layer `WHERE org_id = ...` filters alone can be bypassed by a single forgotten query predicate, and async SQLAlchemy connection pools reuse connections across requests.

**Decision:** Enable `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` on all tenant-owned tables (`projects`, `project_members`, `tasks`, `task_dependencies`, `assignments`, `activity_logs`, `audit_logs`, `memberships`, `invitations`) using the restricted `pm_runtime` role (`NOSUPERUSER`, `NOBYPASSRLS`). Bind `app.current_org_id` inside each transaction via `SELECT set_config('app.current_org_id', :org_id, true)` (`is_local=true`), so PostgreSQL automatically clears the setting on commit or rollback before the connection returns to the pool.

**Alternatives:** Application-only filtering (single bug leaks cross-tenant data) or separate schemas per tenant (high migration complexity for 5–50 person teams).

**Consequences:** Every tenant-scoped endpoint must run inside `get_tenant_context`, and bootstrap endpoints (`GET /orgs`, `POST /invitations/accept`) explicitly set transaction-local `app.current_user_id` or `app.invite_token_hash` for their narrow RLS policies.
