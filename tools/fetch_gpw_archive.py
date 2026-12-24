"""Pobiera archiwum notowań GPW razem ze spółkami wycofanymi z giełdy.

    python -m tools.fetch_gpw_archive
    python -m tools.run_rank_test data/gpw/gpw_all.zip --market gpw

Ok. 7000 sesji od 1999 roku, po jednej naraz, więc kilka godzin. Można przerwać
(Ctrl+C) i uruchomić ponownie: pobierze tylko brakujące. Dane na własny użytek.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

from app import config
from research.data import gpw_archive


def main() -> None:
    parser = argparse.ArgumentParser(description="Archiwum notowań GPW")
    parser.add_argument("--start", default=gpw_archive.START, help="pierwsza sesja, RRRR-MM-DD")
    parser.add_argument("--end", help="ostatnia sesja, RRRR-MM-DD (tylko do prób; bez budowania archiwum)")
    parser.add_argument("--folder", type=Path, default=Path(config.DATA_DIR) / "gpw")
    args = parser.parse_args()
    began = time.monotonic()

    def progress(i: int, total: int, day) -> None:
        if i % 25 == 0:
            left = (time.monotonic() - began) / i * (total - i) / 3600 if i else None
            print(f"  {i}/{total} · {day:%Y-%m-%d}" + (f" · zostało ok. {left:.1f} h" if left else ""), flush=True)

    try:
        with httpx.Client(timeout=120, follow_redirects=True, headers={"User-Agent": "invest-desk-research/1.0"}) as client:
            print("Pobieram listę sesji…", flush=True)
            failed = gpw_archive.download(args.folder, client, args.start, args.end, progress)
        if failed:
            print(f"Giełda nie podała {len(failed)} sesji: " + ", ".join(f"{d:%Y-%m-%d}" for d in failed[:10]))
        if args.end:
            return
        print("Składam archiwum…", flush=True)
        target = args.folder / "gpw_all.zip"
        info = gpw_archive.build_zip(args.folder, target, args.start)
    except KeyboardInterrupt:
        sys.exit("\nPrzerwane. Uruchom to samo polecenie, żeby dokończyć.")
    except (httpx.HTTPError, ValueError) as exc:
        sys.exit(f"\nNie udało się: {exc}\nPobrane sesje zostają. Uruchom to samo polecenie, żeby dokończyć.")
    print(f"Gotowe: {target} · sesji {info['sessions']} · spółek {info['companies']}, w tym wycofanych {info['ended']}")


if __name__ == "__main__":
    main()
