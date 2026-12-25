"""Model A: next-month volatility, covariance and position sizing.

All variances are annualised. A row dated ``t`` uses returns up to and including
``t``; its label is the realised variance over the next ``HORIZON`` sessions.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HORIZON = 21
YEAR = 252
EWMA_LAMBDA = 0.94
MIN_HISTORY = 252
VAR_FLOOR = 0.01 ** 2  # 1% annual volatility; keeps logs finite on flat prices

BASE_FEATURES = ["lv5", "lv21", "lv63", "lv_long", "downside"]


def ewma_variance(returns: pd.Series, lam: float = EWMA_LAMBDA) -> pd.Series:
    """RiskMetrics variance, known at the close of each day."""
    return (returns ** 2).ewm(alpha=1 - lam, adjust=True, min_periods=60).mean() * YEAR


def symbol_frame(close: pd.Series, horizon: int = HORIZON) -> pd.DataFrame:
    """Features and label for one instrument from its adjusted closes."""
    close = close.dropna().sort_index()
    if (close <= 0).any():
        raise ValueError("prices must be positive")
    ret = np.log(close).diff()
    sq = ret ** 2

    def log_var(series: pd.Series) -> pd.Series:
        return np.log((series * YEAR).clip(lower=VAR_FLOOR))

    down = (sq * (ret < 0)).rolling(21).sum()
    total = sq.rolling(21).sum()
    dates = pd.Series(close.index, index=close.index)
    return pd.DataFrame({
        "date": close.index,
        "lv5": log_var(sq.rolling(5).mean()),
        "lv21": log_var(sq.rolling(21).mean()),
        "lv63": log_var(sq.rolling(63).mean()),
        "lv_long": log_var(sq.expanding(MIN_HISTORY).mean()),
        "downside": (down / total.where(total > 0)).fillna(0.5),
        "ewma": ewma_variance(ret).clip(lower=VAR_FLOOR),
        "trailing60": (sq.rolling(60).mean() * YEAR).clip(lower=VAR_FLOOR),
        "realized": (sq.rolling(horizon).mean().shift(-horizon) * YEAR).clip(lower=VAR_FLOOR),
        "label_end": dates.shift(-horizon),
    }).reset_index(drop=True)


def build_panel(closes: dict[str, pd.Series], macro: pd.DataFrame | None = None,
                horizon: int = HORIZON) -> pd.DataFrame:
    """Long panel of all instruments. ``macro`` holds point-in-time columns by date."""
    parts = []
    for symbol, close in closes.items():
        frame = symbol_frame(close, horizon)
        frame["symbol"] = symbol
        parts.append(frame)
    panel = pd.concat(parts, ignore_index=True)
    if macro is not None:
        panel = panel.merge(macro, left_on="date", right_index=True, how="left")
    panel = panel.dropna(subset=["lv_long", "lv63", "ewma", "trailing60"])
    return panel.sort_values(["date", "symbol"]).reset_index(drop=True)


class _LogVarianceModel:
    """Fit log variance, then rescale so the average variance is right.

    exp(E[log v]) is below E[v]. The scale that minimises QLIKE on the training
    rows is the mean of realised / predicted, and it corrects that bias.
    """

    def __init__(self, features: list[str]):
        self.features = list(features)
        self.scale = 1.0

    def _fit(self, x: np.ndarray, y: np.ndarray) -> None:
        raise NotImplementedError

    def _raw(self, x: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def fit(self, train: pd.DataFrame) -> "_LogVarianceModel":
        x = train[self.features].to_numpy(float)
        self._fit(x, np.log(train["realized"].to_numpy(float)))
        self.scale = float(np.mean(train["realized"].to_numpy(float) / np.exp(self._raw(x))))
        return self

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        raw = np.exp(self._raw(rows[self.features].to_numpy(float))) * self.scale
        return np.maximum(raw, VAR_FLOOR)


class HarModel(_LogVarianceModel):
    """Linear model on short, medium and long volatility (HAR in logs)."""

    def _fit(self, x, y):
        design = np.column_stack([np.ones(len(x)), x])
        self.coef = np.linalg.lstsq(design, y, rcond=None)[0]

    def _raw(self, x):
        return self.coef[0] + x @ self.coef[1:]


class LgbmModel(_LogVarianceModel):
    """Gradient boosting with fixed, conservative settings. Not tuned on purpose."""

    PARAMS = dict(n_estimators=200, learning_rate=0.03, num_leaves=15, min_child_samples=200,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0,
                  random_state=7, n_jobs=1, verbose=-1, deterministic=True, force_row_wise=True)

    def _fit(self, x, y):
        import lightgbm as lgb
        self.booster = lgb.train({**{k: v for k, v in self.PARAMS.items() if k != "n_estimators"},
                                  "objective": "regression"},
                                 lgb.Dataset(x, y), num_boost_round=self.PARAMS["n_estimators"])

    def _raw(self, x):
        return self.booster.predict(x)


# --- portfolio ------------------------------------------------------------

def shrunk_correlation(returns: pd.DataFrame) -> pd.DataFrame:
    """Ledoit-Wolf correlation of daily returns (rows = days)."""
    from sklearn.covariance import ledoit_wolf
    clean = returns.dropna()
    cov = ledoit_wolf((clean / clean.std(ddof=0)).to_numpy())[0]
    d = np.sqrt(np.diag(cov))
    return pd.DataFrame(cov / np.outer(d, d), index=returns.columns, columns=returns.columns)


def portfolio_vol(weights: pd.Series, vols: pd.Series, corr: pd.DataFrame) -> float:
    exposure = (weights * vols).reindex(corr.index).to_numpy(float)
    return float(np.sqrt(exposure @ corr.to_numpy(float) @ exposure))


def exposure_for_target(forecast_vol: float, target_vol: float, max_gross: float = 1.0) -> float:
    """Share of capital to invest. ``max_gross=1`` means no leverage."""
    return min(target_vol / forecast_vol, max_gross)
