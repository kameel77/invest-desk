"""Paper account for the ETF basket (M1), separate from the swing account.

Only decisions are stored: target weights, the signal date and the moment they
were made. They are never overwritten. Fills and equity are derived by
replaying the decisions on candles, so a decision is filled at the first
session open **after** it was made and cannot benefit from hindsight.

Two books run side by side: ``model`` (risk model with a 10% volatility target)
and ``control`` (the original 60-day volatility rule).
"""
from __future__ import annotations

import datetime as dt
import json
import math
import time
from typing import Any, Mapping, Optional
from zoneinfo import ZoneInfo

import pandas as pd

from . import costs, db, etf_sim

BOOKS = ("model", "control")
START_CASH = 10_000.0
CASH_RATE = 0.02          # same as the M1 backtest
FEE_RATE = (lambda p: p.commission_pct + p.slippage_pct + p.fx_pct)(costs.get_profile("XTB_USD"))
NEW_YORK = ZoneInfo("America/New_York")
MARKET_OPEN = dt.time(9, 30)
MAX_MONTH_END_GAP = 5     # days between the last session and the calendar month end


def open_timestamp(day: dt.date) -> float:
    return dt.datetime.combine(day, MARKET_OPEN, NEW_YORK).timestamp()


def signal_date(frames: Mapping[str, pd.DataFrame], now: float) -> dt.date:
    """Last common session of the last finished month (New York time)."""
    month_start = dt.datetime.fromtimestamp(now, NEW_YORK).date().replace(day=1)
    missing = [s for s in etf_sim.DEFAULT_M1_UNIVERSE if s not in frames]
    if missing:
        raise ValueError(f"no candles for {', '.join(missing)}")
    last = {s: max((d for d in frames[s]["date"] if d < month_start), default=dt.date.min)
            for s in etf_sim.DEFAULT_M1_UNIVERSE}
    if len(set(last.values())) > 1 or (month_start - min(last.values())).days > MAX_MONTH_END_GAP:
        raise ValueError(f"candles are incomplete at the month end: {({s: str(d) for s, d in last.items()})}")
    return next(iter(last.values()))


def in_trend(frames: Mapping[str, pd.DataFrame], as_of: dt.date) -> list[str]:
    """Instruments above their 10-month average on the signal date."""
    out = []
    for symbol in etf_sim.DEFAULT_M1_UNIVERSE:
        frame = frames[symbol]
        sma = etf_sim.compute_monthly_sma(frame[frame["date"] <= as_of])
        if bool(sma["trend_long"].iloc[-1]):
            out.append(symbol)
    return out


def control_weights(frames: Mapping[str, pd.DataFrame], as_of: dt.date, active: list[str]) -> dict[str, Any]:
    vols = {s: etf_sim.compute_realized_volatility(frames[s], as_of) for s in active}
    return {"weights": etf_sim.calculate_inverse_vol_weights(active, vols), "vols": vols}


def decided(signal: dt.date) -> bool:
    row = db.get_conn().execute("SELECT COUNT(*) FROM etf_paper WHERE signal_date=?", (str(signal),)).fetchone()
    return row[0] >= len(BOOKS)


def record(signal: dt.date, decisions: Mapping[str, Mapping[str, Any]], now: Optional[float] = None) -> None:
    """Store one month for all books at once. Existing decisions stay untouched."""
    if set(decisions) != set(BOOKS):
        raise ValueError(f"expected decisions for {BOOKS}")
    now = time.time() if now is None else now
    with db.tx() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO etf_paper(book, signal_date, decided_at, weights, meta) VALUES (?,?,?,?,?)",
            [(book, str(signal), now, json.dumps(d["weights"]),
              json.dumps({k: v for k, v in d.items() if k != "weights"})) for book, d in decisions.items()])


def load(book: str) -> list[dict[str, Any]]:
    rows = db.get_conn().execute(
        "SELECT signal_date, decided_at, weights, meta FROM etf_paper WHERE book=? ORDER BY signal_date", (book,))
    return [{"signal_date": r["signal_date"], "decided_at": r["decided_at"],
             "weights": json.loads(r["weights"]), "meta": json.loads(r["meta"])} for r in rows.fetchall()]


def replay(decisions: list[dict[str, Any]], frames: Mapping[str, pd.DataFrame],
           start_cash: float = START_CASH, fee_rate: float = FEE_RATE, cash_rate: float = CASH_RATE) -> dict[str, Any]:
    """Fill the decisions and mark the account to market at every close."""
    symbols = [s for s in etf_sim.DEFAULT_M1_UNIVERSE if s in frames]
    by_day = {s: frames[s].set_index("date") for s in symbols}
    close = pd.DataFrame({s: f["adjclose"] for s, f in by_day.items()}).dropna().sort_index()
    # Opens on the same dividend-adjusted scale as the closes.
    opens = pd.DataFrame({s: f["open"] * f["adjclose"] / f["close"] for s, f in by_day.items()}).reindex(close.index)

    fills: dict[dt.date, dict[str, Any]] = {}
    pending = None
    for d in decisions:
        # A session opens at 9:30, so only days from the decision date on can qualify.
        first = dt.datetime.fromtimestamp(d["decided_at"], NEW_YORK).date()
        day = next((x for x in close.index[close.index >= first] if open_timestamp(x) > d["decided_at"]), None)
        if day is None:
            pending = d
        else:
            fills[day] = d

    cash, units = start_cash, dict.fromkeys(symbols, 0.0)
    curve, trades, previous = [], [], None
    for day in close.index[close.index >= min(fills)] if fills else []:
        if day in fills:
            price, target = opens.loc[day], fills[day]["weights"]
            value = cash + sum(units[s] * price[s] for s in symbols)
            turnover = sum(abs(value * target.get(s, 0.0) - units[s] * price[s]) for s in symbols)
            value -= turnover * fee_rate
            units = {s: value * target.get(s, 0.0) / price[s] for s in symbols}
            cash = value * (1 - sum(target.values()))
            trades.append({"date": str(day), "signal_date": fills[day]["signal_date"],
                           "turnover_pct": turnover / value * 100, "cost": turnover * fee_rate})
        if previous is not None:
            cash *= 1 + cash_rate * (day - previous).days / 365.25
        curve.append((day, cash + sum(units[s] * close.at[day, s] for s in symbols)))
        previous = day

    equity = pd.Series(dict(curve), dtype=float)
    last = equity.iloc[-1] if len(equity) else start_cash
    path = pd.concat([pd.Series([start_cash]), equity])
    daily = equity.pct_change().dropna()
    positions = [{"symbol": s, "value": round(units[s] * close[s].iloc[-1], 2),
                  "weight": round(units[s] * close[s].iloc[-1] / last, 4)} for s in symbols if units[s] > 0]
    return {
        "equity": round(float(last), 2), "cash": round(float(cash), 2),
        "return_pct": round((last / start_cash - 1) * 100, 2),
        "max_drawdown_pct": round(float((path / path.cummax() - 1).min()) * 100, 2),
        # Too few days say nothing about volatility.
        "realized_vol": round(float(daily.std() * math.sqrt(252)), 4) if len(daily) >= 21 else None,
        "positions": positions, "rebalances": trades,
        "curve": [{"date": str(d), "equity": round(float(v), 2)} for d, v in equity.items()],
        "pending": pending,
    }


def summary() -> dict[str, Any]:
    """State of both books, computed from stored candles only."""
    decisions = {b: load(b) for b in BOOKS}
    if not any(decisions.values()):
        return {"started": False, "books": {}}
    frames = etf_sim.load_etf_frames()
    return {"started": True, "last_candle": str(min(f["date"].iloc[-1] for f in frames.values())),
            "books": {b: {**replay(d, frames), "last_decision": d[-1]} for b, d in decisions.items()}}
