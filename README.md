# AI-Assisted Project Management Platform

Software teams and agencies can turn a feature request into a **delivery plan that fits the team’s availability**. AI drafts the tasks, the platform explains who could take each one, and a scheduler works around dependencies and time off. Managers review and approve the plan.

[System design](#system-design) · [Run locally](#run-locally) · [Testing](docs/TESTING.md) · [Deployment](docs/SETUP.md#production)

## The problem we solve

A request like *“Let customers download a PDF invoice from their order history”* sounds like one task. It hides several decisions. Who can access an invoice? Can the download button ship before the API is ready? Can the developer who knows the billing code finish the work before going on leave?

When requirements live in a document, assignments on a board, and availability in a calendar, a team can promise a deadline before anyone notices the conflict. This platform puts the tasks, dependencies, and available hours in one place so the team can spot the conflict and adjust the plan early.

## From request to release plan

Here’s how a team could plan the invoice feature.

| Planning step | What the team sees and decides |
| --- | --- |
| **1. Break down the request** | Groq proposes tasks for access checks, PDF generation, the download endpoint, the button, and tests. The manager reviews estimates, edits the drafts, and confirms dependencies before creating tasks. |
| **2. Choose an assignee** | The manager adds the required skills to the endpoint task. The platform compares eligible teammates and flags when someone has only two free hours for a six-hour task. The manager can accept a suggestion or choose someone else. |
| **3. Build the schedule** | The scheduler places the endpoint before the dependent download button, respects working hours and approved leave, and highlights work projected to finish late. The team can preview the effect of an urgent task before changing the plan. |
| **4. Track delivery** | The team updates tasks on the Kanban board, reviews linked GitHub issues and pull requests, and checks risk alerts for overdue tasks and projected delays. |

Teams can also create tasks manually, including when the AI provider is unavailable.

## System design

[![React connects through a reverse proxy to FastAPI. A relay publishes jobs from the Neon PostgreSQL outbox to Upstash Redis for AI, scheduling and GitHub integration workers.](docs/system-design.svg)](docs/system-design.svg)

[Open the full-size diagram](docs/system-design.svg) · [Architecture and permissions](docs/ARCHITECTURE.md) · [Database relationships](docs/DATABASE.md)

The backend is a **modular monolith**. FastAPI, an outbox relay, and independently scalable Celery workers share the Python codebase. Each worker in the diagram represents a separate queue. A single Celery process can serve all three during development.

The [Caddy configuration](infra/Caddyfile) serves the React build and proxies API requests. A CDN is optional. Monitoring and logging represent application metrics and logs.

- **Interactive requests.** The React and TypeScript client calls `/api/v1` through a same-origin proxy. FastAPI checks organization membership and project permissions. Neon PostgreSQL enforces row-level security on tenant data.
- **AI drafts.** FastAPI saves the requirement and an outbox record in one Neon transaction. The relay forwards committed job IDs and organization IDs to Upstash Redis. Celery calls Groq’s `openai/gpt-oss-120b`, validates the returned JSON and dependency graph, and saves the draft. The browser listens for server-sent events and periodically checks pending jobs in case it misses an update. Approval creates the project tasks.
- **Planning.** The API scores assignees. A scheduling worker runs Google OR-Tools CP-SAT for schedule generation and simulations. The solver respects dependencies, working hours, leave, and pinned starts. It penalizes late finishes more heavily for higher-priority tasks.
- **GitHub integration.** FastAPI calls the GitHub API to list repositories and manage installations. It verifies webhook signatures and deduplicates deliveries. The integration worker processes saved events to update issue and pull request records.

### How assignment recommendations work

For each task, the [allocation engine](backend/app/modules/allocation/scorer.py) returns up to three candidates with a score breakdown, missing skills, and capacity warnings. Organizations can change the default weights.

| Factor | Default weight | What it measures |
| --- | ---: | --- |
| Skill match | 40% | Coverage of the skills required for this task |
| Availability | 30% | How much of the estimated effort fits in the person’s free hours |
| Estimate accuracy | 20% | How closely estimates matched actual hours on similar completed tasks |
| Priority fit | 10% | How soon someone can start urgent work, or how much capacity they have for routine work |

Skill matching uses normalized names by default. Teams can enable semantic matching with a local 384-dimensional sentence transformer and pgvector. The score applies to a specific task and time window.

## Run locally

Use Python 3.12, uv, and Node.js 24. The native setup uses Neon, Upstash Redis, and Groq without Docker.

1. Run `uv sync --locked` in `backend/` and `npm ci` in `frontend/`.
2. If the project root has no `.env` file, copy [`.env.example`](.env.example) to `.env`. Follow the [setup guide](docs/SETUP.md) to configure credentials and [run migrations](docs/SETUP.md#neon-migrations) with a separate database owner.
3. Start the API, relay, worker, and web client in separate terminals.

| Process | Directory | Command |
| --- | --- | --- |
| API | `backend/` | `uv run --locked --env-file ../.env uvicorn app.main:app --reload` |
| Outbox relay | `backend/` | `uv run --locked --env-file ../.env python -m app.relay` |
| Local worker | `backend/` | `uv run --locked --env-file ../.env celery -A app.worker:worker worker -Q ai,scheduling,integrations --pool=solo --loglevel=INFO` |
| Web client | `frontend/` | `npm run dev` |

Open [the app](http://localhost:5173), [interactive API docs](http://127.0.0.1:8000/docs), or the [readiness check](http://127.0.0.1:8000/api/v1/health/ready). On Windows, use `npm.cmd` if PowerShell blocks npm scripts.

## Further reading

- [Run tests and AI evaluations](docs/TESTING.md)
- [Deploy the app and verify backups](docs/SETUP.md#production)
- [Review operational limits before rollout](docs/KNOWN_ISSUES.md)
