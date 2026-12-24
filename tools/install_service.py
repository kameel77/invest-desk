"""Pliki usług launchd (macOS): serwer i zadanie dzienne. Woła je install_service.sh."""
from __future__ import annotations

import os
import plistlib
import sys
from pathlib import Path
from typing import Any, Mapping

from app import config

SERVER, DAILY = "ai.hermes.tradingdesk", "ai.hermes.tradingdesk.daily"
CHECK_EVERY = 1800
PASSED_ON = ("TD_DATA_DIR", "TD_BACKUP_DIR")


def agents(root: Path, env: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    python = str(root / ".venv" / "bin" / "python")
    passed = {k: env[k] for k in PASSED_ON if env.get(k)}
    common = {"WorkingDirectory": str(root), "RunAtLoad": True}
    return {
        SERVER: {
            **common, "Label": SERVER, "KeepAlive": True,
            "ProgramArguments": [python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                                 "--port", env.get("TD_PORT") or "8770", "--log-level", "warning"],
            "EnvironmentVariables": {"TD_SCAN_INTERVAL": "600", **passed},
            "StandardOutPath": str(root / "logs" / "server.out"), "StandardErrorPath": str(root / "logs" / "server.err"),
        },
        # Wakes often and decides by itself whether anything is due, so a computer
        # that was off at 18:30 catches up.
        DAILY: {
            **common, "Label": DAILY, "StartInterval": CHECK_EVERY,
            "ProgramArguments": [python, "-m", "tools.run_daily", "--if-due"],
            "EnvironmentVariables": {"PYTHONUNBUFFERED": "1", **passed},
            "StandardOutPath": str(root / "logs" / "daily.log"), "StandardErrorPath": str(root / "logs" / "daily.log"),
        },
    }


def main() -> None:
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    (config.ROOT / "logs").mkdir(exist_ok=True)
    for label, content in agents(config.ROOT, os.environ).items():
        path = folder / f"{label}.plist"
        path.write_bytes(plistlib.dumps(content))
        print(path)


if __name__ == "__main__":
    main()
