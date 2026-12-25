"""Paper trading rankingu małych i średnich spółek GPW.

    python -m tools.run_gpw_paper

Można uruchamiać codziennie. Decyzja zapada raz w miesiącu, w pierwszych 10 dniach,
na danych z końca poprzedniego miesiąca, i jest realizowana na zamknięciu
najbliższej sesji po jej zapisaniu. Obok prowadzony jest portfel porównawczy:
wszystkie 150 spółek po równo, bez kosztów, i strategia: te same spółki z hamulcem
ryzyka (research/strategy_study.py). Na jej podstawie zakładka „Strategia” podaje
zlecenia dla prawdziwego portfela. Pierwsze uruchomienie pobiera
notowania od czerwca 2025 i trwa kilkanaście minut.
Wymaga: pip install -r requirements-research.txt
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx
import pandas as pd

from app import config, db, gpw_paper, gpw_strategy
from research import rank_study, strategy_study
from research.data import gpw_archive, monthly
from research.models.ranker import PRICE_SIGNS, Composite, rank_columns

SPEC = rank_study.GPW
# Over a year before the first decision. Do not move it: company ids depend on the first session read.
HISTORY_START = "2025-06-01"


def refresh_quotes(folder: Path) -> None:
    def progress(i: int, total: int, day: pd.Timestamp) -> None:
        if i % 25 == 0:
            print(f"  notowania {i}/{total} · {day:%Y-%m-%d}", flush=True)

    with httpx.Client(timeout=120, follow_redirects=True, headers={"User-Agent": "invest-desk-research/1.0"}) as client:
        gpw_archive.download(folder, client, HISTORY_START, progress=progress)


def rank(quotes: gpw_archive.Quotes, signal: pd.Timestamp) -> tuple[pd.Series, dict[str, str]]:
    """Composite score of every company in the universe on the signal date, and their names."""
    plan = pd.DataFrame({"date": [signal], "entry": [signal], "exit": [signal]})   # no future prices needed
    parts, names = [], {}
    for company, daily in quotes.companies():
        daily = daily[daily["date"] <= signal]
        months = monthly.ticker_months(daily, plan, signal)
        if months is not None:
            months.insert(1, "symbol", company)
            parts.append(months)
            names[company] = str(daily["name"].iloc[-1])
    universe = rank_study.select_universe(pd.concat(parts, ignore_index=True), SPEC) if parts else pd.DataFrame()
    if len(universe) < SPEC.size:
        raise ValueError(f"only {len(universe)} of {SPEC.size} companies have enough history")
    scores = Composite(PRICE_SIGNS).predict(rank_columns(universe, list(PRICE_SIGNS)))
    return pd.Series(scores, index=universe["symbol"].to_numpy()), names


def total_returns(quotes: gpw_archive.Quotes) -> pd.DataFrame:
    return pd.DataFrame({c: d.set_index("date")["close"] for c, d in quotes.companies()}).sort_index()


def brake(quotes: gpw_archive.Quotes, signal: pd.Timestamp, chosen: list[str], invested: float) -> dict:
    """Invested share for the chosen companies, from quotes up to ``signal``."""
    wig = quotes.wig.set_index("date")["close"].loc[:signal]
    ends = wig.groupby([wig.index.year, wig.index.month]).tail(1)
    past = total_returns(quotes)[chosen].loc[:signal].ffill().pct_change(fill_method=None)
    return strategy_study.exposure(ends, past, chosen, invested)


def preview(quotes: gpw_archive.Quotes) -> dict:
    """What the decision would be on the last session. Shown for information, never recorded."""
    day = quotes.rows["date"].max()
    scores, names = rank(quotes, day)
    past = gpw_paper.load("ranking")
    chosen = rank_study.choose(scores, past[-1]["weights"] if past else [], SPEC.holdings)
    return {"day": str(day.date()), "names": {s: names[s] for s in chosen}, "brake": brake(quotes, day, chosen, 0.0)}


def snapshot(quotes: gpw_archive.Quotes) -> dict:
    """Prices the dashboard needs to size real orders: raw closes, turnover and corporate actions."""
    companies = {}
    for company, part in quotes.rows.sort_values("date").groupby("company"):
        value = (part["close"] * part["volume"].fillna(0)).tail(63)
        gap = (part["close"].pct_change() * 100 - part["change"]).abs() > gpw_archive.CORPORATE_ACTION_PP
        last = part.iloc[-1]
        companies[company] = {"name": str(last["name"]), "close": float(last["close"]), "date": str(last["date"].date()),
                              "turnover": float(value.median()), "actions": [str(d.date()) for d in part["date"][gap]]}
    return {"last_session": str(quotes.rows["date"].max().date()), "companies": companies,
            "wig": {str(d.date()): float(c) for d, c in zip(quotes.wig["date"], quotes.wig["close"])}}


def real_account(quotes: gpw_archive.Quotes) -> dict:
    """Drawdown and trading costs of the owner's account, from the ledger and raw closes."""
    rows = gpw_strategy.ledger()
    mine = quotes.rows[quotes.rows["company"].isin({r["company"] for r in rows})]
    closes = mine.pivot_table(index="date", columns="company", values="close").reindex(pd.DatetimeIndex(quotes.wig["date"]))
    return gpw_strategy.measure(rows, closes)


def decide(quotes: gpw_archive.Quotes, now: float | None = None) -> str | None:
    """Record this month's decision for both books. None if already made or if it is not the time for one."""
    signal = gpw_paper.signal_date(pd.DatetimeIndex(quotes.wig["date"]), time.time() if now is None else now)
    if signal is None or gpw_paper.decided(signal):
        return None
    gaps = [d for d in quotes.missing if d.date() <= signal]
    if gaps:
        raise ValueError(f"{len(gaps)} sessions are missing, first {gaps[0]:%Y-%m-%d}")
    scores, names = rank(quotes, pd.Timestamp(signal))
    past = gpw_paper.load("ranking")
    chosen = rank_study.choose(scores, past[-1]["weights"] if past else [], SPEC.holdings)
    prices, wig = total_returns(quotes), quotes.wig.set_index("date")["close"]
    invested = gpw_paper.replay(gpw_paper.load("strategy"), prices, wig, SPEC.cost_per_side)["invested"]
    picks = {s: names[s] for s in chosen}
    gpw_paper.record(signal, {"ranking": picks, "strategy": picks, "universe": {s: names[s] for s in scores.index}}, now,
                     brake(quotes, pd.Timestamp(signal), chosen, invested))
    return str(signal)


def state(quotes: gpw_archive.Quotes) -> dict:
    return gpw_paper.summary(total_returns(quotes), quotes.wig.set_index("date")["close"], SPEC.cost_per_side)


def report(res: dict) -> None:
    if not res["started"]:
        print("Rachunek czeka na pierwszą decyzję: zapadnie na początku następnego miesiąca.")
        return
    labels = {"ranking": "Ranking (po kosztach)", "strategy": "Strategia z hamulcem", "universe": "Całe uniwersum (bez kosztów)"}
    print(f"\nPaper trading rankingu GPW · notowania do {res['last_session']}")
    for book, b in res["books"].items():
        print(f"  {labels[book]:<30}{b['equity']:>12,.2f} PLN ({b['return_pct']:+.2f}%) · MDD {b['max_drawdown_pct']:.1f}%")
    ranking = res["books"]["ranking"]
    print(f"  {'WIG':<30}{'':>12}     ({ranking['wig_return_pct']:+.2f}%)")
    last = ranking["last_decision"]
    print(f"\nWybór z {last['signal_date']}: " + ", ".join(last["names"].values()))
    if ranking["pending"]:
        print("Czeka na zamknięcie najbliższej sesji.")
    stale = [p["name"] for p in ranking["positions"] if p["stale"]]
    if stale:
        print("Bez notowań od ponad tygodnia: " + ", ".join(stale))


def main() -> None:
    db.init_db()
    folder = Path(config.DATA_DIR) / "gpw"
    try:
        refresh_quotes(folder)
        quotes = gpw_archive.load(folder, HISTORY_START)
        made = decide(quotes)
        res = state(quotes)
        market = {**snapshot(quotes), "preview": preview(quotes), "real": real_account(quotes)}
    except (ValueError, httpx.HTTPError, FileNotFoundError) as exc:
        sys.exit(f"Ranking GPW bez aktualizacji, dane są niekompletne: {exc}")
    gpw_paper.save_state(res)
    gpw_strategy.save_market(market)
    if made:
        print(f"Nowa decyzja na danych z {made}")
    report(res)


if __name__ == "__main__":
    main()
