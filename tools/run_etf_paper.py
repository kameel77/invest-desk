"""Paper trading koszyka ETF (M1) z modelem ryzyka.

    python -m tools.run_etf_paper

Można uruchamiać codziennie. Decyzja zapada raz na miesiąc, na danych z końca
poprzedniego miesiąca, i jest realizowana na otwarciu najbliższej sesji po jej
zapisaniu. Prowadzone są dwa rachunki: z modelem ryzyka i kontrolny, z dawną
regułą 60 dni. Bez kompletnych danych nie zapada żadna decyzja.
Wymaga: pip install -r requirements-research.txt
"""
from __future__ import annotations

import asyncio
import sys
import time

import httpx
import pandas as pd

from app import config, db, etf_paper, etf_sim, market
from research import risk_forecast
from research.data import sources, store
from research.data.catalog import CATALOG
from research.models import risk


def refresh_prices() -> None:
    """Full history each time, so dividend adjustments stay consistent."""
    symbols = etf_sim.DEFAULT_M1_UNIVERSE
    written = asyncio.run(market.refresh_candles(symbols, rng="max"))
    failed = [s for s in symbols if not written.get(s)]
    if failed:
        sys.exit(f"Nie pobrano notowań: {', '.join(failed)}. Spróbuj ponownie później.")


def refresh_macro() -> None:
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": config.USER_AGENT}) as client:
        for series_id in risk_forecast.MACRO_SERIES:
            store.save_macro(CATALOG[series_id], sources.fetch(CATALOG[series_id], client))


def decide(frames: dict[str, pd.DataFrame], now: float) -> str | None:
    """Record this month's decision for both books. Returns the signal date, or None if already made."""
    signal = etf_paper.signal_date(frames, now)
    if etf_paper.decided(signal):
        return None
    refresh_macro()
    closes = {s: pd.Series(f["adjclose"].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(f["date"])))
              .loc[:pd.Timestamp(signal)] for s, f in frames.items()}
    dates = pd.DatetimeIndex(sorted(set().union(*(c.index for c in closes.values()))))
    panel = risk.build_panel(closes, risk_forecast.load_macro(dates))
    active = etf_paper.in_trend(frames, signal)
    etf_paper.record(signal, {
        "model": {**risk_forecast.size(closes, panel, pd.Timestamp(signal), active),
                  "model": risk_forecast.MODEL_NAME},
        "control": etf_paper.control_weights(frames, signal, active),
    }, now)
    return str(signal)


def report(res: dict) -> None:
    names = {"model": "Model ryzyka", "control": "Kontrolny (60 dni)"}
    print(f"\nPaper trading koszyka ETF · notowania do {res['last_candle']}")
    for book, b in res["books"].items():
        d = b["last_decision"]
        weights = ", ".join(f"{s} {w:.0%}" for s, w in d["weights"].items() if w > 0) or "sama gotówka"
        print(f"\n{names[book]}: {b['equity']:,.2f} USD ({b['return_pct']:+.2f}%) · MDD {b['max_drawdown_pct']:.1f}%")
        print(f"  cel z {d['signal_date']}: {weights}")
        if "portfolio_vol" in d["meta"]:
            print(f"  prognoza zmienności {d['meta']['portfolio_vol']:.1%}, zainwestowana część {d['meta']['exposure']:.0%}")
        if b["pending"]:
            print("  czeka na otwarcie najbliższej sesji")


def main() -> None:
    db.init_db()
    refresh_prices()
    try:
        made = decide(etf_sim.load_etf_frames(), time.time())
    except (ValueError, httpx.HTTPError, FileNotFoundError) as exc:
        sys.exit(f"Bez decyzji, dane są niekompletne: {exc}")
    print(f"Nowa decyzja na danych z {made}" if made else "Decyzja na ten miesiąc już zapisana.")
    report(etf_paper.summary())


if __name__ == "__main__":
    main()
