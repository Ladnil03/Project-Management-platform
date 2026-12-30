#!/usr/bin/env bash
set -euo pipefail
exec uv run --no-project --python 3.12 python "$(dirname "$0")/backup_restore.py"
