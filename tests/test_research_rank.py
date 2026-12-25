"""Ranking test: timing, universe, portfolio accounting, positive and negative controls."""
from __future__ import annotations

import zipfile
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")
pytest.importorskip("pyarrow")

from research import rank_study
from research.data import monthly
from research.models.ranker import PRICE_SIGNS, rank_columns
from research.validation import trials

SMALL = replace(rank_study.US, size=300)

CAL = pd.bdate_range("2004-01-01", "2010-12-31")


def daily(seed: int, days=CAL) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 50 * np.exp(np.cumsum(rng.normal(0.0002, 0.015, len(days))))
    return pd.DataFrame({"date": days, "close": close, "volume": rng.integers(1e5, 1e6, len(days))})


def fake_panel(edge: float, seed: int = 0, months: int = 156, stocks: int = 300) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly panel where ``edge`` is the monthly return gap per unit of momentum rank."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2005-01-31", periods=months, freq="BME")
    n = months * stocks
    frame = pd.DataFrame({c: rng.normal(size=n) for c in PRICE_SIGNS})
    frame.insert(0, "date", np.repeat(dates, stocks))
    frame.insert(1, "symbol", np.tile([f"S{i}" for i in range(stocks)], months))
    # Momentum persists from month to month, so turnover stays realistic.
    state = np.empty((months, stocks))
    state[0] = rng.normal(size=stocks)
    for t in range(1, months):
        state[t] = 0.9 * state[t - 1] + np.sqrt(1 - 0.81) * rng.normal(size=stocks)
    frame["mom12_1"] = state.ravel()
    market = rng.normal(0.007, 0.04, months)
    rank = frame.groupby("date")["mom12_1"].rank(pct=True) - 0.5
    frame["fwd_ret"] = np.repeat(market, stocks) + edge * rank + rng.normal(0, 0.09, n)
    frame["dollar_volume"] = 1e7
    frame["label_end"] = frame["date"] + pd.offsets.BMonthEnd(1)
    frame["ended"] = rng.random(n) < 0.05 / 12  # a normal pace of delistings
    return frame, pd.DataFrame({"date": dates, "etf": market})


def test_schedule_trades_after_the_signal_and_periods_tile():
    plan = monthly.schedule(CAL)
    assert (plan["entry"] > plan["date"]).all()
    assert (plan["exit"].iloc[:-1].to_numpy() == plan["entry"].iloc[1:].to_numpy()).all()
    assert plan["exit"].max() <= CAL.max()


def test_features_ignore_the_future_and_label_matches_prices():
    plan, d = monthly.schedule(CAL), daily(1)
    rows = monthly.ticker_months(d, plan, CAL.max())
    k = 20
    day = rows.loc[k, "date"]
    later = d.copy()
    later.loc[later["date"] > day, ["close", "volume"]] *= 7
    cols = list(PRICE_SIGNS) + ["dollar_volume"]
    pd.testing.assert_frame_equal(rows.loc[:k, cols], monthly.ticker_months(later, plan, CAL.max()).loc[:k, cols])
    px, p = d.set_index("date")["close"], plan.set_index("date").loc[day]
    assert rows.loc[k, "fwd_ret"] == pytest.approx(px[p["exit"]] / px[p["entry"]] - 1)


def test_later_split_adjustment_does_not_change_features():
    """Archives rescale old prices after a split. The universe must not notice."""
    plan, d = monthly.schedule(CAL), daily(2)
    split = d.assign(close=d["close"] / 20, volume=d["volume"] * 20)
    cols = list(PRICE_SIGNS) + ["dollar_volume"]
    pd.testing.assert_frame_equal(monthly.ticker_months(d, plan, CAL.max())[cols],
                                  monthly.ticker_months(split, plan, CAL.max())[cols])


def test_delisted_company_stays_until_its_last_quote():
    plan = monthly.schedule(CAL)
    d = daily(3)
    d = d[d["date"] <= "2008-05-15"]
    rows = monthly.ticker_months(d, plan, CAL.max())
    assert rows["date"].max() == pd.Timestamp("2008-04-30")
    assert rows["ended"].tolist() == [False] * (len(rows) - 1) + [True]
    assert rows["fwd_ret"].notna().all()


def test_driver_feature_waits_for_publication():
    plan, d = monthly.schedule(CAL), daily(4)
    obs = pd.DatetimeIndex(CAL)
    change = pd.Series(np.random.default_rng(0).normal(size=len(obs)), index=obs)
    late = obs + pd.Timedelta(days=30)
    frame = pd.DataFrame({"change": change, "available_from": late})
    base = monthly.ticker_months(d, plan, CAL.max(), {"oil": frame})
    k = 30
    changed = frame.copy()
    unseen = changed["available_from"] > base.loc[k, "date"]
    changed.loc[unseen, "change"] += 5
    again = monthly.ticker_months(d, plan, CAL.max(), {"oil": changed})
    pd.testing.assert_series_equal(base.loc[:k, "drv_oil"], again.loc[:k, "drv_oil"])
    assert base.loc[k, "drv_oil"] != 0


def test_universe_keeps_the_most_traded():
    panel, _ = fake_panel(0, months=3, stocks=10)
    panel["dollar_volume"] = np.tile(np.arange(1, 11), 3)
    got = monthly.universe(panel, 3)
    assert set(got["symbol"]) == {"S7", "S8", "S9"} and len(got) == 9


def test_polish_universe_skips_the_largest_and_early_years():
    panel, _ = fake_panel(0, months=3, stocks=10)
    panel["dollar_volume"] = np.tile(np.arange(1, 11), 3)
    days = sorted(panel["date"].unique())
    spec = replace(rank_study.GPW, skip_top=2, size=3, start=str(pd.Timestamp(days[1]).date()))
    got = rank_study.select_universe(panel, spec)
    assert set(got["symbol"]) == {"S5", "S6", "S7"} and sorted(got["date"].unique()) == days[1:]


def test_ranks_are_centred_and_missing_is_neutral():
    x = pd.DataFrame({"date": [1, 1, 1, 1], "a": [1.0, 2.0, 3.0, np.nan]})
    assert rank_columns(x, ["a"])["a"].iloc[3] == 0


def test_portfolio_accounting_and_sell_buffer():
    """10 stocks: buy the top one, keep it at the edge of the buffer, sell below it."""
    names = [f"S{i}" for i in range(10)]
    def month(day, order, ret):
        return pd.DataFrame({"date": pd.Timestamp(day), "symbol": names, "m": order, "ret": ret})
    first = list(range(10))                      # S9 is best
    kept = [9, 0, 1, 2, 3, 4, 5, 6, 8, 7]        # S9 is 8th of 10 -> pct 0.8, S0 is best
    sold = [9, 1, 2, 3, 4, 5, 6, 7, 8, 0]        # S9 is last
    sim = rank_study.simulate(pd.concat([month("2020-01-31", first, [0.0] * 9 + [0.1]),
                                         month("2020-02-28", kept, [0.0] * 10),
                                         month("2020-03-31", sold, [0.0] * 10)]), "m")
    assert sim["gross"].iloc[0] == pytest.approx(0.1)
    assert sim["turnover"].tolist() == pytest.approx([1.0, 1.0, 1.0])  # buy; half swapped; S9 sold
    assert sim["names"].tolist() == [1, 2, 1]


def test_planted_edge_is_found_and_noise_is_not_significant():
    found = rank_study.run(*fake_panel(edge=0.03), spec=SMALL)
    assert found["go"] and found["models"][found["selected"]]["deflated_sharpe"] > 0.95
    noise = rank_study.run(*fake_panel(edge=0.0), spec=SMALL)
    assert noise["models"][noise["selected"]]["deflated_sharpe"] < 0.95


def test_holdout_is_never_scored():
    panel, _ = fake_panel(0)
    scored, info = rank_study.score(panel, [])
    assert scored["label_end"].max() < pd.Timestamp(info["holdout_start"])


def test_more_trials_lower_the_deflated_sharpe():
    x = pd.Series(np.random.default_rng(1).normal(0.004, 0.02, 120))
    one, many = rank_study.deflated_sharpe(x, 1), rank_study.deflated_sharpe(x, 100)
    assert one > many


def test_repeating_a_run_does_not_inflate_the_trial_count(tmp_path):
    path = tmp_path / "t.jsonl"
    a, b = {"data": "a", "n_variants": 3}, {"data": "a", "n_variants": 5}
    for p in (a, a, b):
        trials.log_trial("rank", p, {}, path)
    assert trials.count_variants("rank", path=path) == 8
    assert trials.count_variants("rank", a, path=path) == 5


@pytest.mark.parametrize("market, bench, bench_folder, folder, extra", [
    ("us", "SPY.US", "nyse etfs", "nasdaq stocks/1", 0),
    ("gpw", "WIG", "wse indices", "wse stocks", 20),
])
def test_command_line_run_from_archive(tmp_path, monkeypatch, capsys, market, bench, bench_folder, folder, extra):
    """End to end from a zip, with a tiny market. Other instrument types are ignored."""
    from tools import run_rank_test
    days = pd.bdate_range("2004-01-01", "2014-12-31")
    path = tmp_path / "d_us_txt.zip"
    head = "<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>\n"
    with zipfile.ZipFile(path, "w") as z:
        for i in range(32 + extra):
            d = daily(i, days)
            ticker = bench if i == 0 else f"T{i}"
            where = {0: bench_folder, 1: "nc bonds"}.get(i, folder)
            text = "".join(f"{ticker},D,{t:%Y%m%d},000000,{c:.4f},{c:.4f},{c:.4f},{c:.4f},{v},0\n"
                           for t, c, v in zip(d["date"], d["close"], d["volume"]))
            z.writestr(f"data/daily/{where}/{ticker.lower()}.txt", head + text)
    log = tmp_path / "trials.jsonl"
    log_trial, count = trials.log_trial, trials.count_variants
    monkeypatch.setattr(trials, "log_trial", lambda f, p, r: log_trial(f, p, r, log))
    monkeypatch.setattr(trials, "count_variants", lambda f, p: count(f, p, log))
    monkeypatch.setattr("sys.argv", ["run_rank_test", str(path), "--market", market])
    run_rank_test.main()
    out = capsys.readouterr().out
    assert "Wynik: NIEWAŻNY" in out and "śr. 30 spółek" in out and bench in out
    run_rank_test.main()  # second run reads the cache
    assert "Czytam archiwum" not in capsys.readouterr().out
    assert trials.count_variants("rank", None) == 3


def random_market(survivors_only: bool, seed: int = 0, stocks: int = 1500, months: int = 240, keep: int = 300):
    """Unpredictable returns with the same expected value for every stock.

    ``survivors_only`` keeps the companies that are largest on the last day,
    which is what a list of today's index members does.
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2005-01-31", periods=months, freq="BME")
    vol = np.exp(rng.normal(np.log(0.10), 0.4, stocks)).clip(0.04, 0.30)
    market = rng.normal(0.008, 0.044, months)
    ret = np.clip(market[:, None] + rng.standard_normal((months, stocks)) * vol, -0.9, 0.9)
    size = rng.normal(0, 1.5, stocks) + np.cumsum(np.log1p(ret), axis=0)
    log = pd.DataFrame(np.log1p(ret)).cumsum()
    raw = pd.DataFrame(ret)
    feats = {"mom12_1": log.shift(1) - log.shift(12), "mom6_1": log.shift(1) - log.shift(6), "rev1": raw,
             "vol63": raw.rolling(6).std(), "max21": raw.rolling(3).max(), "high52": log - log.rolling(12).max(),
             "illiq": pd.DataFrame(-size), "volume_trend": pd.DataFrame(rng.normal(size=ret.shape))}
    who = np.argsort(-size[-1])[:keep] if survivors_only else rng.choice(stocks, keep, replace=False)
    t, n = (a.ravel() for a in np.meshgrid(np.arange(12, months - 1), who, indexing="ij"))
    frame = pd.DataFrame({k: v.to_numpy()[t, n] for k, v in feats.items()})
    frame.insert(0, "date", dates[t])
    frame.insert(1, "symbol", [f"S{i}" for i in n])
    frame["fwd_ret"], frame["label_end"] = ret[t + 1, n], dates[t + 1]
    frame["dollar_volume"], frame["ended"] = np.exp(size[t, n]), False
    return frame, pd.DataFrame({"date": dates[:-1], "etf": market[1:]})


def test_survivors_only_sample_fakes_an_edge_and_is_refused():
    """The reason for the data requirement: luck looks like skill among survivors."""
    honest = rank_study.run(*random_market(survivors_only=False), spec=SMALL)
    biased = rank_study.run(*random_market(survivors_only=True), spec=SMALL)
    assert not all(honest["checks"].values())
    assert all(biased["checks"].values()) and biased["models"]["ridge"]["vs_universe"]["annual"] > 0.05
    assert not biased["data_ok"] and not biased["go"]
