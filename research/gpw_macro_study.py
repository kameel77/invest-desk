"""What moves Polish sectors and companies: commodities, currencies, rates, fear.

Rules fixed on 2026-12-24, before any Polish data was seen. All returns are
relative to the WIG index; the last three years stay unopened.

1. **Influence** (descriptive): same-month sensitivities of sector indices and
   of the most traded companies, plus a check of the signs expected in advance.
   Usable for risk, not for forecasts. With hundreds of coefficients some look
   significant by luck, so companies need |t| > 3.
2. **Prediction** on sector indices: sensitivities from 60 months times the
   latest published driver changes, hold the best 3 sectors, 0.50% cost per
   side. The verdict uses the same three criteria as ``macro_study``. Sector
   indices were computed live, so failed companies are in their history. One
   variant only; companies are not ranked, because the archive lacks the
   delisted ones.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import macro_study
from .data import stooq
from .factor_study import HOLDOUT_YEARS

BENCHMARK = "WIG"
SECTORS = ("WIG_BANKI", "WIG_BUDOW", "WIG_CHEMIA", "WIG_ENERG", "WIG_GORNIC", "WIG_INFO", "WIG_LEKI", "WIG_MEDIA",
           "WIG_MOTO", "WIG_NRCHOM", "WIG_ODZIEZ", "WIG_PALIWA", "WIG_SPOZYW", "WIG_TELKOM")
MIN_SECTORS = 6
ZLOTY = "EURPLN"
DRIVERS = {
    "oil": ("DCOILBRENTEU", True), "copper": ("PCOPPUSDM", True), "coal": ("PCOALAUUSDM", True),
    "usd": ("DTWEXBGS", True), "pl_yield": ("IRLTLT01PLM156N", False), "credit": ("BAA10Y", False),
    "vix": ("VIXCLS", True),
}
# Written down before the run: (company or sector, driver, expected sign).
EXPECTED = (
    ("KGH", "copper", 1), ("PKN", "oil", 1), ("JSW", "coal", 1), ("PGE", "coal", -1), ("TPE", "coal", -1),
    ("ENA", "coal", -1), ("PKO", "pl_yield", 1), ("PEO", "pl_yield", 1), ("LPP", "eurpln", -1),
    ("WIG_BANKI", "pl_yield", 1), ("WIG_GORNIC", "copper", 1), ("WIG_PALIWA", "oil", 1), ("WIG_NRCHOM", "pl_yield", -1),
)
COMPANIES = 60
MIN_MONTHS = 60
STRONG_T = 3.0
HOLDINGS = 3
COST_PER_SIDE = 0.0050


def month_end(frame: pd.DataFrame) -> pd.Series:
    """Month-end closes. A month without a quote stays empty instead of repeating the old price."""
    series = frame.drop_duplicates("date", keep="last").set_index("date")["close"].astype(float)
    series = series[series > 0]
    return series.groupby(series.index.to_period("M")).last().asfreq("M")


def load(poland: Path, world: Path) -> dict[str, Any]:
    files = stooq.read_tickers(poland, lambda c, t: c == "wse stocks" or (c == "wse indices" and t in (BENCHMARK, *SECTORS)))
    if BENCHMARK not in files:
        raise ValueError(f"{BENCHMARK} not found in {poland}")
    sectors = [s for s in SECTORS if s in files]
    if len(sectors) < MIN_SECTORS:
        known = stooq.read_tickers(poland, lambda c, t: c == "wse indices")
        raise ValueError(f"only {len(sectors)} sector indices found; available indices: {', '.join(sorted(known))}")
    fx = stooq.read_tickers(world, lambda c, t: t == ZLOTY)
    if ZLOTY not in fx:
        raise ValueError(f"{ZLOTY} not found in {world}")
    prices = pd.DataFrame({t: month_end(f) for t, (_, f) in files.items()})
    turnover = {t: float((f["close"] * f["volume"]).tail(252).median()) for t, (c, f) in files.items() if c == "wse stocks"}
    return {"prices": prices, "sectors": sectors, "turnover": pd.Series(turnover), "eurpln": np.log(month_end(fx[ZLOTY][1]))}


def expected_signs(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for name, driver, sign in EXPECTED:
        for table in tables:
            if name in table["tstat"].index:
                t = float(table["tstat"].at[name, driver])
                rows.append({"name": name, "driver": driver, "expected": sign, "t": t,
                             "effect": float(table["effect"].at[name, driver]),
                             "verdict": "confirmed" if t * sign > 1.96 else "opposite" if t * sign < -1.96 else "unclear"})
    return rows


def run(data: dict[str, Any], observed: pd.DataFrame, published: pd.DataFrame) -> dict[str, Any]:
    prices = data["prices"]
    last = prices.index.max() - 1  # the current month is unfinished
    cut = last - HOLDOUT_YEARS * 12
    returns = prices.pct_change(fill_method=None).loc[:cut]
    market = returns.pop(BENCHMARK)
    # Exchange quotes are public at once, so both versions share the zloty series.
    changes = {k: f.assign(eurpln=data["eurpln"].reindex(f.index)).diff().loc[:cut]
               for k, f in (("observed", observed), ("published", published))}
    relative = returns.sub(market, axis=0)
    valid = changes["observed"].dropna().index
    enough = relative.reindex(valid).count()
    stocks = data["turnover"][lambda s: enough.reindex(s.index) >= MIN_MONTHS].nlargest(COMPANIES).index
    sectors = [s for s in data["sectors"] if enough[s] >= MIN_MONTHS]
    by_sector = macro_study.influence(relative[sectors], changes["observed"])
    by_company = macro_study.influence(relative[list(stocks)], changes["observed"])
    return {"sectors": by_sector, "companies": by_company, "expected": expected_signs([by_sector, by_company]),
            "ranking": macro_study.rank_industries(returns[sectors], market.dropna(), changes["published"],
                                                   HOLDINGS, COST_PER_SIDE)}
