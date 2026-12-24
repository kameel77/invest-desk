"""Tani test rankingu spółek na cenach ze Stooq (model B, faza 1).

    python -m tools.run_rank_test data/stooq/d_us_txt.zip
    python -m tools.run_rank_test data/stooq/d_us_txt.zip --drivers   # + ropa, dolar, stopa realna
    python -m tools.run_rank_test data/stooq/d_pl_txt.zip --market gpw  # małe i średnie spółki GPW

Wariant --drivers wymaga wcześniejszego: python -m tools.research_fetch
Ostatnie 3 lata nie są używane. Każde uruchomienie trafia do rejestru prób.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from app import config
from research import rank_study
from research.data import monthly, store
from research.validation import trials

MARKETS = {"us": rank_study.US, "gpw": rank_study.GPW}
# name -> (series, use log change)
DRIVERS = {"oil": ("DCOILBRENTEU", True), "usd": ("DTWEXBGS", True), "real_rate": ("DFII10", False)}


def load_drivers() -> dict[str, pd.DataFrame]:
    out = {}
    for name, (series_id, log) in DRIVERS.items():
        try:
            frame = store.load_macro(series_id).set_index("date").sort_index()
        except FileNotFoundError as exc:
            sys.exit(f"Brak danych {series_id}. Uruchom: python -m tools.research_fetch {series_id} ({exc})")
        value = frame["value"]
        if log:
            value = np.log(value.where(value > 0))
        out[name] = pd.DataFrame({"change": value.diff(), "available_from": frame["available_from"]}).dropna()
    return out


def load_panel(source: Path, use_drivers: bool, rebuild: bool,
               spec: rank_study.Market = rank_study.US) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Monthly panel, cached because reading the full archive takes minutes."""
    drivers = load_drivers() if use_drivers else {}
    stat = source.stat()
    code = Path(monthly.__file__).read_bytes()
    state = [source.name, stat.st_size, stat.st_mtime_ns, {k: len(v) for k, v in drivers.items()}]
    if spec != rank_study.US:
        state.append([spec.benchmark, spec.category])
    key = hashlib.sha256(code + json.dumps(state).encode()).hexdigest()[:16]
    folder = Path(config.DATA_DIR) / "research" / "rank"
    panel_path, market_path = folder / f"{key}_panel.parquet", folder / f"{key}_market.parquet"
    if rebuild or not (panel_path.exists() and market_path.exists()):
        print("Czytam archiwum, to potrwa kilka minut…", flush=True)
        panel, market = monthly.build(source, spec.benchmark, lambda c: c.lower().endswith(spec.category), drivers,
                                      progress=lambda i: print(f"  {i} plików", flush=True))
        folder.mkdir(parents=True, exist_ok=True)
        panel.to_parquet(panel_path, index=False)
        market.to_parquet(market_path, index=False)
    return pd.read_parquet(panel_path), pd.read_parquet(market_path), key


def report(res: dict, spec: rank_study.Market = rank_study.US) -> None:
    pct = lambda v: f"{v:+.1%}"  # noqa: E731
    print(f"\nRanking spółek · {res['oos_start']} – {res['oos_end']} · {res['months']} miesięcy · "
          f"śr. {res['stocks_per_month']:.0f} spółek")
    print(f"Skarbiec od {res['holdout_start']}: nieużywany · prób w rejestrze: {res['trials_total']}\n")
    print(f"{'':<20}{'CAGR':>8}{'MDD':>8}{'nadw. uniw.':>13}{'90% CI':>18}{'nadw. ETF':>11}{'IR':>7}{'DSR':>7}{'obrót/rok':>11}")
    for name, m in res["models"].items():
        u = m["vs_universe"]
        ci = f"[{u['ci90'][0]:+.1%},{u['ci90'][1]:+.1%}]"
        print(f"{name:<20}{m['cagr']:>8.1%}{m['mdd']:>8.1%}{pct(u['annual']):>13}{ci:>18}"
              f"{pct(m['vs_etf']['annual']):>11}{u['ir']:>7.2f}{m['deflated_sharpe']:>7.2f}{m['turnover_year']:>10.1f}x")
    for name, label in (("universe", "całe uniwersum"), ("etf", spec.benchmark)):
        b = res["benchmarks"][name]
        print(f"{label:<20}{b['cagr']:>8.1%}{b['mdd']:>8.1%}")
    best = res["models"][res["selected"]]
    print(f"\nWybrany model: {res['selected']}")
    print(f"  koszty ×2: {pct(best['vs_universe_cost2x'])} rocznie nad uniwersum")
    print(f"  dodatkowa strata 30% przy końcu notowań: {pct(best['vs_universe_delisting_stress'])}")
    print(f"  spółki znikające z notowań: {res['ended_per_year']:.1%} rocznie")
    print()
    for name, ok in res["checks"].items():
        print(f"  [{'x' if ok else ' '}] {name}")
    print(f"  [{'x' if res['data_ok'] else ' '}] dane zawierają spółki wycofane z giełdy")
    if not res["data_ok"]:
        print("\nWynik: NIEWAŻNY. W danych brakuje upadłych spółek, a wtedy nawet losowy rynek\n"
              "wygląda na przewidywalny. Tych liczb nie wolno używać do decyzji.")
    elif res["go"]:
        step = "zakup lepszych danych" if spec == rank_study.US else "kontrolę danych i paper trading"
        print(f"\nWynik: PRZECHODZI. To uzasadnia {step}, nie inwestowanie.")
    else:
        print("\nWynik: ODPADA. Zgodnie z planem zamykamy ranking bez wydatków.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test rankingu spółek")
    parser.add_argument("archive", type=Path, help="archiwum ze Stooq (zip lub rozpakowany katalog)")
    parser.add_argument("--market", choices=MARKETS, default="us", help="us albo gpw (małe i średnie spółki)")
    parser.add_argument("--drivers", action="store_true", help="dodaj wrażliwość na ropę, dolara i stopę realną")
    parser.add_argument("--rebuild", action="store_true", help="przelicz dane od nowa")
    parser.add_argument("--json", action="store_true", help="wypisz pełny wynik")
    args = parser.parse_args()
    if not args.archive.exists():
        sys.exit(f"Nie ma pliku: {args.archive}")
    if args.drivers and args.market != "us":
        parser.error("--drivers działa tylko z --market us")
    spec = MARKETS[args.market]
    panel, market, key = load_panel(args.archive, args.drivers, args.rebuild, spec)
    drivers = [c for c in panel.columns if c.startswith("drv_")]
    params = {"data": key, "drivers": drivers, "n_variants": len(rank_study.candidates(drivers))}
    if args.market != "us":
        params["market"] = args.market
    res = rank_study.run(panel, market, previous_trials=trials.count_variants("rank", params), spec=spec)
    trials.log_trial("rank", params,
                     {k: res[k] for k in ("oos_start", "oos_end", "selected", "checks", "data_ok", "go", "ended_per_year")}
                     | {"excess": {n: m["vs_universe"]["annual"] for n, m in res["models"].items()}})
    report(res, spec)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
