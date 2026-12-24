"""GPW ranking paper account: no hindsight, immutable decisions, accounting equal to the backtest."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from app import db, gpw_paper
from research import rank_study
from research.data import gpw_archive
from tools import run_gpw_paper

DAYS = pd.bdate_range("2019-01-01", "2020-06-10")


def at(day: str, hour: int) -> float:
    return dt.datetime.fromisoformat(day).replace(hour=hour, tzinfo=gpw_paper.WARSAW).timestamp()


def make_quotes(companies=200, seed=0, missing=()) -> gpw_archive.Quotes:
    rng = np.random.default_rng(seed)
    parts = []
    for i in range(companies):
        change = np.round(rng.normal(0.05, 2, len(DAYS)), 2)
        parts.append(pd.DataFrame({"date": DAYS, "name": f"N{i}", "isin": f"PL{i:03d}", "company": f"PL{i:03d}",
                                   "close": 10 * np.cumprod(1 + change / 100), "change": change,
                                   "volume": 1000.0 * (i + 1)}))
    wig = pd.DataFrame({"date": DAYS, "close": np.linspace(1000, 1200, len(DAYS)), "volume": 1.0})
    rows = pd.concat(parts, ignore_index=True)
    return gpw_archive.Quotes(wig, list(missing), rows[~rows["date"].isin(missing)])


def frame(prices: dict[str, list]) -> pd.DataFrame:
    first = next(iter(prices.values()))
    return pd.DataFrame(prices, index=pd.bdate_range("2020-06-01", periods=len(first)), dtype=float)


def decision(signal: str, decided_at: float, *names: str) -> dict:
    return {"signal_date": signal, "decided_at": decided_at, "weights": dict.fromkeys(names, 1 / len(names)),
            "names": {n: n for n in names}}


@pytest.fixture(autouse=True)
def small_market(monkeypatch):
    spec = rank_study.Market(benchmark="WIG", category="wse stocks", size=100, holdings=10, cost_per_side=0.005, skip_top=20)
    monkeypatch.setattr(run_gpw_paper, "SPEC", spec)
    return spec


def test_monthly_decisions_match_the_backtest(small_market):
    """Same picks and the same return as rank_study.simulate, month after month."""
    quotes = make_quotes()
    signals = [d.date() for d in DAYS[:-1][DAYS[:-1].month != DAYS[1:].month] if str(d.date()) > "2020-01-15"]
    rows = []
    for signal in signals:
        first = (signal + dt.timedelta(days=5)).replace(day=1)
        assert run_gpw_paper.decide(quotes, at(str(first), 1)) == str(signal)
        scores, _ = run_gpw_paper.rank(quotes, pd.Timestamp(signal))
        rows.append(pd.DataFrame({"date": pd.Timestamp(signal), "symbol": scores.index, "score": scores.to_numpy()}))
    prices = pd.DataFrame({c: d.set_index("date")["close"] for c, d in quotes.companies()})
    entry = [DAYS[DAYS > pd.Timestamp(s)][0] for s in signals]
    leave = entry[1:] + [DAYS[-1]]
    for part, a, b in zip(rows, entry, leave):
        part["ret"] = (prices.loc[b] / prices.loc[a] - 1).reindex(part["symbol"]).to_numpy()
    sim = rank_study.simulate(pd.concat(rows), "score", holdings=10)

    books = run_gpw_paper.state(quotes)["books"]
    ranking = books["ranking"]
    assert [r["date"] for r in ranking["rebalances"]] == [str(e.date()) for e in entry]
    assert len(ranking["positions"]) == 10 and len(books["universe"]["positions"]) == 100
    net = (1 + sim["gross"] - sim["turnover"] * 0.005).prod() - 1
    assert ranking["return_pct"] / 100 == pytest.approx(net, abs=1e-3)
    ew = pd.concat(rows).groupby("date")["ret"].mean()
    assert books["universe"]["return_pct"] / 100 == pytest.approx((1 + ew).prod() - 1, abs=1e-4)


def test_ranking_ignores_later_quotes():
    quotes, signal = make_quotes(), pd.Timestamp("2020-04-30")
    cut = gpw_archive.Quotes(quotes.wig, [], quotes.rows[quotes.rows["date"] <= signal])
    pd.testing.assert_series_equal(run_gpw_paper.rank(quotes, signal)[0], run_gpw_paper.rank(cut, signal)[0])


@pytest.mark.parametrize("hour, filled", [(16, "2020-06-02"), (18, "2020-06-03")])
def test_fill_waits_for_the_next_close(hour, filled):
    prices = frame({"A": [10, 10, 20, 40]})
    got = gpw_paper.replay([decision("2020-05-29", at("2020-06-02", hour), "A")], prices, prices["A"], 0.0)
    assert got["rebalances"][0]["date"] == filled
    assert got["return_pct"] == {"2020-06-02": 300.0, "2020-06-03": 100.0}[filled] == got["wig_return_pct"]


def test_costs_pending_and_company_without_quotes():
    prices = frame({"A": [10] * 12, "B": [10, 5] + [np.nan] * 10})
    first = decision("2020-05-29", at("2020-05-31", 12), "A", "B")
    late = decision("2020-06-30", at("2020-07-01", 12), "A")
    got = gpw_paper.replay([first, late], prices, prices["A"], 0.005)
    assert got["rebalances"][0]["cost"] == 500 and got["pending"] == late
    assert got["equity"] == pytest.approx(99_500 * 0.75)     # B stays at its last price
    assert {p["name"]: p["stale"] for p in got["positions"]} == {"A": False, "B": True}


def test_decides_only_early_in_the_month_and_on_complete_data():
    quotes = make_quotes()
    assert run_gpw_paper.decide(quotes, at("2020-06-11", 18)) is None      # too late, that would be another strategy
    assert run_gpw_paper.state(quotes) == {"started": False, "books": {}}
    with pytest.raises(ValueError, match="1 sessions are missing"):
        run_gpw_paper.decide(make_quotes(missing=[DAYS[300]]), at("2020-06-02", 18))
    with pytest.raises(ValueError, match="incomplete"):
        gpw_paper.signal_date(DAYS[DAYS < "2020-05-20"], at("2020-06-02", 18))
    with pytest.raises(ValueError, match="enough history"):
        run_gpw_paper.decide(make_quotes(companies=90), at("2020-06-02", 18))
    assert not gpw_paper.load("ranking")


def test_recorded_decisions_are_never_overwritten():
    day = dt.date(2020, 5, 29)
    gpw_paper.record(day, {b: {"A": "Alfa", "B": "Beta"} for b in gpw_paper.BOOKS}, now=1.0)
    gpw_paper.record(day, {b: {"C": "Gamma"} for b in gpw_paper.BOOKS}, now=2.0)
    assert gpw_paper.decided(day)
    assert gpw_paper.load("ranking") == [{"signal_date": "2020-05-29", "decided_at": 1.0,
                                          "weights": {"A": 0.5, "B": 0.5}, "names": {"A": "Alfa", "B": "Beta"}}]


def test_saved_state_reaches_the_dashboard():
    from app.main import gpw_paper_state
    gpw_paper.state_path().unlink(missing_ok=True)
    assert gpw_paper_state() == {"started": False, "books": {}}
    quotes = make_quotes()
    run_gpw_paper.decide(quotes, at("2020-06-01", 1))
    gpw_paper.save_state(run_gpw_paper.state(quotes))
    got = gpw_paper_state()
    assert got["started"] and got["last_session"] == "2020-06-10" and len(got["books"]["ranking"]["positions"]) == 10
    run_gpw_paper.report(got)
