#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="backup_$(date +%Y%m%d_%H%M%S).dump"
echo "Creating PostgreSQL backup: ${BACKUP_FILE}"
docker compose exec -T db pg_dump -U postgres -Fc pm > "${BACKUP_FILE}"

echo "Verifying restore into temporary database pm_restore_verify..."
docker compose exec -T db psql -U postgres -c "DROP DATABASE IF EXISTS pm_restore_verify;"
docker compose exec -T db psql -U postgres -c "CREATE DATABASE pm_restore_verify;"
docker compose exec -T db pg_restore -U postgres -d pm_restore_verify --no-owner --role=postgres < "${BACKUP_FILE}"

REV=$(docker compose exec -T db psql -U postgres -d pm_restore_verify -Atc "SELECT version_num FROM alembic_version")
echo "Restored alembic_version: ${REV}"
docker compose exec -T db psql -U postgres -d pm_restore_verify -c "SELECT count(*) AS organisations FROM organisations; SELECT count(*) AS projects FROM projects;"
docker compose exec -T db psql -U postgres -c "DROP DATABASE IF EXISTS pm_restore_verify;"
echo "Backup and restore verification succeeded."
