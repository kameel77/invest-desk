"""Test: duże spółki europejskie z mocnym trendem i wysoką rentownością, przez dwa ETF-y.

    python -m tools.run_europe_test

Etapy otwierają się po kolei, następny tylko po zaliczeniu poprzedniego. Zasady: research/europe_study.py.
"""
from __future__ import annotations

import asyncio
import json
import sys

import httpx
import pandas as pd

from app import config, market
from research import europe_study as study, factor_study
from research.validation import trials

FAMILY = "europe"


def fund_prices() -> pd.DataFrame:
    async def one(symbol: str) -> pd.Series:
        chart = await market._yahoo_chart(symbol, "20y", "1d")
        if not chart:
            sys.exit(f"Brak notowań {symbol}")
        bars = market._parse_yahoo(chart)[0]
        return pd.Series([b[6] for b in bars], pd.to_datetime([b[0] for b in bars], unit="s"))

    async def everything() -> dict[str, pd.Series]:
        return {k: await one(s) for k, s in {**study.FUNDS, "market": study.BENCHMARK_FUND}.items()}
    daily = pd.DataFrame({k: s.groupby(s.index.to_period("D")).last() for k, s in asyncio.run(everything()).items()}).dropna()
    ends = daily.groupby(daily.index.asfreq("M")).last()
    return ends[ends.index < pd.Timestamp.now().to_period("M")]


def report(res: dict) -> None:
    print(f"\n{res['stage']} · {res['start']} – {res['end']} · {res['months']} miesięcy")
    for name, s in res["stats"].items():
        print(f"  {name:<15}{s['cagr']:>7.1%} rocznie, wahania {s['vol']:.1%}, spadek {s['mdd']:.0%}")
    e = res["excess"]
    print(f"  nadwyżka {e['annual']:+.1%} [{e['ci90'][0]:+.1%}; {e['ci90'][1]:+.1%}], połowy {e['halves'][0]:+.1%} / {e['halves'][1]:+.1%}")
    for name, ok in res["checks"].items():
        print(f"  [{'x' if ok else ' '}] {name}")


def main() -> None:
    log = trials.DEFAULT_LOG
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.exists() else []
    if any(r["family"] == FAMILY for r in rows):
        sys.exit("Ten test już się odbył. Wynik jest w rejestrze prób i w planie.")
    with httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": "invest-desk-research/1.0"}) as client:
        tables = {k: factor_study.fetch(v, client) for k, v in study.FILES.items()}
        factors = factor_study.fetch(study.MARKET, client)
    parts = study.split(study.paper(tables, factors))
    for stage in study.STAGES:
        res = study.judge(parts[stage] if stage in parts else study.funds(fund_prices()), stage)
        trials.log_trial(FAMILY, {"stage": stage, "n_variants": 1}, res)
        report(res)
        if not res["passed"]:
            sys.exit(f"\nWynik: ODPADA na etapie „{stage}”.")
    print("\nWynik: PRZECHODZI")


if __name__ == "__main__":
    main()
