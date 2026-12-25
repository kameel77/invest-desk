"""Pobiera darmowe dane makro do data/research/macro (FRED, Fed, NBP).

    python -m tools.research_fetch              # wszystkie serie
    python -m tools.research_fetch VIXCLS USD   # wybrane

Każde pobranie zapisuje osobną kopię z datą. Warto uruchamiać co miesiąc, bo
część serii jest później korygowana i tylko własne kopie pokażą dawny stan.
"""
from __future__ import annotations

import argparse
import sys

import httpx

from app import config
from research.data import sources, store
from research.data.catalog import CATALOG


def main() -> None:
    parser = argparse.ArgumentParser(description="Pobieranie danych makro")
    parser.add_argument("ids", nargs="*", help="identyfikatory serii (domyślnie wszystkie)")
    args = parser.parse_args()
    unknown = [i for i in args.ids if i not in CATALOG]
    if unknown:
        sys.exit(f"Nieznane serie: {', '.join(unknown)}. Dostępne: {', '.join(CATALOG)}")

    failed = 0
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": config.USER_AGENT}) as client:
        for series_id in args.ids or CATALOG:
            series = CATALOG[series_id]
            try:
                values = sources.fetch(series, client)
                store.save_macro(series, values)
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                failed += 1
                print(f"BŁĄD  {series_id:<18}{exc}")
                continue
            note = " (korygowana wstecz, poza backtestem)" if series.revised else ""
            print(f"OK    {series_id:<18}{len(values):>6}  {values.index[0].date()} – {values.index[-1].date()}{note}")
    if failed:
        sys.exit(f"Nie pobrano {failed} serii.")


if __name__ == "__main__":
    main()
