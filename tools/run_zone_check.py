"""Do support and resistance zones stop the price more often than random prices? (Result 2026-12-25: barely.)

Every 10th session take each zone 0.5 to 3 ATR away from the close, built only from bars
known that day. If the price reaches it within 10 sessions, the zone holds when a close
one ATR back comes before a close one ATR beyond, within 20 sessions. Control: the same
symbols and days with the distances shuffled between events, away from real zones.
The interval is a bootstrap over calendar quarters. Prices are not saved, the
result goes to ``reports/research_trials.jsonl`` like every experiment.

    .venv/bin/python -m tools.run_zone_check

The symbols are today's watchlist, so companies that failed are missing.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from app import config, levels, market
from research.validation.trials import log_trial

STEP, REACH, DECIDE = 10, 10, 20


async def download(symbols: list[str]) -> dict[str, pd.DataFrame]:
    sem, out = asyncio.Semaphore(4), {}

    async def one(symbol: str) -> None:
        async with sem:
            raw = await market._yahoo_chart(symbol, "20y", "1d")
        if raw:
            df = pd.DataFrame(market._parse_yahoo(raw)[0], columns=["ts", "open", "high", "low", "close", "volume", "adj"])
            if len(df) > 600:
                out[symbol] = df

    await asyncio.gather(*(one(s) for s in symbols))
    await market.close_client()
    return out


def holds(high, low, close, t: int, level: float, side: float, atr: float):
    """1 when the level stopped the price, 0 when it broke, None when neither happened."""
    for i in range(t + 1, t + 1 + REACH):
        if low[i] <= level if side < 0 else high[i] >= level:
            for c in close[i:i + DECIDE]:
                if abs(c - level) >= atr:
                    return int((c - level) * side < 0)
            return None
    return None


def study(item: tuple[str, pd.DataFrame]) -> list[tuple]:
    symbol, df = item
    high, low, close = (df[k].to_numpy(float) for k in ("high", "low", "close"))
    prev = np.r_[close[0], close[:-1]]
    tr = np.maximum(high - low, np.maximum(abs(high - prev), abs(low - prev)))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    events, known = [], {}
    for t in range(levels.LOOKBACK, len(close) - REACH - DECIDE - 1, STEP):
        if not atr[t] > 0:
            continue
        past = slice(t - levels.LOOKBACK + 1, t + 1)
        for z in levels.zones(pd.DataFrame({"high": high[past], "low": low[past]}), atr[t]):
            away = (z["price"] - close[t]) / atr[t]
            if 0.5 <= abs(away) <= 3:
                events.append((t, away))
                known.setdefault(t, []).append(z["price"])
    market_name, rows = "GPW" if market.is_gpw(symbol) else "US", []
    shuffled = np.random.default_rng(7).permutation([e[1] for e in events])
    for (t, away), other in zip(events, shuffled):
        quarter = str(pd.Timestamp(df["ts"].iloc[t], unit="s").to_period("Q"))
        for kind, d in (("zone", away), ("random", other)):
            level = close[t] + d * atr[t]
            if kind == "zone" or all(abs(level - z) > atr[t] for z in known[t]):
                rows.append((market_name, quarter, kind, holds(high, low, close, t, level, np.sign(d), atr[t])))
    return rows


def summary(name: str, rows: pd.DataFrame) -> dict:
    t = rows.groupby(["quarter", "kind"])["held"].agg(["sum", "count"]).unstack(fill_value=0)
    a = t[[("sum", "zone"), ("count", "zone"), ("sum", "random"), ("count", "random")]].to_numpy(float)
    rng = np.random.default_rng(1)
    draws = np.array([a[rng.integers(0, len(a), len(a))].sum(axis=0) for _ in range(2000)])
    lo, hi = np.quantile(draws[:, 0] / draws[:, 1] - draws[:, 2] / draws[:, 3], [0.05, 0.95]) * 100
    s = a.sum(axis=0)
    zone, other = s[0] / s[1], s[2] / s[3]
    print(f"{name:4} zones hold {zone:.1%} (n={s[1]:.0f}), random prices {other:.1%} (n={s[3]:.0f}), "
          f"difference {(zone - other) * 100:+.1f} pp, 90% CI [{lo:+.1f}; {hi:+.1f}]")
    return {"zones": round(zone, 4), "random": round(other, 4), "n_zones": int(s[1]), "n_random": int(s[3]),
            "ci90_pp": [round(lo, 2), round(hi, 2)]}


def main() -> int:
    data = asyncio.run(download(config.DEFAULT_WATCHLIST))
    if not data:
        print("no data downloaded")
        return 1
    with ProcessPoolExecutor(3) as pool:
        rows = pd.DataFrame([r for part in pool.map(study, data.items()) for r in part],
                            columns=["market", "quarter", "kind", "held"]).dropna()
    rows["held"] = rows["held"].astype(float)
    print(f"{len(data)} symbols, up to 20 years")
    result = {name: summary(name, part) for name, part in [("all", rows), *rows.groupby("market")]}
    log_trial("chart_zones", {"pivot": levels.PIVOT, "lookback": levels.LOOKBACK, "zone_atr": levels.ZONE_ATR,
                              "min_touches": levels.MIN_TOUCHES, "symbols": len(data)}, result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
