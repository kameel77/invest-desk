"""Sprawdza prognozę ryzyka portfela na spółkach z GPW, także wycofanych.

    python -m tools.fetch_gpw_archive      # wcześniej, raz
    python -m tools.run_holdings_check

Zasady oceny są w research/holdings_study.py. Ostatnie 3 lata nie są używane.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from app import config
from research import holdings_study
from research.data import gpw_archive
from research.validation import trials


def main() -> None:
    try:
        quotes = gpw_archive.load(Path(config.DATA_DIR) / "gpw", "2001-01-01")
    except (FileNotFoundError, ValueError) as exc:
        sys.exit(f"Brak archiwum GPW, uruchom: python -m tools.fetch_gpw_archive ({exc})")
    frames = {c: f.set_index("date") for c, f in quotes.companies()}
    prices = pd.DataFrame({c: f["close"] for c, f in frames.items()}).sort_index()
    turnover = pd.DataFrame({c: f["close"] * f["volume"] for c, f in frames.items()}).sort_index()
    res = holdings_study.judge(holdings_study.sample(prices, turnover))
    trials.log_trial("holdings_risk", {"sessions": len(prices), "last": str(prices.index[-1].date())},
                     {"passed": res["passed"], "sizes": {s: {k: r[k] for k in ("calibration", "exceeded", "vs_trailing60")}
                                                         for s, r in res["sizes"].items()}})
    print(f"Losowe portfele GPW, {res['start']} – {res['end']}\n")
    print(f"{'spółek':>7}{'portfeli':>10}{'prognoza':>10}{'kalibracja':>12}{'mediana':>9}{'QLIKE do 60 dni [90% CI]':>30}{'zły miesiąc':>13}")
    for size, r in res["sizes"].items():
        d, lo, hi = r["vs_trailing60"]
        print(f"{size:>7}{r['portfolios']:>10}{r['forecast_vol']:>10.0%}{r['calibration']:>12.2f}{r['median_ratio']:>9.2f}"
              f"{f'{d:+.3f} [{lo:+.3f}; {hi:+.3f}]':>30}{r['exceeded']:>13.1%}")
    for size in holdings_study.JUDGED:
        for name, ok in res["sizes"][size]["checks"].items():
            print(f"  [{'x' if ok else ' '}] {size} spółek: {name}")
    print("\nWynik: " + ("PRZECHODZI" if res["passed"] else "ODPADA"))


if __name__ == "__main__":
    main()
