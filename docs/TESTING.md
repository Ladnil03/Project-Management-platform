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

Local tests use a mocked readiness probe and browser fetch. They check configuration, correlation, failure redaction and UI recovery. The CI workflow separately starts a clean Compose project, checks service health, validates the proxy, revision and runtime role, then reapplies migrations.

For manual recovery testing on an isolated development stack stop Redis with `docker compose stop redis`. Confirm liveness stays available and readiness returns 503. Restart with `docker compose start redis` and use Check again. Preserve existing database volumes.
