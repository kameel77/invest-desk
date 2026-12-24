"""Strategy study: the brake works as written, periods do not overlap, nothing looks ahead."""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from research import strategy_study as study
from research.data import monthly


@pytest.fixture(scope="module")
def market():
    days = pd.bdate_range("2003-01-01", "2008-12-31")
    rng = np.random.default_rng(3)
    common = rng.normal(0.0003, 0.01, len(days))
    common[900:1150] -= 0.004                                     # a long fall
    prices = pd.DataFrame({f"S{i:02d}": 100 * np.cumprod(1 + common + rng.normal(0, 0.015, len(days))) for i in range(40)}, index=days)
    wig = pd.Series(1000 * np.cumprod(1 + common), index=days)
    plan = monthly.schedule(days)
    parts = []
    for i, name in enumerate(prices):
        daily = pd.DataFrame({"date": days, "close": prices[name].to_numpy(), "volume": 1000.0 + i})
        rows = monthly.ticker_months(daily, plan, days[-1])
        rows.insert(1, "symbol", name)
        parts.append(rows)
    return pd.concat(parts, ignore_index=True), prices, wig


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setattr(study, "SPEC", dataclasses.replace(study.SPEC, size=30, skip_top=2, holdings=8))


def test_brake():
    days = pd.bdate_range("2020-01-01", periods=300)
    calm = pd.DataFrame(np.random.default_rng(1).normal(0, 0.32 / 252 ** 0.5, (300, 1)), days, ["A"])
    up, down = pd.Series(range(1, 13), dtype=float), pd.Series(range(12, 0, -1), dtype=float)
    first = study.exposure(up, calm, ["A"], 0.0)
    assert first["share"] == pytest.approx(0.5, abs=0.08)
    assert study.exposure(up, calm, ["A"], first["share"] + 0.1)["share"] == first["share"] + 0.1    # small change: no trade
    assert study.exposure(up, calm, ["A"], first["share"] + 0.3)["share"] == first["share"]
    assert study.exposure(down, calm, ["A"], 0.1)["share"] == 0.0                                    # always leaves in a downtrend
    assert study.exposure(up, calm / 10, ["A"], 0.0)["share"] == 1.0                                 # never borrows
    with pytest.raises(ValueError):
        study.exposure(up.head(5), calm, ["A"], 0.0)


def test_periods_are_disjoint():
    d = pd.Series(pd.to_datetime(["2004-12-31", "2005-01-31", "2023-08-31", "2023-09-29"]))
    assert list(study.period_of(d)) == ["early", "known", "known", "holdout"]


def test_strategy_leaves_a_falling_market_and_pays_costs(market):
    months = study.simulate(*market)
    fall = months.loc["2006-12":"2007-04"]
    assert (months["share"] == 0).any() and (fall["share"] == 0).all() and (fall["strategy"].iloc[1:] == 0).all()
    assert (months["ranking"] <= months["ranking_gross"]).all() and months["share"].max() <= 1
    first = months.iloc[0]
    assert first["ranking_traded"] == pytest.approx(1) and first["strategy_traded"] == pytest.approx(first["share"])


def test_no_look_ahead(market):
    panel, prices, wig = market
    cut = pd.Timestamp("2006-06-30")
    before = study.simulate(panel, prices, wig).loc[:cut]
    late, late_wig = prices.copy(), wig.copy()
    late.loc[late.index > cut] *= 3
    late_wig.loc[late_wig.index > cut] /= 3
    pd.testing.assert_frame_equal(before, study.simulate(panel, late, late_wig).loc[:cut])


def test_alpha_and_verdict():
    rng = np.random.default_rng(2)
    days = pd.date_range("2005-01-31", periods=200, freq="ME")
    wig = pd.Series(rng.normal(0.005, 0.06, 200), days)
    good = 0.5 * wig + 0.01 + rng.normal(0, 0.01, 200)
    got = study.alpha(good, wig)
    assert got["annual"] == pytest.approx(0.12, abs=0.02) and got["beta"] == pytest.approx(0.5, abs=0.05) and got["ci90"][0] > 0
    months = pd.DataFrame({"strategy": good, "strategy_gross": good, "strategy_traded": 0.1, "ranking": wig + 0.004, "universe": wig,
                           "wig": wig, "share": 0.5, "companies": 150})
    assert study.judge(months, "known")["passed"] and study.judge(months, "holdout")["passed"]
    months["strategy"] = months["strategy_gross"] = wig - 0.01
    assert not study.judge(months, "known")["passed"]
    months["ranking"] = wig - 0.001
    assert not study.judge(months, "holdout")["checks"]["7_ranking_beats_universe_and_wig"]
