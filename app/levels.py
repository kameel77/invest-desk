"""Chart overlays: moving averages, support and resistance zones, the owner's own levels.

Reading aids only. Nothing here feeds the scanner, the paper accounts or the GPW strategy.

A zone is a price area where the market turned at least twice. A turn is a bar whose
high (low) is the highest (lowest) of the ``PIVOT`` bars on each side, so the last
``PIVOT`` sessions never create one. Highs and lows are pooled, because broken
resistance often becomes support. Turns within one ATR of each other form one zone.
"""
from __future__ import annotations

import re
from typing import Any, Optional

import numpy as np
import pandas as pd

from . import db, signals

MAX_AVERAGES = 4
MAX_PERIOD = 400
WARMUP = 4 * MAX_PERIOD      # an EMA forgets its first bar well within this many
PIVOT = 5
LOOKBACK = 250               # about a year of sessions
ZONE_ATR = 1.0
MIN_TOUCHES = 2
PER_SIDE = 3


def parse_averages(text: str) -> list[tuple[str, str, int]]:
    """``"sma50,ema20"`` -> ``[("sma50", "sma", 50), ("ema20", "ema", 20)]``."""
    out: list[tuple[str, str, int]] = []
    for key in dict.fromkeys(k.strip().lower() for k in text.split(",") if k.strip()):
        m = re.fullmatch(r"(sma|ema)([1-9]\d{0,2})", key)
        if not m or not 2 <= int(m[2]) <= MAX_PERIOD:
            raise ValueError(f"nieznana średnia: {key[:20]} (sma lub ema, od 2 do {MAX_PERIOD} sesji)")
        out.append((key, m[1], int(m[2])))
    if len(out) > MAX_AVERAGES:
        raise ValueError(f"najwyżej {MAX_AVERAGES} średnie naraz")
    return out


def average(close: pd.Series, kind: str, period: int) -> pd.Series:
    if kind == "ema":
        return close.ewm(span=period, adjust=False, min_periods=period).mean()
    return close.rolling(period).mean()


def turning_points(high: np.ndarray, low: np.ndarray, width: int = PIVOT) -> list[float]:
    """Prices of confirmed swing highs and lows. Of equal neighbours only the first counts."""
    out: list[float] = []
    for i in range(width, len(high) - width):
        if high[i] > high[i - width:i].max() and high[i] >= high[i + 1:i + width + 1].max():
            out.append(float(high[i]))
        if low[i] < low[i - width:i].min() and low[i] <= low[i + 1:i + width + 1].min():
            out.append(float(low[i]))
    return out


def zones(df: pd.DataFrame, atr: float) -> list[dict[str, Any]]:
    """Every zone of the last ``LOOKBACK`` bars, from the lowest price up."""
    part = df.tail(LOOKBACK)
    groups: list[list[float]] = []
    for p in sorted(turning_points(part["high"].to_numpy(float), part["low"].to_numpy(float))):
        if groups and p - groups[-1][0] <= ZONE_ATR * atr:
            groups[-1].append(p)
        else:
            groups.append([p])
    return [{"price": float(np.median(g)), "low": g[0], "high": g[-1], "touches": len(g)}
            for g in groups if len(g) >= MIN_TOUCHES]


def nearest(found: list[dict[str, Any]], price: float) -> list[dict[str, Any]]:
    """The closest zones on each side of the price, named by where the price is now."""
    below = [z | {"kind": "support"} for z in found if z["price"] <= price]
    above = [z | {"kind": "resistance"} for z in found if z["price"] > price]
    return below[-PER_SIDE:] + above[:PER_SIDE]


def report(symbol: str) -> dict[str, Any]:
    symbol = symbol.upper()
    out: dict[str, Any] = {"symbol": symbol, "price": None, "atr": None, "year": None,
                           "zones": [], "own": db.get_chart_levels(symbol)}
    df: Optional[pd.DataFrame] = signals.load_frame(symbol, limit=LOOKBACK + 50)
    if df is None:
        return out
    df = signals.compute_indicators(df)
    price, atr = float(df["close"].iloc[-1]), float(df["atr"].iloc[-1])
    year = df[df["ts"] > df["ts"].iloc[-1] - 365 * 86400]
    out |= {"price": price, "year": {"high": float(year["high"].max()), "low": float(year["low"].min())}}
    if atr > 0:                      # False for NaN too
        out |= {"atr": atr, "zones": nearest(zones(df, atr), price)}
    return out
