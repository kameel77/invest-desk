"""The owner's real portfolio: what it holds and how risky it is. Read-only advice, no orders.

Kept apart from the watchlist and the paper accounts, so nothing here can make
the scanner trade. Holdings stay in the local database; only ticker symbols are
sent out, to download quotes.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Iterable, Optional

import numpy as np
import pandas as pd

from . import db, market, portfolio_risk

PROFILES = {"cautious": ("Ostrożny", 0.06), "balanced": ("Zrównoważony", 0.10), "dynamic": ("Dynamiczny", 0.16)}
DEFAULT_PROFILE = "balanced"
HISTORY = 1200               # sessions, under the five years that are downloaded
REFRESH_EVERY = 6 * 3600
STALE_DAYS = 7
BIG_RISK_SHARE = 0.30        # same limit per instrument as in the ETF basket
MONTH = 21

# Moves shown to the owner. ``log`` False means a change in percentage points.
DRIVERS = {
    # No coal: Yahoo stopped quoting it at the end of 2025.
    "HG=F": ("Miedź", True, "tanieje o 10%", -0.10), "BZ=F": ("Ropa", True, "tanieje o 10%", -0.10),
    "GC=F": ("Złoto", True, "tanieje o 10%", -0.10),
    "USDPLN=X": ("Dolar", True, "tanieje o 10%", -0.10), "EURPLN=X": ("Euro", True, "tanieje o 10%", -0.10),
    "^TNX": ("Rentowność obligacji USA", False, "rośnie o 1 pp", 1.0),
}
MARKETS = ("ETFBW20TR.WA", "SPY")   # WIG20 with dividends, S&P 500
MIN_WEEKS = 104
CLEAR_T = 3.0                # strict, because several drivers are tried at once


# --- storage --------------------------------------------------------------

def settings() -> dict[str, Any]:
    row = db.get_conn().execute("SELECT v FROM kv WHERE k='holdings'").fetchone()
    return {"cash": 0.0, "profile": DEFAULT_PROFILE, **(json.loads(row["v"]) if row else {})}


def save_settings(**changes: Any) -> None:
    value = json.dumps({**settings(), **changes})
    with db.tx() as conn:
        conn.execute("INSERT INTO kv(k, v) VALUES ('holdings', ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (value,))


def positions() -> list[dict[str, Any]]:
    return [dict(r) for r in db.get_conn().execute("SELECT symbol, name, currency, qty FROM holdings ORDER BY symbol")]


def save_position(symbol: str, name: str, currency: str, qty: float) -> None:
    with db.tx() as conn:
        conn.execute("INSERT INTO holdings(symbol, name, currency, qty) VALUES (?,?,?,?) ON CONFLICT(symbol) DO UPDATE "
                     "SET name=excluded.name, currency=excluded.currency, qty=excluded.qty", (symbol, name, currency, qty))


def remove_position(symbol: str) -> None:
    with db.tx() as conn:
        conn.execute("DELETE FROM holdings WHERE symbol=?", (symbol.upper(),))


# --- quotes ---------------------------------------------------------------

def fx_symbol(currency: str) -> Optional[str]:
    return None if currency == "PLN" else f"{currency.upper()}PLN=X"   # GBp (pence) uses GBP too


async def find(query: str) -> Optional[dict[str, str]]:
    """Instrument for a ticker or a company name. A Warsaw listing wins over a foreign one with the same ticker."""
    q = query.strip()
    for candidate in ([f"{q}.WA"] if q.isalnum() and len(q) <= 5 else []) + [q]:
        chart = await market._yahoo_chart(candidate, "5d", "1d")
        if chart:
            break
    else:
        found = await market.resolve_symbol(q)
        if not found:
            return None
        candidate, chart = found["symbol"], await market._yahoo_chart(found["symbol"], "5d", "1d")
        if not chart:
            return None
    info = market._parse_yahoo(chart)[1]
    if not info["currency"]:
        return None
    return {"symbol": candidate.upper(), "name": info["name"], "currency": info["currency"]}


async def add(query: str, qty: float) -> Optional[dict[str, str]]:
    """Save a position with its full history. The scanner may have stored only two years of it."""
    found = await find(query)
    if found:
        await download([s for s in (found["symbol"], fx_symbol(found["currency"])) if s])
        save_position(found["symbol"], found["name"], found["currency"], qty)
    return found


async def refresh(force: bool = False) -> None:
    """Five years of candles for the holdings, their currencies, the drivers and both markets."""
    held = positions()
    needed = [p["symbol"] for p in held] + [s for s in {fx_symbol(p["currency"]) for p in held} if s]
    recent = time.time() - settings().get("refreshed", 0) < REFRESH_EVERY
    wanted = {s for s in needed if force or not recent or len(db.get_candles(s, HISTORY)) < portfolio_risk.MIN_DAYS}
    if held and (force or not recent):
        wanted |= {*DRIVERS, *MARKETS}
    if not wanted:
        return
    await download(wanted)
    if force or not recent:
        save_settings(refreshed=time.time())


async def download(symbols: Iterable[str]) -> None:
    limit = asyncio.Semaphore(4)

    async def one(symbol: str) -> None:
        async with limit:
            # A failure leaves the old candles, and the report says how old they are.
            await market.fetch_candles(symbol, rng="5y", force=True)
    await asyncio.gather(*(one(s) for s in symbols), return_exceptions=True)


def _series(symbol: str, column: str = "adjclose") -> pd.Series:
    rows = db.get_candles(symbol, HISTORY)
    days = pd.to_datetime([r["ts"] for r in rows], unit="s", utc=True).tz_convert("Europe/Warsaw").tz_localize(None).normalize()
    s = pd.Series([float(r[column]) for r in rows], index=days, dtype=float)
    return s[(s > 0) & ~s.index.duplicated(keep="last")]


def _in_pln(price: pd.Series, currency: str) -> pd.Series:
    fx = fx_symbol(currency)
    if fx is None or price.empty:
        return price
    rate = _series(fx, "close")
    if rate.empty:
        return price.iloc[:0]
    scale = 0.01 if currency == "GBp" else 1.0
    return (price * rate.reindex(price.index.union(rate.index)).ffill().reindex(price.index) * scale).dropna()


# --- analysis -------------------------------------------------------------

def stress(daily: pd.Series) -> dict[str, Any]:
    """Worst month and deepest fall of today's composition over the available history."""
    equity = (1 + daily).cumprod()
    month = equity / equity.shift(MONTH).fillna(1.0) - 1
    fall = equity / equity.cummax().clip(lower=1.0) - 1
    return {"since": str(daily.index[0].date()), "worst_month": float(month.min()), "worst_month_end": str(month.idxmin().date()),
            "max_drawdown": float(fall.min()), "max_drawdown_day": str(fall.idxmin().date())}


def sensitivities(daily: pd.Series, drivers: dict[str, pd.Series], markets: dict[str, pd.Series]) -> list[dict[str, Any]]:
    """Weekly co-movement with each driver beyond the general move of both markets. Only clear ones."""
    week = lambda s: s.resample("W-FRI").last()  # noqa: E731
    y = week((1 + daily).cumprod()).pct_change()
    base = {k: week(s).pct_change() for k, s in markets.items() if len(s)}
    out = []
    for key, price in drivers.items():
        if price.empty or (daily.index[-1] - price.index[-1]).days > STALE_DAYS:
            continue             # a series that ended describes the past, not this portfolio
        name, log, move, shock = DRIVERS[key]
        change = week(price).pct_change() if log else week(price).diff()
        data = pd.DataFrame({"y": y, "x": change, **base}).dropna().tail(3 * 52)
        if len(data) < MIN_WEEKS or data["x"].std() == 0:
            continue
        x = np.column_stack([np.ones(len(data)), data.drop(columns="y").to_numpy(float)])
        coef, _, rank, _ = np.linalg.lstsq(x, data["y"].to_numpy(float), rcond=None)
        if rank < x.shape[1]:
            continue
        rest = data["y"].to_numpy(float) - x @ coef
        error = np.sqrt(rest @ rest / (len(data) - x.shape[1]) * np.linalg.inv(x.T @ x)[1, 1])
        if error > 0 and abs(coef[1] / error) >= CLEAR_T:
            out.append({"driver": name, "move": move, "effect": float(coef[1] * shock), "t": float(coef[1] / error)})
    return sorted(out, key=lambda r: -abs(r["effect"]))


def report(today: Optional[pd.Timestamp] = None) -> dict[str, Any]:
    """State of the portfolio from stored candles."""
    today = today or pd.Timestamp.now(tz="Europe/Warsaw").tz_localize(None).normalize()
    conf = settings()
    label, target = PROFILES[conf["profile"]]
    rows, prices = [], {}
    for p in positions():
        price = _in_pln(_series(p["symbol"], "close"), p["currency"])
        value = float(price.iloc[-1] * p["qty"]) if len(price) else None
        rows.append({**p, "value": value, "last": str(price.index[-1].date()) if len(price) else None})
        prices[p["symbol"]] = _in_pln(_series(p["symbol"]), p["currency"])
    invested = sum(r["value"] or 0.0 for r in rows)
    total = invested + conf["cash"]
    out: dict[str, Any] = {"cash": conf["cash"], "profile": conf["profile"], "target_vol": target, "total": total,
                           "profiles": {k: {"label": n, "vol": v} for k, (n, v) in PROFILES.items()},
                           "positions": rows, "risk": None, "notes": []}
    notes = out["notes"]
    old = [r["symbol"] for r in rows if r["last"] and (today - pd.Timestamp(r["last"])).days > STALE_DAYS]
    if old:
        notes.append(f"Stare notowania, starsze niż tydzień: {', '.join(old)}.")
    unpriced = [r["symbol"] for r in rows if r["value"] is None]
    if unpriced:
        notes.append(f"Brak notowań, pozycje pominięte w wartości i ryzyku: {', '.join(unpriced)}.")
    used = [r for r in rows if r["value"] and len(prices[r["symbol"]]) > portfolio_risk.MIN_DAYS]
    short = [r["symbol"] for r in rows if r["value"] and r not in used]
    if short:
        notes.append(f"Za krótka historia, ryzyko policzone bez: {', '.join(short)}.")
    if not used:
        return out

    weights = pd.Series({r["symbol"]: r["value"] / total for r in used})
    returns = pd.DataFrame({s: prices[s] for s in weights.index}).dropna().pct_change().dropna()
    try:
        risk = portfolio_risk.forecast(returns, weights)
    except ValueError:
        notes.append("Za mało wspólnych notowań pozycji, żeby policzyć ryzyko.")
        return out
    daily = returns @ weights
    for r in used:
        r["share"], r["risk_share"] = r["value"] / total, float(risk["risk_share"][r["symbol"]])
    keep = min(1.0, target / risk["vol"])
    out["risk"] = {
        "vol": risk["vol"], "bad_month": risk["bad_month"], "bad_month_pln": risk["bad_month"] * total,
        "fits": keep == 1.0, "to_cash_pln": (1 - keep) * float(weights.sum()) * total,
        "stress": stress(daily),
        "drivers": sensitivities(daily, {k: _series(k) for k in DRIVERS}, {k: _series(k) for k in MARKETS}),
    }
    if keep < 1:
        notes.append(f"Wahania {risk['vol']:.0%} rocznie przekraczają profil „{label}” ({target:.0%}).")
    top = max(used, key=lambda r: r["risk_share"])
    if len(used) > 1 and top["risk_share"] > BIG_RISK_SHARE:
        notes.append(f"{top['name'] or top['symbol']} to {top['share']:.0%} wartości, ale {top['risk_share']:.0%} ryzyka portfela."
                     if top["risk_share"] > top["share"] * 1.1 else
                     f"{top['name'] or top['symbol']} odpowiada za {top['risk_share']:.0%} ryzyka portfela.")
    if {market.is_gpw(r["symbol"]) for r in used} != {True}:
        notes.append("Prognoza była sprawdzona na portfelach spółek z GPW. Dla kilku rynków naraz może być zaniżona, "
                     "bo giełdy zamykają się o różnych porach.")
    return out
