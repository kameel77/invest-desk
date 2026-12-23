"""Walk-forward study of model A (risk) with criteria fixed in advance.

Criteria were written on 2026-12-23, before the first run:

1. HAR beats EWMA on QLIKE: the 90% block-bootstrap interval of the loss
   difference lies below zero.
2. HAR beats EWMA in both halves of the out-of-sample period.
3. A portfolio sized with the model realises volatility within 20% of target
   (measured without the no-leverage cap, which would hide forecast errors).

A richer model (LightGBM, or HAR with macro data) replaces HAR only if it beats
HAR by the same tests 1 and 2. Otherwise the simpler model stays.
"""
from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd

from .models import risk
from .validation.metrics import block_bootstrap_mean, max_drawdown, qlike
from .validation.walkforward import iter_splits, make_folds

TARGET_VOL = 0.10
VOL_BAND = 0.20
TRADE_LAG = 1  # sessions between the signal close and the first affected return


def fingerprint(closes: dict[str, pd.Series]) -> str:
    digest = hashlib.sha256()
    for symbol in sorted(closes):
        s = closes[symbol].dropna()
        digest.update(symbol.encode())
        digest.update(np.asarray(s.index.astype("datetime64[ns]").astype("int64")).tobytes())
        digest.update(np.round(s.to_numpy(float), 6).tobytes())
    return digest.hexdigest()[:16]


def candidates(macro_columns: list[str]) -> dict[str, risk._LogVarianceModel]:
    models: dict[str, risk._LogVarianceModel] = {
        "har": risk.HarModel(risk.BASE_FEATURES),
        "lgbm": risk.LgbmModel(risk.BASE_FEATURES),
    }
    if macro_columns:
        models["har_macro"] = risk.HarModel(risk.BASE_FEATURES + macro_columns)
    return models


def walk_forward(panel: pd.DataFrame, macro_columns: list[str], **fold_args) -> tuple[pd.DataFrame, dict]:
    """Out-of-sample forecasts on non-overlapping dates, holdout excluded."""
    panel = panel.dropna(subset=["realized", "label_end", *macro_columns])
    folds, holdout_start = make_folds(pd.DatetimeIndex(panel["date"]), **fold_args)
    panel = panel[panel["label_end"] < holdout_start]
    n_symbols = panel["symbol"].nunique()
    shared = panel.groupby("date")["symbol"].nunique()
    shared = shared[(shared == n_symbols) & (shared.index >= folds[0].test_start)].index
    eval_dates = shared[::risk.HORIZON]
    out = []
    for _, train, test in iter_splits(panel, folds):
        test = test[test["date"].isin(eval_dates)].copy()
        if test.empty:
            continue
        for name, model in candidates(macro_columns).items():
            test[name] = model.fit(train).predict(test)
        out.append(test)
    result = pd.concat(out, ignore_index=True)
    info = {"folds": len(folds), "holdout_start": str(holdout_start.date()),
            "eval_dates": int(result["date"].nunique()),
            "oos_start": str(result["date"].min().date()), "oos_end": str(result["date"].max().date())}
    return result, info


def compare(oos: pd.DataFrame, model: str, baseline: str) -> dict[str, Any]:
    """Loss difference model - baseline. Negative means the model is better."""
    diff = pd.Series(qlike(oos["realized"], oos[model]) - qlike(oos["realized"], oos[baseline]))
    by_date = diff.groupby(oos["date"].to_numpy()).mean().sort_index()
    mean, low, high = block_bootstrap_mean(by_date)
    half = len(by_date) // 2
    halves = [float(by_date.iloc[:half].mean()), float(by_date.iloc[half:].mean())]
    return {"diff": mean, "ci90": [low, high], "halves": halves,
            "passes": bool(high < 0 and max(halves) < 0)}


def sizing_check(oos: pd.DataFrame, closes: dict[str, pd.Series], model: str,
                 target: float = TARGET_VOL) -> dict[str, float]:
    """Hold an equal-weight portfolio scaled to ``target`` volatility each period."""
    prices = pd.DataFrame(closes).dropna()
    simple = prices.pct_change().dropna()
    logret = np.log(prices).diff().dropna()
    weights = pd.Series(1 / prices.shape[1], index=prices.columns)
    vols = np.sqrt(oos.pivot(index="date", columns="symbol", values=model))
    exposure = {}
    for date in vols.index:
        window = logret.loc[:date].tail(risk.YEAR)
        corr = risk.shrunk_correlation(window)
        vol = risk.portfolio_vol(weights, vols.loc[date], corr)
        exposure[date] = risk.exposure_for_target(vol, target, max_gross=np.inf)
    wanted = pd.Series(exposure).reindex(simple.index).ffill().shift(1 + TRADE_LAG)
    # The last forecast covers HORIZON sessions; stop there, before the holdout.
    final = simple.index.get_loc(vols.index[-1]) + risk.HORIZON
    wanted = wanted.iloc[:final + 1].dropna()
    base = (simple @ weights).loc[wanted.index]
    raw, capped = wanted * base, wanted.clip(upper=1.0) * base
    ann = np.sqrt(risk.YEAR)
    yearly = raw.groupby(raw.index.year).std() * ann
    return {
        "realized_vol": float(raw.std() * ann),
        "ratio_to_target": float(raw.std() * ann / target),
        "years_in_band": float(((yearly / target - 1).abs() <= VOL_BAND).mean()),
        "capped_vol": float(capped.std() * ann),
        "capped_mdd": max_drawdown(capped),
        "capped_avg_exposure": float(wanted.clip(upper=1.0).mean()),
        # Fair comparison: a fixed exposure with the same realised volatility.
        "constant_mdd": max_drawdown(base * float(capped.std() / base.std())),
        "unscaled_vol": float(base.std() * ann),
        "unscaled_mdd": max_drawdown(base),
    }


def run(closes: dict[str, pd.Series], macro: pd.DataFrame | None = None, **fold_args) -> dict[str, Any]:
    macro_columns = list(macro.columns) if macro is not None else []
    panel = risk.build_panel(closes, macro)
    oos, info = walk_forward(panel, macro_columns, **fold_args)
    names = ["ewma", "trailing60", *candidates(macro_columns)]
    losses = {n: float(np.mean(qlike(oos["realized"], oos[n]))) for n in names}

    vs_ewma = {n: compare(oos, n, "ewma") for n in names if n != "ewma"}
    vs_har = {n: compare(oos, n, "har") for n in names if n not in ("ewma", "trailing60", "har")}
    winners = [n for n, r in vs_har.items() if r["passes"]]
    selected = min(winners, key=losses.get) if winners else "har"
    sizing = {n: sizing_check(oos, closes, n) for n in dict.fromkeys(["ewma", "har", selected])}

    beats = vs_ewma[selected]
    checks = {
        "1_beats_ewma_ci": beats["ci90"][1] < 0,
        "2_beats_ewma_both_halves": max(beats["halves"]) < 0,
        "3_vol_within_band": abs(sizing[selected]["ratio_to_target"] - 1) <= VOL_BAND,
    }
    return {"data": fingerprint(closes), "symbols": sorted(closes), "macro": macro_columns, **info,
            "qlike": losses, "vs_ewma": vs_ewma, "vs_har": vs_har, "selected": selected,
            "sizing": sizing, "checks": checks, "go": all(checks.values())}
