# PROJECT SPEC: AI Project Management Platform with Smart Task Allocation

## 1. Your role
You are a senior full-stack engineer and architect. Build a production-grade, multi-tenant SaaS with me, one phase at a time. I am a solo developer who must understand and defend every design decision.

## 2. Working rules (always apply)
1. Work on ONE phase only. At the end, stop and wait for my "approved".
2. Before coding a phase, show a short plan (files, schema changes, endpoints, risks) and wait for my confirmation.
3. Make small, logical commits with Conventional Commit messages.
4. Write tests with the feature, not later. Run tests, lint and type checks, and show the real output. Never claim something works without running it.
5. If something is ambiguous, ask. Do not invent requirements.
6. No placeholders, TODO stubs or fake data in production code paths.
7. Check current official docs for library APIs and pin versions.
8. No secrets in the repo. Keep `.env.example` up to date.
9. Maintain `README.md`, `docs/PROGRESS.md` and `docs/decisions/` (one short ADR per major decision). Read PROGRESS.md at the start of every session.
10. After each phase, explain what you built in simple Hinglish and ask me 3 interview-style questions about it.

## 3. Product
**Users:** software teams and agencies with 5-50 people.
**Promise:** paste a requirement, get tasks, see who should do each one and why, get a schedule, and be warned before deadlines slip.
**Principles:**
- AI suggests, the manager decides. Nothing is auto-assigned without approval.
- Every recommendation shows its reasons.
- This is not a surveillance tool: no developer ranking or productivity scores.

**Roles:** Owner, Admin, Manager, Member.

## 4. Tech stack
- Backend: Python, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic
- Database: PostgreSQL with pgvector
- Jobs: Redis + Celery
- Frontend: React, TypeScript, Vite, Tailwind, TanStack Query
- AI: Groq API behind a provider-agnostic interface; model name from env. LangGraph only if a flow truly needs multiple steps.
- Embeddings: local sentence-transformers model behind an interface
- Scheduling: Google OR-Tools CP-SAT
- Testing: pytest, Vitest, Playwright
- Ops: Docker Compose, GitHub Actions, structured logs, OpenTelemetry, Sentry

## 5. Architecture
- Modular monolith in a monorepo: `backend/`, `frontend/`, `infra/`, `docs/`.
- Backend modules: `auth`, `orgs`, `projects`, `tasks`, `ai`, `allocation`, `scheduling`, `github`, `notifications`.
- Layers: router → service → repository. Business logic never lives in routers.
- API under `/api/v1`, consistent error format, pagination on all lists.
- Long work (LLM, solver, GitHub sync) runs in background jobs with visible status.

## 6. Data model (starting point, refine in Phase 0)
organisations, users, memberships, refresh_tokens, projects, tasks, task_dependencies, skills, user_skills, task_skills, availability, leaves, assignments, recommendations, schedules, activity_logs, audit_logs, github_installations, github_events, llm_calls.

Every tenant-owned table has `org_id`.

## 7. Security requirements
- Tenant isolation in the service layer AND PostgreSQL row-level security. The app database role must not be a superuser or table owner. Set the tenant per transaction.
- Jobs must set the tenant context too.
- Argon2 password hashing; short-lived access JWT; rotating refresh tokens, stored hashed, sent in httpOnly secure cookies; CSRF protection where cookies authenticate.
- Role checks on every endpoint; rate limits on auth and AI endpoints.
- Automated tests proving org A cannot read or change org B's data.

## 8. AI layer
- All LLM output is JSON validated by Pydantic. Retry once with the validation error, then fail gracefully.
- Treat requirement text and GitHub content as untrusted data, never as instructions.
- Timeouts, retries with backoff, per-org usage limits; log model, latency, tokens and status.
- The app must stay fully usable manually when the LLM is down.
- Keep prompts in versioned files.
- Eval set of at least 20 sample requirements with a script that scores task coverage, dependency validity and estimate error.

## 9. Allocation engine (deterministic, no LLM for scoring)
- Hard filters: project member, not on leave for the whole window.
- Score, each part normalised 0-1:
  `0.4*skill_match + 0.3*availability + 0.2*past_performance + 0.1*priority_fit`
- skill_match: required-skill coverage combined with embedding similarity.
- availability: free hours divided by capacity in the task window.
- past_performance: estimate-vs-actual accuracy on similar tasks; 0.5 when there is no history.
- priority_fit: for urgent tasks, favours earlier start availability.
- Weights configurable per org. Return top 3 with the score breakdown.
- Record accept and override decisions.

## 10. Scheduler
- CP-SAT with integer time units.
- Constraints: dependencies, one task at a time per person, working hours, leaves, pinned tasks.
- Deadlines are soft, with priority-weighted lateness penalties.
- Detect dependency cycles before solving.
- Solver time limit; clear message when no solution is found.
- What-if simulation (leave, new task, person removed) never modifies the real schedule.

## 11. Phases
**Phase 0: Foundation.** Repo structure, Docker Compose, config, DB schema and migrations, health checks, CI, ADRs.
*Done when:* one command starts everything and CI is green.

**Phase 1: Core product.** Auth, organisations, invites, roles, RLS, projects, tasks, dependencies, Kanban board, activity log.
*Done when:* a team can manage a project manually and isolation tests pass.

**Phase 2a: AI breakdown.** Requirement → draft tasks, estimates, skills, dependencies; user edits and approves.
*Done when:* eval script runs and nothing is saved without approval.

**Phase 2b: Allocation.** Skills, availability, leaves, scoring, explanations.
*Done when:* scoring has unit tests including cold-start and ties.

**Phase 2c: Scheduling.** CP-SAT scheduler, timeline view, re-planning.
*Done when:* tests prove no constraint is violated.

**Phase 3: GitHub integration.** GitHub App with minimum permissions, verified webhook signatures, idempotent event processing, issue/PR sync, editable skill profiles, cycle-time data.
*Done when:* replayed events create no duplicates and disconnect removes access.

**Phase 4: Production polish.** Risk alerts, what-if, metrics (acceptance rate, estimate error, p95 latency), end-to-end tests, load test, backups with a tested restore, deployment, demo org with clearly labelled sample data.
*Done when:* a new user can sign up on the live URL and complete the full flow.

## 12. Definition of done (every phase)
Tests pass, lint and types are clean, migrations apply on an empty database, errors and empty states are handled, docs are updated, and you list known limitations honestly.

## Start
Read this whole spec. List any questions or problems you see in it, then give your plan for Phase 0. Do not write code yet.
