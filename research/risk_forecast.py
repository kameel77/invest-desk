"""Live forecasts from the selected risk model (HAR with VIX and credit spread).

The model is refitted for each signal date on rows whose 21-day label had
already ended by then, the same rule the walk-forward study used.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app import etf_sim

from .data import store
from .models import risk
from .risk_study import TARGET_VOL

MODEL_NAME = "har_macro"
MACRO_SERIES = ("VIXCLS", "BAA10Y")
MACRO_COLUMNS = ["log_vix_var", "baa_spread"]
MAX_MACRO_AGE_DAYS = 10
MIN_TRAIN_DAYS = 1200  # the shortest training window in the walk-forward study


def load_macro(dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Macro inputs as they were public on each date. Stale data is an error, not a guess."""
    frames = {s: store.load_macro(s) for s in MACRO_SERIES}
    for series, frame in frames.items():
        age = (dates.max() - frame["available_from"].max()).days
        if age > MAX_MACRO_AGE_DAYS:
            raise ValueError(f"{series} is {age} days old on {dates.max().date()}; "
                             f"run: python -m tools.research_fetch {series}")
    vix, baa = (store.as_of(frames[s], dates) for s in MACRO_SERIES)
    return pd.DataFrame({"log_vix_var": 2 * np.log(vix / 100), "baa_spread": baa})


def forecast(panel: pd.DataFrame, as_of: pd.Timestamp) -> dict[str, float]:
    """Annualised volatility per symbol for the 21 sessions after ``as_of``."""
    as_of = pd.Timestamp(as_of)
    train = panel[panel["label_end"] <= as_of].dropna(subset=["realized", *MACRO_COLUMNS])
    if train["date"].nunique() < MIN_TRAIN_DAYS:
        raise ValueError(f"only {train['date'].nunique()} training days before {as_of.date()}, need {MIN_TRAIN_DAYS}")
    rows = panel[panel["date"] == as_of]
    missing = set(panel["symbol"]) - set(rows.dropna(subset=MACRO_COLUMNS)["symbol"])
    if missing:
        raise ValueError(f"no complete inputs on {as_of.date()} for {', '.join(sorted(missing))}")
    model = risk.HarModel(risk.BASE_FEATURES + MACRO_COLUMNS).fit(train)
    return dict(zip(rows["symbol"], np.sqrt(model.predict(rows)).astype(float)))


def size(closes: dict[str, pd.Series], panel: pd.DataFrame, as_of: pd.Timestamp, active: list[str],
         max_weight: float = 0.30) -> dict[str, object]:
    """Weights of the instruments in trend, scaled down when the forecast risk exceeds the target.

    Forecast volatilities set the proportions. Together with the shrunk
    correlation of the last year they give the forecast portfolio volatility.
    """
    as_of = pd.Timestamp(as_of)
    if not active:
        return {"weights": {}, "vols": {}, "portfolio_vol": 0.0, "exposure": 0.0}
    vols = forecast(panel, as_of)
    weights = etf_sim.calculate_inverse_vol_weights(active, vols, max_weight=max_weight)
    returns = np.log(pd.DataFrame(closes).dropna().loc[:as_of]).diff().dropna().tail(risk.YEAR)
    vol = risk.portfolio_vol(pd.Series(weights).reindex(returns.columns).fillna(0.0),
                             pd.Series(vols), risk.shrunk_correlation(returns))
    exposure = risk.exposure_for_target(vol, TARGET_VOL)
    return {"weights": {s: w * exposure for s, w in weights.items()}, "vols": vols,
            "portfolio_vol": vol, "exposure": exposure}
