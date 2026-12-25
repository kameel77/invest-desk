"""GPW archive: total returns, ISIN changes, resuming, and use by the ranking loader."""
from __future__ import annotations

import httpx
import numpy as np
import pandas as pd
import pytest

from research.data import gpw_archive as ga
from research.data import monthly, stooq

DAYS = pd.bdate_range("2019-01-01", periods=700)


def quotes(isin, name, close, change=None, days=DAYS):
    close = pd.Series(close, dtype=float)
    change = (close.pct_change() * 100).fillna(0).round(2) if change is None else change
    return pd.DataFrame({"date": days[:len(close)], "name": name, "isin": isin, "close": close, "change": change, "volume": 1000})


def store(folder, *frames, skip=()):
    rows = pd.concat(frames)
    for day, part in rows.groupby("date"):
        if day not in skip:
            ga._save(part, ga.day_path(folder, day))
    ga._save(quotes("PLWIG", "WIG", np.linspace(1000, 1500, len(DAYS))), folder / "wig.csv.gz")


def closes(path):
    return {t: f.set_index("date")["close"] for t, (_, f) in stooq.read_tickers(path, lambda c, t: True).items()}


def test_dividends_splits_and_placeholders():
    dividend = quotes("PLDIV", "DIV", [100, 100, 80, 80], [0, 0, 0.0, 0])      # 20 zł paid out
    split = quotes("PLSPL", "SPL", [100, 100, 10, 11], [0, 0, 0, 10.0])
    broken = quotes("PLBRK", "BRK", [10, 10, 9, 9], [0, 0, 100.0, 0])
    total = lambda f: float((1 + ga.daily_returns(f, set())).prod() - 1)  # noqa: E731
    assert total(dividend) == pytest.approx(0) and total(split) == pytest.approx(0.10) and total(broken) == pytest.approx(-0.10)
    old = quotes("PLOLD", "OLD", [10, 11, 5.5], [0, 3.0, 0.0], pd.bdate_range("2000-03-01", periods=3))
    assert total(old) == pytest.approx(0.10)  # plain close, then a 1:2 split taken from the exchange


def test_archive_keeps_delisted_and_joins_changed_isin(tmp_path):
    rng = np.random.default_rng(0)
    walk = lambda n: np.round(50 * np.cumprod(1 + rng.normal(0, 0.01, n)), 2)  # noqa: E731
    dead = quotes("PLDEAD", "DEAD", walk(400))
    before = quotes("PLOLD1", "SAME", [1.0] * 300)
    after = quotes("PLNEW1", "SAME", [20.0] * 400, [0.0] * 400, DAYS[300:])   # 20:1 reverse split, new ISIN
    store(tmp_path, dead, before, after, skip={DAYS[50]})
    info = ga.build_zip(tmp_path, tmp_path / "all.zip", "2019-01-01")
    assert info == {"sessions": 699, "missing": 1, "companies": 2, "ended": 1}
    got = closes(tmp_path / "all.zip")
    assert got["PLOLD1"].to_numpy() == pytest.approx(100) and len(got["PLOLD1"]) == 699
    assert got["PLDEAD"].iloc[-1] / got["PLDEAD"].iloc[0] == pytest.approx(dead["close"].iloc[-1] / 50, rel=0.03)
    panel, _ = monthly.build(tmp_path / "all.zip", "WIG", lambda c: c.endswith("wse stocks"))
    assert panel[panel["symbol"] == "PLDEAD"]["ended"].any()
    assert panel["dollar_volume"][panel["symbol"] == "PLDEAD"].iloc[0] == pytest.approx(50_000, rel=0.4)


def test_refuses_a_partial_download(tmp_path):
    store(tmp_path, quotes("PLX", "X", [1.0] * 700), skip=set(DAYS[:20]))
    with pytest.raises(ValueError, match="20 of 700"):
        ga.build_zip(tmp_path, tmp_path / "all.zip", "2019-01-01")


def test_download_resumes_and_stops_on_refusal(tmp_path, monkeypatch):
    monkeypatch.setattr(ga.time, "sleep", lambda s: None)
    wig = quotes("PLWIG", "WIG", [1.0, 2, 3], days=DAYS)
    monkeypatch.setattr(ga, "parse", lambda b: wig if b.endswith(b"wig") else quotes("PLA", "A", [1.0], days=DAYS[[int(b[-1:])]]))
    asked, blocked = [], []

    def answer(request):
        q = request.url.params
        if q["type"] == ga.INDICES:
            return httpx.Response(200, content=ga.XLS_MAGIC + b"wig")
        asked.append(q["date"])
        i = [f"{d:%d-%m-%Y}" for d in DAYS[:3]].index(q["date"])
        if i == 1:
            return httpx.Response(403) if blocked else httpx.Response(200, text="<html>")
        return httpx.Response(200, content=ga.XLS_MAGIC + str(i).encode())

    with httpx.Client(transport=httpx.MockTransport(answer)) as client:
        assert ga.download(tmp_path, client, "2019-01-01") == [DAYS[1]] and len(asked) == 3
        blocked.append(True)
        with pytest.raises(httpx.HTTPStatusError):
            ga.download(tmp_path, client, "2019-01-01")
    assert len(asked) == 4  # only the missing day, asked once
