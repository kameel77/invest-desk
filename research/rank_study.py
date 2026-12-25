"""Cheap test of model B (stock ranking) on prices alone.

Rules and criteria were fixed on 2026-12-23, before any run on market data.

Portfolio: the 1000 most traded US stocks each month; hold up to 50 at equal
weight; buy from the top 10% of the ranking, sell after a fall below the top
30%; trade one session after the signal; 0.10% cost per side.

The test is passed only when the selected model has all of:

1. net return above both the equal-weight universe and the ETF;
2. net return above the universe in both halves of the period;
3. still above the universe with doubled costs.

The rank composite is the default model. A learned model, or a variant with
commodity/currency/rate drivers, replaces it only if its net return is higher
with a 90% bootstrap interval above zero and in both halves.

Added on 2026-12-24, after the first run and only making the test stricter: data
that lose fewer than 2% of companies a year cannot pass. On a random market with
nothing to predict, a sample of today's index members passed the three criteria
in 21 of 21 simulations; the full sample passed in 0 of 21.

The Polish variant (``GPW``) tests small and mid caps, the hypothesis from section
5.3 of the plan. Its rules were fixed on 2026-12-24, before any Polish data was
available: from 2000 on, the 150 most traded companies after the 20 largest, up to
20 holdings, 0.50% cost per side for wide spreads, the WIG index as the ETF
benchmark. Everything else, criteria included, is the same as above. It is one
hypothesis: no other size band or cost level is to be tried if it fails.

Passing proves nothing by itself: free archives tend to omit failed companies,
which flatters the result against an ETF. It only justifies paying for proper
data. Failing means no money is spent; see ``research/data/yahoo.py`` for why a
survivors-only sample is not favourable in every respect.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist
from typing import Any, Iterable

import numpy as np
import pandas as pd

from .data import monthly
from .models.ranker import PRICE_SIGNS, Composite, Lgbm, Ridge, rank_columns
from .validation.metrics import block_bootstrap_mean, max_drawdown
from .validation.walkforward import iter_splits, make_folds

BUY_ABOVE = 0.90
SELL_BELOW = 0.70
DELISTING_LOSS = 0.30   # stress: extra loss when quotes end while a stock is held
RETURN_CAP = 2.0        # a +200% month is more often a data error than a gain
MIN_ENDED_PER_YEAR = 0.02
MONTHS = 12


@dataclass(frozen=True)
class Market:
    """What differs between markets. ``skip_top`` leaves out the most traded companies."""
    benchmark: str
    category: str
    size: int
    holdings: int
    cost_per_side: float
    skip_top: int = 0
    start: str | None = None


US = Market(benchmark="SPY.US", category="stocks", size=1000, holdings=50, cost_per_side=0.0010)
GPW = Market(benchmark="WIG", category="wse stocks", size=150, holdings=20, cost_per_side=0.0050,
             skip_top=20, start="2000-01-01")


def select_universe(panel: pd.DataFrame, spec: Market) -> pd.DataFrame:
    if spec.start:
        panel = panel[panel["date"] >= spec.start]
    chosen = monthly.universe(panel, spec.skip_top + spec.size)
    if not spec.skip_top:
        return chosen
    rank = chosen.groupby("date")["dollar_volume"].rank(ascending=False, method="first")
    return chosen[rank > spec.skip_top].reset_index(drop=True)


def candidates(driver_columns: list[str]) -> dict[str, Any]:
    base = list(PRICE_SIGNS)
    models: dict[str, Any] = {"composite": Composite(PRICE_SIGNS), "ridge": Ridge(base), "lgbm": Lgbm(base)}
    if driver_columns:
        # Positive sign: prices react late to a move in the company's own driver.
        models["composite_drivers"] = Composite({**PRICE_SIGNS, **{c: 1 for c in driver_columns}})
        models["lgbm_drivers"] = Lgbm(base + driver_columns)
    return models


def score(universe: pd.DataFrame, driver_columns: list[str], **fold_args) -> tuple[pd.DataFrame, dict]:
    """Out-of-sample scores for every model. The holdout is excluded."""
    columns = list(PRICE_SIGNS) + driver_columns
    data = universe.copy()
    data[columns] = rank_columns(universe, columns)
    data["target"] = data.groupby("date")["fwd_ret"].rank(pct=True) - 0.5
    folds, holdout_start = make_folds(pd.DatetimeIndex(data["date"]), **fold_args)
    data = data[data["label_end"] < holdout_start]
    out = []
    for _, train, test in iter_splits(data, folds):
        test = test.copy()
        for name, model in candidates(driver_columns).items():
            test[name] = model.fit(train[columns], train["target"].to_numpy()).predict(test[columns])
        out.append(test)
    result = pd.concat(out, ignore_index=True)
    return result, {"folds": len(folds), "holdout_start": str(holdout_start.date()),
                    "oos_start": str(result["date"].min().date()), "oos_end": str(result["date"].max().date()),
                    "months": int(result["date"].nunique())}


def choose(scores: pd.Series, held: Iterable[str], holdings: int) -> list[str]:
    """Names to hold next month. ``scores`` is indexed by symbol. Used by the backtest and the paper account."""
    pct = scores.rank(pct=True, method="first")
    keep = [s for s in held if s in pct.index and pct[s] > SELL_BELOW]
    fresh = pct[(pct > BUY_ABOVE) & ~pct.index.isin(keep)]
    buys = fresh.sort_values(ascending=False).index[:max(holdings - len(keep), 0)]
    return keep + list(buys)


def simulate(scored: pd.DataFrame, model: str, returns: str = "ret", holdings: int = US.holdings) -> pd.DataFrame:
    """Monthly gross return and turnover of the long-only portfolio."""
    held: dict[str, float] = {}   # weights just before the rebalance
    rows = []
    for date, month in scored.groupby("date", sort=True):
        ranked = month.set_index("symbol")
        names = choose(ranked[model], held, holdings)
        weight = 1 / len(names)
        turnover = sum(abs((weight if s in names else 0.0) - held.get(s, 0.0)) for s in set(names) | set(held))
        period = ranked.loc[names, returns]
        gross = float(period.mean())
        held = {s: weight * (1 + r) / (1 + gross) for s, r in period.items()}
        rows.append((date, gross, turnover, len(names)))
    return pd.DataFrame(rows, columns=["date", "gross", "turnover", "names"]).set_index("date")


def excess_stats(diff: pd.Series) -> dict[str, Any]:
    """Annualised mean of a monthly difference with uncertainty."""
    mean, low, high = block_bootstrap_mean(diff)
    half = len(diff) // 2
    sd = float(diff.std())
    return {"annual": mean * MONTHS, "ci90": [low * MONTHS, high * MONTHS],
            "halves": [float(diff.iloc[:half].mean()) * MONTHS, float(diff.iloc[half:].mean()) * MONTHS],
            "ir": mean / sd * math.sqrt(MONTHS) if sd > 0 else 0.0}


def deflated_sharpe(diff: pd.Series, trials: int) -> float:
    """Probability that the true Sharpe is above what luck gives the best of ``trials``."""
    x = diff.to_numpy(float)
    n, sd = len(x), x.std(ddof=1)
    if sd == 0:
        return 0.0
    sr = x.mean() / sd
    z = (x - x.mean()) / sd
    skew, kurt = float((z ** 3).mean()), float((z ** 4).mean())
    norm = NormalDist()
    luck = 0.0
    if trials > 1:
        g = 0.5772156649
        luck = ((1 - g) * norm.inv_cdf(1 - 1 / trials) + g * norm.inv_cdf(1 - 1 / (trials * math.e))) / math.sqrt(n - 1)
    spread = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr ** 2, 1e-12) / (n - 1))
    return norm.cdf((sr - luck) / spread)


def _summary(net: pd.Series) -> dict[str, float]:
    years = len(net) / MONTHS
    return {"cagr": float((1 + net).prod() ** (1 / years) - 1),
            "vol": float(net.std() * math.sqrt(MONTHS)), "mdd": max_drawdown(net)}


def run(panel: pd.DataFrame, market: pd.DataFrame, previous_trials: int = 0,
        spec: Market = US, **fold_args) -> dict[str, Any]:
    drivers = [c for c in panel.columns if c.startswith("drv_")]
    chosen = select_universe(panel, spec)
    scored, info = score(chosen, drivers, **fold_args)
    scored["ret"] = scored["fwd_ret"].clip(upper=RETURN_CAP)
    scored["ret_stress"] = np.where(scored["ended"], (1 + scored["ret"]) * (1 - DELISTING_LOSS) - 1, scored["ret"])

    ew = scored.groupby("date")["ret"].mean()
    etf = market.set_index("date")["etf"].reindex(ew.index)
    if etf.isna().any():
        raise ValueError("benchmark has gaps in the test period")
    names = list(candidates(drivers))
    trials = previous_trials + len(names)
    sims = {n: simulate(scored, n, holdings=spec.holdings) for n in names}
    net = {n: s["gross"] - s["turnover"] * spec.cost_per_side for n, s in sims.items()}

    models = {}
    for n in names:
        ic = scored.groupby("date")[[n, "ret"]].apply(lambda g: g[n].corr(g["ret"], method="spearman"))
        stress = simulate(scored, n, "ret_stress", spec.holdings)
        stress_net = stress["gross"] - stress["turnover"] * spec.cost_per_side
        models[n] = {
            **_summary(net[n]),
            "ic": float(ic.mean()),
            "turnover_year": float(sims[n]["turnover"].mean() / 2 * MONTHS),
            "names": float(sims[n]["names"].mean()),
            "vs_universe": excess_stats(net[n] - ew),
            "vs_etf": excess_stats(net[n] - etf),
            "vs_universe_cost2x": float((sims[n]["gross"] - 2 * spec.cost_per_side * sims[n]["turnover"] - ew).mean() * MONTHS),
            "vs_universe_delisting_stress": float(
                (stress_net - scored.groupby("date")["ret_stress"].mean()).mean() * MONTHS),
            "deflated_sharpe": deflated_sharpe(net[n] - ew, trials),
        }
    vs_composite = {n: excess_stats(net[n] - net["composite"]) for n in names if n != "composite"}
    winners = [n for n, r in vs_composite.items() if r["ci90"][0] > 0 and min(r["halves"]) > 0]
    selected = max(winners, key=lambda n: vs_composite[n]["annual"]) if winners else "composite"

    best = models[selected]
    checks = {
        "1_beats_universe_and_etf": best["vs_universe"]["annual"] > 0 and best["vs_etf"]["annual"] > 0,
        "2_beats_universe_both_halves": min(best["vs_universe"]["halves"]) > 0,
        "3_survives_double_costs": best["vs_universe_cost2x"] > 0,
    }
    years = info["months"] / MONTHS
    ended = float(scored["ended"].sum() / years / scored.groupby("date").size().mean())
    data_ok = ended >= MIN_ENDED_PER_YEAR
    return {
        **info, "drivers": drivers, "n_variants": len(names), "trials_total": trials,
        "stocks_per_month": float(scored.groupby("date").size().mean()),
        "capped_returns": int((scored["fwd_ret"] > RETURN_CAP).sum()),
        # Healthy US data loses a few percent of listed companies each year.
        "ended_per_year": ended, "data_ok": data_ok,
        "benchmarks": {"universe": _summary(ew), "etf": _summary(etf)},
        "models": models, "vs_composite": vs_composite, "selected": selected,
        "checks": checks, "go": data_ok and all(checks.values()),
    }
