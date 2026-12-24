"""The owner's real portfolio: values in PLN, honest gaps, clear dependencies only, no effect on paper accounts."""
from __future__ import annotations

import asyncio

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from app import db, holdings, main, market

DAYS = pd.bdate_range(end="2026-12-23", periods=900)
TODAY = pd.Timestamp("2026-12-24")


def candles(symbol: str, close, days=DAYS) -> None:
    ts = [int(d.timestamp()) + 9 * 3600 for d in days]
    db.upsert_candles(symbol, [(t, c, c, c, c, 1e6, c) for t, c in zip(ts, close)])


def walk(vol: float, seed: int, n: int = len(DAYS)) -> np.ndarray:
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, vol / np.sqrt(252), n)))


def test_value_risk_and_way_back_to_the_profile():
    candles("AAA.WA", walk(0.20, 1))
    candles("BBB", walk(0.40, 2))
    candles("USDPLN=X", [4.0] * len(DAYS))
    a, b = walk(0.20, 1)[-1], walk(0.40, 2)[-1]
    holdings.save_position("AAA.WA", "Alfa", "PLN", 100)
    holdings.save_position("BBB", "Beta", "USD", 50)
    holdings.save_settings(cash=1000.0, profile="cautious")
    got = holdings.report(TODAY)
    assert got["total"] == pytest.approx(100 * a + 50 * b * 4 + 1000)
    risk, rows = got["risk"], {p["symbol"]: p for p in got["positions"]}
    assert sum(p["risk_share"] for p in rows.values()) == pytest.approx(1)
    assert rows["BBB"]["risk_share"] > rows["BBB"]["share"] and not risk["fits"]
    assert any("Beta to" in n for n in got["notes"]) and any("kilku rynków" in n for n in got["notes"])
    # Moving the suggested amount to cash, evenly, brings the forecast to the target.
    keep = 1 - risk["to_cash_pln"] / (got["total"] - 1000)
    for p in rows.values():
        holdings.save_position(p["symbol"], p["name"], p["currency"], p["qty"] * keep)
    holdings.save_settings(cash=1000 + risk["to_cash_pln"])
    after = holdings.report(TODAY)
    assert after["total"] == pytest.approx(got["total"]) and after["risk"]["vol"] == pytest.approx(0.06, rel=1e-6)


def test_pence_and_missing_currency():
    candles("ISF.L", [800.0] * len(DAYS))
    holdings.save_position("ISF.L", "FTSE", "GBp", 10)
    assert holdings.report(TODAY)["positions"][0]["value"] is None       # never guesses a rate
    candles("GBPPLN=X", [5.0] * len(DAYS))
    assert holdings.report(TODAY)["positions"][0]["value"] == pytest.approx(10 * 8 * 5)


def test_gaps_are_reported_not_hidden():
    candles("OLD.WA", walk(0.2, 3), DAYS - pd.Timedelta(days=30))
    candles("NEW.WA", walk(0.2, 4, 40), DAYS[-40:])
    for s in ("OLD.WA", "NEW.WA", "NONE.WA"):
        holdings.save_position(s, s, "PLN", 1)
    got = holdings.report(TODAY)
    text = " ".join(got["notes"])
    assert "Stare notowania" in text and "OLD.WA" in text
    assert "Za krótka historia, ryzyko policzone bez: NEW.WA" in text and "pominięte w wartości i ryzyku: NONE.WA" in text
    assert got["risk"] and [p.get("risk_share") for p in got["positions"]] == [None, None, pytest.approx(1)]


def test_only_clear_dependencies_are_shown():
    rng = np.random.default_rng(5)
    metal, noise = rng.normal(0, 0.015, len(DAYS)), rng.normal(0, 0.01, len(DAYS))
    candles("HG=F", 100 * np.cumprod(1 + metal))
    candles("BZ=F", walk(0.3, 6))
    for s, seed in zip(holdings.MARKETS, (7, 8)):
        candles(s, walk(0.2, seed))
    candles("MINE.WA", 100 * np.cumprod(1 + 0.8 * metal + noise))
    holdings.save_position("MINE.WA", "Kopalnia", "PLN", 10)
    drivers = holdings.report(TODAY)["risk"]["drivers"]
    assert [d["driver"] for d in drivers] == ["Miedź"] and drivers[0]["effect"] == pytest.approx(-0.08, abs=0.02)


def test_a_driver_that_stopped_trading_is_ignored():
    metal = np.random.default_rng(5).normal(0, 0.015, len(DAYS))
    candles("HG=F", 100 * np.cumprod(1 + metal[:-60]), DAYS[:-60])
    candles("MINE.WA", 100 * np.cumprod(1 + metal))
    holdings.save_position("MINE.WA", "Kopalnia", "PLN", 10)
    assert holdings.report(TODAY)["risk"]["drivers"] == []


def test_stress_finds_the_crash():
    r = pd.Series(0.0, index=DAYS)
    r.iloc[400:410] = -0.03
    got = holdings.stress(r)
    assert got["worst_month"] == pytest.approx(0.97 ** 10 - 1) == got["max_drawdown"]
    assert got["max_drawdown_day"] == str(DAYS[409].date())


def test_api_prefers_warsaw_and_stays_away_from_paper_accounts(monkeypatch):
    listed = {"KGH.WA": ("KGHM", "PLN"), "SPY": ("S&P 500", "USD")}
    asked = []

    async def chart(symbol, rng, interval):
        name = listed.get(symbol.upper())
        return {"meta": {"currency": name[1], "longName": name[0]}} if name else None

    async def fetch(symbol, rng="2y", interval="1d", force=False):
        asked.append(symbol)
        candles(symbol, walk(0.2, 9))
        return 1

    async def nothing(query):
        return None
    monkeypatch.setattr(market, "_yahoo_chart", chart)
    monkeypatch.setattr(market, "fetch_candles", fetch)
    monkeypatch.setattr(market, "resolve_symbol", nothing)
    watch = sorted(db.get_watchlist())
    candles("KGH.WA", walk(0.2, 9, 500), DAYS[-500:])      # two years, as left by the scanner
    add = lambda s, q: asyncio.run(main.holdings_save(main.HoldingIn(symbol=s, qty=q)))  # noqa: E731
    assert add("kgh", 10)["symbol"] == "KGH.WA" and add("SPY", 2)["currency"] == "USD"
    assert len(holdings._series("KGH.WA")) == len(DAYS)
    with pytest.raises(HTTPException, match="nie znaleziono"):
        add("nope nope", 1)
    main.holdings_settings(main.HoldingsSettingsIn(cash=500, profile="dynamic"))
    got = asyncio.run(main.holdings_report())
    assert {"KGH.WA", "SPY", "USDPLN=X", "HG=F"} <= set(asked) and got["risk"] and got["target_vol"] == 0.16
    asked.clear()
    asyncio.run(main.holdings_report())
    assert not asked                      # fresh quotes are not downloaded again
    main.holdings_remove("spy")
    assert [p["symbol"] for p in holdings.positions()] == ["KGH.WA"]
    assert sorted(db.get_watchlist()) == watch and not db.all_positions() and holdings.settings()["cash"] == 500


@pytest.mark.parametrize("qty", [0, -1, float("nan"), float("inf")])
def test_bad_quantity_is_refused(qty):
    with pytest.raises(ValueError):
        main.HoldingIn(symbol="KGH", qty=qty)
