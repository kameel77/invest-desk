"""Research data: publication dates, downloads, store, Stooq archives."""
from __future__ import annotations

import datetime as dt
import zipfile

import httpx
import pandas as pd
import pytest

pytest.importorskip("pyarrow")

from research.data import sources, stooq, store
from research.data.catalog import CATALOG, available_from


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_value_is_never_available_before_its_period_ends():
    day = pd.DatetimeIndex(["2026-11-01"])
    for series in CATALOG.values():
        if series.frequency == "M":
            assert available_from(day, series)[0] > pd.Timestamp("2026-11-30"), series.id
        elif series.frequency in ("D", "W"):
            assert available_from(day, series)[0] > day[0], series.id


def test_publication_never_falls_on_a_weekend():
    days = pd.date_range("2026-01-01", periods=60)
    for series in CATALOG.values():
        assert (available_from(days, series).dayofweek < 5).all(), series.id


def test_real_publication_dates_are_not_beaten():
    # Observed on FRED: observation date -> day the value was posted.
    observed = {"SAHMREALTIME": ("2026-11-01", "2026-12-04"), "PCOPPUSDM": ("2026-11-01", "2026-12-17"),
                "DRTSCILM": ("2026-10-01", "2026-11-02"), "NFCI": ("2026-12-11", "2026-12-16"),
                "ICSA": ("2026-12-12", "2026-12-17"), "DTWEXBGS": ("2026-12-18", "2026-12-21"),
                "IRLTLT01PLM156N": ("2026-11-01", "2026-12-15")}
    for series_id, (obs, posted) in observed.items():
        got = available_from(pd.DatetimeIndex([obs]), CATALOG[series_id])[0]
        assert got >= pd.Timestamp(posted), series_id


def test_fred_csv_parsing_skips_missing_values():
    body = "observation_date,VIXCLS\n2026-12-21,15.5\n2026-12-22,\n2026-12-23,.\n"
    with _client(lambda r: httpx.Response(200, text=body)) as client:
        got = sources.fetch_fred("VIXCLS", client)
    assert got.to_dict() == {pd.Timestamp("2026-12-21"): 15.5}


def test_html_instead_of_csv_is_an_error():
    with _client(lambda r: httpx.Response(200, text="<!DOCTYPE html><p>moved</p>")) as client:
        with pytest.raises(ValueError, match="HTML"):
            sources.fetch_fred("VIXCLS", client)


def test_nbp_is_read_in_windows_without_gaps():
    windows = []

    def handler(request):
        start, end = request.url.path.strip("/").split("/")[-2:]
        windows.append((dt.date.fromisoformat(start), dt.date.fromisoformat(end)))
        if len(windows) == 2:
            return httpx.Response(404)
        return httpx.Response(200, json={"rates": [{"effectiveDate": start, "mid": 4.0}]})

    with _client(handler) as client:
        got = sources.fetch_nbp("USD", client, dt.date(2020, 1, 1), dt.date(2022, 12, 31))
    assert windows[0][0] == dt.date(2020, 1, 1) and windows[-1][1] == dt.date(2022, 12, 31)
    assert all(b[0] - a[1] == dt.timedelta(days=1) for a, b in zip(windows, windows[1:]))
    assert all((e - s).days <= 367 for s, e in windows)
    assert len(got) == len(windows) - 1


def test_as_of_uses_publication_date_not_observation_date():
    values = pd.Series([1.0, 2.0], index=pd.to_datetime(["2026-10-01", "2026-11-01"]))
    store.save_macro(CATALOG["PCOPPUSDM"], values)
    got = store.as_of(store.load_macro("PCOPPUSDM"), pd.to_datetime(["2026-11-20", "2026-12-01", "2026-12-28"]))
    assert pd.isna(got.iloc[0])
    assert got.iloc[1] == 1.0   # November copper is not public on 1 December
    assert got.iloc[2] == 2.0


def test_latest_download_wins_and_old_copy_is_kept():
    series = CATALOG["VIXCLS"]
    idx = pd.to_datetime(["2026-12-21"])
    first = store.save_macro(series, pd.Series([1.0], index=idx), dt.date(2026, 12, 22))
    store.save_macro(series, pd.Series([2.0], index=idx), dt.date(2026, 12, 23))
    assert store.load_macro("VIXCLS")["value"].tolist() == [2.0]
    assert first.exists()


def test_revised_series_are_blocked_from_backtests():
    store.save_macro(CATALOG["NFCI"], pd.Series([0.1], index=pd.to_datetime(["2026-12-11"])))
    with pytest.raises(ValueError, match="revised"):
        store.load_macro("NFCI")
    assert len(store.load_macro("NFCI", allow_revised=True)) == 1


HEAD = "<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>\r\n"


def _row(ticker, day, close=10.0):
    return f"{ticker},D,{day},000000,{close},{close},{close},{close},100,0\r\n"


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "d_pl_txt.zip"
    base = "data/daily/pl/wse stocks/"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(base + "cdr.txt", HEAD + _row("CDR", 20260101) + _row("CDR", 20261222))
        z.writestr(base + "pgn.txt", HEAD + _row("PGN", 20050923) + _row("PGN", 20221101))
        z.writestr(base + "2/new.txt", HEAD + _row("NEW", 20261201))
        z.writestr(base + "empty.txt", "")
        z.writestr(base + "junk.txt", "not,a,stooq,file\r\n1,2,3,4\r\n")
    return path


def test_stooq_check_finds_delisted_empty_and_damaged(archive):
    res = stooq.verify(archive)
    assert (res["tickers"], res["ended"], res["empty_files"], res["bad_count"]) == (3, 1, 1, 1)
    assert res["gpw_delisted_probes"] == {"PGN": True, "LTS": False}
    assert list(res["categories"]) == ["wse stocks"]
    assert res["newest_day"] == "2026-12-22"


def test_stooq_check_rejects_truncated_download(archive, tmp_path):
    broken = tmp_path / "broken.zip"
    broken.write_bytes(archive.read_bytes()[:-60])
    with pytest.raises(zipfile.BadZipFile):
        stooq.verify(broken)


def test_stooq_parse():
    frame = stooq.parse((HEAD + _row("CDR", 20261222, 201.5)).encode())
    assert frame.loc[0, "date"] == pd.Timestamp("2026-12-22") and frame.loc[0, "close"] == 201.5


def test_yahoo_history_round_trips_through_the_stooq_reader(tmp_path):
    import asyncio
    from research.data import yahoo

    def handler(request):
        if request.url.path.endswith("GONE"):
            return httpx.Response(404)
        return httpx.Response(200, json={"chart": {"result": [{
            "meta": {"gmtoffset": -18000}, "timestamp": [1766413800, 1766500200, 1766586600],
            "indicators": {"quote": [{"close": [100.0, 102.0, None], "volume": [1000, 2000, None]}],
                           "adjclose": [{"adjclose": [50.0, 51.0, None]}]}}]}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await yahoo.download(["AAA", "GONE"], tmp_path, client, 1766600000, pause=0)

    assert asyncio.run(run()) == {"GONE": "HTTP 404"}
    files = dict(stooq.iter_files(tmp_path))
    assert sorted(files) == ["us etfs/spy.us.txt", "us stocks/aaa.us.txt"]
    frame = stooq.parse(files["us stocks/aaa.us.txt"])
    assert frame["close"].tolist() == [50.0, 51.0]
    assert (frame["close"] * frame["volume"]).tolist() == [100_000.0, 204_000.0]  # real turnover


def test_stalled_download_is_retried(monkeypatch):
    from research.data import sources
    monkeypatch.setattr(sources, "RETRY_PAUSE", 0)
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ReadTimeout("stalled", request=request)
        return httpx.Response(200, text="observation_date,VIXCLS\n2026-01-02,15.0\n")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert sources.fetch_fred("VIXCLS", client).tolist() == [15.0]
        calls.clear()
        monkeypatch.setattr(sources, "ATTEMPTS", 2)
        with pytest.raises(httpx.ReadTimeout):
            sources.fetch_fred("VIXCLS", client)
