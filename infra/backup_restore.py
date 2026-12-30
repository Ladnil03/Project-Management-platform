"""Create a native PostgreSQL archive and verify it on a separate test server."""

import os
import secrets
import subprocess
from datetime import UTC, datetime
from pathlib import Path


def run(env: dict[str, str], *args: str) -> str:
    return subprocess.run(
        args, env=env, check=True, text=True, stdout=subprocess.PIPE
    ).stdout.strip()


def main() -> None:
    os.umask(0o077)
    source = os.environ.copy()
    # Never inherit source connection options or passwords for the restore.
    verify = {k: v for k, v in source.items() if not k.startswith("PG")}
    verify.update(
        {
            k.removeprefix("VERIFY_"): v
            for k, v in source.items()
            if k.startswith("VERIFY_PG")
        }
    )
    for key in ("PGHOST", "PGUSER", "PGDATABASE"):
        if not source.get(key) or not verify.get(key):
            raise SystemExit(f"Set {key} and VERIFY_{key} before running.")
    archive = Path(
        f"backup_{datetime.now(UTC):%Y%m%d_%H%M%S}_{secrets.token_hex(4)}.dump"
    )
    query = "SELECT version_num FROM public.alembic_version"
    expected = run(source, "psql", "-XAtw", "-v", "ON_ERROR_STOP=1", "-c", query)
    if not expected:
        raise SystemExit("Missing source migration revision.")
    run(source, "pg_dump", "--no-password", "--format=custom", "--file", str(archive))
    print(f"Created {archive}")
    target = "pm_verify_" + secrets.token_hex(10)
    maintenance = verify["PGDATABASE"]
    run(verify, "createdb", "-w", "--maintenance-db", maintenance, target)
    try:
        run(
            verify,
            "pg_restore",
            "-w",
            "--exit-on-error",
            "--no-owner",
            "--dbname",
            target,
            str(archive),
        )
        revision = run(
            verify, "psql", "-XAtw", "-d", target, "-v", "ON_ERROR_STOP=1", "-c", query
        )
        if revision != expected:
            raise SystemExit("Restored migration revision differs from source.")
        run(
            verify,
            "psql",
            "-XAtw",
            "-d",
            target,
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "SELECT count(*) FROM organisations; SELECT count(*) FROM projects; SELECT '[1]'::vector",
        )
        print(f"Restore verified at revision {revision}")
    finally:
        run(verify, "dropdb", "-w", "--maintenance-db", maintenance, target)


if __name__ == "__main__":
    main()
