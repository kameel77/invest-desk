"""Local Parquet store with point-in-time reads.

Each download is kept as its own dated file. Sources rewrite history, so the
dated copies become a real vintage archive from the first download onwards.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd

from app import config

from .catalog import CATALOG, Series, available_from


def macro_dir() -> Path:
    return Path(config.DATA_DIR) / "research" / "macro"


def save_macro(series: Series, values: pd.Series, fetched: dt.date | None = None) -> Path:
    fetched = fetched or dt.date.today()
    frame = pd.DataFrame({
        "date": values.index,
        "available_from": available_from(values.index, series),
        "value": values.to_numpy(dtype=float),
    })
    path = macro_dir() / series.id / f"{fetched.isoformat()}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return path


def load_macro(series_id: str, allow_revised: bool = False) -> pd.DataFrame:
    """Latest stored copy: ``date``, ``available_from``, ``value``."""
    series = CATALOG[series_id]
    if series.revised and not allow_revised:
        raise ValueError(f"{series_id} is revised after publication; today's copy would leak "
                         "later knowledge into a backtest")
    files = sorted((macro_dir() / series_id).glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"no stored data for {series_id}; run tools.research_fetch")
    return pd.read_parquet(files[-1])


def as_of(frame: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.Series:
    """Most recent value already public on each date (NaN before the first one)."""
    known = frame.sort_values(["available_from", "date"]).drop_duplicates("available_from", keep="last")
    series = pd.Series(known["value"].to_numpy(), index=pd.DatetimeIndex(known["available_from"]))
    idx = pd.DatetimeIndex(dates)
    return series.reindex(series.index.union(idx)).ffill().reindex(idx)
