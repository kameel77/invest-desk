"""Copies of the account database.

SQLite in WAL mode keeps recent writes in a side file, so copying ``trading.db``
alone can lose them. ``sqlite3.Connection.backup`` reads a consistent state even
while the server is writing.
"""
from __future__ import annotations

import datetime as dt
import gzip
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from . import config

KEEP_DAILY = 14
KEEP_MONTHLY = 12
NAME = re.compile(r"trading-(\d{4}-\d{2}-\d{2})\.db\.gz")


def snapshot(target: Path, source: Path | None = None) -> None:
    """Consistent, verified copy of a database. Replaces ``target`` only when the copy is sound."""
    source = config.DB_PATH if source is None else source
    if not Path(source).exists():
        raise FileNotFoundError(f"no database at {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(str(source), timeout=30)) as src, closing(sqlite3.connect(str(tmp))) as dst:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")   # one self-contained file
            state = dst.execute("PRAGMA quick_check").fetchone()[0]
        if state != "ok":
            raise ValueError(f"database copy is damaged: {state}")
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def available() -> list[Path]:
    """Backups, oldest first."""
    return sorted(p for p in config.BACKUP_DIR.glob("trading-*.db.gz") if NAME.fullmatch(p.name))


def _expired(files: list[Path]) -> list[Path]:
    """Keep the newest daily copies and the last copy of each recent month."""
    monthly = {p.name[:len("trading-2026-12")]: p for p in files}   # later files win
    keep = set(files[-KEEP_DAILY:]) | set(list(monthly.values())[-KEEP_MONTHLY:])
    return [p for p in files if p not in keep]


def create(day: dt.date | None = None) -> Path:
    """Today's compressed copy. A second run on the same day replaces the first."""
    target = config.BACKUP_DIR / f"trading-{day or dt.date.today()}.db.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    with tempfile.TemporaryDirectory(dir=config.DATA_DIR) as folder:
        plain = Path(folder) / "copy.db"
        snapshot(plain)
        with open(plain, "rb") as src, gzip.open(tmp, "wb", compresslevel=6) as dst:
            shutil.copyfileobj(src, dst)
    tmp.replace(target)
    for old in _expired(available()):
        old.unlink()
    return target


def restore(source: Path) -> Path:
    """Replace the content of the live database. Returns a copy of what was there before."""
    before = config.DATA_DIR / f"before_restore_{dt.datetime.now():%Y%m%d_%H%M%S}.db"
    with tempfile.TemporaryDirectory(dir=config.DATA_DIR) as folder:
        plain = Path(folder) / "restore.db"
        with gzip.open(source, "rb") as src, open(plain, "wb") as dst:
            shutil.copyfileobj(src, dst)
        checked = Path(folder) / "checked.db"
        snapshot(checked, plain)      # refuse a damaged backup before touching anything
        snapshot(before)
        with closing(sqlite3.connect(str(checked))) as src, closing(sqlite3.connect(str(config.DB_PATH), timeout=30)) as dst:
            src.backup(dst)
    return before
