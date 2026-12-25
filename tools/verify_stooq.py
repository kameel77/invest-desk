"""Sprawdza pobrane archiwa Stooq, zanim serwis je wyłączy.

    python -m tools.verify_stooq data/stooq/*.zip

Pokazuje zakres dat, liczbę spółek i to, czy są w nich spółki wycofane z
giełdy. Bez nich test rankingu zawyża wynik.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

from research.data import stooq


def main() -> None:
    parser = argparse.ArgumentParser(description="Kontrola archiwów Stooq")
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    failed = 0
    for path in args.paths:
        print(f"\n=== {path}")
        try:
            res = stooq.verify(path)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            failed += 1
            print(f"BŁĄD: {exc}")
            continue
        print(f"Instrumenty: {res['tickers']} · ostatni dzień: {res['newest_day']} · "
              f"bez notowań od {stooq.STALE_DAYS}+ dni: {res['ended']}")
        print(f"Puste pliki: {res['empty_files']} · nieczytelne: {res['bad_count']}")
        for name, group in sorted(res["categories"].items()):
            print(f"  {name:<28}{group['tickers']:>6}  zakończone {group['ended']:>5}  "
                  f"od {group['earliest']}  mediana {group['median_years']} lat")
        if any("wse stocks" in name for name in res["categories"]):
            for ticker, present in res["gpw_delisted_probes"].items():
                print(f"  wycofana {ticker}: {'jest' if present else 'BRAK'}")
        if res["bad_count"]:
            failed += 1
            print(f"  przykłady nieczytelnych: {', '.join(res['bad_files'][:5])}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
