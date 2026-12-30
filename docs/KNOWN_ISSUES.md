
# Known Issues and Limitations

## Phase 0–4 Environment Notes
1. **Git safe.directory ownership on Windows:** When the repository was initialized under a different Windows/sandbox account, `git status` may fail with `dubious ownership` until `git config --global --add safe.directory D:/Project/Project-Management` is configured for the current user.
2. **Database credential rotation:** `infra/init.sql` only executes on initial PostgreSQL volume creation. Changing `APP_DB_PASSWORD` in `.env` after the volume exists will not update `pm_runtime`'s password in PostgreSQL automatically.
3. **Production migration role:** Currently `migrate` runs as `postgres` locally so `0001_vector.py` can create the `vector` extension. Before production deployment, extension provisioning must be separated from a dedicated least-privilege migration role, and Phase 1+ migrations must explicitly `GRANT` table/sequence privileges to `pm_runtime`.
4. **Development-only proxy:** The Vite dev server (`frontend` container on port `5173`) proxies `/api` to `http://api:8000` and is intended for local development only, not production serving.
5. **Local C: drive storage constraint (No Docker):** Docker Desktop builds (especially `sentence-transformers` + `torch` + `ortools`) are intentionally skipped locally due to limited `C:\` drive space. Migrations `0004`–`0007`, `RUN_PG_TESTS=1` RLS tests, E2E, load, and backup/restore checks can be executed via GitHub Actions CI or against a lightweight PostgreSQL/Redis instance installed on `D:\`.
