"""Do oil, currencies, rates and fear indicators move stock prices, and can they predict them?

Rules fixed on 2026-12-24, before the first run. Data: Kenneth French's 49 US
industry portfolios (CRSP, delisted companies included) and FRED. The last
three years stay unopened.

1. **Influence** (descriptive, no verdict). For each industry: regression of its
   monthly return minus the market on the same month's driver changes. This says
   what moves with what. It cannot be traded, because both happen together.
2. **Ranking industries.** Sensitivities from the last 60 months times the
   drivers' latest published monthly change give a score. Hold the best 10 of 49
   for the next month, at 0.10% cost per side. The idea: prices react late. Passed
   only if net return is above both the equal-weight industries and the market,
   above the industries in both halves, and still above them at doubled costs.
3. **Timing the market.** VIX, credit spread and yield curve levels predict next
   month's market return, refitted monthly on all past data, at least 120 months.
   Passed only if the squared error is lower than that of the plain historical
   mean, with a 90% interval above zero and in both halves.

There is one variant of each. If a test fails, no other driver set, window or
holding count is to be tried on this data.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .data import store
from .factor_study import HOLDOUT_YEARS
from .rank_study import MONTHS, _summary, excess_stats
from .validation.metrics import block_bootstrap_mean

# name -> (series, use log change)
DRIVERS = {
    "oil": ("DCOILBRENTEU", True), "copper": ("PCOPPUSDM", True), "usd": ("DTWEXBGS", True),
    "real_rate": ("DFII10", False), "curve": ("T10Y3M", False), "credit": ("BAA10Y", False),
    "vix": ("VIXCLS", True),
}
LEVELS = ("vix", "credit", "curve")
WINDOW = 60
MIN_TIMING_MONTHS = 120
HOLDINGS = 10
COST_PER_SIDE = 0.0010


def monthly_drivers(point_in_time: bool, drivers: dict[str, tuple[str, bool]] | None = None) -> pd.DataFrame:
    """Month-end levels (logs where relevant).

    ``point_in_time`` uses what had been published by the month end; otherwise
    the values observed in that month, which suits the descriptive part.
    """
    out = {}
    for name, (series_id, log) in (drivers or DRIVERS).items():
        frame = store.load_macro(series_id)
        if point_in_time:
            ends = pd.date_range(frame["date"].min(), frame["date"].max(), freq="ME")
            values = store.as_of(frame, ends)
            values.index = ends.to_period("M")
        else:
            values = frame.set_index("date")["value"]
            values = values.groupby(values.index.to_period("M")).last()
        out[name] = np.log(values.where(values > 0)) if log else values
    return pd.DataFrame(out)


def _ols(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(np.column_stack([np.ones(len(x)), x]), y, rcond=None)[0]


def influence(relative: pd.DataFrame, changes: pd.DataFrame) -> dict[str, Any]:
    """Same-month link per industry: adjusted R2 and t-statistics."""
    data = changes.dropna()
    z = (data - data.mean()) / data.std()
    r2, tstat, effect = {}, {}, {}
    for name in relative:
        y = relative[name].reindex(z.index).dropna()
        x = np.column_stack([np.ones(len(y)), z.loc[y.index].to_numpy()])
        coef = np.linalg.lstsq(x, y.to_numpy(), rcond=None)[0]
        resid = y.to_numpy() - x @ coef
        dof = len(y) - x.shape[1]
        se = np.sqrt(np.diag(np.linalg.inv(x.T @ x)) * (resid @ resid) / dof)
        r2[name] = 1 - (resid @ resid / dof) / y.var()
        tstat[name], effect[name] = coef[1:] / se[1:], coef[1:]
    t = pd.DataFrame(tstat, index=z.columns).T
    e = pd.DataFrame(effect, index=z.columns).T
    drivers = {}
    for d in z.columns:
        order = e[d].sort_values()
        drivers[d] = {"share_significant": float((t[d].abs() > 1.96).mean()),
                      "hurt": {k: float(v) for k, v in order.head(3).items()},
                      "helped": {k: float(v) for k, v in order.tail(3)[::-1].items()}}
    return {"start": str(z.index[0]), "end": str(z.index[-1]), "median_r2": float(np.median(list(r2.values()))),
            "best_r2": dict(sorted(((k, float(v)) for k, v in r2.items()), key=lambda p: -p[1])[:5]),
            "drivers": drivers, "effect": e, "tstat": t, "r2": pd.Series(r2)}


def rank_industries(industries: pd.DataFrame, market: pd.Series, changes: pd.DataFrame,
                    holdings: int = HOLDINGS, cost_per_side: float = COST_PER_SIDE) -> dict[str, Any]:
    relative = industries.sub(market, axis=0)
    months = changes.dropna().index.intersection(relative.index)
    held: pd.Series = pd.Series(dtype=float)
    rows = []
    for i in range(WINDOW - 1, len(months) - 1):
        window, target = months[i - WINDOW + 1:i + 1], months[i + 1]
        y = relative.loc[window].dropna(axis=1)
        coef = _ols(changes.loc[window].to_numpy(), y.to_numpy())
        score = pd.Series(changes.loc[months[i]].to_numpy() @ coef[1:], index=y.columns)
        picks = score.nlargest(holdings).index
        weight = pd.Series(1 / holdings, index=picks)
        turnover = weight.sub(held, fill_value=0).abs().sum()
        returns = industries.loc[target, picks]
        gross = float(returns.mean())
        held = weight * (1 + returns) / (1 + gross)
        rows.append((target, gross, turnover, industries.loc[target, y.columns].mean(), market[target]))
    r = pd.DataFrame(rows, columns=["month", "gross", "turnover", "equal", "market"]).set_index("month")
    net = r["gross"] - r["turnover"] * cost_per_side
    vs_equal, vs_market = excess_stats(net - r["equal"]), excess_stats(net - r["market"])
    cost2x = float((net - r["turnover"] * cost_per_side - r["equal"]).mean() * MONTHS)
    checks = {"1_beats_industries_and_market": vs_equal["annual"] > 0 and vs_market["annual"] > 0,
              "2_beats_industries_both_halves": min(vs_equal["halves"]) > 0,
              "3_survives_double_costs": cost2x > 0}
    return {"start": str(r.index[0]), "end": str(r.index[-1]), "months": len(r), "strategy": _summary(net),
            "industries": _summary(r["equal"]), "market": _summary(r["market"]), "vs_industries": vs_equal,
            "vs_market": vs_market, "vs_industries_cost2x": cost2x,
            "turnover_year": float(r["turnover"].mean() / 2 * MONTHS), "checks": checks, "go": all(checks.values())}


def time_market(excess: pd.Series, levels: pd.DataFrame) -> dict[str, Any]:
    known = levels.dropna()
    data = known.join(excess.shift(-1).rename("next"), how="inner").dropna()
    rows = []
    for i in range(MIN_TIMING_MONTHS, len(data)):
        past, now = data.iloc[:i], data.iloc[i]
        coef = _ols(past[known.columns].to_numpy(), past["next"].to_numpy())
        model = coef[0] + now[known.columns].to_numpy() @ coef[1:]
        rows.append((data.index[i], (now["next"] - past["next"].mean()) ** 2, (now["next"] - model) ** 2))
    e = pd.DataFrame(rows, columns=["month", "mean", "model"]).set_index("month")
    gain = e["mean"] - e["model"]
    _, low, high = block_bootstrap_mean(gain)
    half = len(e) // 2
    r2 = lambda part: float(1 - part["model"].sum() / part["mean"].sum())  # noqa: E731
    halves = [r2(e.iloc[:half]), r2(e.iloc[half:])]
    scale = float(e["mean"].mean())
    checks = {"1_beats_historical_mean_ci": low > 0, "2_both_halves": min(halves) > 0}
    return {"start": str(e.index[0]), "end": str(e.index[-1]), "months": len(e), "oos_r2": r2(e),
            "ci90": [low / scale, high / scale], "halves": halves, "checks": checks, "go": all(checks.values())}


def run(industries: pd.DataFrame, factors: pd.DataFrame, observed: pd.DataFrame, published: pd.DataFrame) -> dict[str, Any]:
    cut = industries.index.max() - HOLDOUT_YEARS * MONTHS
    industries, factors = industries.loc[:cut], factors.loc[:cut]
    observed, published = observed.loc[:cut], published.loc[:cut]
    market = factors["Mkt-RF"] + factors["RF"]
    return {"influence": influence(industries.sub(market, axis=0).dropna(how="all"), observed.diff()),
            "ranking": rank_industries(industries, market, published.diff()),
            "timing": time_market(factors["Mkt-RF"], published[list(LEVELS)])}
