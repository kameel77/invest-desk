"""Reader and integrity check for Stooq bulk ASCII archives.

Expected layout: a zip (or an unpacked folder) of ``*.txt`` files, one per
ticker, with the header ``<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,...,<OPENINT>``.
"""
from __future__ import annotations

import datetime as dt
import io
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterator

import pandas as pd

HEADER = ("<TICKER>", "<PER>", "<DATE>", "<TIME>", "<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>", "<VOL>")
STALE_DAYS = 90
# Delisted GPW companies with long histories: PGNiG and Lotos (both 2022).
GPW_DELISTED_PROBES = ("PGN", "LTS")


def iter_files(source: Path) -> Iterator[tuple[str, bytes]]:
    """Yield (relative path, content) for every ticker file."""
    if source.is_dir():
        for path in sorted(source.rglob("*.txt")):
            yield path.relative_to(source).as_posix(), path.read_bytes()
        return
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():
            if name.lower().endswith(".txt"):
                yield name, archive.read(name)


def read_tickers(source: Path, wanted: Callable[[str, str], bool]) -> dict[str, tuple[str, pd.DataFrame]]:
    """Parse only files where ``wanted(category, TICKER)`` holds: {ticker: (category, frame)}."""
    out = {}

    def keep(name: str) -> bool:
        return name.lower().endswith(".txt") and wanted(category(name).lower(), PurePosixPath(name).stem.upper())

    def add(name: str, content: bytes) -> None:
        if content.strip():
            out[PurePosixPath(name).stem.upper()] = (category(name).lower(), parse(content))

    if source.is_dir():
        for path in sorted(source.rglob("*.txt")):
            name = path.relative_to(source).as_posix()
            if keep(name):
                add(name, path.read_bytes())
        return out
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():
            if keep(name):
                add(name, archive.read(name))
    return out


def category(name: str) -> str:
    """Folder that describes the instrument type, ignoring numbered subfolders."""
    parts = [p for p in PurePosixPath(name).parts[:-1] if not p.isdigit()]
    return parts[-1] if parts else "?"


def parse(content: bytes) -> pd.DataFrame:
    frame = pd.read_csv(io.BytesIO(content), dtype={"<DATE>": str, "<TIME>": str})
    missing = [c for c in HEADER if c not in frame.columns]
    if missing:
        raise ValueError(f"unexpected Stooq header, missing {missing}")
    out = pd.DataFrame({
        "ticker": frame["<TICKER>"].astype(str).str.upper(),
        "date": pd.to_datetime(frame["<DATE>"], format="%Y%m%d"),
        "open": frame["<OPEN>"], "high": frame["<HIGH>"], "low": frame["<LOW>"],
        "close": frame["<CLOSE>"], "volume": frame["<VOL>"],
    })
    return out


def _span(content: bytes) -> tuple[str, dt.date, dt.date, int] | None:
    """Ticker, first day, last day, rows. Reads the edges only, so 10k files stay fast."""
    lines = content.strip().splitlines()
    if len(lines) < 2:
        return None
    if tuple(lines[0].decode("ascii", "replace").strip().split(",")[:9]) != HEADER:
        raise ValueError("unexpected Stooq header")
    first, last = lines[1].decode().split(","), lines[-1].decode().split(",")
    day = lambda s: dt.datetime.strptime(s, "%Y%m%d").date()  # noqa: E731
    return first[0].upper(), day(first[2]), day(last[2]), len(lines) - 1


def verify(source: Path) -> dict[str, Any]:
    """Summarise an archive: coverage, damage, and whether delisted tickers survive."""
    source = Path(source)
    if not source.is_dir():
        with zipfile.ZipFile(source) as archive:
            damaged = archive.testzip()
        if damaged:
            raise ValueError(f"archive is damaged, first bad file: {damaged}")
    rows, empty, bad = [], [], []
    for name, content in iter_files(source):
        try:
            span = _span(content)
        except (ValueError, IndexError):
            bad.append(name)
            continue
        if span is None:
            empty.append(name)
        else:
            rows.append((category(name), *span))
    if not rows:
        raise ValueError(f"{source}: no readable ticker files")
    frame = pd.DataFrame(rows, columns=["category", "ticker", "first", "last", "rows"])
    newest = frame["last"].max()
    frame["ended"] = frame["last"].map(lambda d: (newest - d).days > STALE_DAYS)
    groups = {
        str(cat): {
            "tickers": int(len(g)),
            "ended": int(g["ended"].sum()),
            "earliest": str(g["first"].min()),
            "median_years": round(float((g["rows"] / 252).median()), 1),
        }
        for cat, g in frame.groupby("category")
    }
    tickers = set(frame["ticker"])
    return {
        "source": source.name, "newest_day": str(newest), "tickers": int(len(frame)),
        "ended": int(frame["ended"].sum()), "empty_files": len(empty),
        "bad_files": bad[:20], "bad_count": len(bad), "categories": groups,
        "gpw_delisted_probes": {t: t in tickers for t in GPW_DELISTED_PROBES},
    }
