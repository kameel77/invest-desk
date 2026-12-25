"""Paper account for the GPW ranking of small and mid caps.

Same principle as ``etf_paper``: only decisions are stored, never overwritten,
and fills are derived by replaying them on quotes. A decision is filled at the
first session **close** after it was made, as in the backtest.

Three books run side by side: ``ranking`` (up to 20 companies, with costs),
``strategy`` (the same companies with the risk brake of
``research.strategy_study``, the rest in cash) and ``universe`` (all 150
candidates at equal weight, without costs), which is what the ranking has to beat.

Quotes come from the exchange archive, which the server does not read. The
state is computed by ``tools/run_gpw_paper.py`` and saved for the dashboard.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path
from typing import Any, Mapping, Optional
from zoneinfo import ZoneInfo

import pandas as pd

from . import config, db

BOOKS = ("ranking", "universe", "strategy")
START_CASH = 100_000.0       # PLN, so a position is about 5 000
WARSAW = ZoneInfo("Europe/Warsaw")
MARKET_CLOSE = dt.time(17, 5)
MAX_MONTH_END_GAP = 5        # days between the last session and the calendar month end
MAX_SIGNAL_AGE = 10          # a later decision would not be the strategy that was tested
STALE_DAYS = 7


def signal_date(sessions: pd.DatetimeIndex, now: float) -> Optional[dt.date]:
    """Last session of the last finished month. None when it is too late to act on it."""
    today = dt.datetime.fromtimestamp(now, WARSAW).date()
    month_start = today.replace(day=1)
    if (today - month_start).days >= MAX_SIGNAL_AGE:
        return None
    last = max((d.date() for d in sessions if d.date() < month_start), default=dt.date.min)
    if (month_start - last).days > MAX_MONTH_END_GAP:
        raise ValueError(f"quotes are incomplete at the month end, last session {last}")
    return last


def decided(signal: dt.date) -> bool:
    row = db.get_conn().execute("SELECT COUNT(*) FROM gpw_paper WHERE signal_date=?", (str(signal),)).fetchone()
    return row[0] >= len(BOOKS)


def record(signal: dt.date, names: Mapping[str, Mapping[str, str]], now: Optional[float] = None,
           brake: Optional[Mapping[str, Any]] = None) -> None:
    """Store equal weights for one month. ``names`` maps a book to {company id: name}. Existing decisions stay.

    ``brake`` applies to the strategy book: ``share`` is invested, the rest is cash.
    """
    if set(names) != set(BOOKS) or not all(names.values()):
        raise ValueError(f"expected companies for {BOOKS}")
    brake = dict(brake or {"share": 1.0})

    def row(book: str, chosen: Mapping[str, str]) -> tuple:
        share, meta = 1.0, {"names": dict(chosen)}
        if book == "strategy":
            share, meta["brake"] = brake["share"], brake
        weights = dict.fromkeys(chosen, share / len(chosen)) if share else {}
        return book, str(signal), now, json.dumps(weights), json.dumps(meta)
    now = time.time() if now is None else now
    with db.tx() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO gpw_paper(book, signal_date, decided_at, weights, meta) VALUES (?,?,?,?,?)",
            [row(book, chosen) for book, chosen in names.items()])


def load(book: str) -> list[dict[str, Any]]:
    rows = db.get_conn().execute(
        "SELECT signal_date, decided_at, weights, meta FROM gpw_paper WHERE book=? ORDER BY signal_date", (book,))
    return [{"signal_date": r["signal_date"], "decided_at": r["decided_at"],
             "weights": json.loads(r["weights"]), **json.loads(r["meta"])} for r in rows.fetchall()]


def replay(decisions: list[dict[str, Any]], prices: pd.DataFrame, wig: pd.Series, cost_per_side: float,
           start_cash: float = START_CASH) -> dict[str, Any]:
    """Fill the decisions and mark the account at every close.

    ``prices`` holds total return indices (sessions x company ids, NaN without a
    quote). A company without a quote keeps its last price, as in the backtest.
    Weights may add up to less than one; the rest is cash without interest.
    """
    known = prices.ffill()
    fills: dict[pd.Timestamp, dict[str, Any]] = {}
    pending = None
    for d in decisions:
        day = next((x for x in prices.index
                    if dt.datetime.combine(x.date(), MARKET_CLOSE, WARSAW).timestamp() > d["decided_at"]), None)
        if day is None:
            pending = d
        else:
            fills[day] = d

    value, cash, units, names = start_cash, start_cash, pd.Series(dtype=float), {}
    curve, trades = [], []
    for day in prices.index[prices.index >= min(fills)] if fills else []:
        if len(units):
            value = cash + float((units * known.loc[day, units.index]).sum())
        if day in fills:
            target = pd.Series(fills[day]["weights"], dtype=float)
            price = known.loc[day, target.index]
            if price.isna().any():
                raise ValueError(f"no quotes for {', '.join(price.index[price.isna()])} on {day.date()}")
            now_held = units * known.loc[day, units.index]
            turnover = float((target * value).sub(now_held, fill_value=0.0).abs().sum())
            value -= turnover * cost_per_side
            units, names = target * value / price, fills[day]["names"]
            cash = value * (1 - float(target.sum())) if len(target) else value
            trades.append({"date": str(day.date()), "signal_date": fills[day]["signal_date"],
                           "turnover_pct": round(turnover / value * 100, 1), "cost": round(turnover * cost_per_side, 2)})
        curve.append((day, value))

    equity = pd.Series(dict(curve), dtype=float)
    path = pd.concat([pd.Series([start_cash]), equity])
    last_quote = prices[units.index].apply(pd.Series.last_valid_index) if len(units) else {}
    positions = [{"id": s, "name": names[s], "weight": round(float(units[s] * known[s].iloc[-1] / value), 4),
                  "stale": (prices.index[-1] - last_quote[s]).days > STALE_DAYS} for s in units.index]
    return {
        "equity": round(value, 2), "return_pct": round((value / start_cash - 1) * 100, 2),
        "wig_return_pct": round(float(wig.iloc[-1] / wig[min(fills)] - 1) * 100, 2) if fills else 0.0,
        "max_drawdown_pct": round(float((path / path.cummax() - 1).min()) * 100, 2),
        "positions": sorted(positions, key=lambda p: -p["weight"]), "rebalances": trades,
        "invested": round(1 - cash / value, 4),
        "curve": [{"date": str(d.date()), "equity": round(v, 2)} for d, v in curve],
        "pending": pending,
    }


def summary(prices: pd.DataFrame, wig: pd.Series, cost_per_side: float) -> dict[str, Any]:
    decisions = {b: load(b) for b in BOOKS}
    if not any(decisions.values()):
        return {"started": False, "books": {}}
    cost = {"ranking": cost_per_side, "strategy": cost_per_side, "universe": 0.0}
    return {"started": True, "last_session": str(prices.index[-1].date()),
            "books": {b: {**replay(d, prices, wig, cost[b]), "last_decision": d[-1]} for b, d in decisions.items()}}


def state_path() -> Path:
    return Path(config.DATA_DIR) / "gpw" / "paper.json"


def write_json(path: Path, state: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def save_state(state: Mapping[str, Any]) -> None:
    write_json(state_path(), state)


def read_state() -> dict[str, Any]:
    try:
        return json.loads(state_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"started": False, "books": {}}
