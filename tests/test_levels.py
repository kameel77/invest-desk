"""Chart overlays: averages match the analysis tab, zones are where the price really turned, own levels persist."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from starlette.testclient import TestClient

from app import db, levels, main, signals

DAY = 86_400
START = 1_700_000_000


def save(symbol: str, close, spread: float = 0.5) -> None:
    db.upsert_candles(symbol, [(START + i * DAY, c, c + spread, c - spread, c, 1000, c) for i, c in enumerate(close)])


def walk(n: int, seed: int = 1) -> np.ndarray:
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.02, n)))


@pytest.fixture
def client():
    # Without "with" the background jobs stay off.
    return TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def test_averages_cover_the_whole_view_and_match_the_analysis(client):
    save("AAA.WA", walk(600))
    got = client.get("/api/candles/AAA.WA?limit=250&ma=sma50,sma200,ema20").json()
    assert got["count"] == len(got["bars"]) == 250
    assert all(len(v) == 250 and None not in v for v in got["averages"].values())     # history before the view is used
    frame = signals.compute_indicators(signals.load_frame("AAA.WA"))
    assert got["averages"]["sma50"][-1] == pytest.approx(frame["sma_fast"].iloc[-1])
    assert got["averages"]["sma200"][-1] == pytest.approx(frame["sma_slow"].iloc[-1])
    # The range on screen does not change the value of the same day.
    short = client.get("/api/candles/AAA.WA?limit=60&ma=ema20").json()
    assert short["averages"]["ema20"] == pytest.approx(got["averages"]["ema20"][-60:])


def test_average_is_empty_until_there_is_enough_history(client):
    save("NEW.WA", walk(60))
    line = client.get("/api/candles/NEW.WA?ma=sma50,sma200").json()["averages"]
    assert line["sma50"][:49] == [None] * 49 and line["sma50"][49] is not None
    assert line["sma200"] == [None] * 60
    assert client.get("/api/candles/NEW.WA").json()["averages"] == {}


@pytest.mark.parametrize("text", ["wma20", "sma1", "sma401", "sma", "sma20,sma30,sma40,sma50,sma60"])
def test_unknown_averages_are_refused(client, text):
    save("AAA.WA", walk(60))
    assert client.get(f"/api/candles/AAA.WA?ma={text}").status_code == 422


def test_zones_lie_where_the_price_turned():
    # Swings between 100 and 120, ending in the middle.
    save("BOX.WA", 110 + 10 * np.sin(np.arange(246) * 2 * np.pi / 40))
    got = levels.report("BOX.WA")
    support, resistance = got["zones"]
    assert (support["kind"], resistance["kind"]) == ("support", "resistance")
    assert support["price"] == pytest.approx(99.5, abs=0.2) and resistance["price"] == pytest.approx(120.5, abs=0.2)
    assert support["touches"] == resistance["touches"] == 6
    assert got["year"] == {"high": pytest.approx(120.5), "low": pytest.approx(99.5)}


def test_a_turn_needs_later_bars_and_counts_once():
    high = np.array([1, 2, 3, 4, 5, 9, 9, 4, 3, 2, 1, 1, 8], dtype=float)
    assert levels.turning_points(high, np.zeros(13)) == [9.0]          # flat top once, the last bar not yet
    lonely = pd.DataFrame({"high": high, "low": 0.0})
    assert levels.zones(lonely, atr=1.0) == []                         # one turn is not a zone


def test_only_the_nearest_zones_are_shown():
    found = [{"price": float(p)} for p in range(10, 100, 10)]
    got = levels.nearest(found, 55.0)
    assert [z["price"] for z in got] == [30, 40, 50, 60, 70, 80]
    assert [z["kind"] for z in got] == ["support"] * 3 + ["resistance"] * 3


def test_own_levels_stay_with_their_company(client):
    save("AAA.WA", walk(300))
    client.post("/api/levels/aaa.wa", json={"price": 120.5})
    own = client.post("/api/levels/AAA.WA", json={"price": 120.5}).json()["own"]       # the same price twice is one level
    assert [o["price"] for o in own] == [120.5]
    assert client.get("/api/levels/BBB.WA").json() == {
        "symbol": "BBB.WA", "price": None, "atr": None, "year": None, "zones": [], "own": []}
    client.delete(f"/api/levels/BBB.WA/{own[0]['id']}")
    assert len(db.get_chart_levels("AAA.WA")) == 1
    assert client.delete(f"/api/levels/AAA.WA/{own[0]['id']}").json()["own"] == []
    assert client.post("/api/levels/AAA.WA", json={"price": 0}).status_code == 422


def test_flat_prices_give_no_zones_and_no_crash():
    save("FLAT.WA", [50.0] * 100, spread=0.0)
    got = levels.report("FLAT.WA")
    assert got["zones"] == [] and got["atr"] is None
