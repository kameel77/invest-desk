"""Portfolio risk: right level, shares that add up, no look-ahead in the check."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app import portfolio_risk as pr
from research import holdings_study


def returns(vols, days=400, seed=0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data = {f"S{i}": rng.normal(0, v / np.sqrt(252), days) for i, v in enumerate(vols)}
    return pd.DataFrame(data, index=pd.bdate_range("2020-01-01", periods=days))


def test_level_and_shares():
    got = pr.forecast(returns([0.2, 0.4]), pd.Series({"S0": 0.5, "S1": 0.5}))
    assert got["vol"] == pytest.approx(np.hypot(0.1, 0.2), rel=0.15)
    assert got["risk_share"].sum() == pytest.approx(1)
    assert got["risk_share"]["S1"] == pytest.approx(0.8, abs=0.1)
    half = pr.forecast(returns([0.2, 0.4]), pd.Series({"S0": 0.25, "S1": 0.25}))   # the rest is cash
    assert half["vol"] == pytest.approx(got["vol"] / 2) and half["bad_month"] == pytest.approx(got["bad_month"] / 2)


def test_reacts_to_a_recent_change_and_refuses_short_history():
    r = returns([0.2])
    storm = r.copy()
    storm.iloc[-21:] *= 3
    w = pd.Series({"S0": 1.0})
    assert 1.3 < pr.forecast(storm, w)["vol"] / pr.forecast(r, w)["vol"] < 2.5
    with pytest.raises(ValueError, match="common sessions"):
        pr.forecast(r.head(100), w)
    assert pr.day_weights(252).sum() == pytest.approx(1)


def test_study_accepts_a_market_that_fits_and_ignores_the_locked_years():
    r = returns([0.3] * 60, days=252 * 9, seed=1)
    r.index = pd.bdate_range("2002-01-01", periods=len(r))
    prices = 100 * (1 + r).cumprod()
    turnover = pd.DataFrame(1.0, prices.index, prices.columns)
    rows = holdings_study.sample(prices, turnover)
    res = holdings_study.judge(rows)
    assert res["passed"] and res["sizes"][15]["calibration"] == pytest.approx(1, abs=0.05)
    cut = prices.index[-1] - pd.DateOffset(years=3)
    changed = prices.copy()
    changed.loc[changed.index > cut] *= 5
    pd.testing.assert_frame_equal(rows, holdings_study.sample(changed, turnover))
