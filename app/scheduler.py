"""Runs the daily job from inside the server (TD_DAILY=1), for hosts without launchd or cron.

It only wakes ``tools.run_daily --if-due`` every half hour. That tool decides what is
due, retries failed steps and holds a lock, so a second scheduler does no harm. The job
gets its own process: a crash or a long download there cannot take the dashboard down.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import sys

from . import config

log = logging.getLogger("trading.daily")
CHECK_EVERY = 1800
COMMAND = (sys.executable, "-m", "tools.run_daily", "--if-due")

_running = False


def running() -> bool:
    return _running


async def run_once() -> int:
    """One check. The job's output goes to the server log."""
    global _running
    proc = await asyncio.create_subprocess_exec(*COMMAND, cwd=config.ROOT, start_new_session=True,
                                                stdin=asyncio.subprocess.DEVNULL)
    _running = True
    try:
        return await proc.wait()
    finally:
        _running = False
        if proc.returncode is None:       # the server is stopping: take the job and its steps along
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGTERM)
            await proc.wait()


async def loop() -> None:
    while True:
        try:
            code = await run_once()
            if code:
                log.warning("daily job finished with code %s; it will be retried", code)
        except OSError as exc:
            log.error("daily job did not start: %s", exc)
        await asyncio.sleep(CHECK_EVERY)
