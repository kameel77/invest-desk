"""Large European companies with a strong trend and high profitability, bought through two ETFs.

Written on 2026-12-25, before any return was looked at. One strategy, one market, no variants.

Why this one: profitability was the only sleeve with an interval above zero in the US test
(plan 12.3) and was written down there as a hypothesis for unseen data. Momentum held up
on the GPW (plan 18.2). Europe has not been used in this project, trades in any size, and
both sleeves exist as funds a Polish investor can buy.

* Half in big companies with high momentum (12-2), half in big companies with high
  profitability: Kenneth French's European 2x3 sorts, value-weighted, delisted companies
  included, US dollars. Rebalanced monthly; 0.10% per side on the turnover assumed in
  ``factor_study`` (3.0 and 0.6 a year).
* Benchmark: the European market of the same source.

Three stages, each opened only if the previous one passed:

``history``  from the start of the data, without the last three years. (1) excess over the
             market with a 90% interval above zero; (2) above zero in both halves;
             (3) above zero with doubled costs; (4) drawdown at most 5 points deeper.
``holdout``  the last three years, once. (5) excess above zero.
``funds``    what the real funds paid, fees included, since both exist: CEMR.DE and CEMQ.DE,
             half each, reset every January at 0.10% per side, against EUNK.DE (MSCI Europe).
             (6) higher CAGR; (7) drawdown at most 5 points deeper.

An edge that exists in portfolios on paper but not in the funds is of no use to the owner,
so failing any stage closes the idea. The effects were published before 2015, so ``funds``
is also a test after publication.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from .factor_study import COST_PER_SIDE, HOLDOUT_YEARS, SLEEVES
from .rank_study import MONTHS, _summary, excess_stats

FILES = {"momentum": "Europe_6_Portfolios_ME_Prior_12_2", "profitability": "Europe_6_Portfolios_ME_OP"}
MARKET = "Europe_3_Factors"
FUNDS = {"momentum": "CEMR.DE", "profitability": "CEMQ.DE"}
BENCHMARK_FUND = "EUNK.DE"
EXTRA_DRAWDOWN = 0.05
STAGES = ("history", "holdout", "funds")


def paper(tables: dict[str, pd.DataFrame], factors: pd.DataFrame) -> pd.DataFrame:
    """Monthly ``strategy``, ``double`` (costs twice as high), each sleeve and ``market``."""
    out = pd.DataFrame({"market": factors["Mkt-RF"] + factors["RF"]})
    for name, table in tables.items():
        if table.shape[1] != 6:
            raise ValueError(f"expected 6 portfolios, got {table.shape[1]}")
        out[name + "_gross"] = table.iloc[:, 5]       # big companies, best group
        out[name] = out[name + "_gross"] - 2 * COST_PER_SIDE * SLEEVES[name][2] / MONTHS
    out = out.dropna()
    out["strategy"] = out[list(tables)].mean(axis=1)
    out["double"] = 2 * out["strategy"] - out[[n + "_gross" for n in tables]].mean(axis=1)
    return out


def funds(prices: pd.DataFrame) -> pd.DataFrame:
    """Monthly returns of the two funds held together and of the benchmark fund. ``prices``: month ends."""
    r = prices.dropna().pct_change().dropna()
    held, rows = pd.Series(0.0, list(FUNDS)), []
    for month, row in r.iterrows():
        cost = 0.0
        if not held.any() or month.month == 1:
            target = pd.Series(1 / len(held), held.index)
            cost, held = COST_PER_SIDE * float((target - held).abs().sum()), target
        gross = float((held * row[held.index]).sum())
        held = held * (1 + row[held.index]) / (1 + gross)
        rows.append({"strategy": (1 + gross) * (1 - cost) - 1, "market": row["market"], **row[held.index]})
    return pd.DataFrame(rows, r.index)


def judge(data: pd.DataFrame, stage: str) -> dict[str, Any]:
    stats = {c: _summary(data[c]) for c in ("strategy", *FUNDS, "market")}
    excess = excess_stats(data["strategy"] - data["market"])
    calm = stats["strategy"]["mdd"] >= stats["market"]["mdd"] - EXTRA_DRAWDOWN
    if stage == "history":
        checks = {"1_interval_above_zero": excess["ci90"][0] > 0, "2_both_halves": min(excess["halves"]) > 0,
                  "3_double_costs": float((data["double"] - data["market"]).mean()) > 0, "4_drawdown": calm}
    elif stage == "holdout":
        checks = {"5_excess_above_zero": excess["annual"] > 0}
    else:
        checks = {"6_funds_beat_market_fund": stats["strategy"]["cagr"] > stats["market"]["cagr"], "7_drawdown": calm}
    return {"stage": stage, "start": str(data.index[0]), "end": str(data.index[-1]), "months": len(data), "stats": stats,
            "excess": excess, "checks": checks, "passed": all(checks.values())}


def split(data: pd.DataFrame) -> dict[str, pd.DataFrame]:
    cut = -HOLDOUT_YEARS * MONTHS
    return {"history": data.iloc[:cut], "holdout": data.iloc[cut:]}
