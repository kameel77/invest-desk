"""The GPW ranking with a risk brake: is it fit to guide real money?

Written on 2026-12-25, before the first run. One strategy, no variants to pick from:

* selection: the composite ranking exactly as in ``rank_study.GPW``;
* invested share, decided once a month together with the ranking:
  zero when WIG closes the month below the mean of its last 10 month ends,
  otherwise min(1, 16% / forecast volatility of the chosen portfolio), with
  ``app.portfolio_risk.forecast`` and the "dynamic" profile of the plan (16%);
* the share is left alone when it would move by less than 20 points, unless it
  goes to or from zero;
* the rest is cash that earns nothing, 0.50% cost per side, fills one session
  after the signal.

The three periods are opened in order, each only if the previous one passed:

``known``   2005-01 to 2023-08. The ranking itself was already tested here, the
            brake was not. (1) higher CAGR than WIG and than the universe;
            (2) alpha against WIG with a 90% interval above zero; (3) alpha above
            zero in both halves; (4) still higher CAGR than WIG with doubled costs;
            (5) drawdown no deeper than 44%, the bad case of the dynamic profile.
``early``   signals before 2005, never used: the earlier test spent those years on
            training the learned models. (6) the ranking beats the universe after
            costs; (5) again.
``holdout`` signals after 2023-08, opened once. (7) the ranking beats both the
            universe and WIG after costs, criterion 8 of the plan; (5) again.

The brake is judged on what it is for, the drawdown. The unseen periods judge the
ranking, because only the ranking claims an edge. Seven unseen years cannot prove an
edge of this size (standard error about 5 points a year); they can only refute it.

Known before the run and not repaired by passing: the ranking test keeps its verdict
"invalid" (fewer companies ended than its 2% threshold) and its deflated Sharpe ratio
was 0.80, below 0.95.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from app import portfolio_risk as pr

from . import rank_study
from .models.ranker import PRICE_SIGNS, Composite, rank_columns
from .validation.metrics import max_drawdown

SPEC = rank_study.GPW
TARGET_VOL = 0.16
TREND_MONTHS = 10
BAND = 0.20
MAX_DRAWDOWN = -0.44
MONTHS = 12
KNOWN_FROM, KNOWN_TO = pd.Timestamp("2005-01-01"), pd.Timestamp("2023-08-31")
PERIODS = ("known", "early", "holdout")


def trend_on(wig_month_ends: pd.Series) -> bool:
    """``wig_month_ends``: closes up to and including the signal month."""
    if len(wig_month_ends) < TREND_MONTHS:
        raise ValueError(f"need {TREND_MONTHS} month ends of WIG")
    last = wig_month_ends.tail(TREND_MONTHS)
    return bool(last.iloc[-1] > last.mean())


def exposure(wig_month_ends: pd.Series, returns: pd.DataFrame, names: list[str], current: float) -> dict[str, Any]:
    """Invested share for the next month. ``returns`` are daily and end on the signal day."""
    vol = pr.forecast(returns, pd.Series(1 / len(names), names))["vol"]
    trend = trend_on(wig_month_ends)
    wanted = min(1.0, TARGET_VOL / vol) if trend else 0.0
    keep = wanted > 0 and current > 0 and abs(wanted - current) < BAND
    return {"share": current if keep else wanted, "vol": vol, "trend": trend}


def period_of(dates: pd.Series) -> pd.Series:
    return pd.Series(np.select([dates < KNOWN_FROM, dates <= KNOWN_TO], ["early", "known"], "holdout"), dates.index)


def simulate(panel: pd.DataFrame, prices: pd.DataFrame, wig: pd.Series) -> pd.DataFrame:
    """Monthly returns of the ranking, the strategy and both benchmarks.

    ``panel`` comes from ``research.data.monthly`` cut to one period, ``prices`` holds daily
    total return indices and ``wig`` daily closes. Each period starts from cash.
    """
    universe = rank_study.select_universe(panel, SPEC)
    universe["score"] = Composite(PRICE_SIGNS).predict(rank_columns(universe, list(PRICE_SIGNS)))
    returns = prices.ffill().pct_change(fill_method=None)
    ends = wig.groupby([wig.index.year, wig.index.month]).tail(1)
    held: dict[str, dict[str, float]] = {"ranking": {}, "strategy": {}}
    names, share, rows = [], 0.0, []
    for date, month in universe.groupby("date", sort=True):
        month = month.set_index("symbol")
        names = rank_study.choose(month["score"], names, SPEC.holdings)
        past = returns.iloc[:returns.index.searchsorted(date, side="right")].tail(pr.WINDOW)
        brake = exposure(ends[ends.index <= date], past, names, share)
        share = brake["share"]
        gain = month["fwd_ret"].clip(upper=rank_study.RETURN_CAP)
        row = {"date": date, "universe": gain.mean(), "companies": len(month), "share": share, "vol": brake["vol"], "trend": brake["trend"]}
        for book, invested in (("ranking", 1.0), ("strategy", share)):
            target = dict.fromkeys(names, invested / len(names)) if invested else {}
            old = held[book]
            traded = sum(abs(target.get(s, 0.0) - old.get(s, 0.0)) for s in set(target) | set(old))
            gross = sum(w * gain[s] for s, w in target.items())
            held[book] = {s: w * (1 + gain[s]) / (1 + gross) for s, w in target.items()}
            row |= {book + "_gross": gross, book + "_traded": traded, book: gross - traded * SPEC.cost_per_side}
        share = sum(held["strategy"].values())      # what is invested just before the next decision
        rows.append(row)
    return pd.DataFrame(rows).set_index("date")


def alpha(y: pd.Series, x: pd.Series, block: int = 3, n_boot: int = 4000, seed: int = 7) -> dict[str, Any]:
    """Annual return of ``y`` beyond its exposure to ``x``, with a block-bootstrap interval."""
    a, b = y.to_numpy(float), x.to_numpy(float)
    n = len(a)

    def fit(i):
        yy, xx = a[i], b[i]
        mx, my = xx.mean(-1, keepdims=True), yy.mean(-1, keepdims=True)
        beta = ((xx - mx) * (yy - my)).sum(-1) / ((xx - mx) ** 2).sum(-1)
        return (my[..., 0] - beta * mx[..., 0]) * MONTHS, beta

    point, beta = fit(np.arange(n))
    starts = np.random.default_rng(seed).integers(0, n, size=(n_boot, math.ceil(n / block)))
    picks = (starts[:, :, None] + np.arange(block)).reshape(n_boot, -1)[:, :n] % n
    low, high = np.quantile(fit(picks)[0], [0.05, 0.95])
    half = n // 2
    return {"annual": float(point), "beta": float(beta), "ci90": [float(low), float(high)],
            "halves": [float(fit(np.arange(half))[0]), float(fit(np.arange(half, n))[0])]}


def _stats(r: pd.Series) -> dict[str, float]:
    vol = float(r.std() * math.sqrt(MONTHS))
    return {"cagr": float((1 + r).prod() ** (MONTHS / len(r)) - 1), "vol": vol, "mdd": max_drawdown(r),
            "sharpe": float(r.mean() * MONTHS / vol) if vol else 0.0, "worst_year": float(((1 + r).rolling(12).apply(np.prod, raw=True) - 1).min())}


def judge(months: pd.DataFrame, period: str) -> dict[str, Any]:
    """``months`` from ``simulate`` with a ``wig`` column added."""
    stats = {k: _stats(months[k]) for k in ("strategy", "ranking", "universe", "wig")}
    double = months["strategy_gross"] - 2 * SPEC.cost_per_side * months["strategy_traded"]
    vs_wig = alpha(months["strategy"], months["wig"])
    ranking = {"vs_universe": rank_study.excess_stats(months["ranking"] - months["universe"]),
               "vs_wig": rank_study.excess_stats(months["ranking"] - months["wig"])}
    s = stats["strategy"]
    checks = {"5_drawdown_within_profile": s["mdd"] >= MAX_DRAWDOWN}
    if period == "known":
        checks |= {"1_beats_wig_and_universe": s["cagr"] > max(stats["wig"]["cagr"], stats["universe"]["cagr"]),
                   "2_alpha_interval_above_zero": vs_wig["ci90"][0] > 0,
                   "3_alpha_in_both_halves": min(vs_wig["halves"]) > 0,
                   "4_survives_double_costs": _stats(double)["cagr"] > stats["wig"]["cagr"]}
    elif period == "early":
        checks["6_ranking_beats_universe"] = ranking["vs_universe"]["annual"] > 0
    else:
        checks["7_ranking_beats_universe_and_wig"] = min(r["annual"] for r in ranking.values()) > 0
    return {"period": period, "start": str(months.index[0].date()), "end": str(months.index[-1].date()), "months": len(months),
            "companies": float(months["companies"].mean()), "stats": stats, "alpha": vs_wig, "ranking": ranking,
            "cagr_cost2x": _stats(double)["cagr"], "share": float(months["share"].mean()),
            "months_in_cash": float((months["share"] == 0).mean()),
            "traded_year": float(months["strategy_traded"].mean() * MONTHS),
            "checks": dict(sorted(checks.items())), "passed": all(checks.values())}
