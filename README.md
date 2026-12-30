# Project Management Platform

Create organizations and projects, manage tasks and dependencies, review AI-generated task drafts, recommend assignees, and generate schedules. The app also supports signed GitHub webhooks and project risk alerts.

The React client talks to FastAPI. Neon PostgreSQL stores application data and pgvector embeddings. Upstash Redis handles rate limiting and Celery delivery. The worker uses Groq's `openai/gpt-oss-120b` model for decomposition. A manager reviews drafts before they become tasks.

## Run locally

Follow the [native setup guide](docs/SETUP.md) for credentials and migrations. Use Python 3.12, uv, and Node.js 24. Start these processes in separate terminals.

| Directory | Command |
|---|---|
| `backend` | `uv run --locked --env-file ../.env uvicorn app.main:app --reload` |
| `backend` | `uv run --locked --env-file ../.env celery -A app.worker:worker worker --pool=solo --loglevel=INFO` |
| `frontend` | `npm run dev` |

Open [the application](http://localhost:5173) and [API docs](http://127.0.0.1:8000/docs). On Windows use `npm.cmd` if PowerShell blocks npm scripts.

[Testing](docs/TESTING.md) · [Deployment and recovery](docs/SETUP.md#production) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) · [Limitations](docs/KNOWN_ISSUES.md)
