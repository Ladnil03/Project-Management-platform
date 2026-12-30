$ErrorActionPreference = "Stop"
uv run --no-project --python 3.12 python (Join-Path $PSScriptRoot 'backup_restore.py')
exit $LASTEXITCODE
