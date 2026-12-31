# Verification

From backend run each command in sequence.

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests migrations
uv run pytest -q
uv run alembic heads
```

From frontend use npm.cmd on PowerShell if script execution is restricted.

```sh
npm ci
npm run format
npm run lint
npm test
npm run build
```

Unit tests run without service credentials. For the integration suite, provision a disposable database at the current migration head and an isolated Redis instance. Supply runtime settings as described in [setup](SETUP.md), set `RUN_PG_TESTS=1`, and run pytest again. These tests create records. Keep the live Neon and Upstash credentials out of this environment. Use `COOKIE_SECURE=false` for HTTP tests. The AI and GitHub tests substitute test clients.

For browser testing, start the API, relay, scheduling worker and Vite against those test services. From `frontend` run `npx playwright install chromium` and `npx playwright test`. Set `PLAYWRIGHT_CHANNEL=msedge` to use installed Edge. The test registers an account, creates a project and task, checks changes in a second tab, reloads the session and generates a schedule via Celery.

From `backend` run `uv run python -m evals.run_eval --mode mock` for the offline AI fixtures. The deterministic provider tests validation and scoring. It cannot establish live model quality. Run `uv run python tests/load_test.py --requests 100 --concurrency 10` only against a local test API. The default target checks readiness.

GitHub Actions starts native PostgreSQL with pgvector and Redis on the runner. It runs migrations under a separate owner and executes database tests with the restricted runtime role. No cloud credentials are needed.
