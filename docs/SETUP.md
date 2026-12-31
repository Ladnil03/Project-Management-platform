# Native setup

Install Python 3.12, uv and Node.js 24. Run `uv sync --locked` from `backend` and `npm ci` from `frontend`. Keep the root `.env` private. If it does not exist, copy `.env.example` to `.env`. The uv commands below explicitly load this file. Use separate secrets for development, testing and production.

| Variable | Value |
|---|---|
| `DATABASE_URL_ENV` | Neon PostgreSQL URL with a dedicated `pm_runtime` login, database and `sslmode=require`. A pooled hostname is supported. |
| `REDIS_URL` | [Upstash TCP connection string](https://upstash.com/docs/redis/howto/connect-client) starting with `rediss://`. Use the Redis connection credentials, not a REST token. |
| `JWT_SECRET` | Generate with `node -p "require('node:crypto').randomBytes(32).toString('hex')"`. |
| `GROQ_API_KEY`, `LLM_MODEL` | Groq API key and [`openai/gpt-oss-120b`](https://console.groq.com/docs/model/openai/gpt-oss-120b). `AI_DAILY_ORG_LIMIT` defaults to 50 jobs per rolling 24 hours. |
| `CORS_ORIGINS` | JSON array of explicit browser origins. The local default is `["http://localhost:5173"]`. |
| `COOKIE_SECURE` | Use `true` in production. Local HTTP development uses `false`. |

Skill allocation uses exact normalized skill names by default. For semantic similarity, set `SKILL_MODEL_PATH` to an installed 384-dimensional sentence transformer directory. Model loading uses local files only. The first recommendation refreshes legacy placeholder vectors when a real model is configured.

## Neon migrations

Use a dedicated database. Provision pgvector and the runtime login before the first migration. On a fresh database, a provisioning role can run `CREATE EXTENSION IF NOT EXISTS vector` and execute `infra/init.sql` using psql with `APP_DB_PASSWORD` set to the new runtime password. Skip role creation if the role already exists. Grant the migration role ownership of the application schema and tables. The runtime role must have no ownership, superuser, role creation or RLS bypass privileges.

Use a direct, unpooled Neon connection for migrations. See [Neon connection pooling](https://neon.com/docs/connect/connection-pooling). Inject its owner URL as `DATABASE_URL_ENV` in a separate release process, or use a private root `.env.migrate` containing only that setting. Check that no existing environment variable overrides the migration URL. Back up the database and test on an isolated branch first. From `backend` run

```sh
uv run --locked --env-file ../.env.migrate alembic current
uv run --locked --env-file ../.env.migrate alembic upgrade head
uv run --locked --env-file ../.env.migrate alembic current --check-heads
```

Revision `0008` limits write access to membership rows, audit history and Alembic metadata. Earlier installations that shared a schema with unrelated tables should review existing grants to `pm_runtime`. New installations grant access only to application tables.

Start the four processes in the [README](../README.md). Vite proxies `/api` to `http://127.0.0.1:8000`. Check `/api/v1/health/ready` through the proxy. The worker is a separate process. The Windows development command uses Celery's solo pool.

## GitHub App

An operator must verify who controls each GitHub App installation. Map each installation ID to its authorized organization UUID in `GITHUB_INSTALLATION_ORGS`, for example `{"12345":"11111111-1111-4111-8111-111111111111"}`. Configure `GITHUB_APP_ID`, the PEM content in `GITHUB_PRIVATE_KEY`, and a random `GITHUB_WEBHOOK_SECRET`. Point the GitHub App webhook at `/api/v1/github/webhooks`. Restart the API after mapping changes. Unmapped installations cannot be connected or receive updates. Review existing links before enabling them. Disconnecting an installation revokes it at GitHub.

## Production

Serve `frontend/dist` from `npm run build` behind HTTPS. Configure SPA fallback and proxy `/api` to the API on the same origin so the browser can read its CSRF cookie. Set the exact origin in `CORS_ORIGINS`. Trust forwarded headers only from your reverse proxy. Set request-size and timeout limits there and keep database and Redis credentials server-side.

Deploy migration `0009` before switching clients. Drain the old workers and stop old producers first. The migration backfills queued jobs. Run the API without reload, supervise one or more outbox relays and run workers for all three queues. From `backend/` with runtime variables injected, use independent processes.

```sh
uv run --locked python -m app.relay
uv run --locked celery -A app.worker:worker worker -Q ai -n ai@%h --loglevel=INFO
uv run --locked celery -A app.worker:worker worker -Q scheduling -n scheduling@%h --concurrency=1 --loglevel=INFO
uv run --locked celery -A app.worker:worker worker -Q integrations -n integrations@%h --loglevel=INFO
```

The [Caddy configuration](../infra/Caddyfile) serves the SPA and streams API responses. Set `APP_HOST` to your hostname, `WEB_ROOT` to the absolute path of the built client, and `API_UPSTREAM` to the private API address. A CDN can cache hashed `/assets/*` files for a year. Bypass caching and buffering for `/api/*`, including event streams. Allow long-lived connections. Use an isolated Upstash database with Redis Pub/Sub and Celery command support.

Owners and admins can inspect pending work, age, retries, failures and AI token counts in Analytics. A rising oldest-job age warrants checking relay logs, Redis connectivity and subscriptions for the affected worker queue. An idle relay queries Neon every two seconds, which can prevent database suspension. Drain outstanding jobs before a rollback to revision `0008`, which removes the outbox.

Run `caddy validate --config infra/Caddyfile` from the repository root before starting the proxy with `caddy run --config infra/Caddyfile`. Use isolated Upstash databases for each environment. Authentication fails with 503 when rate limiting is unavailable. Monitor readiness, job failures, queue age, connection counts and provider usage. Run a staging job through each queue before release.

### Backups

Install PostgreSQL client tools compatible with the server. Use the direct database endpoint and a backup role able to read all rows, including rows under forced RLS. Supply libpq settings `PGHOST`, `PGUSER`, `PGDATABASE`, `PGSSLMODE=verify-full` and a secure password file. Set the corresponding `VERIFY_PGHOST`, `VERIFY_PGUSER`, `VERIFY_PGDATABASE` and other `VERIFY_PG*` settings for a disposable verification server with pgvector installed, the referenced roles present and permission to create databases. The verification database setting names its maintenance database.

Run `python infra/backup_restore.py` in a protected directory using the script's full path when needed. It writes a custom-format archive, creates a randomly named restore database, verifies the revision and application tables, and drops only the database it created. Retain successful archives in encrypted storage with access controls. A failed restore returns a nonzero exit code. Never commit archives or credentials.
