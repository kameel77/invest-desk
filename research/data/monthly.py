"""Turn daily ticker files into one row per ticker and month.

Timing, for a month whose last session is ``t``:

* features use prices up to and including the close of ``t``;
* the position is opened at the close of ``t+1`` and held until the close of
  the first session after the next month end;
* ``label_end`` is that exit day.

Filters never use the price level. Archive prices are adjusted for later
splits, so "price above 5 dollars" would leak which companies split afterwards.
Dollar volume does not have that problem.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from . import stooq

MIN_HISTORY = 252
MAX_GAP_DAYS = 7      # a ticker without a recent quote cannot be traded
DRIVER_WINDOW = 252
DRIVER_CHANGE = 21


def schedule(calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """Signal, entry and exit days. The unfinished last month is dropped."""
    cal = pd.DatetimeIndex(calendar).sort_values().unique()
    pos = pd.Series(np.arange(len(cal)), index=cal)
    last = pos.groupby([cal.year, cal.month]).max().to_numpy()
    last = last[last + 1 < len(cal)]
    out = pd.DataFrame({"date": cal[last], "entry": cal[last + 1]})
    out["exit"] = out["entry"].shift(-1)
    return out.dropna().reset_index(drop=True)


def _at(series: pd.Series, days: pd.DatetimeIndex) -> np.ndarray:
    """Last known value on each day."""
    where = series.index.searchsorted(days, side="right") - 1
    values = series.to_numpy(float)
    return np.where(where >= 0, values[np.maximum(where, 0)], np.nan)


def driver_features(ret: pd.Series, drivers: dict[str, pd.DataFrame], days: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Sensitivity to each driver times the driver's latest known move.

    ``drivers`` maps a name to a frame with ``change`` indexed by observation
    date and ``available_from``. Both the sensitivity and the move are looked up
    by publication date.
    """
    out = {}
    for name, frame in drivers.items():
        x = frame["change"]
        y = ret.reindex(x.index)
        x = x.where(y.notna())
        roll = dict(window=DRIVER_WINDOW, min_periods=DRIVER_WINDOW // 2)
        beta = y.rolling(**roll).cov(x) / x.rolling(**roll).var()
        move = frame["change"].rolling(DRIVER_CHANGE).sum()
        value = pd.Series((beta * move).to_numpy(), index=pd.DatetimeIndex(frame["available_from"]))
        value = value[~value.index.duplicated(keep="last")].sort_index()
        out[f"drv_{name}"] = _at(value, days)
    return out


def ticker_months(daily: pd.DataFrame, plan: pd.DataFrame, newest: pd.Timestamp,
                  drivers: dict[str, pd.DataFrame] | None = None) -> pd.DataFrame | None:
    """Monthly rows for one ticker. ``daily`` has ``date``, ``close``, ``volume``."""
    daily = daily.drop_duplicates("date", keep="last").sort_values("date")
    daily = daily[(daily["close"] > 0) & np.isfinite(daily["close"])]
    if len(daily) <= MIN_HISTORY:
        return None
    idx = pd.DatetimeIndex(daily["date"])
    close = pd.Series(daily["close"].to_numpy(float), index=idx)
    value = close * daily["volume"].to_numpy(float)
    ret = close.pct_change()

    signals = pd.DatetimeIndex(plan["date"])
    where = idx.searchsorted(signals, side="right") - 1
    fresh = np.zeros(len(plan), dtype=bool)
    ok = where >= MIN_HISTORY
    fresh[ok] = (signals[ok] - idx[where[ok]]).days <= MAX_GAP_DAYS
    if not fresh.any():
        return None
    plan = plan[fresh]
    days = pd.DatetimeIndex(plan["date"])

    traded = value.where(value > 0)
    dollar63 = value.rolling(63).median()
    features = {
        "mom12_1": close.shift(21) / close.shift(252) - 1,
        "mom6_1": close.shift(21) / close.shift(126) - 1,
        "rev1": close / close.shift(21) - 1,
        "vol63": ret.rolling(63).std(),
        "max21": ret.rolling(21).max(),
        "high52": close / close.rolling(252).max(),
        "illiq": (ret.abs() / traded).rolling(63, min_periods=40).mean(),
        "volume_trend": value.rolling(21).mean() / value.rolling(252).mean().where(lambda v: v > 0),
        "dollar_volume": dollar63,
    }
    out = pd.DataFrame({k: _at(v, days) for k, v in features.items()})
    for name, col in driver_features(ret, drivers or {}, days).items():
        out[name] = col

    entry, exit_ = pd.DatetimeIndex(plan["entry"]), pd.DatetimeIndex(plan["exit"])
    out.insert(0, "date", days)
    out["label_end"] = exit_
    out["fwd_ret"] = _at(close, exit_) / _at(close, entry) - 1
    gone = (newest - idx[-1]).days > stooq.STALE_DAYS
    out["ended"] = gone & (idx[-1] < exit_)
    return out.replace([np.inf, -np.inf], np.nan)


def build(source: Path, benchmark: str, stock_categories: Callable[[str], bool],
          drivers: dict[str, pd.DataFrame] | None = None,
          progress: Callable[[int], None] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read an archive. Returns (monthly stock panel, benchmark period returns)."""
    bench = None
    for name, content in stooq.iter_files(source):
        if Path(name).stem.upper() == benchmark.upper():
            bench = stooq.parse(content)
            break
    if bench is None:
        raise ValueError(f"benchmark {benchmark} not found in {source}")
    calendar = pd.DatetimeIndex(bench["date"])
    plan, newest = schedule(calendar), calendar.max()
    px = pd.Series(bench["close"].to_numpy(float), index=calendar)
    market = pd.DataFrame({"date": plan["date"],
                           "etf": _at(px, pd.DatetimeIndex(plan["exit"])) / _at(px, pd.DatetimeIndex(plan["entry"])) - 1})
    parts = []
    for i, (name, content) in enumerate(stooq.iter_files(source)):
        if progress and i % 1000 == 0:
            progress(i)
        if not stock_categories(stooq.category(name)) or not content.strip():
            continue
        try:
            daily = stooq.parse(content)
        except ValueError:
            continue  # reported separately by tools.verify_stooq
        rows = ticker_months(daily, plan, newest, drivers)
        if rows is not None:
            rows.insert(1, "symbol", Path(name).stem.upper())
            parts.append(rows)
    if not parts:
        raise ValueError(f"no stocks with enough history in {source}")
    return pd.concat(parts, ignore_index=True), market


def universe(panel: pd.DataFrame, size: int) -> pd.DataFrame:
    """The ``size`` most traded stocks of each month, chosen with past volume only."""
    usable = panel.dropna(subset=["dollar_volume", "mom12_1", "fwd_ret"])
    usable = usable[usable["dollar_volume"] > 0]
    rank = usable.groupby("date")["dollar_volume"].rank(ascending=False, method="first")
    return usable[rank <= size].sort_values(["date", "symbol"]).reset_index(drop=True)
