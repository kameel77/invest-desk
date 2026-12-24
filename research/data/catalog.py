"""Catalogue of macro series and the rule for when each value became public.

Every observation needs two dates: the period it describes and the day it could
first be read. ``available_from`` is a deliberately late estimate based on each
publisher's normal schedule. Too late costs a little signal; too early leaks
the future into the backtest.

``revised=True`` marks series whose history is rewritten after publication. A
download made today contains knowledge from later years, so those series are
stored but must not enter a backtest until real vintages are available.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Series:
    id: str
    source: str           # "fred", "ebp" or "nbp"
    group: str
    frequency: str        # "D", "W", "M" or "Q"
    lag_days: int         # calendar days after the observation period ends
    revised: bool = False
    note: str = ""


_ALL = [
    # Rates and inflation
    Series("T10Y3M", "fred", "rates", "D", 1),
    Series("DFII10", "fred", "rates", "D", 1),
    Series("T10YIE", "fred", "rates", "D", 1),
    Series("IRLTLT01PLM156N", "fred", "rates", "M", 20, note="PL 10Y, monthly average"),
    # Credit and liquidity
    Series("BAA10Y", "fred", "credit", "D", 1),
    Series("EBP", "ebp", "credit", "M", 35, revised=True, note="excess bond premium"),
    Series("NFCI", "fred", "credit", "W", 6, revised=True),
    Series("WALCL", "fred", "credit", "W", 2, note="Fed balance sheet"),
    # Economy
    Series("ICSA", "fred", "economy", "W", 6, revised=True, note="jobless claims"),
    Series("SAHMREALTIME", "fred", "economy", "M", 12, note="real-time by construction"),
    Series("DRTSCILM", "fred", "economy", "Q", -40, note="dated at quarter start, out ~5 weeks later"),
    # Currencies
    Series("DTWEXBGS", "fred", "fx", "D", 8, note="H.10, published weekly"),
    Series("USD", "nbp", "fx", "D", 1, note="USD/PLN, table A"),
    Series("EUR", "nbp", "fx", "D", 1, note="EUR/PLN, table A"),
    # Commodities. Monthly IMF prices are period averages, not month-end quotes.
    Series("DCOILBRENTEU", "fred", "commodities", "D", 8),
    Series("DHHNGSP", "fred", "commodities", "D", 8),
    Series("PCOPPUSDM", "fred", "commodities", "M", 25, note="monthly average"),
    Series("PNGASEUUSDM", "fred", "commodities", "M", 25, note="monthly average"),
    Series("PCOALAUUSDM", "fred", "commodities", "M", 25, note="monthly average"),
    # Sentiment
    Series("VIXCLS", "fred", "sentiment", "D", 1),
    Series("USEPUINDXD", "fred", "sentiment", "D", 2, revised=True),
]
CATALOG: dict[str, Series] = {s.id: s for s in _ALL}


def available_from(dates: pd.DatetimeIndex, series: Series) -> pd.DatetimeIndex:
    """First day a value may be used, given its observation date.

    Monthly and quarterly sources stamp a value with the first day of the
    period, so the lag counts from the end of that period. A result that falls
    on a weekend moves to Monday.
    """
    idx = pd.DatetimeIndex(dates)
    if series.frequency == "M":
        idx = idx + pd.offsets.MonthEnd(0)
    elif series.frequency == "Q":
        idx = idx + pd.offsets.QuarterEnd(0)
    out = idx + pd.Timedelta(days=series.lag_days)
    weekend_shift = [{5: 2, 6: 1}.get(day, 0) for day in out.dayofweek]
    return out + pd.to_timedelta(weekend_shift, unit="D")
