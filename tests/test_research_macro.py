"""Macro study: finds planted links, tells influence from prediction, never opens the holdout."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research import macro_study as ms

MONTHS = pd.period_range("1995-01", periods=360, freq="M")


def world(same: float, later: float, seed: int = 0):
    """Industries react to drivers in the same month (``same``) and one month late (``later``)."""
    rng = np.random.default_rng(seed)
    n = len(MONTHS)
    changes = rng.normal(size=(n, len(ms.DRIVERS)))
    beta = rng.normal(size=(len(ms.DRIVERS), 49))
    market = rng.normal(0.008, 0.04, n)
    lagged = np.vstack([np.zeros(len(ms.DRIVERS)), changes[:-1]])
    industries = market[:, None] + same * changes @ beta + later * lagged @ beta + rng.normal(0, 0.03, (n, 49))
    levels = pd.DataFrame(changes.cumsum(axis=0), index=MONTHS, columns=list(ms.DRIVERS))
    factors = pd.DataFrame({"Mkt-RF": market - 0.002, "RF": 0.002}, index=MONTHS)
    return pd.DataFrame(industries, index=MONTHS, columns=[f"I{i}" for i in range(49)]), factors, levels, levels


def test_influence_without_prediction():
    """Drivers explain prices of the same month, yet the ranking earns nothing."""
    res = ms.run(*world(same=0.01, later=0.0))
    assert res["influence"]["median_r2"] > 0.2
    assert res["ranking"]["vs_industries"]["ci90"][0] < 0
    assert not res["timing"]["go"]


def test_late_reaction_is_found():
    res = ms.run(*world(same=0.01, later=0.005))
    assert res["ranking"]["go"] and res["ranking"]["vs_industries"]["ci90"][0] > 0


def test_holdout_stays_closed():
    industries, factors, observed, published = world(0.01, 0.0)
    base = str(ms.run(industries, factors, observed, published))
    for frame in (industries, factors, observed, published):
        frame.iloc[-36:] = 9.0
    assert str(ms.run(industries, factors, observed, published)) == base


def test_timing_finds_a_predictable_market():
    levels = pd.DataFrame(np.random.default_rng(1).normal(size=(360, 3)), index=MONTHS, columns=list(ms.LEVELS))
    noise = pd.Series(np.random.default_rng(2).normal(0, 0.04, 360), index=MONTHS)
    signal = 0.02 * levels["vix"].shift(1).fillna(0)
    assert ms.time_market(noise + signal, levels)["go"]
    assert not ms.time_market(noise, levels)["go"]


def test_polish_macro_run_from_archives(tmp_path, monkeypatch, capsys):
    """End to end from Stooq-shaped zips: planted copper link found, holdout and other files ignored."""
    import zipfile

    from research import gpw_macro_study as gpw
    from research.data import store
    from research.data.catalog import CATALOG
    from research.validation import trials
    from tools import run_gpw_macro

    rng = np.random.default_rng(3)
    months = pd.period_range("2004-01", "2026-12", freq="M")
    days = pd.DatetimeIndex([m.to_timestamp() + pd.Timedelta(days=d) for m in months for d in (3, 14, 24)])
    shocks = pd.DataFrame(rng.normal(size=(len(months), len(gpw.DRIVERS))), index=months, columns=list(gpw.DRIVERS))
    for name, (series, log) in gpw.DRIVERS.items():
        level = 5 + 0.05 * shocks[name].cumsum()
        values = np.exp(level) if log else level
        monthly = CATALOG[series].frequency == "M"
        idx = months.to_timestamp() if monthly else months.to_timestamp() + pd.Timedelta(days=20)
        store.save_macro(CATALOG[series], pd.Series(values.to_numpy(), index=idx))
    market = rng.normal(0.005, 0.04, len(months))

    def text(ticker, monthly_returns):
        close = 100 * np.cumprod(1 + np.asarray(monthly_returns))
        return "<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>\n" + "".join(
            f"{ticker},D,{d:%Y%m%d},000000,{c:.5f},{c:.5f},{c:.5f},{c:.5f},1000,0\n" for d, c in zip(days, np.repeat(close, 3)))

    noise = lambda: rng.normal(0, 0.03, len(months))  # noqa: E731
    poland, world_zip = tmp_path / "d_pl_txt.zip", tmp_path / "d_world_txt.zip"
    with zipfile.ZipFile(poland, "w") as z:
        z.writestr("data/daily/pl/wse indices/wig.txt", text("WIG", market))
        for s in gpw.SECTORS[:8]:
            z.writestr(f"data/daily/pl/wse indices/{s.lower()}.txt", text(s, market + noise()))
        z.writestr("data/daily/pl/wse stocks/kgh.txt", text("KGH", market + 0.04 * shocks["copper"].to_numpy() + noise()))
        z.writestr("data/daily/pl/wse stocks/pkn.txt", text("PKN", market + noise()))
        z.writestr("data/daily/pl/wse stocks indicators/kgh_pe.txt", text("KGH_PE", noise()))
    with zipfile.ZipFile(world_zip, "w") as z:
        z.writestr("data/daily/world/currencies/major/eurpln.txt", text("EURPLN", noise() / 3))
        z.writestr("data/daily/world/currencies/major/eurusd.txt", text("EURUSD", noise() / 3))
    log_trial, log = trials.log_trial, tmp_path / "t.jsonl"
    monkeypatch.setattr(trials, "log_trial", lambda f, p, r: log_trial(f, p, r, log))
    monkeypatch.setattr("sys.argv", ["run_gpw_macro", str(poland), str(world_zip)])
    run_gpw_macro.main()
    out = capsys.readouterr().out
    line = next(x for x in out.splitlines() if x.strip().startswith("KGH ") and "oczekiwany" in x)
    assert "potwierdzone" in line and "KGH_PE" not in out and "2023-11" in out
    assert "PRZEWIDYWANIE: 3 z 8" in out and log.exists()
