"""Europe study: the right portfolios, costs that bite, stages that cannot leak."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from research import europe_study as study


def tables(edge: float, months=240):
    idx = pd.period_range("2000-01", periods=months, freq="M")
    rng = np.random.default_rng(0)
    base = rng.normal(0.006, 0.05, months)
    names = ["SMALL Lo", "ME1 2", "SMALL Hi", "BIG Lo", "ME2 2", "BIG Hi"]
    one = lambda: pd.DataFrame({n: base + rng.normal(0, 0.01, months) + (edge if n == "BIG Hi" else 0) for n in names}, idx)  # noqa: E731
    return {k: one() for k in study.FILES}, pd.DataFrame({"Mkt-RF": base - 0.002, "RF": 0.002}, idx)


def test_verdict_follows_the_edge():
    good = study.split(study.paper(*tables(0.004)))
    assert study.judge(good["history"], "history")["passed"] and len(good["holdout"]) == 36
    assert good["history"].index[-1] < good["holdout"].index[0]
    assert not study.judge(study.split(study.paper(*tables(0.0)))["history"], "history")["passed"]


def test_costs():
    data = study.paper(*tables(0.0))
    gross = data[["momentum_gross", "profitability_gross"]].mean(axis=1)
    assert ((gross - data["strategy"]) * 12).mean() == pytest.approx(0.0036)
    assert ((gross - data["double"]) * 12).mean() == pytest.approx(0.0072)


def test_funds_are_reset_every_january():
    idx = pd.period_range("2015-11", periods=16, freq="M")
    prices = pd.DataFrame({"momentum": 1.1 ** np.arange(16.0), "profitability": 1.0, "market": 1.0}, idx)
    got = study.funds(prices)
    assert got["strategy"].iloc[0] == pytest.approx(1.05 * 0.999 - 1)
    assert got["strategy"][pd.Period("2016-12")] > 0.07 and got["strategy"][pd.Period("2017-01")] == pytest.approx(0.05, abs=0.001)
    assert study.judge(got, "funds")["passed"]
