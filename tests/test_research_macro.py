"""Macro study: finds planted links, tells influence from prediction, never opens the holdout."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research import macro_study as ms

MONTHS = pd.period_range("1995-01", periods=360, freq="M")


def world(same: float, later: float, seed: int = 0):
    """Industries react to drivers in the same month (``same``) and one month late (``later``)."""
    rng = np.random.default_rng(seed)
    n = len(MONTHS)
    changes = rng.normal(size=(n, len(ms.DRIVERS)))
    beta = rng.normal(size=(len(ms.DRIVERS), 49))
    market = rng.normal(0.008, 0.04, n)
    lagged = np.vstack([np.zeros(len(ms.DRIVERS)), changes[:-1]])
    industries = market[:, None] + same * changes @ beta + later * lagged @ beta + rng.normal(0, 0.03, (n, 49))
    levels = pd.DataFrame(changes.cumsum(axis=0), index=MONTHS, columns=list(ms.DRIVERS))
    factors = pd.DataFrame({"Mkt-RF": market - 0.002, "RF": 0.002}, index=MONTHS)
    return pd.DataFrame(industries, index=MONTHS, columns=[f"I{i}" for i in range(49)]), factors, levels, levels


def test_influence_without_prediction():
    """Drivers explain prices of the same month, yet the ranking earns nothing."""
    res = ms.run(*world(same=0.01, later=0.0))
    assert res["influence"]["median_r2"] > 0.2
    assert res["ranking"]["vs_industries"]["ci90"][0] < 0
    assert not res["timing"]["go"]


def test_late_reaction_is_found():
    res = ms.run(*world(same=0.01, later=0.005))
    assert res["ranking"]["go"] and res["ranking"]["vs_industries"]["ci90"][0] > 0


def test_holdout_stays_closed():
    industries, factors, observed, published = world(0.01, 0.0)
    base = ms.run(industries, factors, observed, published)
    for frame in (industries, factors, observed, published):
        frame.iloc[-36:] = 9.0
    assert ms.run(industries, factors, observed, published) == base


def test_timing_finds_a_predictable_market():
    levels = pd.DataFrame(np.random.default_rng(1).normal(size=(360, 3)), index=MONTHS, columns=list(ms.LEVELS))
    noise = pd.Series(np.random.default_rng(2).normal(0, 0.04, 360), index=MONTHS)
    signal = 0.02 * levels["vix"].shift(1).fillna(0)
    assert ms.time_market(noise + signal, levels)["go"]
    assert not ms.time_market(noise, levels)["go"]
