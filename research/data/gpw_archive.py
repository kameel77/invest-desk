"""Daily history of every company ever quoted on the GPW main market, delisted ones included.

Source: the exchange's own archive (www.gpw.pl/archiwum-notowan), one XLS per
session. Personal use only; the files stay in ``data/``.

Returns come from the column "Zmiana" (percent change against the reference
price). The exchange adjusts the reference for dividends, splits and rights, so
chaining it gives total returns. Two exceptions use plain closes:

* before 2001 the column was measured against another reference and does not
  match the closes, except on days with a corporate action (a gap above 15 pp);
* the value 100.00 is a placeholder used when no reference exists, and a session
  that follows a missing one has an unknown reference.

``build_zip`` writes the Stooq layout, so the ranking test reads it unchanged.
"""
from __future__ import annotations

import io
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

import httpx
import numpy as np
import pandas as pd

URL = "https://www.gpw.pl/archiwum-notowan"
STOCKS, INDICES = "10", "1"
XLS_MAGIC = b"\xd0\xcf\x11\xe0"
START = "1999-01-01"
PAUSE = 1.0
ATTEMPTS = 4
RETRY_PAUSE = 20.0
CHANGE_RELIABLE_FROM = pd.Timestamp("2001-01-01")
CORPORATE_ACTION_PP = 15.0
PLACEHOLDER = 100.0
RELINK_DAYS = 45          # a new ISIN under the same name within this gap is the same company
MAX_MISSING = 0.005
COLUMNS = {"Data": "date", "Nazwa": "name", "ISIN": "isin", "Kurs zamknięcia": "close", "Zmiana": "change", "Wolumen": "volume"}


def fetch(client: httpx.Client, kind: str, instrument: str = "", date: str = "") -> pd.DataFrame | None:
    """One XLS as a frame. None when the exchange answers with a page instead (no session)."""
    params = {"fetch": "1", "type": kind, "instrument": instrument, "date": date}
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = client.get(URL, params=params)
            response.raise_for_status()
            break
        except httpx.HTTPStatusError as exc:
            # 4xx other than 429 is a refusal, so do not insist.
            if attempt == ATTEMPTS or (exc.response.status_code < 500 and exc.response.status_code != 429):
                raise
        except httpx.TransportError:
            if attempt == ATTEMPTS:
                raise
        time.sleep(RETRY_PAUSE * attempt)
    return parse(response.content) if response.content.startswith(XLS_MAGIC) else None


def parse(content: bytes) -> pd.DataFrame:
    frame = pd.read_excel(io.BytesIO(content), engine="calamine")
    missing = [c for c in COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"unexpected GPW file, missing {missing}")
    out = frame[list(COLUMNS)].rename(columns=COLUMNS)
    out["date"] = pd.to_datetime(out["date"])
    for col in ("close", "change", "volume"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def day_path(folder: Path, day: pd.Timestamp) -> Path:
    return folder / "days" / f"{day:%Y}" / f"{day:%Y-%m-%d}.csv.gz"


def _save(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("tmp_" + path.name)
    frame.to_csv(tmp, index=False)
    tmp.replace(path)


def download(folder: Path, client: httpx.Client, start: str = START, end: str | None = None,
             progress: Callable[[int, int, pd.Timestamp], None] | None = None) -> list[pd.Timestamp]:
    """Fetch sessions not on disk yet, one at a time. Returns sessions the exchange did not serve."""
    index = fetch(client, INDICES, "WIG")
    if index is None or index.empty:
        raise ValueError("the exchange did not return the WIG history")
    _save(index, folder / "wig.csv.gz")
    sessions = pd.DatetimeIndex(index["date"]).sort_values().unique()
    sessions = sessions[(sessions >= start) & (sessions <= (end or sessions.max()))]
    todo = [d for d in sessions if not day_path(folder, d).exists()]
    failed = []
    for i, day in enumerate(todo):
        if progress:
            progress(i, len(todo), day)
        time.sleep(PAUSE)
        frame = fetch(client, STOCKS, date=f"{day:%d-%m-%Y}")
        if frame is None or frame.empty or not (frame["date"] == day).all():
            failed.append(day)
        else:
            _save(frame, day_path(folder, day))
    return failed


def company_ids(frame: pd.DataFrame) -> pd.Series:
    """ISIN per row, following a company whose ISIN changed (reverse split) while its name stayed."""
    spans = frame.groupby("isin").agg(first=("date", "min"), last=("date", "max"), first_name=("name", "first"),
                                      last_name=("name", "last")).sort_values("first")
    parent = {}
    for isin, row in spans.iterrows():
        gap = (row["first"] - spans["last"]).dt.days
        match = spans[(spans["last_name"] == row["first_name"]) & (gap > 0) & (gap <= RELINK_DAYS)]
        parent[isin] = parent[match["last"].idxmax()] if len(match) else isin
    return frame["isin"].map(parent)


def daily_returns(rows: pd.DataFrame, after_gap: set[pd.Timestamp]) -> pd.Series:
    """Total return per session of one company; ``rows`` sorted by date."""
    raw = rows["close"].pct_change() * 100
    change = rows["change"]
    old = rows["date"] < CHANGE_RELIABLE_FROM
    use_raw = (old & ((change - raw).abs() <= CORPORATE_ACTION_PP)) | (change.abs() == PLACEHOLDER) | change.isna()
    use_raw |= rows["date"].isin(after_gap)
    return (change.where(~use_raw, raw) / 100).fillna(0.0)


def _text(ticker: str, dates: pd.Series, close: pd.Series, volume: pd.Series) -> str:
    c = close.map("{:.6g}".format)
    frame = pd.DataFrame({"<TICKER>": ticker, "<PER>": "D", "<DATE>": dates.dt.strftime("%Y%m%d"), "<TIME>": "000000",
                          "<OPEN>": c, "<HIGH>": c, "<LOW>": c, "<CLOSE>": c, "<VOL>": volume.map("{:.8g}".format), "<OPENINT>": 0})
    return frame.to_csv(index=False)


@dataclass(frozen=True)
class Quotes:
    wig: pd.DataFrame                  # every session: date, close, volume
    missing: list[pd.Timestamp]        # sessions not on disk
    rows: pd.DataFrame                 # one row per session and company; ``company`` is a stable id

    def companies(self) -> Iterator[tuple[str, pd.DataFrame]]:
        """(id, frame) with ``close`` as a total return index and ``close * volume`` as turnover in PLN."""
        gaps = set(self.missing)
        after_gap = set(self.wig["date"][self.wig["date"].isin(gaps).shift(1, fill_value=False).to_numpy()])
        for company, part in self.rows.groupby("company"):
            part = part.sort_values("date").reset_index(drop=True)
            index = (100 * (1 + daily_returns(part, after_gap)).cumprod()).clip(lower=1e-6)
            volume = part["close"] * part["volume"].fillna(0) / index
            yield company, pd.DataFrame({"date": part["date"], "name": part["name"], "close": index, "volume": volume})


def load(folder: Path, start: str = START) -> Quotes:
    """Downloaded sessions from ``start`` on."""
    wig = pd.read_csv(folder / "wig.csv.gz", parse_dates=["date"]).drop_duplicates("date").sort_values("date")
    wig = wig[(wig["date"] >= start) & (wig["close"] > 0)].reset_index(drop=True)
    have = wig["date"].map(lambda d: day_path(folder, d).exists()).astype(bool)
    if not have.any():
        raise ValueError(f"no sessions on disk in {folder}")
    rows = pd.concat([pd.read_csv(day_path(folder, d), parse_dates=["date"]) for d in wig["date"][have]], ignore_index=True)
    rows = rows[rows["close"] > 0].dropna(subset=["isin", "close"])
    rows = rows.sort_values(["date", "volume"]).drop_duplicates(["date", "isin"], keep="last")
    rows["company"] = company_ids(rows)
    return Quotes(wig, list(wig["date"][~have]), rows.drop_duplicates(["date", "company"], keep="last"))


def build_zip(folder: Path, target: Path, start: str = START) -> dict[str, int]:
    """Combine downloaded sessions into one archive in the Stooq layout."""
    quotes = load(folder, start)
    wig, missing = quotes.wig, len(quotes.missing)
    if missing / len(wig) > MAX_MISSING:
        raise ValueError(f"{missing} of {len(wig)} sessions are missing; run the download again to resume")
    newest, companies, ended = wig["date"].max(), 0, 0
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name("tmp_" + target.name)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("daily/pl/wse indices/wig.txt", _text("WIG", wig["date"], wig["close"], wig["volume"].fillna(0)))
        for company, part in quotes.companies():
            archive.writestr(f"daily/pl/wse stocks/{company}.txt", _text(company, part["date"], part["close"], part["volume"]))
            companies += 1
            ended += (newest - part["date"].iloc[-1]).days > 90
    tmp.replace(target)
    return {"sessions": len(wig) - missing, "missing": missing, "companies": companies, "ended": int(ended)}
