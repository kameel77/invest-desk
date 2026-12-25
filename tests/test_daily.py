"""Reliability: backups that can be restored, a daily job that catches up, alarms that are not noise."""
from __future__ import annotations

import datetime as dt
import gzip
import sqlite3
from pathlib import Path

import pytest

from app import backup, config, daily, db, execution, gpw_paper
from tools import install_service, run_daily

DAY = dt.date(2026, 12, 31)


def at(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text).replace(tzinfo=daily.WARSAW)


def decide(signal: str) -> None:
    gpw_paper.record(dt.date.fromisoformat(signal), {b: {"A": "Alfa"} for b in gpw_paper.BOOKS}, now=1.0)


def signal_dates(path) -> list[str]:
    conn = sqlite3.connect(str(path))
    rows = [r[0] for r in conn.execute("SELECT signal_date FROM gpw_paper WHERE book='ranking' ORDER BY 1")]
    conn.close()
    return rows


# --- backup ---------------------------------------------------------------

def test_backup_has_the_latest_writes_and_restores():
    decide("2026-12-31")          # still in the WAL file: the connection stays open
    path = backup.create(DAY)
    assert path.name == "trading-2026-12-31.db.gz" and backup.available() == [path]
    decide("2027-01-29")
    before = backup.restore(path)
    assert signal_dates(config.DB_PATH) == ["2026-12-31"]
    assert signal_dates(before) == ["2026-12-31", "2027-01-29"]
    assert not [p for p in config.DATA_DIR.iterdir() if p.is_dir() and p.name.startswith("tmp")]


def test_reset_archive_has_the_latest_writes():
    decide("2026-12-31")
    archive = execution.reset()["archive"]
    assert signal_dates(archive) == ["2026-12-31"] == signal_dates(config.DB_PATH)   # reset leaves decisions alone


def test_damaged_backup_is_refused():
    decide("2026-12-31")
    bad = config.DATA_DIR / "bad.db.gz"
    with gzip.open(bad, "wb") as f:
        f.write(b"not a database" * 1000)
    with pytest.raises(sqlite3.DatabaseError):
        backup.restore(bad)
    assert signal_dates(config.DB_PATH) == ["2026-12-31"]


def test_retention_keeps_recent_days_and_one_per_month():
    config.BACKUP_DIR.mkdir()
    days = [dt.date(2025, 1, 1) + dt.timedelta(days=i) for i in range(700)]
    files = [config.BACKUP_DIR / f"trading-{d}.db.gz" for d in days]
    for f in files:
        f.touch()
    other = config.BACKUP_DIR / "trading-mine.db.gz"
    other.touch()
    kept = set(files) - set(backup._expired(backup.available()))
    assert set(files[-14:]) <= kept and len(kept) == 14 + 10     # November and December are already among the daily ones
    assert config.BACKUP_DIR / "trading-2026-03-31.db.gz" in kept and other not in backup.available()


# --- schedule -------------------------------------------------------------

@pytest.mark.parametrize("now, due", [
    ("2026-12-28 18:29", "2026-12-25 18:30"),    # Monday before the run: Friday
    ("2026-12-28 18:30", "2026-12-28 18:30"),
    ("2027-01-02 09:00", "2027-01-01 18:30"),    # Saturday
])
def test_last_due(now, due):
    assert daily.last_due(at(now)) == at(due)


@pytest.fixture
def job(monkeypatch):
    """Fake steps. ``job.broken`` holds modules that fail, ``job.during`` runs inside the GPW step."""
    class Job:
        broken: set[str] = set()
        ran: list[str] = []
        messages: list[str] = []
        during = staticmethod(lambda: None)
    Job.broken, Job.ran, Job.messages = set(), [], []

    def execute(module):
        Job.ran.append(module)
        if module == "tools.run_gpw_paper":
            Job.during()
        return module not in Job.broken, "brak sieci" if module in Job.broken else "gotowe"
    monkeypatch.setattr(run_daily, "execute", execute)
    monkeypatch.setattr(run_daily, "notify", lambda message, title="": Job.messages.append(message))
    return Job


def test_runs_once_per_day_and_catches_up(job):
    assert run_daily.run(at("2026-12-28 19:00"), True) and len(job.ran) == 4
    assert run_daily.run(at("2026-12-28 19:30"), True) and len(job.ran) == 4
    assert run_daily.run(at("2026-12-29 08:00"), True) and len(job.ran) == 4
    assert run_daily.run(at("2026-12-31 08:00"), True) and len(job.ran) == 8      # was off for two evenings
    assert run_daily.run(at("2026-12-31 08:05"), False) and len(job.ran) == 12    # by hand: always
    assert not job.messages


def test_retries_only_the_failed_step_and_warns_once(job):
    job.broken = {"tools.run_gpw_paper"}
    for i in range(12):
        assert not run_daily.run(at("2026-12-28 19:00") + dt.timedelta(minutes=30 * i), True)
    assert job.ran.count("tools.run_gpw_paper") == run_daily.MAX_ATTEMPTS and job.ran.count("tools.backup") == 1
    assert len(job.messages) == 1 and "Ranking GPW" in job.messages[0] and "brak sieci" in job.messages[0]
    got = daily.status(at("2026-12-28 23:00"))
    assert got["status"] == "failed" and [s["name"] for s in got["steps"] if not s["ok"]] == ["Ranking GPW"]
    job.broken = set()
    assert run_daily.run(at("2026-12-29 19:00"), True)
    assert daily.status(at("2026-12-29 20:00"))["status"] == "ok"


def test_announces_a_new_decision(job):
    job.during = lambda: decide("2026-12-31")
    run_daily.run(at("2027-01-01 18:40"), True)
    run_daily.run(at("2027-01-04 18:40"), True)
    assert len(job.messages) == 1 and "2026-12-31" in job.messages[0]


def test_reports_a_missed_month_once(job):
    run_daily.run(at("2026-12-28 19:00"), True)            # installed in December: November is not a miss
    for day in ("2027-01-08", "2027-01-11", "2027-01-12"):
        run_daily.run(at(f"{day} 19:00"), True)
    assert len(job.messages) == 1 and "2026-12" in job.messages[0]
    decide("2027-01-29")
    run_daily.run(at("2027-02-15 19:00"), True)
    assert len(job.messages) == 1


def test_dashboard_sees_a_job_that_stopped(job):
    from app.main import daily_state
    assert daily_state() == {"status": "never", "steps": [], "on_server": False, "running": False}
    run_daily.run(at("2026-12-28 19:00"), True)
    assert daily.status(at("2026-12-29 18:45"))["status"] == "ok"       # today's run may still be going
    assert daily.status(at("2026-12-29 22:00"))["status"] == "late"


def test_step_result_comes_from_the_process(monkeypatch):
    assert run_daily.execute("tools.no_such_module")[0] is False
    ok, message = run_daily.execute("tools.backup")
    assert isinstance(ok, bool) and message


def test_notification_text_is_not_a_script(monkeypatch):
    calls = []
    monkeypatch.setattr(run_daily.shutil, "which", lambda name: "/usr/bin/osascript")
    monkeypatch.setattr(run_daily.subprocess, "run", lambda args, **kw: calls.append(args))
    run_daily.notify('" & (do shell script "id") & "')
    assert calls[0][-2] == '" & (do shell script "id") & "' and not any("id" in x for x in calls[0][:-2])


def test_launchd_agents():
    got = install_service.agents(Path("/Users/x/A & B"), {"TD_BACKUP_DIR": "/Volumes/K", "SECRET": "x"})
    job, server = got[install_service.DAILY], got[install_service.SERVER]
    assert job["ProgramArguments"] == ["/Users/x/A & B/.venv/bin/python", "-m", "tools.run_daily", "--if-due"]
    assert job["StartInterval"] == 1800 and job["RunAtLoad"] and "KeepAlive" not in job
    assert server["KeepAlive"] and "8770" in server["ProgramArguments"]
    assert job["EnvironmentVariables"]["TD_BACKUP_DIR"] == "/Volumes/K" and "SECRET" not in str(got)
