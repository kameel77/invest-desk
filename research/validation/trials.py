"""Append-only log of every experiment.

The number of attempts decides how impressive the best result has to be, so
failed and repeated runs are logged too.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from app import config

DEFAULT_LOG = Path(config.ROOT) / "reports" / "research_trials.jsonl"


def log_trial(family: str, params: dict[str, Any], result: dict[str, Any],
              path: Path = DEFAULT_LOG) -> dict[str, Any]:
    entry = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
             "family": family, "params": params, "result": result}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True, default=str) + "\n")
    return entry


def count_trials(family: str | None = None, path: Path = DEFAULT_LOG) -> int:
    if not path.exists():
        return 0
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return sum(1 for r in rows if family is None or r["family"] == family)


def count_variants(family: str, current: dict[str, Any] | None = None, path: Path = DEFAULT_LOG) -> int:
    """Distinct model variants tried before ``current``. Repeating a run adds none."""
    if not path.exists():
        return 0
    seen: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row["family"] == family:
                seen[json.dumps(row["params"], sort_keys=True)] = int(row["params"].get("n_variants", 1))
    seen.pop(json.dumps(current, sort_keys=True), None)
    return sum(seen.values())
