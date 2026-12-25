"""Real orders from the monthly decision: right amounts, no overdraft, honest warnings, same decision as on paper."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from app import gpw_paper, gpw_strategy as gs, main
from research import strategy_study
from tools import run_gpw_paper

from test_gpw_paper import DAYS, at, make_quotes, small_market  # noqa: F401

TODAY = dt.date(2020, 6, 3)


def quote(close, turnover=1e6, date="2020-06-02", name="X", actions=()):
    return {"name": name, "close": close, "date": date, "turnover": turnover, "actions": list(actions)}


def market(**companies) -> None:
    wig = {str(d.date()): 1000.0 if d < pd.Timestamp("2020-06-01") else 1100.0 for d in DAYS if d <= pd.Timestamp("2020-06-02")}
    gs.save_market({"last_session": "2020-06-02", "companies": companies, "wig": wig})


def decide(share=0.5, names=("A", "B")) -> None:
    gpw_paper.record(dt.date(2020, 5, 29), {b: {n: f"Firma {n}" for n in names} for b in gpw_paper.BOOKS}, at("2020-06-01", 10),
                     {"share": share, "vol": 0.3, "trend": share > 0})


def test_first_month_from_deposit_to_done():
    market(A=quote(10, name="Alfa"), B=quote(100, 20_000, name="Beta"))
    decide()
    assert gs.report(TODAY)["orders"] == []                          # no money, no orders
    gs.add_deposit(20_000, dt.date(2020, 5, 25))
    got = gs.report(TODAY)
    # Half of 19 800 in two companies, whole shares only; Beta trades 20 000 a day, so 2 000 at once.
    assert [(o["name"], o["side"], o["qty"], o["days"]) for o in got["orders"]] == [("Alfa", "kup", 495, 1), ("Beta", "kup", 49, 3)]
    gs.add_trade("A", 495, 10.1, 5, dt.date(2020, 6, 2))
    gs.add_trade("B", 49, 100, 5, dt.date(2020, 6, 2))
    got = gs.report(TODAY)
    assert got["orders"] == [] and got["account"]["gain"] == pytest.approx(-59.5)
    assert got["account"]["wig_gain"] == pytest.approx(2_000)
    # A price move inside the month is not an order.
    market(A=quote(14, name="Alfa"), B=quote(100, name="Beta"))
    assert gs.report(TODAY)["orders"] == []


def test_brake_and_dropped_companies_are_sold():
    market(A=quote(10), B=quote(100), C=quote(50, name="Gamma"))
    gs.add_deposit(10_000, dt.date(2020, 4, 1))
    gs.add_trade("C", 20, 40, 0, dt.date(2020, 4, 2))
    gs.add_trade("A", 260, 10, 0, dt.date(2020, 4, 2))
    decide()
    got = gs.report(TODAY)["orders"]
    assert [(o["side"], o["name"]) for o in got] == [("sprzedaj", "Gamma"), ("kup", "X")] and got[1]["company"] == "B"   # A is close enough
    decision = {"weights": {}}
    assert {(o["company"], o["side"], o["qty"]) for o in gs.orders(decision, {"A": 260, "C": 20}, 10_000, {"A": quote(10), "C": quote(50)})} \
        == {("A", "sprzedaj", 260), ("C", "sprzedaj", 20)}


def test_fully_invested_orders_fit_in_cash():
    market(A=quote(7.3), B=quote(11.9))
    decide(share=1.0)
    gs.add_deposit(5_000, dt.date(2020, 6, 1))
    assert sum(o["amount"] for o in gs.report(TODAY)["orders"]) * 1.005 <= 5_000


def test_ledger_refuses_impossible_entries():
    market(A=quote(10))
    with pytest.raises(ValueError, match="brakuje"):
        gs.add_trade("A", 1, 10)
    first = gs.add_deposit(1_000, dt.date(2020, 6, 1))
    trade = gs.add_trade("A", 50, 10, 1, dt.date(2020, 6, 1))        # same day as the deposit
    with pytest.raises(ValueError, match="większa"):
        gs.add_trade("A", -51, 10)
    with pytest.raises(ValueError, match="brakuje"):
        gs.remove(first)                                              # the purchase would be unpaid
    with pytest.raises(ValueError, match="nieznana"):
        gs.add_trade("ZZZ", 1, 1)
    with pytest.raises(ValueError, match="przyszłości"):
        gs.add_deposit(1, dt.date(2999, 1, 1))
    gs.remove(trade)
    gs.add_deposit(-1_000)
    assert gs.report(TODAY)["account"]["value"] == 0
    with pytest.raises(HTTPException):
        main.strategy_deposit(main.DepositIn(amount=-1))


def test_warnings():
    assert "Brak notowań" in gs.report(TODAY)["notes"][0]
    market(A=quote(10, turnover=100, name="Alfa"), B=quote(5, date="2020-05-01", name="Beta", actions=["2020-04-20"]))
    gs.add_deposit(50_000, dt.date(2020, 4, 1))
    gs.add_trade("B", 10, 5, 0, dt.date(2020, 4, 2))
    decide()
    text = " ".join(gs.report(TODAY)["notes"])
    assert "Beta: brak świeżych" in text and "Beta: możliwy podział" in text and "za duże" in text and "poczekać" not in text
    assert "poczekać" in " ".join(gs.report(dt.date(2020, 6, 20))["notes"])
    later = gs.report(dt.date(2020, 7, 3))
    assert later["orders"] == [] and "Nie ma decyzji" in " ".join(later["notes"]) and "Nie składaj" in " ".join(later["notes"])


def test_decision_and_paper_account_follow_the_study():
    quotes = make_quotes()
    assert run_gpw_paper.decide(quotes, at("2020-05-01", 1)) == "2020-04-30"
    assert run_gpw_paper.decide(quotes, at("2020-06-01", 1)) == "2020-05-29"
    for d in gpw_paper.load("strategy"):
        signal, names = pd.Timestamp(d["signal_date"]), list(d["names"])
        prices = run_gpw_paper.total_returns(quotes).loc[:signal]
        wig = quotes.wig.set_index("date")["close"].loc[:signal]
        ends = wig.groupby([wig.index.year, wig.index.month]).tail(1)
        want = strategy_study.exposure(ends, prices.pct_change(), names, 0.0)
        assert d["brake"]["vol"] == pytest.approx(want["vol"]) and d["brake"]["trend"]
        assert sum(d["weights"].values()) == pytest.approx(d["brake"]["share"])
    books = run_gpw_paper.state(quotes)["books"]
    assert books["strategy"]["invested"] == pytest.approx(gpw_paper.load("strategy")[-1]["brake"]["share"], abs=0.05)
    shot = run_gpw_paper.snapshot(quotes)
    assert shot["companies"]["PL001"]["close"] == pytest.approx(quotes.rows.query("company == 'PL001'")["close"].iloc[-1])
    assert run_gpw_paper.preview(quotes)["names"]


def test_paper_account_keeps_cash_out_of_the_market():
    prices = pd.DataFrame({"A": [10.0, 10, 20, 20]}, index=pd.bdate_range("2020-06-01", periods=4))
    half = {"signal_date": "2020-05-29", "decided_at": at("2020-06-01", 18), "weights": {"A": 0.5}, "names": {"A": "A"}}
    out = {"signal_date": "2020-06-02", "decided_at": at("2020-06-03", 10), "weights": {}, "names": {"A": "A"}}
    got = gpw_paper.replay([half], prices, prices["A"], 0.0)
    assert got["equity"] == 150_000 and got["invested"] == pytest.approx(2 / 3, abs=1e-4)
    got = gpw_paper.replay([half, out], prices, prices["A"], 0.0)
    assert got["equity"] == 150_000 and got["invested"] == 0 and got["positions"] == []
