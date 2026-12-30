# Local setup

Use Docker Engine with the Compose plugin and Linux containers. On Windows use Docker Desktop with a supported virtualization backend. Verify with `docker info` and `docker compose version`. Local development checks also use uv 0.11.24, Python 3.12 and Node 24.15.0.

If .env is absent, create it from .env.example. PowerShell uses `Copy-Item .env.example .env` and Linux uses `cp -n .env.example .env`. Generate two different values with `node -p "require('node:crypto').randomBytes(32).toString('hex')"` and set each variable in .env. Never commit this file. Keep credentials stable for an existing Postgres volume.

Run `docker compose up --build --wait`. Check `docker compose ps -a`. The migration should exit with code 0 and five long-running services should be healthy. Visit http://localhost:5173. Stop with `docker compose down` to retain the database volume.

For failures, inspect `docker compose logs migrate api worker` locally. Database initialization scripts run on first volume creation. Changing .env alone cannot rotate credentials. The Vite development server and internal Redis network are for local use only.
