"""State of the daily job, shared by ``tools.run_daily`` and the dashboard.

The dashboard reads it because a scheduler that has stopped cannot report that
it has stopped.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from . import config

WARSAW = ZoneInfo("Europe/Warsaw")
RUN_AT = dt.time(18, 30)          # weekdays, after the GPW close
LATE_AFTER = dt.timedelta(hours=3)


def last_due(now: dt.datetime) -> dt.datetime:
    """The latest moment the job should have started."""
    day = now.astimezone(WARSAW).date()
    while True:
        due = dt.datetime.combine(day, RUN_AT, WARSAW)
        if day.weekday() < 5 and due <= now:
            return due
        day -= dt.timedelta(days=1)


def state_path() -> Path:
    return config.DATA_DIR / "daily.json"


def load() -> dict[str, Any]:
    try:
        return json.loads(state_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(state: dict[str, Any]) -> None:
    tmp = state_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(state_path())


def status(now: dt.datetime | None = None) -> dict[str, Any]:
    """For the dashboard: never | ok | failed | late, with the failed steps."""
    now = now or dt.datetime.now(WARSAW)
    state = load()
    if not state:
        return {"status": "never", "steps": []}
    due = last_due(now)
    steps = [{"name": s["label"], "ok": s["ok"], "message": s["message"]} for s in state["steps"].values()]
    if dt.datetime.fromisoformat(state["slot"]) < due and now - due > LATE_AFTER:
        result = "late"
    else:
        result = "ok" if all(s["ok"] for s in steps) else "failed"
    return {"status": result, "last_run": state["last_run"], "steps": steps}
