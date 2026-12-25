"""Does the risk forecast shown for a real portfolio hold on GPW companies?

Written on 2026-12-25, before the first run. The method under test is
``app.portfolio_risk.forecast`` as it stands, with no variants to choose from.

Sample: random portfolios of 1, 5 and 15 companies out of the 200 most traded on
the GPW main market, companies delisted later included, with random weights. One
draw of 20 portfolios per size every 21 sessions, 2003 to the start of the locked
last three years. Realised volatility comes from the next 21 sessions.

All must hold for the 5 and 15 company portfolios:

1. calibration: root mean of realised / forecast variance between 0.80 and 1.20;
2. the QLIKE loss is not worse than that of plain 60-day volatility, the rule used
   elsewhere in the app (the 90% interval of the difference must not be above zero);
3. the "bad month" loss is exceeded in 3% to 8% of months (5% is the aim).

Single companies are reported but not judged: one company can always go bankrupt.
If any point fails, the dashboard must not show that number as a forecast.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app import portfolio_risk as pr

from .validation.metrics import block_bootstrap_mean, qlike

SIZES = (1, 5, 15)
JUDGED = (5, 15)
DRAWS = 20
UNIVERSE = 200
HORIZON = 21
START = "2003-01-01"
HOLDOUT_YEARS = 3
LATEST_END = "2023-09-30"     # the ranking test has its own locked period from here on
CALIBRATION = (0.80, 1.20)
EXCEEDED = (0.03, 0.08)


def sample(prices: pd.DataFrame, turnover: pd.DataFrame, seed: int = 7) -> pd.DataFrame:
    """``prices``: total return indices (sessions x companies). ``turnover``: PLN per session."""
    rng = np.random.default_rng(seed)
    end = min(prices.index[-1] - pd.DateOffset(years=HOLDOUT_YEARS), pd.Timestamp(LATEST_END))
    prices, turnover = prices.loc[:end], turnover.loc[:end]
    # After the last quote the price stays, as for a holder of a suspended company.
    returns = prices.ffill().pct_change(fill_method=None)
    rows = []
    for i in range(int(prices.index.searchsorted(pd.Timestamp(START))), len(prices) - HORIZON, HORIZON):
        past = returns.iloc[i - pr.WINDOW + 1:i + 1]
        # Quoted in the last week and with a full year of history.
        ok = past.notna().all() & prices.iloc[i - 4:i + 1].notna().any()
        pool = turnover.iloc[i - 62:i + 1].median()[ok].nlargest(UNIVERSE).index
        if len(pool) < max(SIZES):
            continue
        for size in SIZES:
            for _ in range(DRAWS):
                names = list(rng.choice(pool, size, replace=False))
                w = pd.Series(rng.dirichlet(np.ones(size) * 3), names)
                future = returns.iloc[i + 1:i + 1 + HORIZON][names]
                daily = future.to_numpy() @ w.to_numpy()
                window = past[names].to_numpy() @ w.to_numpy()
                if not window.any():
                    continue
                got = pr.forecast(past, w)
                rows.append({"date": prices.index[i], "size": size, "forecast": got["vol"] ** 2,
                             "trailing60": max(float((window[-60:] ** 2).mean()) * pr.YEAR, 1e-4),
                             "realized": max(float((daily ** 2).mean()) * pr.YEAR, 1e-4),
                             "loss": -float((w * ((1 + future).prod() - 1)).sum()), "bad_month": got["bad_month"]})
    return pd.DataFrame(rows)


def judge(rows: pd.DataFrame) -> dict[str, Any]:
    out = {}
    for size, part in rows.groupby("size"):
        diff = pd.Series(qlike(part["realized"], part["forecast"]) - qlike(part["realized"], part["trailing60"]))
        mean, low, high = block_bootstrap_mean(diff.groupby(part["date"].to_numpy()).mean())
        calibration = float(np.sqrt((part["realized"] / part["forecast"]).mean()))
        exceeded = float((part["loss"] > part["bad_month"]).mean())
        out[int(size)] = {
            "calibration": calibration, "median_ratio": float(np.sqrt((part["realized"] / part["forecast"]).median())),
            "vs_trailing60": [mean, low, high], "exceeded": exceeded, "portfolios": len(part),
            "forecast_vol": float(np.sqrt(part["forecast"].median())),
            "checks": {"calibration": CALIBRATION[0] <= calibration <= CALIBRATION[1],
                       "not_worse_than_60d": low <= 0, "bad_month": EXCEEDED[0] <= exceeded <= EXCEEDED[1]},
        }
    return {"sizes": out, "start": str(rows["date"].min().date()), "end": str(rows["date"].max().date()),
            "passed": all(all(out[s]["checks"].values()) for s in JUDGED)}
