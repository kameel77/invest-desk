"""The daily job started by the server: runs, reports that it is running, and stops with the server."""
from __future__ import annotations

import asyncio
import os
import sys
import time

import pytest

from app import config, scheduler


def test_run_once_reports_progress_and_the_result(monkeypatch):
    monkeypatch.setattr(scheduler, "COMMAND", (sys.executable, "-c", "import time; time.sleep(.3); raise SystemExit(3)"))

    async def go():
        task = asyncio.create_task(scheduler.run_once())
        await asyncio.sleep(.15)
        assert scheduler.running()
        assert await task == 3
        assert not scheduler.running()
    asyncio.run(go())


def test_loop_survives_failures_and_checks_again(monkeypatch):
    calls = []

    async def once():
        calls.append(1)
        if len(calls) == 1:
            raise OSError("no such file")
        return 1
    monkeypatch.setattr(scheduler, "run_once", once)
    monkeypatch.setattr(scheduler, "CHECK_EVERY", 0)

    async def go():
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(scheduler.loop(), .1)
    asyncio.run(go())
    assert len(calls) > 2


def test_stopping_the_server_stops_the_job_and_its_step(monkeypatch, tmp_path):
    # The job starts its own child, as run_daily does for every step.
    pid_file = tmp_path / "step.pid"
    step = f"import os, time; open({str(pid_file)!r}, 'w').write(str(os.getpid())); time.sleep(60)"
    monkeypatch.setattr(scheduler, "COMMAND", (sys.executable, "-c", f"import subprocess, sys; subprocess.run([sys.executable, '-c', {step!r}])"))

    async def go():
        task = asyncio.create_task(scheduler.loop())
        for _ in range(100):
            await asyncio.sleep(.05)
            if pid_file.exists() and pid_file.read_text():
                break
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(go())
    pid = int(pid_file.read_text())
    for _ in range(100):
        try:
            os.kill(pid, 0)
            with open(f"/proc/{pid}/stat") as f:      # a zombie waiting for init has stopped as well
                if f.read().rsplit(")", 1)[1].split()[0] == "Z":
                    break
        except (ProcessLookupError, FileNotFoundError):
            break
        time.sleep(.05)
    else:
        pytest.fail("the step is still running")
    assert not scheduler.running()


def test_off_by_default():
    assert config.DAILY is False
