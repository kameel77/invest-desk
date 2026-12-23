"""Expanding walk-forward folds with purging and a locked holdout."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

import pandas as pd


@dataclass(frozen=True)
class Fold:
    train_end: pd.Timestamp   # labels must be fully known before this day
    test_start: pd.Timestamp
    test_end: pd.Timestamp    # exclusive


def make_folds(dates: pd.DatetimeIndex, train_years: int = 5, test_years: int = 1,
               holdout_years: int = 3) -> tuple[list[Fold], pd.Timestamp]:
    """Folds that stop before the holdout. Returns (folds, holdout_start)."""
    first, last = dates.min(), dates.max()
    holdout_start = last - pd.DateOffset(years=holdout_years) + pd.Timedelta(days=1)
    folds, start = [], first + pd.DateOffset(years=train_years)
    while start < holdout_start:
        end = min(start + pd.DateOffset(years=test_years), holdout_start)
        folds.append(Fold(start, start, end))
        start = end
    if not folds:
        raise ValueError("history too short for this split")
    return folds, holdout_start


def split(panel: pd.DataFrame, fold: Fold) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train rows whose label window ended before the test starts, and test rows.

    ``panel`` needs ``date`` (when features are known) and ``label_end`` (last
    day that enters the label). Test labels must also end inside the fold's
    allowed period, which the caller guarantees by cutting at the holdout.
    """
    train = panel[panel["label_end"] < fold.train_end]
    test = panel[(panel["date"] >= fold.test_start) & (panel["date"] < fold.test_end)]
    return train, test


def iter_splits(panel: pd.DataFrame, folds: list[Fold]) -> Iterator[tuple[Fold, pd.DataFrame, pd.DataFrame]]:
    for fold in folds:
        train, test = split(panel, fold)
        if len(train) and len(test):
            yield fold, train, test
