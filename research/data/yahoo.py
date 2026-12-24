"""Daily history of current S&P 500 and S&P 600 members from Yahoo.

Fallback for the Stooq archive. **Only companies that are in the index today
are included**, so every one of them survived and most of them did well. The
effect on results is not one-sided:

* against an ETF the result is inflated, because the ETF held the losers too;
* against the equal-weight universe it can go either way. Beaten-down, volatile
  stocks look better than they were, since the ones that failed are missing.
  That works against momentum and low volatility.

Files use the Stooq text layout, so the same reader handles both sources.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pandas as pd

CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
START = 946684800  # 2000-01-01
BENCHMARK = "SPY"
INDICES = ("S&P 500", "S&P 600")


def index_members() -> list[str]:
    from pytickersymbols import PyTickerSymbols
    source = PyTickerSymbols()
    symbols = {row["symbol"] for name in INDICES for row in source.get_stocks_by_index(name) if row.get("symbol")}
    return sorted(s.replace(".", "-") for s in symbols)


def to_frame(payload: dict) -> pd.DataFrame:
    """Dividend-adjusted closes, with volume rescaled to keep true dollar turnover."""
    result = payload["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    frame = pd.DataFrame({
        "date": (pd.to_datetime(result["timestamp"], unit="s")
                 + pd.Timedelta(seconds=result["meta"]["gmtoffset"])).normalize(),
        "raw": quote["close"], "volume": quote["volume"],
        "close": result["indicators"]["adjclose"][0]["adjclose"],
    }).dropna()
    frame = frame[(frame["raw"] > 0) & (frame["close"] > 0)].drop_duplicates("date", keep="last")
    frame["volume"] = frame["volume"] * frame["raw"] / frame["close"]
    return frame[["date", "close", "volume"]]


def write(frame: pd.DataFrame, symbol: str, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    ticker = f"{symbol}.US"
    price = frame["close"].map("{:.6f}".format)
    out = pd.DataFrame({"<TICKER>": ticker, "<PER>": "D", "<DATE>": frame["date"].dt.strftime("%Y%m%d"),
                        "<TIME>": "000000", "<OPEN>": price, "<HIGH>": price, "<LOW>": price, "<CLOSE>": price,
                        "<VOL>": frame["volume"].round().astype("int64"), "<OPENINT>": 0})
    out.to_csv(folder / f"{ticker.lower()}.txt", index=False)


async def download(symbols: list[str], target: Path, client: httpx.AsyncClient, end: int,
                   workers: int = 4, pause: float = 0.1) -> dict[str, str]:
    """Fetch symbols into ``target``. Returns the failures with their reasons."""
    gate, failed = asyncio.Semaphore(workers), {}

    async def one(symbol: str) -> None:
        folder = target / ("us etfs" if symbol == BENCHMARK else "us stocks")
        async with gate:
            reason = ""
            for attempt in range(3):
                try:
                    resp = await client.get(CHART.format(symbol=symbol),
                                            params={"period1": START, "period2": end, "interval": "1d"})
                    if resp.status_code == 404:
                        reason = "HTTP 404"
                        break
                    resp.raise_for_status()
                    write(to_frame(resp.json()), symbol, folder)
                    await asyncio.sleep(pause)
                    return
                except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
                    reason = f"{type(exc).__name__}: {exc}"[:120]
                    await asyncio.sleep(2 * (attempt + 1))
            failed[symbol] = reason

    await asyncio.gather(*(one(s) for s in dict.fromkeys([BENCHMARK, *symbols])))
    return failed
