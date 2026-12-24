"""Downloaders for free macro data: FRED, the Fed's excess bond premium, NBP.

Each function returns a Series indexed by observation date. No API key needed.
"""
from __future__ import annotations

import datetime as dt
import io
import time

import httpx
import pandas as pd

from .catalog import Series

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
EBP_CSV = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"
NBP_RATES = "https://api.nbp.pl/api/exchangerates/rates/a/{code}/{start}/{end}/"
NBP_FIRST_DAY = dt.date(2002, 1, 2)
NBP_MAX_DAYS = 360  # the API rejects ranges longer than 367 days
ATTEMPTS = 3
RETRY_PAUSE = 2.0


def _get(client: httpx.Client, url: str, **kwargs) -> httpx.Response:
    """GET with retries for stalled connections. FRED sometimes hangs, then answers at once."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return client.get(url, **kwargs)
        except httpx.TransportError:
            if attempt == ATTEMPTS:
                raise
            time.sleep(RETRY_PAUSE)
    raise AssertionError("unreachable")


def _clean(dates, values, name: str) -> pd.Series:
    out = pd.Series(pd.to_numeric(pd.Series(list(values)), errors="coerce").to_numpy(),
                    index=pd.DatetimeIndex(pd.to_datetime(list(dates))), name=name).dropna()
    out = out[~out.index.duplicated(keep="last")].sort_index()
    if out.empty:
        raise ValueError(f"{name}: source returned no usable values")
    return out


def _csv(text: str, name: str) -> pd.DataFrame:
    # A blocked or moved page answers 200 with HTML. Fail instead of storing it.
    if text.lstrip()[:1] == "<":
        raise ValueError(f"{name}: expected CSV, got an HTML page")
    return pd.read_csv(io.StringIO(text))


def fetch_fred(series_id: str, client: httpx.Client) -> pd.Series:
    resp = _get(client, FRED_CSV, params={"id": series_id})
    resp.raise_for_status()
    frame = _csv(resp.text, series_id)
    if series_id not in frame.columns:
        raise ValueError(f"{series_id}: column missing in FRED response")
    return _clean(frame.iloc[:, 0], frame[series_id], series_id)


def fetch_ebp(client: httpx.Client) -> pd.Series:
    resp = _get(client, EBP_CSV)
    resp.raise_for_status()
    frame = _csv(resp.text, "EBP")
    return _clean(frame["date"], frame["ebp"], "EBP")


def fetch_nbp(code: str, client: httpx.Client, start: dt.date = NBP_FIRST_DAY,
              end: dt.date | None = None) -> pd.Series:
    end = end or dt.date.today()
    dates: list[str] = []
    values: list[float] = []
    cursor = start
    while cursor <= end:
        stop = min(cursor + dt.timedelta(days=NBP_MAX_DAYS), end)
        resp = _get(client, NBP_RATES.format(code=code.lower(), start=cursor, end=stop),
                          params={"format": "json"})
        if resp.status_code != 404:  # 404 means no fixing in this window
            resp.raise_for_status()
            for row in resp.json()["rates"]:
                dates.append(row["effectiveDate"])
                values.append(row["mid"])
        cursor = stop + dt.timedelta(days=1)
    return _clean(dates, values, code)


def fetch(series: Series, client: httpx.Client) -> pd.Series:
    if series.source == "fred":
        return fetch_fred(series.id, client)
    if series.source == "ebp":
        return fetch_ebp(client)
    if series.source == "nbp":
        return fetch_nbp(series.id, client)
    raise ValueError(f"unknown source: {series.source}")
