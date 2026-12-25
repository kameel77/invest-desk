"""Test strategii: ranking GPW z hamulcem ryzyka, na pełnym archiwum giełdy.

    python -m tools.fetch_gpw_archive     # wcześniej, raz
    python -m tools.run_strategy_test     # okres znany, potem 2001-2004, jeśli znany przejdzie
    python -m tools.run_strategy_test --open-holdout   # skarbiec, tylko raz i tylko po zaliczeniu obu

Zasady są w research/strategy_study.py. Każdy przebieg trafia do rejestru prób.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from app import config
from research import rank_study, strategy_study as study
from research.data import gpw_archive
from research.validation import trials
from tools.run_rank_test import load_panel

FAMILY = "gpw_strategy"
LABELS = {"strategy": "Strategia", "ranking": "Ranking bez hamulca", "universe": "Całe uniwersum", "wig": "WIG"}


def past_runs() -> list[dict]:
    if not trials.DEFAULT_LOG.exists():
        return []
    rows = [json.loads(line) for line in trials.DEFAULT_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in rows if r["family"] == FAMILY]


def report(res: dict) -> None:
    print(f"\n{res['period']} · {res['start']} – {res['end']} · {res['months']} miesięcy · śr. {res['companies']:.0f} spółek")
    print(f"{'':<22}{'CAGR':>8}{'wahania':>9}{'MDD':>7}{'Sharpe':>8}{'najgorsze 12 mies.':>20}")
    for key, s in res["stats"].items():
        print(f"{LABELS[key]:<22}{s['cagr']:>8.1%}{s['vol']:>9.1%}{s['mdd']:>7.0%}{s['sharpe']:>8.2f}{s['worst_year']:>20.0%}")
    a = res["alpha"]
    print(f"Alfa strategii do WIG {a['annual']:+.1%} [{a['ci90'][0]:+.1%}; {a['ci90'][1]:+.1%}], beta {a['beta']:.2f}, "
          f"połowy {a['halves'][0]:+.1%} / {a['halves'][1]:+.1%}, koszty x2: CAGR {res['cagr_cost2x']:.1%}")
    for key, r in res["ranking"].items():
        print(f"Ranking {key}: {r['annual']:+.1%} [{r['ci90'][0]:+.1%}; {r['ci90'][1]:+.1%}]")
    print(f"Średnio zainwestowane {res['share']:.0%}, w gotówce {res['months_in_cash']:.0%} miesięcy, obrót {res['traded_year']:.1f}x rocznie")
    for name, ok in res["checks"].items():
        print(f"  [{'x' if ok else ' '}] {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--open-holdout", action="store_true")
    args = parser.parse_args()
    done = past_runs()
    if args.open_holdout:
        passed = {r["result"]["period"] for r in done if r["result"]["passed"]}
        if any(r["result"]["period"] == "holdout" for r in done):
            sys.exit("Skarbiec był już otwarty. Drugi raz niczego nie dowodzi.")
        if not {"known", "early"} <= passed:
            sys.exit("Skarbiec zostaje zamknięty: strategia nie zaliczyła wcześniejszych okresów.")
    folder = Path(config.DATA_DIR) / "gpw"
    try:
        panel, market, key = load_panel(folder / "gpw_all.zip", False, False, rank_study.GPW)
        quotes = gpw_archive.load(folder)
    except (FileNotFoundError, ValueError) as exc:
        sys.exit(f"Brak archiwum GPW, uruchom: python -m tools.fetch_gpw_archive ({exc})")
    prices = pd.DataFrame({c: d.set_index("date")["close"] for c, d in quotes.companies()}).sort_index()
    wig = quotes.wig.set_index("date")["close"]
    periods = study.period_of(panel["date"])
    for period in ("holdout",) if args.open_holdout else ("known", "early"):
        months = study.simulate(panel[periods == period], prices, wig)
        months["wig"] = market.set_index("date")["etf"].reindex(months.index)
        res = study.judge(months, period)
        trials.log_trial(FAMILY, {"data": key, "period": period, "n_variants": 1}, res)
        report(res)
        if not res["passed"]:
            sys.exit(f"\nWynik: ODPADA w okresie „{period}”. Dalsze okresy zostają zamknięte.")
    print("\nWynik: PRZECHODZI" + ("" if args.open_holdout else ". Zostaje skarbiec: --open-holdout, jeden raz."))


if __name__ == "__main__":
    main()
