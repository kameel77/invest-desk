"""Factor test on survivorship-free portfolios: parsing, selection, accounting."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from research import factor_study as fs

TEXT = """This file was created using the CRSP database.

  Average Value Weighted Returns -- Monthly
,SMALL LoBM,BIG HiBM
202401,   1.50,  -2.00
202402, -99.99,   3.00

  Average Equal Weighted Returns -- Monthly
,SMALL LoBM,BIG HiBM
202401,   9.00,   9.00
"""


def test_only_the_value_weighted_monthly_table_is_read():
    got = fs.parse_monthly(TEXT)
    assert got.shape == (2, 2)
    assert got.loc["2024-01", "BIG HiBM"] == pytest.approx(-0.02)
    assert pd.isna(got.loc["2024-02", "SMALL LoBM"])


def test_sleeve_takes_the_right_cells():
    table = pd.DataFrame([np.arange(25, dtype=float)])
    assert fs.sleeve_return(table, "high").iloc[0] == (19 + 24) / 2
    assert fs.sleeve_return(table, "low").iloc[0] == (15 + 20) / 2


def _world(edge: float):
    idx = pd.period_range("2005-01", periods=250, freq="M")
    rng = np.random.default_rng(0)
    market = rng.normal(0.008, 0.04, 250)
    tables = {k: pd.DataFrame(market[:, None] + edge + rng.normal(0, 0.01, (250, 25)), index=idx) for k in fs.SLEEVES}
    return tables, pd.DataFrame({"Mkt-RF": market - 0.001, "RF": 0.001}, index=idx)


def test_costs_holdout_and_verdict():
    good, bad = fs.run(*_world(0.004)), fs.run(*_world(-0.001))
    assert good["go"] and not bad["go"]
    assert good["start"] == "2006-01" and good["end"] == "2022-10"  # last 36 months unused
    p = good["portfolios"]["composite"]
    mean_cost = np.mean([2 * fs.COST_PER_SIDE * v[2] for v in fs.SLEEVES.values()])
    assert p["vs_market"]["annual"] - p["vs_market_cost2x"] == pytest.approx(mean_cost)
