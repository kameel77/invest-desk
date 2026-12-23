"""Model B: monthly cross-sectional ranking, simplest method first."""
from __future__ import annotations

import numpy as np
import pandas as pd

# Direction of each published effect, fixed before any test on market data.
PRICE_SIGNS = {
    "mom12_1": 1, "mom6_1": 1, "high52": 1,      # winners keep winning
    "rev1": -1, "max21": -1,                     # last month's jump fades
    "vol63": -1,                                 # calm stocks beat their risk
    "illiq": 1, "volume_trend": 1,               # illiquidity and attention premium
}


def rank_columns(panel: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Percentile ranks within each month, centred on zero. Missing becomes neutral."""
    ranks = panel.groupby("date")[columns].rank(pct=True) - 0.5
    return ranks.fillna(0.0)


class Composite:
    """Average of signed ranks. Learns nothing, so it cannot overfit."""

    def __init__(self, signs: dict[str, int]):
        self.signs = signs
        self.features = list(signs)

    def fit(self, x: pd.DataFrame, y: np.ndarray) -> "Composite":
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        return (x[self.features] * pd.Series(self.signs)).mean(axis=1).to_numpy()


class Ridge:
    """Linear weights with fixed shrinkage."""

    def __init__(self, features: list[str], penalty: float = 0.01):
        self.features, self.penalty = list(features), penalty

    def fit(self, x: pd.DataFrame, y: np.ndarray) -> "Ridge":
        a = x[self.features].to_numpy(float)
        gram = a.T @ a / len(a)
        self.coef = np.linalg.solve(gram + self.penalty * np.eye(a.shape[1]), a.T @ y / len(a))
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        return x[self.features].to_numpy(float) @ self.coef


class Lgbm:
    """Gradient boosting with fixed, conservative settings. Not tuned on purpose."""

    PARAMS = dict(objective="regression", learning_rate=0.03, num_leaves=15, min_child_samples=1000,
                  subsample=0.7, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0,
                  seed=7, num_threads=4, verbose=-1, deterministic=True, force_row_wise=True)
    ROUNDS = 200

    def __init__(self, features: list[str]):
        self.features = list(features)

    def fit(self, x: pd.DataFrame, y: np.ndarray) -> "Lgbm":
        import lightgbm as lgb
        self.booster = lgb.train(self.PARAMS, lgb.Dataset(x[self.features].to_numpy(float), y), self.ROUNDS)
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(x[self.features].to_numpy(float))
