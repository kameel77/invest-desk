#!/usr/bin/env bash
# Install two launchd services (macOS, user-level): the server and the daily job.
# They survive reboots, crashes and agent sessions — which a background process
# started from a chat session does not (it dies with SIGTERM on session close).
# Safe to run again, for example after moving the repository.
#   TD_BACKUP_DIR=/Volumes/Dysk/kopie ./install_service.sh   # keep backups elsewhere
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
AGENTS="$HOME/Library/LaunchAgents"
PY="$ROOT/.venv/bin/python"
PORT="${TD_PORT:-8770}"

if [[ ! -x "$PY" ]]; then
  echo "Brak venv: $PY" >&2
  echo "Najpierw: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-research.txt" >&2
  exit 1
fi
if ! "$PY" -c "import lightgbm, sklearn, pyarrow, python_calamine" 2>/dev/null; then
  echo "Brakuje pakietów dla rachunków papierowych." >&2
  echo "Najpierw: .venv/bin/pip install -r requirements-research.txt" >&2
  exit 1
fi

"$PY" -m tools.install_service "$AGENTS" | while read -r plist; do
  launchctl unload "$plist" 2>/dev/null || true
  launchctl load "$plist"
done
"$PY" -m tools.run_daily --test-notification
sleep 3

if curl -s -m 10 -o /dev/null "http://127.0.0.1:${PORT}/api/health"; then
  echo "Trading Desk działa jako usługa: http://127.0.0.1:${PORT}"
  echo "Zadanie dzienne: dni robocze po 18:30, log: $ROOT/logs/daily.log"
  echo "Nie widać powiadomienia? Ustawienia systemowe → Powiadomienia → Edytor skryptów"
  echo "Stop:  launchctl unload $AGENTS/ai.hermes.tradingdesk*.plist"
else
  echo "Nie udało się wystartować. Sprawdź: tail -20 $ROOT/logs/server.err" >&2
  exit 1
fi
