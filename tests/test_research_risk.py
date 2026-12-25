"""Risk model: no look-ahead, honest validation, sensible sizing."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")
pytest.importorskip("sklearn")

from research import risk_study
from research.models import risk
from research.validation import trials
from research.validation.metrics import block_bootstrap_mean, max_drawdown, qlike
from research.validation.walkforward import make_folds, split


def garch_close(seed: int, n: int = 3500) -> pd.Series:
    """Prices with persistent, mean-reverting volatility around 16% a year."""
    rng = np.random.default_rng(seed)
    base = 0.01 ** 2
    var, rets = base, np.empty(n)
    for i in range(n):
        rets[i] = np.sqrt(var) * rng.standard_normal()
        var = 0.02 * base + 0.08 * rets[i] ** 2 + 0.90 * var
    return pd.Series(100 * np.exp(np.cumsum(rets)), index=pd.bdate_range("2005-01-03", periods=n))


@pytest.fixture(scope="module")
def closes():
    return {"A": garch_close(1), "B": garch_close(2), "C": garch_close(3)}


def test_features_ignore_the_future(closes):
    close = closes["A"]
    cut = 1500
    changed = close.copy()
    changed.iloc[cut + 1:] *= np.linspace(1, 5, len(close) - cut - 1)
    cols = risk.BASE_FEATURES + ["ewma", "trailing60"]
    before = risk.symbol_frame(close).loc[:cut, cols]
    pd.testing.assert_frame_equal(before, risk.symbol_frame(changed).loc[:cut, cols])


def test_label_covers_only_the_following_sessions(closes):
    close = closes["A"]
    frame = risk.symbol_frame(close)
    ret = np.log(close).diff()
    t = 1000
    assert frame.loc[t, "realized"] == pytest.approx((ret.iloc[t + 1:t + 22] ** 2).mean() * 252)
    assert frame.loc[t, "label_end"] == close.index[t + 21]
    assert frame["realized"].tail(21).isna().all()


def test_training_labels_end_before_the_test_and_holdout_is_untouched(closes):
    panel = risk.build_panel(closes).dropna(subset=["realized", "label_end"])
    folds, holdout = make_folds(pd.DatetimeIndex(panel["date"]))
    for fold in folds:
        train, test = split(panel, fold)
        assert train["label_end"].max() < test["date"].min()
        assert fold.test_end <= holdout
    oos, _ = risk_study.walk_forward(risk.build_panel(closes), [])
    assert oos["label_end"].max() < holdout


def test_evaluation_windows_do_not_overlap(closes):
    oos, _ = risk_study.walk_forward(risk.build_panel(closes), [])
    one = oos[oos["symbol"] == "A"].sort_values("date")
    assert (one["label_end"].to_numpy()[:-1] <= one["date"].to_numpy()[1:]).all()


def test_shuffled_labels_show_no_skill(closes):
    """Negative control: with labels cut from their dates, nothing should win."""
    panel = risk.build_panel(closes)
    rng = np.random.default_rng(0)
    known = panel["realized"].notna()
    panel.loc[known, "realized"] = rng.permutation(panel.loc[known, "realized"].to_numpy())
    oos, _ = risk_study.walk_forward(panel, [])
    oos["flat"] = panel["realized"].mean()
    assert not risk_study.compare(oos, "har", "flat")["passes"]
    assert not risk_study.compare(oos, "lgbm", "flat")["passes"]


def test_leaked_label_is_visible_in_the_result(closes):
    """Positive control: the study must react strongly to a planted leak."""
    dates = closes["A"].index
    frame = risk.symbol_frame(closes["A"])
    leak = pd.DataFrame({"leak": np.log(frame["realized"]).to_numpy()}, index=dates)
    oos, _ = risk_study.walk_forward(risk.build_panel({"A": closes["A"]}, leak), ["leak"])
    loss = {m: qlike(oos["realized"], oos[m]).mean() for m in ("har", "har_macro")}
    assert loss["har_macro"] < 0.1 * loss["har"]


def test_har_beats_ewma_when_volatility_reverts_to_its_mean(closes):
    res = risk_study.run(closes)
    assert res["vs_ewma"]["har"]["diff"] < 0
    assert res["checks"]["3_vol_within_band"]
    assert res["go"] == all(res["checks"].values())


def test_qlike_is_zero_only_for_a_perfect_forecast():
    assert qlike(0.04, 0.04) == pytest.approx(0)
    assert qlike(0.04, 0.02) > qlike(0.04, 0.08) > 0  # under-forecasting costs more


def test_bootstrap_interval_covers_the_mean_and_needs_data():
    x = pd.Series(np.random.default_rng(0).normal(0.5, 1, 300))
    mean, low, high = block_bootstrap_mean(x)
    assert low < mean < high and low > 0
    with pytest.raises(ValueError):
        block_bootstrap_mean(x.head(4))


def test_drawdown_counts_a_loss_on_the_first_day():
    assert max_drawdown(pd.Series([-0.10, 0.05])) == pytest.approx(-0.10)


def test_portfolio_volatility_and_exposure():
    corr = pd.DataFrame(np.eye(2), index=["A", "B"], columns=["A", "B"])
    vol = risk.portfolio_vol(pd.Series({"B": 0.5, "A": 0.5}), pd.Series({"A": 0.2, "B": 0.2}), corr)
    assert vol == pytest.approx(0.2 / np.sqrt(2))
    assert risk.exposure_for_target(0.20, 0.10) == pytest.approx(0.5)
    assert risk.exposure_for_target(0.05, 0.10) == 1.0  # no leverage


def test_non_positive_prices_are_rejected():
    with pytest.raises(ValueError, match="positive"):
        risk.symbol_frame(pd.Series([1.0, -37.6, 10.0], index=pd.bdate_range("2020-04-17", periods=3)))


def test_every_run_is_logged(tmp_path):
    path = tmp_path / "trials.jsonl"
    trials.log_trial("risk", {"a": 1}, {"go": False}, path)
    trials.log_trial("rank", {}, {}, path)
    assert trials.count_trials(path=path) == 2 and trials.count_trials("risk", path) == 1


def test_refresh_stops_when_any_symbol_is_missing(monkeypatch):
    from app import market
    from tools import run_risk_model

    async def fake(symbols, rng):
        assert rng == "max"
        return {"SPY": 5000, "TLT": 0}

    monkeypatch.setattr(market, "refresh_candles", fake)
    with pytest.raises(SystemExit, match="TLT"):
        run_risk_model.refresh(["SPY", "TLT"])
