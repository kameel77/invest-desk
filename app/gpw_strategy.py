"""Real money run by the GPW strategy: what to trade this month and how it is going.

The decision is the one recorded for the ``strategy`` book of ``gpw_paper``, so the
advice and the paper account cannot drift apart. The owner places the orders at the
broker and records the fills here; nothing in this module sends an order.

Amounts come from raw closes of the exchange archive, saved by ``tools/run_gpw_paper.py``.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import math
import re
import time
from pathlib import Path
from typing import Any, Mapping, Optional

import pandas as pd

from . import config, db, gpw_paper, market as quotes_feed

COST = 0.005                 # per side, as tested
SKIP_BELOW = 0.20            # a change under 20% of a full position is not worth the fee
SKIP_DONE = 0.50             # once traded this month, only a large unfilled part is still an order
MAX_OF_TURNOVER = 0.10       # of the median daily turnover
STALE_DAYS = 7

# Reasons to stop, written down in section 18.4 of the plan before the first decision.
STOP_DRAWDOWN = -0.29        # one and a half times the worst in the test
STOP_LAG = -0.21             # ranking against its universe, reviewed once every 12 months
STOP_COST = 0.01             # average real cost per side
MIN_TRADES = 20              # one trade says more about that day's move than about costs

# Result of the pre-registered test, section 18 of the plan. Annual figures after 0.50% cost per side, before tax.
EVIDENCE = {
    "passed": False,
    "periods": [
        {"label": "2000–2004", "strategy": 0.229, "strategy_mdd": -0.07, "segment": 0.123, "wig": 0.059, "wig_mdd": -0.46},
        {"label": "2005–2023", "strategy": 0.149, "strategy_mdd": -0.19, "segment": 0.069, "wig": 0.049, "wig_mdd": -0.67},
        {"label": "2023–2026", "strategy": 0.235, "strategy_mdd": -0.08, "segment": 0.107, "wig": 0.330, "wig_mdd": -0.09},
    ],
    "verdict": "Strategia nie zaliczyła całego testu: w ostatnich 3 latach zarobiła mniej niż WIG. "
               "To pomoc w decyzji, nie obietnica zysku.",
}


# --- quotes saved by the daily job ------------------------------------------

def market_path() -> Path:
    return Path(config.DATA_DIR) / "gpw" / "market.json"


def save_market(market: Mapping[str, Any]) -> None:
    gpw_paper.write_json(market_path(), market)


def read_market() -> Optional[dict[str, Any]]:
    try:
        return json.loads(market_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


# --- ledger -------------------------------------------------------------------

def ledger() -> list[dict[str, Any]]:
    return [dict(r) for r in db.get_conn().execute("SELECT * FROM strategy_ledger ORDER BY day, id")]


def _today() -> dt.date:
    return dt.datetime.now(gpw_paper.WARSAW).date()


def _check(rows: list[dict[str, Any]]) -> None:
    """Neither cash nor any holding may go below zero at the end of any day."""
    cash, held = 0.0, {}
    ordered = sorted(rows, key=lambda r: r["day"])
    for i, r in enumerate(ordered):
        cash += r["cash"]
        if r["company"]:
            held[r["company"]] = held.get(r["company"], 0) + r["qty"]
        if i + 1 < len(ordered) and ordered[i + 1]["day"] == r["day"]:
            continue
        if cash < -0.005:
            raise ValueError(f"brakuje {-cash:.2f} zł gotówki na dzień {r['day']}, najpierw dopisz wpłatę")
        short = [c for c, q in held.items() if q < 0]
        if short:
            raise ValueError(f"sprzedaż większa niż liczba posiadanych akcji na dzień {r['day']}")


def _insert(day: Optional[dt.date], cash: float, company: Optional[str] = None, name: Optional[str] = None,
            qty: float = 0, price: float = 0, fee: float = 0) -> int:
    day = day or _today()
    if day > _today():
        raise ValueError("data nie może być z przyszłości")
    row = {"day": str(day), "company": company, "name": name, "qty": qty, "price": price, "fee": fee, "cash": cash}
    _check(ledger() + [row])
    with db.tx() as conn:
        return conn.execute("INSERT INTO strategy_ledger(day, company, name, qty, price, fee, cash) "
                            "VALUES (:day, :company, :name, :qty, :price, :fee, :cash)", row).lastrowid


def add_deposit(amount: float, day: Optional[dt.date] = None) -> int:
    if not amount:
        raise ValueError("podaj kwotę")
    return _insert(day, amount)


def add_trade(company: str, qty: int, price: float, fee: float = 0.0, day: Optional[dt.date] = None) -> int:
    if not qty:
        raise ValueError("podaj liczbę sztuk")
    known = {**{r["company"]: r["name"] for r in ledger() if r["company"]},
             **{c: q["name"] for c, q in ((read_market() or {}).get("companies") or {}).items()}}
    if company not in known:
        raise ValueError(f"nieznana spółka: {company}")
    return _insert(day, -qty * price - fee, company, known[company], qty, price, fee)


def remove(entry: int) -> None:
    rows = ledger()
    if entry not in {r["id"] for r in rows}:
        raise ValueError("nie ma takiego wpisu")
    _check([r for r in rows if r["id"] != entry])
    with db.tx() as conn:
        conn.execute("DELETE FROM strategy_ledger WHERE id=?", (entry,))


# --- shares still held ----------------------------------------------------------

def purchases(rows: Optional[list[dict[str, Any]]] = None) -> dict[str, dict[str, Any]]:
    """Shares still held and what they cost each, fees included.

    The first shares bought are the first sold, as in the Polish tax return.
    """
    lots: dict[str, list[dict[str, Any]]] = {}
    # Within a day purchases go first: the ledger checks holdings at the end of a day.
    for r in sorted(ledger() if rows is None else rows, key=lambda r: (r["day"], r["qty"] < 0)):
        if not r["company"]:
            continue
        mine = lots.setdefault(r["company"], [])
        if r["qty"] > 0:
            mine.append({"day": r["day"], "qty": r["qty"], "paid": r["price"], "cost": r["price"] + r["fee"] / r["qty"]})
            continue
        left = -r["qty"]
        while left > 0 and mine:
            taken = min(left, mine[0]["qty"])
            mine[0]["qty"] -= taken
            left -= taken
            if mine[0]["qty"] <= 0:
                mine.pop(0)
    return {c: {"qty": (qty := sum(x["qty"] for x in mine)), "price": sum(x["qty"] * x["cost"] for x in mine) / qty, "lots": mine}
            for c, mine in lots.items() if mine}


LOOKUP_AGAIN = 3600          # seconds before asking again about a company that was not found
_not_found: dict[str, float] = {}


def _saved_symbols() -> dict[str, str]:
    row = db.get_conn().execute("SELECT v FROM kv WHERE k='strategy_symbols'").fetchone()
    return json.loads(row["v"]) if row else {}


async def symbols(timeout: float = 8.0) -> dict[str, str]:
    """Chart symbol of every held company. The ledger knows them by ISIN; each is looked up once and saved."""
    held, known = purchases(), _saved_symbols()
    missing = [c for c in held if c not in known and time.time() - _not_found.get(c, 0) > LOOKUP_AGAIN]
    if missing:
        limit = asyncio.Semaphore(4)

        async def find(company: str) -> None:
            async with limit:
                got = await quotes_feed.resolve_symbol(company)
            if got and re.fullmatch(r"[A-Z0-9]+\.WA", got["symbol"]):
                known[company] = got["symbol"]

        try:
            await asyncio.wait_for(asyncio.gather(*(find(c) for c in missing), return_exceptions=True), timeout)
        except asyncio.TimeoutError:
            pass                                       # keep what was found, ask for the rest later
        _not_found.update({c: time.time() for c in missing if c not in known})
        with db.tx() as conn:
            conn.execute("INSERT INTO kv(k, v) VALUES ('strategy_symbols', ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                         (json.dumps(known),))
    return {c: known[c] for c in held if c in known}


# --- reasons to stop ----------------------------------------------------------

def measure(rows: list[dict[str, Any]], closes: pd.DataFrame) -> dict[str, Any]:
    """Drawdown of the real account without the effect of deposits, and the real cost of trading.

    ``closes``: raw closes, sessions x companies. Cost compares every fill with the close of
    the same session, the price the test assumed, and adds the fee.
    """
    if not rows:
        return {"drawdown": None, "cost": None, "trades": 0}
    trades = [r for r in rows if r["company"]]
    paid = traded = 0.0
    counted = 0
    for r in trades:
        day = pd.Timestamp(r["day"])
        close = closes[r["company"]].get(day) if r["company"] in closes else None
        if close is None or pd.isna(close):
            continue
        counted += 1
        paid += r["qty"] * (r["price"] - close) + r["fee"]
        traded += abs(r["qty"]) * close

    known = closes.ffill()
    growth = peak = 1.0
    worst, before, cash, held, left = 0.0, 0.0, 0.0, {}, sorted(rows, key=lambda r: r["day"])
    for day in closes.index[closes.index >= pd.Timestamp(left[0]["day"])]:
        flow = 0.0
        while left and pd.Timestamp(left[0]["day"]) <= day:
            r = left.pop(0)
            cash += r["cash"]
            if r["company"]:
                qty, _ = held.get(r["company"], (0, 0))
                held[r["company"]] = (qty + r["qty"], r["price"])
            else:
                flow += r["cash"]
        value = cash
        for company, (qty, last) in held.items():
            price = known[company].get(day) if company in known else None
            value += qty * (last if price is None or pd.isna(price) else price)
        if before + flow > 0.01:
            growth *= value / (before + flow)
        peak = max(peak, growth)
        worst, before = min(worst, growth / peak - 1), value
    return {"drawdown": worst, "cost": paid / traded if traded else None, "trades": counted}


def _yearly_lag(books: Mapping[str, Any]) -> Optional[float]:
    """Ranking minus universe in the worst full year since the start; None in the first year."""
    if not {"ranking", "universe"} <= set(books):
        return None
    curves = pd.DataFrame({b: pd.Series({pd.Timestamp(x["date"]): x["equity"] for x in books[b]["curve"]}, dtype=float)
                           for b in ("ranking", "universe")}).dropna()
    if curves.empty:
        return None
    first, gaps, year = curves.index[0], [], 1
    while (end := first + pd.DateOffset(years=year)) <= curves.index[-1]:
        gain = curves.asof(end) / curves.asof(first + pd.DateOffset(years=year - 1))
        gaps.append(float(gain["ranking"] - gain["universe"]))
        year += 1
    return min(gaps, default=None)


def guard(real: Mapping[str, Any], books: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every stop rule with its current value. ``state``: ok, stop, or wait when there is too little data."""
    def rule(label: str, value: Optional[float], limit: float, wait: str) -> dict[str, Any]:
        broken = value is not None and (value > limit if limit > 0 else value < limit)
        return {"label": label, "value": value, "limit": limit, "state": "wait" if value is None else "stop" if broken else "ok",
                "wait": wait if value is None else None}
    paper = books.get("strategy")
    cost = real.get("cost") if real.get("trades", 0) >= MIN_TRADES else None
    return [
        rule("Największy spadek mojego rachunku", real.get("drawdown"), STOP_DRAWDOWN, "po pierwszej wpłacie i sesji"),
        rule("Największy spadek na papierze", paper["max_drawdown_pct"] / 100 if paper and paper["curve"] else None,
             STOP_DRAWDOWN, "po pierwszej decyzji"),
        rule("Ranking wobec średniej segmentu w roku", _yearly_lag(books), STOP_LAG, "po pierwszych 12 miesiącach"),
        rule("Średni prawdziwy koszt transakcji", cost, STOP_COST, f"po {MIN_TRADES} transakcjach, jest {real.get('trades', 0)}"),
    ]


# --- advice ---------------------------------------------------------------------

def orders(decision: Mapping[str, Any], held: Mapping[str, float], value: float,
           quotes: Mapping[str, Mapping[str, Any]], done: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """Trades that bring the real holdings to the decision. Sales come first, they pay for the purchases.

    ``done`` names companies already traded for this decision. Their price drifts during the
    month, and the strategy does not rebalance until the next decision.
    """
    out = []
    # Whole shares and a reserve for costs, so a fully invested month does not run out of cash.
    room = value * (1 - 2 * COST)
    for company in {**decision["weights"], **held}:
        quote = quotes.get(company)
        weight, have = decision["weights"].get(company, 0.0), held.get(company, 0)
        if quote is None:
            continue
        want = math.floor(weight * room / quote["close"])
        change = want - have
        amount = abs(change) * quote["close"]
        if not change or (have and want and amount < (SKIP_DONE if company in done else SKIP_BELOW) * weight * room):
            continue
        daily = quote["turnover"] * MAX_OF_TURNOVER
        out.append({"company": company, "name": quote["name"], "side": "kup" if change > 0 else "sprzedaj",
                    "qty": int(abs(change)), "price": quote["close"], "amount": round(amount, 2),
                    "days": max(1, math.ceil(amount / daily)) if daily > 0 else None})
    return sorted(out, key=lambda o: (o["side"] == "kup", -o["amount"]))


def _wig_value(rows: list[dict[str, Any]], wig: Mapping[str, float]) -> Optional[float]:
    """The same deposits put into the WIG index on the same days, without costs."""
    days, total = sorted(wig), 0.0
    for r in rows:
        if r["company"]:
            continue
        before = [d for d in days if d <= r["day"]]
        if not before:
            return None
        total += r["cash"] / wig[before[-1]] * wig[days[-1]]
    return total


def report(today: Optional[dt.date] = None) -> dict[str, Any]:
    today = today or _today()
    market, rows = read_market(), ledger()
    decisions = gpw_paper.load("strategy")
    decision = decisions[-1] if decisions else None
    out: dict[str, Any] = {"evidence": EVIDENCE, "ledger": rows[::-1], "decision": None, "orders": [], "positions": [],
                           "guard": [], "notes": [], "preview": (market or {}).get("preview"), "ready": market is not None}
    if market is None:
        out["notes"].append("Brak notowań GPW. " + ("Serwer pobiera je w zadaniu dziennym, za pierwszym razem trwa to kilkanaście minut."
                                                  if config.DAILY else "Uruchom zadanie dzienne: ./install_service.sh"))
        return out
    quotes, notes = market["companies"], out["notes"]
    out["last_session"] = market["last_session"]
    out["guard"] = guard(market.get("real") or {}, gpw_paper.read_state()["books"])
    broken = [g["label"].lower() for g in out["guard"] if g["state"] == "stop"]
    if broken:
        notes.append(f"STOP. Przekroczony warunek przerwania: {', '.join(broken)}. "
                     "Nie kupuj. Nowe zakupy są wyłączone, zostają tylko sprzedaże.")
    if (today - dt.date.fromisoformat(market["last_session"])).days > STALE_DAYS:
        notes.append(f"Notowania są z {market['last_session']}. Nie składaj zleceń, dopóki zadanie dzienne ich nie odświeży.")

    held: dict[str, float] = {}
    for r in rows:
        if r["company"]:
            held[r["company"]] = held.get(r["company"], 0) + r["qty"]
    held = {c: q for c, q in held.items() if q}
    names = {r["company"]: r["name"] for r in rows if r["company"]}
    bought = purchases(rows)
    cash, paid = sum(r["cash"] for r in rows), sum(r["cash"] for r in rows if not r["company"])
    value = cash
    for company, qty in held.items():
        mine = [r for r in rows if r["company"] == company]
        quote = quotes.get(company)
        price = quote["close"] if quote else mine[-1]["price"]
        value += qty * price
        out["positions"].append({"company": company, "name": names[company], "qty": qty, "price": price, "value": round(qty * price, 2),
                                 "bought": bought[company]["price"],
                                 "date": quote["date"] if quote else None,
                                 "result": round(qty * price + sum(r["cash"] for r in mine), 2)})
        if quote is None or (today - dt.date.fromisoformat(quote["date"])).days > STALE_DAYS:
            notes.append(f"{names[company]}: brak świeżych notowań. Sprawdź komunikaty spółki u brokera.")
        if quote and any(d > mine[-1]["day"] for d in quote["actions"]):
            notes.append(f"{names[company]}: możliwy podział akcji lub inna operacja. Sprawdź liczbę akcji u brokera.")
    out["positions"].sort(key=lambda p: -p["value"])
    out["account"] = {"value": round(value, 2), "cash": round(cash, 2), "paid": round(paid, 2), "gain": round(value - paid, 2),
                      "wig_gain": None}
    index = _wig_value(rows, market["wig"])
    if index is not None:
        out["account"]["wig_gain"] = round(index - paid, 2)

    if decision:
        month = dt.date.fromisoformat(decision["signal_date"]) + dt.timedelta(days=gpw_paper.MAX_MONTH_END_GAP + 1)
        current = (month.year, month.month) == (today.year, today.month)
        out["decision"] = {"signal_date": decision["signal_date"], "names": decision["names"], "brake": decision["brake"],
                           "current": current, "late": current and today.day > gpw_paper.MAX_SIGNAL_AGE}
        if not current:
            notes.append("Nie ma decyzji na ten miesiąc, więc nie ma też zleceń. Do następnej decyzji nic nie zmieniaj.")
        elif value > 0:
            since = str(dt.datetime.fromtimestamp(decision["decided_at"], gpw_paper.WARSAW).date())
            done = frozenset(r["company"] for r in rows if r["company"] and r["day"] >= since)
            out["orders"] = orders(decision, held, value, quotes, done)
            if broken:
                out["orders"] = [o for o in out["orders"] if o["side"] == "sprzedaj"]
            if out["decision"]["late"] and out["orders"]:
                notes.append("Test sprawdzał transakcje do tygodnia po decyzji. Teraz bezpieczniej poczekać na następną.")
            slow = [o["name"] for o in out["orders"] if o["days"] is None or o["days"] > 5]
            if slow:
                notes.append(f"Zlecenie za duże na obrót spółki: {', '.join(slow)}. Kwota nie pasuje do tak małych spółek.")
    return out
