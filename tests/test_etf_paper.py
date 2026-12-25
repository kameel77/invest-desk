"""ETF paper account: no hindsight, immutable decisions, accounting equal to the backtest."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from app import db, etf_paper, etf_sim

U = etf_sim.DEFAULT_M1_UNIVERSE


def make_frames(start="2015-01-01", end="2020-06-10", seed=0) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, end)
    frames = {}
    for i, s in enumerate(U):
        close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.006 + 0.003 * i, len(days))))
        frames[s] = pd.DataFrame({"date": days.date, "open": close * (1 + rng.normal(0, 0.003, len(days))),
                                  "close": close, "adjclose": close * np.linspace(0.8, 1, len(days))})
    return frames


def at(day: str, hour: int) -> float:
    return dt.datetime.fromisoformat(day).replace(hour=hour, tzinfo=etf_paper.NEW_YORK).timestamp()


def test_replay_matches_the_backtest_engine():
    """Decisions made after each month end must give the same equity as simulate_m1."""
    frames = make_frames()
    ref = etf_sim.simulate_m1(frames, fee_rate=0.0005, start_date=dt.date(2016, 1, 1))
    decisions = [{"signal_date": r["eom_signal_date"], "decided_at": at(r["eom_signal_date"], 20),
                  "weights": etf_paper.control_weights(frames, dt.date.fromisoformat(r["eom_signal_date"]),
                                                       r["active_symbols"])["weights"]}
                 for r in ref["rebalance_log"]]
    for d in decisions:
        assert sorted(d["weights"]) == sorted(etf_paper.in_trend(frames, dt.date.fromisoformat(d["signal_date"])))
    got = etf_paper.replay(decisions, frames, fee_rate=0.0005)
    first = ref["rebalance_log"][0]["date"]
    assert got["curve"][0]["date"] == first and len(got["rebalances"]) == ref["rebalances_count"]
    # The backtest account earns interest on idle cash until the first signal.
    signal = dt.date.fromisoformat(ref["rebalance_log"][0]["eom_signal_date"])
    idle = 1 + 0.02 * (signal - dt.date.fromisoformat(ref["start_date"])).days / 365.25
    assert got["equity"] == pytest.approx(ref["final_equity"] / idle, rel=1e-4)


@pytest.mark.parametrize("hour, filled", [(8, "2020-06-01"), (11, "2020-06-02")])
def test_fill_waits_for_the_next_open(hour, filled):
    decision = {"signal_date": "2020-05-29", "decided_at": at("2020-06-01", hour), "weights": {"SPY": 0.3}}
    assert etf_paper.replay([decision], make_frames())["rebalances"][0]["date"] == filled


def test_decision_after_the_last_candle_is_pending():
    decision = {"signal_date": "2020-05-29", "decided_at": at("2020-06-10", 18), "weights": {"SPY": 0.3}}
    got = etf_paper.replay([decision], make_frames())
    assert got["pending"] == decision and got["equity"] == etf_paper.START_CASH and not got["positions"]


def test_signal_date_needs_a_complete_month_end():
    frames = make_frames()
    assert etf_paper.signal_date(frames, at("2020-06-10", 18)) == dt.date(2020, 5, 29)
    frames["GLD"] = frames["GLD"][frames["GLD"]["date"] < dt.date(2020, 5, 28)]
    with pytest.raises(ValueError, match="incomplete"):
        etf_paper.signal_date(frames, at("2020-06-10", 18))


def test_recorded_decisions_are_never_overwritten():
    day = dt.date(2020, 5, 29)
    one = {b: {"weights": {"SPY": 0.3}, "vols": {"SPY": 0.1}} for b in etf_paper.BOOKS}
    etf_paper.record(day, one, now=1.0)
    etf_paper.record(day, {b: {"weights": {"TLT": 0.3}} for b in etf_paper.BOOKS}, now=2.0)
    assert etf_paper.decided(day)
    assert etf_paper.load("model") == [{"signal_date": "2020-05-29", "decided_at": 1.0,
                                        "weights": {"SPY": 0.3}, "meta": {"vols": {"SPY": 0.1}}}]


def seed_db(frames):
    for s, f in frames.items():
        db.upsert_candles(s, [(int(etf_paper.open_timestamp(r.date)), r.open, r.close, r.close, r.close, 1e6, r.adjclose)
                              for r in f.itertuples()])


def test_monthly_run_end_to_end(monkeypatch):
    pytest.importorskip("sklearn")
    from research.data import store
    from research.data.catalog import CATALOG
    from tools import run_etf_paper

    def fake_macro():
        days = pd.bdate_range("2010-01-01", "2020-06-09")
        wave = np.sin(np.arange(len(days)) / 50)
        store.save_macro(CATALOG["VIXCLS"], pd.Series(18 + 5 * wave, index=days))
        store.save_macro(CATALOG["BAA10Y"], pd.Series(2 + 0.3 * wave, index=days))

    monkeypatch.setattr(run_etf_paper, "refresh_macro", fake_macro)
    seed_db(make_frames(start="2012-01-01"))
    assert etf_paper.summary() == {"started": False, "books": {}}
    frames = etf_sim.load_etf_frames()
    assert run_etf_paper.decide(frames, at("2020-06-02", 18)) == "2020-05-29"
    assert run_etf_paper.decide(frames, at("2020-06-03", 18)) is None

    books = etf_paper.summary()["books"]
    model, control = books["model"], books["control"]
    assert model["rebalances"][0]["date"] == control["rebalances"][0]["date"] == "2020-06-03"
    meta = model["last_decision"]["meta"]
    invested = sum(model["last_decision"]["weights"].values())
    assert meta["portfolio_vol"] * min(1.0, meta["exposure"]) <= 0.10 + 1e-9
    assert invested == pytest.approx(sum(control["last_decision"]["weights"].values()) * meta["exposure"], abs=0.05)
    run_etf_paper.report(etf_paper.summary())


def test_stale_macro_blocks_the_decision(monkeypatch):
    from research.data import store
    from research.data.catalog import CATALOG
    from tools import run_etf_paper
    days = pd.bdate_range("2010-01-01", "2020-04-01")
    monkeypatch.setattr(run_etf_paper, "refresh_macro", lambda: [
        store.save_macro(CATALOG[s], pd.Series(2.0, index=days)) for s in ("VIXCLS", "BAA10Y")])
    with pytest.raises(ValueError, match="days old"):
        run_etf_paper.decide(make_frames(start="2012-01-01"), at("2020-06-02", 18))
    assert not etf_paper.load("model")
