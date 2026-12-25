"""Risk of a real portfolio: how much it may swing, where that comes from, and how it behaved.

Everything is computed from daily returns of today's weights. One set of day
weights drives the forecast and the split into positions, so the shares add up:
half of it is the last year at equal weight, half is recent (EWMA), which reacts
to a change in the market without forgetting the calm or the storm before it.

It describes risk. It says nothing about which positions will earn money.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

YEAR = 252
WINDOW = 252
MIN_DAYS = 126
DECAY = 0.97
BAD_MONTH_SIGMAS = 1.645     # one month in twenty, for a normal distribution


def day_weights(n: int) -> np.ndarray:
    """Weights of the last ``n`` days, oldest first."""
    recent = DECAY ** np.arange(n - 1, -1, -1, dtype=float)
    return 0.5 * recent / recent.sum() + 0.5 / n


def forecast(returns: pd.DataFrame, weights: pd.Series) -> dict:
    """Annual volatility of ``weights`` and the share of each position in it.

    ``returns`` holds daily returns (days x positions). Weights are shares of
    the whole portfolio, so cash is what is missing to one.
    """
    window = returns[weights.index].dropna().tail(WINDOW)
    if len(window) < MIN_DAYS:
        raise ValueError(f"only {len(window)} common sessions, need {MIN_DAYS}")
    r, w = window.to_numpy(float), weights.to_numpy(float)
    portfolio = r @ w
    variance = float(day_weights(len(r)) @ portfolio ** 2)
    if variance <= 0:
        raise ValueError("prices did not move, nothing to measure")
    share = w * (r.T @ (day_weights(len(r)) * portfolio)) / variance
    vol = float(np.sqrt(variance * YEAR))
    return {"vol": vol, "bad_month": BAD_MONTH_SIGMAS * vol / np.sqrt(12), "risk_share": pd.Series(share, weights.index)}
