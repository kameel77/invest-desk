"""Kopia bazy z kontami papierowymi i zapisanymi decyzjami.

    python -m tools.backup                                   # zrób kopię teraz
    python -m tools.backup --list
    python -m tools.backup --restore trading-2026-12-24.db.gz   # najpierw zatrzymaj serwer

Kopie trafiają do data/backups albo do katalogu z TD_BACKUP_DIR (np. na innym
dysku). Zostaje 14 ostatnich i po jednej z każdego z 12 ostatnich miesięcy.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from app import backup, config


def main() -> None:
    parser = argparse.ArgumentParser(description="Kopia bazy kont papierowych")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--list", action="store_true", help="pokaż dostępne kopie")
    group.add_argument("--restore", type=Path, metavar="PLIK", help="przywróć kopię w miejsce obecnej bazy")
    args = parser.parse_args()
    if args.list:
        for path in backup.available():
            print(f"{path}  {path.stat().st_size / 1e6:.1f} MB")
        return
    try:
        if args.restore:
            source = args.restore if args.restore.exists() else config.BACKUP_DIR / args.restore
            before = backup.restore(source)
            print(f"Przywrócono {source}. Poprzednia baza: {before}. Uruchom serwer ponownie.")
        else:
            path = backup.create()
            print(f"Kopia bazy: {path} ({path.stat().st_size / 1e6:.1f} MB)")
    except (OSError, ValueError, EOFError, sqlite3.Error) as exc:
        sys.exit(f"Kopia nie powiodła się: {exc}")


if __name__ == "__main__":
    main()
