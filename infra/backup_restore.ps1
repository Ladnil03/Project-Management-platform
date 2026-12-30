$ErrorActionPreference = "Stop"
$backupFile = "backup_$(Get-Date -Format 'yyyyMMdd_HHmmss').dump"

Write-Host "Creating PostgreSQL custom-format backup: $backupFile"
docker compose exec -T db pg_dump -U postgres -Fc pm > $backupFile

Write-Host "Verifying restore into temporary database pm_restore_verify..."
docker compose exec -T db psql -U postgres -c "DROP DATABASE IF EXISTS pm_restore_verify;"
docker compose exec -T db psql -U postgres -c "CREATE DATABASE pm_restore_verify;"
Get-Content -Raw -Encoding Byte $backupFile | docker compose exec -T db pg_restore -U postgres -d pm_restore_verify --no-owner --role=postgres

$rev = docker compose exec -T db psql -U postgres -d pm_restore_verify -Atc "SELECT version_num FROM alembic_version"
Write-Host "Restored alembic_version: $rev"
docker compose exec -T db psql -U postgres -d pm_restore_verify -c "SELECT count(*) AS organisations FROM organisations; SELECT count(*) AS projects FROM projects;"
docker compose exec -T db psql -U postgres -c "DROP DATABASE IF EXISTS pm_restore_verify;"
Write-Host "Backup and restore verification succeeded."
