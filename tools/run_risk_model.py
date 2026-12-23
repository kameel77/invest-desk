"""Uruchamia badanie modelu ryzyka (model A).

    python -m tools.run_risk_model --refresh            # pobierz 20 lat koszyka M1 i policz
    python -m tools.run_risk_model                      # koszyk M1 z bazy aplikacji
    python -m tools.run_risk_model --symbols SPY TLT GLD
    python -m tools.run_risk_model --source sample      # publiczna próbka z pakietu arch
    python -m tools.run_risk_model --macro              # dodatkowo wariant z VIX i kredytem

Ostatnie 3 lata danych nie są używane. Każde uruchomienie trafia do
reports/research_trials.jsonl.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

import numpy as np
import pandas as pd

from app import db, etf_sim, market
from research import risk_study
from research.data import store
from research.validation import trials


def refresh(symbols: list[str]) -> None:
    """Download the full history. A partial refresh would leave a jump in adjusted
    prices where the old and new dividend adjustments meet."""
    written = asyncio.run(market.refresh_candles(symbols, rng="max"))
    failed = [s for s in symbols if not written.get(s.upper())]
    if failed:
        sys.exit(f"Nie pobrano: {', '.join(failed)}")


def load_db(symbols: list[str]) -> dict[str, pd.Series]:
    frames = etf_sim.load_etf_frames(symbols)
    missing = [s for s in symbols if s.upper() not in frames]
    if missing:
        sys.exit(f"Brak w bazie: {', '.join(missing)}. Uruchom z opcją --refresh.")
    return {s: pd.Series(f["adjclose"].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(f["date"])))
            for s, f in frames.items()}


def load_sample() -> dict[str, pd.Series]:
    from arch.data import nasdaq, sp500, wti
    out = {"SP500": sp500.load()["Adj Close"], "NASDAQ": nasdaq.load()["Adj Close"],
           "WTI": wti.load()["DCOILWTICO"].dropna()}
    return {k: v.loc["1999-01-04":"2018-12-31"] for k, v in out.items()}


def load_macro(dates: pd.DatetimeIndex) -> pd.DataFrame:
    vix = store.as_of(store.load_macro("VIXCLS"), dates)
    baa = store.as_of(store.load_macro("BAA10Y"), dates)
    return pd.DataFrame({"log_vix_var": 2 * np.log(vix / 100), "baa_spread": baa})


def report(res: dict) -> None:
    print(f"\nModel ryzyka · {', '.join(res['symbols'])}")
    print(f"Poza próbką: {res['oos_start']} – {res['oos_end']} · {res['eval_dates']} okresów · {res['folds']} fałdów")
    print(f"Skarbiec od {res['holdout_start']}: nieużywany\n")
    print(f"{'model':<12}{'QLIKE':>8}{'różnica do EWMA':>18}{'90% CI':>22}")
    for name, loss in res["qlike"].items():
        row = res["vs_ewma"].get(name)
        extra = f"{row['diff']:>18.4f}{'[%.4f, %.4f]' % tuple(row['ci90']):>22}" if row else ""
        print(f"{name:<12}{loss:>8.4f}{extra}")
    print(f"\nWybrany model: {res['selected']}")
    for name, s in res["sizing"].items():
        print(f"  {name}: zmienność {s['realized_vol']:.1%} przy celu {risk_study.TARGET_VOL:.0%}, "
              f"lata w paśmie {s['years_in_band']:.0%}; bez dźwigni MDD {s['capped_mdd']:.1%} "
              f"wobec {s['constant_mdd']:.1%} przy stałym udziale o tej samej zmienności")
    print()
    for name, ok in res["checks"].items():
        print(f"  [{'x' if ok else ' '}] {name}")
    print(f"\nWynik: {'GO' if res['go'] else 'NO-GO'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Badanie modelu ryzyka")
    parser.add_argument("--source", choices=["db", "sample"], default="db")
    parser.add_argument("--symbols", nargs="+", default=etf_sim.DEFAULT_M1_UNIVERSE)
    parser.add_argument("--refresh", action="store_true", help="najpierw pobierz 20 lat notowań")
    parser.add_argument("--macro", action="store_true", help="dodaj wariant z VIX i spreadem kredytowym")
    parser.add_argument("--json", action="store_true", help="wypisz pełny wynik")
    args = parser.parse_args()

    db.init_db()
    if args.refresh and args.source == "db":
        refresh(args.symbols)
    closes = load_sample() if args.source == "sample" else load_db(args.symbols)
    macro = None
    if args.macro:
        macro = load_macro(pd.DatetimeIndex(sorted(set().union(*(s.index for s in closes.values())))))
    res = risk_study.run(closes, macro)
    trials.log_trial("risk", {"source": args.source, "symbols": res["symbols"], "macro": res["macro"],
                              "data": res["data"]},
                     {"qlike": res["qlike"], "selected": res["selected"], "checks": res["checks"], "go": res["go"]})
    report(res)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
