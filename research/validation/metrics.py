"""Forecast losses and uncertainty estimates."""
from __future__ import annotations

import numpy as np
import pandas as pd


def qlike(realized_var, forecast_var):
    """QLIKE loss for variance forecasts: 0 is perfect, under-forecasting costs most."""
    ratio = np.asarray(realized_var, dtype=float) / np.asarray(forecast_var, dtype=float)
    return ratio - np.log(ratio) - 1.0


def block_bootstrap_mean(values: pd.Series, block: int = 3, n_boot: int = 4000,
                         level: float = 0.90, seed: int = 7) -> tuple[float, float, float]:
    """Mean with a circular block-bootstrap interval. ``values`` is ordered in time."""
    x = np.asarray(values, dtype=float)
    n = len(x)
    if n < 2 * block:
        raise ValueError("too few observations for a block bootstrap")
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(n_boot, int(np.ceil(n / block))))
    picks = (starts[:, :, None] + np.arange(block)).reshape(n_boot, -1)[:, :n] % n
    means = x[picks].mean(axis=1)
    tail = (1 - level) / 2
    return float(x.mean()), float(np.quantile(means, tail)), float(np.quantile(means, 1 - tail))


def max_drawdown(returns: pd.Series) -> float:
    equity = (1 + returns).cumprod()
    return float((equity / equity.cummax().clip(lower=1.0) - 1).min())
