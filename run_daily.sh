#!/usr/bin/env bash
# Run the whole daily job now. install_service.sh schedules it, so cron is not needed.
set -euo pipefail
cd "$(dirname "$0")"
exec .venv/bin/python -m tools.run_daily "$@"
