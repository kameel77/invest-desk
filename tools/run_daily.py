"""Zadanie dzienne: kopia bazy, test sygnałów i oba rachunki papierowe.

    python -m tools.run_daily             # wszystko teraz
    python -m tools.run_daily --if-due    # tylko zaległe kroki (tak woła je harmonogram)
    python -m tools.run_daily --test-notification

Harmonogram budzi zadanie co 30 minut, a ono samo sprawdza, czy od ostatniej
godziny 18:30 w dzień roboczy wszystko się udało. Dzięki temu nadrabia czas,
gdy komputer był wyłączony, i ponawia nieudane kroki.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import os
import shutil
import subprocess
import sys
from typing import Any

from app import config, daily, db

STEPS = {
    "backup": ("Kopia bazy", "tools.backup"),
    "etf": ("Rachunek ETF", "tools.run_etf_paper"),
    "gpw": ("Ranking GPW", "tools.run_gpw_paper"),
    "signals": ("Test sygnałów", "tools.daily_backtest"),
}
ACCOUNTS = {"etf_paper": "koszyka ETF", "gpw_paper": "rankingu GPW"}
TIMEOUT = 3 * 3600
MAX_ATTEMPTS = 8       # per step and day
NOTIFY_AFTER = 3       # a network that is not up yet after waking is not worth an alarm
DECISION_DAYS = 10     # same window as app.gpw_paper.MAX_SIGNAL_AGE


def notify(message: str, title: str = "Invest Desk") -> None:
    """macOS notification. Text goes in as arguments, so it is never run as a script."""
    print(f"[powiadomienie] {message}", flush=True)
    if not shutil.which("osascript"):
        return
    script = ["on run argv", "display notification (item 1 of argv) with title (item 2 of argv)", "end run"]
    try:
        subprocess.run(["osascript", *(x for line in script for x in ("-e", line)), message, title], timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Powiadomienie nie wyszło: {exc}", flush=True)


def execute(module: str) -> tuple[bool, str]:
    """Run one step in its own process. Returns (success, last line of output)."""
    try:
        done = subprocess.run([sys.executable, "-m", module], cwd=config.ROOT, timeout=TIMEOUT, text=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except subprocess.TimeoutExpired:
        return False, f"przerwane po {TIMEOUT // 3600} h"
    print(done.stdout, flush=True)
    lines = [x.strip() for x in done.stdout.splitlines() if x.strip()]
    return done.returncode == 0, (lines[-1] if lines else f"kod {done.returncode}")[:200]


def last_decisions() -> dict[str, str | None]:
    return {t: db.get_conn().execute(f"SELECT MAX(signal_date) FROM {t}").fetchone()[0] for t in ACCOUNTS}


def missed_month(now: dt.datetime, since: str, last: str | None) -> str | None:
    """Month whose GPW decision never happened although the job was already installed."""
    first = now.date().replace(day=1)
    if (now.date() - first).days < DECISION_DAYS or since >= str(first + dt.timedelta(days=DECISION_DAYS)):
        return None
    month = f"{first - dt.timedelta(days=1):%Y-%m}"
    return None if last and last[:7] >= month else month


def run(now: dt.datetime, only_due: bool) -> bool:
    """Run the steps that are due. Returns False when any of them has failed."""
    slot, state = daily.last_due(now).isoformat(), daily.load()
    if state.get("slot") != slot:
        state = {"slot": slot, "since": state.get("since", str(now.date())), "missed": state.get("missed"), "steps": {}}
    steps: dict[str, Any] = state["steps"]
    todo = [k for k in STEPS if not only_due
            or not (k in steps and (steps[k]["ok"] or steps[k]["attempts"] >= MAX_ATTEMPTS))]
    if not todo:
        return all(s["ok"] for s in steps.values())
    print(f"=== {now:%Y-%m-%d %H:%M} ===", flush=True)
    db.init_db()
    before = last_decisions()
    for key in todo:
        label, module = STEPS[key]
        print(f"--- {label}", flush=True)
        ok, message = execute(module)
        attempts = steps.get(key, {}).get("attempts", 0) + 1
        steps[key] = {"label": label, "ok": ok, "attempts": attempts, "message": message}
        state["last_run"] = dt.datetime.now(daily.WARSAW).isoformat(timespec="seconds")
        daily.save(state)
        if not ok and attempts == NOTIFY_AFTER:
            notify(f"{label}: nie działa od {attempts} prób. {message}")
    after = last_decisions()
    for table, name in ACCOUNTS.items():
        if after[table] != before[table]:
            notify(f"Nowa decyzja {name}, na danych z {after[table]}. Skład jest w pulpicie.")
    month = missed_month(now, state["since"], after["gpw_paper"])
    if month and state["missed"] != month:
        state["missed"] = month
        notify(f"Ranking GPW nie podjął decyzji za {month}. Skład zostaje bez zmian do następnego miesiąca.")
    daily.save(state)
    failed = [s["label"] for s in steps.values() if not s["ok"]]
    print("Nie udało się: " + ", ".join(failed) if failed else "Wszystko gotowe.", flush=True)
    return not failed


def main() -> None:
    parser = argparse.ArgumentParser(description="Zadanie dzienne")
    parser.add_argument("--if-due", action="store_true", help="tylko zaległe kroki")
    parser.add_argument("--test-notification", action="store_true", help="wyślij próbne powiadomienie")
    args = parser.parse_args()
    if args.test_notification:
        notify("Powiadomienia działają. Dam znać o nowej decyzji albo o błędzie.")
        return
    with open(config.DATA_DIR / "daily.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Zadanie dzienne już trwa.")
            return
        os.nice(10)      # the dashboard, and other apps on the same server, go first
        ok = run(dt.datetime.now(daily.WARSAW), args.if_due)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
