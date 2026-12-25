"""Pobiera dzienne notowania obecnych spółek S&P 500 i S&P 600 z Yahoo.

    python -m tools.fetch_us_stocks          # zapisuje do data/yahoo_us
    python -m tools.run_rank_test data/yahoo_us

Zastępstwo, gdy archiwum Stooq jest niedostępne. Zawiera tylko spółki, które
są w indeksie dziś, więc wynik względem ETF-u jest zawyżony.
"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

import httpx

from app import config
from research.data import yahoo


async def _run(target: Path) -> tuple[int, dict[str, str]]:
    symbols = yahoo.index_members()
    today = int(time.time()) // 86400 * 86400  # leave out the unfinished session
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": config.USER_AGENT}) as client:
        return len(symbols), await yahoo.download(symbols, target, client, today)


def main() -> None:
    target = Path(config.DATA_DIR) / "yahoo_us"
    total, failed = asyncio.run(_run(target))
    print(f"Pobrano {total + 1 - len(failed)} z {total + 1} instrumentów do {target}")
    for symbol, reason in sorted(failed.items()):
        print(f"  brak {symbol}: {reason}")
    if yahoo.BENCHMARK in failed or len(failed) > total * 0.05:
        sys.exit("Za dużo braków, żeby uruchamiać test.")


if __name__ == "__main__":
    main()
