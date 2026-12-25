"""Does the classic ranking work once failed companies are included?

Uses Kenneth French's portfolios, built from CRSP with delisted companies, so
there is no survivorship bias. Rules fixed on 2026-12-24, before the download:

* Stocks: the two largest of five size groups, value-weighted within a cell.
* Five long-only sleeves, each the best fifth on one measure: momentum (12-2),
  low variance, value (book/market), profitability, low investment.
* Primary strategy: equal weight of the five sleeves, rebalanced monthly.
* Period: from January 2006, after these effects were published, without the
  last three years, which stay unopened.
* Costs: 0.10% per side on the assumed yearly turnover of each sleeve below.

Passed only if the primary strategy has all of: net return above the market,
above the market in both halves, and above the market with doubled costs.
Single sleeves are reported for information. Picking the best one afterwards
would be the same mistake as tuning.
"""
from __future__ import annotations

import io
import re
import zipfile
from typing import Any

import httpx
import pandas as pd

from .rank_study import MONTHS, _summary, deflated_sharpe, excess_stats

BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{name}_CSV.zip"
MARKET = "F-F_Research_Data_Factors"
START = "2006-01"
HOLDOUT_YEARS = 3
COST_PER_SIDE = 0.0010
# sleeve -> (file, best end of the sort, assumed one-way turnover a year)
SLEEVES = {
    "momentum": ("25_Portfolios_ME_Prior_12_2", "high", 3.0),
    "low_variance": ("25_Portfolios_ME_VAR_5x5", "low", 2.0),
    "value": ("25_Portfolios_5x5", "high", 0.6),
    "profitability": ("25_Portfolios_ME_OP_5x5", "high", 0.6),
    "low_investment": ("25_Portfolios_ME_INV_5x5", "low", 0.8),
}


def parse_monthly(text: str) -> pd.DataFrame:
    """First monthly table of a French CSV (value-weighted), as decimals."""
    lines = text.splitlines()
    first = next(i for i, line in enumerate(lines) if re.match(r"\s*\d{6}\s*,", line))
    rows = []
    for line in lines[first:]:
        if not re.match(r"\s*\d{6}\s*,", line):
            break
        rows.append(line)
    header = [c.strip() for c in lines[first - 1].split(",")][1:]
    frame = pd.read_csv(io.StringIO("\n".join(rows)), header=None, index_col=0)
    frame.columns = header
    frame.index = pd.PeriodIndex([str(int(m)) for m in frame.index], freq="M")
    # -99.99 and -999 mark missing values
    return frame.astype(float).where(lambda v: v > -99) / 100


def fetch(name: str, client: httpx.Client) -> pd.DataFrame:
    resp = client.get(BASE.format(name=name))
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as archive:
        return parse_monthly(archive.read(archive.namelist()[0]).decode("latin-1"))


def sleeve_return(table: pd.DataFrame, best: str) -> pd.Series:
    """Mean of the best sort group in the two largest size groups.

    Columns are ordered by size (small to big) and, inside a size group, by the
    sort variable (low to high).
    """
    if table.shape[1] != 25:
        raise ValueError(f"expected 25 portfolios, got {table.shape[1]}")
    offset = 4 if best == "high" else 0
    return table.iloc[:, [15 + offset, 20 + offset]].mean(axis=1, skipna=False)


def run(tables: dict[str, pd.DataFrame], factors: pd.DataFrame, previous_trials: int = 0) -> dict[str, Any]:
    market = (factors["Mkt-RF"] + factors["RF"]).rename("market")
    gross = pd.DataFrame({k: sleeve_return(tables[k], SLEEVES[k][1]) for k in SLEEVES})
    data = gross.join(market, how="inner").loc[START:]
    data = data.iloc[:-HOLDOUT_YEARS * MONTHS]
    if data.isna().any().any():
        raise ValueError("gaps in the test period")
    costs = pd.Series({k: 2 * COST_PER_SIDE * v[2] / MONTHS for k, v in SLEEVES.items()})

    def excess(multiple: float) -> pd.DataFrame:
        net = data[list(SLEEVES)] - multiple * costs
        net["composite"] = net.mean(axis=1)
        return net

    net = excess(1)
    trials = previous_trials + net.shape[1]
    report = {}
    for name in net:
        diff = net[name] - data["market"]
        report[name] = {**_summary(net[name]), "vs_market": excess_stats(diff),
                        "vs_market_cost2x": float((excess(2)[name] - data["market"]).mean() * MONTHS),
                        "deflated_sharpe": deflated_sharpe(diff, trials)}
    main = report["composite"]
    checks = {"1_beats_market": main["vs_market"]["annual"] > 0,
              "2_beats_market_both_halves": min(main["vs_market"]["halves"]) > 0,
              "3_survives_double_costs": main["vs_market_cost2x"] > 0}
    return {"start": str(data.index[0]), "end": str(data.index[-1]), "months": len(data),
            "n_variants": net.shape[1], "trials_total": trials, "portfolios": report,
            "market": _summary(data["market"]), "checks": checks, "go": all(checks.values())}
