# Project Progress

## Current Phase
- **Phase 4 — Production Readiness** (Implemented & Unit-Verified; Live Compose Migrations `0004`–`0007`, E2E, Load, and Backup/Restore Verification Pending Docker Desktop)

## Completed Features
- **Phase 0, 1, 2A:** Verified and complete (`alembic_version = 0003` in prior live Compose run).
- **Phase 2B:** Implemented & unit-verified (`0004_phase2b_allocation.py`).
- **Phase 2C:** Implemented & unit-verified (`0005_phase2c_scheduling.py`).
- **Phase 3:** Implemented & unit-verified (`0006_phase3_github.py`).
- **Phase 4:**
  - `0007_phase4_production.py`: `simulations` and `risk_alerts` with PostgreSQL RLS policies and `pm_runtime` grants.
  - Isolated What-If Simulation (`extra_leave`, `new_urgent_task`, `unavailable_member`, `estimate_override`) with before/after comparison and explicit `apply` workflow.
  - Deadline Risk Alerts (`evaluate`, `list`, `acknowledge`) and Org Analytics (`recommendation_acceptance_rate`, `mean_estimate_error_pct`, rolling `api_p95_latency_ms`, `open_risk_alerts`).
  - Optional `SENTRY_DSN` initialization in `main.py`.
  - Clearly labelled demo seeder (`app/db/seed_demo.py`), backup/restore verification scripts (`infra/backup_restore.ps1`, `infra/backup_restore.sh`), async load test (`backend/tests/load_test.py`), and Playwright E2E spec (`frontend/e2e/workflow.spec.ts`).
  - Frontend `AnalyticsAndRisksPage` (`/analytics`) and What-If Simulator panel on `ScheduleTimelinePage`.

## Pending / Blocked Verification
- `docker compose up --build --wait` for migrations `0004`–`0007`, `RUN_PG_TESTS=1` live PostgreSQL RLS tests, `seed_demo`, `backup_restore.ps1`, `load_test.py`, and Playwright E2E test require Docker Desktop daemon running.

## Test Results
- **Backend (Local):**
  - `uv run ruff check .` — Passed
  - `uv run mypy app tests migrations evals` — Passed (`93 source files`)
  - `uv run pytest -q` — `23 passed, 6 skipped`
  - `uv run alembic heads` — `0007 (head)`
- **Frontend:**
  - `npm.cmd run format` / `npm.cmd run lint` / `npm.cmd test` (`3 passed`) — Passed (`vite build` completing)
