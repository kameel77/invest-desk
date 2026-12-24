"""Wpływ surowców, walut, stóp i VIX na branże i spółki z GPW.

    python -m tools.research_fetch DCOILBRENTEU PCOPPUSDM PCOALAUUSDM DTWEXBGS IRLTLT01PLM156N BAA10Y VIXCLS
    python -m tools.run_gpw_macro data/stooq/d_pl_txt.zip data/stooq/d_world_txt.zip

Zasady: research/gpw_macro_study.py. Pełna tabela spółek trafia do data/research/gpw_macro.csv.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from app import config
from research import gpw_macro_study as study
from research import macro_study
from research.validation import trials

NAMES = {"oil": "ropa", "copper": "miedź", "coal": "węgiel", "usd": "dolar", "pl_yield": "stopy PL",
         "credit": "spread kred.", "vix": "VIX", "eurpln": "EUR/PLN"}
VERDICTS = {"confirmed": "potwierdzone", "opposite": "ODWROTNIE", "unclear": "bez rozstrzygnięcia"}


def table(part: dict, threshold: float) -> None:
    cols = list(part["effect"].columns)
    print(f"{'':<12}{'R²':>6}" + "".join(f"{NAMES[c]:>14}" for c in cols))
    for name in part["r2"].sort_values(ascending=False).index:
        cells = "".join(f"{part['effect'].at[name, c]:>+13.1%}{'*' if abs(part['tstat'].at[name, c]) > threshold else ' '}"
                        for c in cols)
        print(f"{name:<12}{part['r2'][name]:>6.0%}{cells}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Wpływ makro na GPW")
    parser.add_argument("poland", type=Path, help="d_pl_txt.zip")
    parser.add_argument("world", type=Path, help="d_world_txt.zip")
    args = parser.parse_args()
    try:
        data = study.load(args.poland, args.world)
        res = study.run(data, macro_study.monthly_drivers(False, study.DRIVERS), macro_study.monthly_drivers(True, study.DRIVERS))
    except (ValueError, FileNotFoundError) as exc:
        sys.exit(str(exc))
    rank = res["ranking"]
    trials.log_trial("gpw_macro", {"last_month": str(data["prices"].index[-1]), "n_variants": 1},
                     {"excess": rank["vs_industries"]["annual"], "go": rank["go"], "expected": res["expected"]})

    sectors, companies = res["sectors"], res["companies"]
    print(f"\nZmiana kursu względem WIG przy typowym miesięcznym wzroście wskaźnika · {sectors['start']} – {sectors['end']}")
    print("Gwiazdka: wynik istotny. To wpływ w tym samym miesiącu, a nie prognoza.\n\nBRANŻE")
    table(sectors, 1.96)
    print(f"\nSPÓŁKI (najbardziej płynne, tylko z co najmniej jednym silnym związkiem, |t| > {study.STRONG_T:.0f})")
    strong = (companies["tstat"].abs() > study.STRONG_T).any(axis=1)
    table({k: companies[k][strong] for k in ("effect", "tstat", "r2")}, study.STRONG_T)
    print("\nZałożenia zapisane przed testem")
    for r in res["expected"]:
        print(f"  {r['name']:<12}{NAMES[r['driver']]:<14}oczekiwany {'+' if r['expected'] > 0 else '-'} · "
              f"wynik {r['effect']:+.1%} (t = {r['t']:+.1f}) · {VERDICTS[r['verdict']]}")
    x = rank["vs_industries"]
    print(f"\nPRZEWIDYWANIE: 3 z {len(sectors['r2'])} branż na następny miesiąc · {rank['start']} – {rank['end']}")
    print(f"  strategia {rank['strategy']['cagr']:.1%} · wszystkie branże {rank['industries']['cagr']:.1%} · WIG {rank['market']['cagr']:.1%}")
    print(f"  nadwyżka nad branżami {x['annual']:+.1%} rocznie, 90% CI [{x['ci90'][0]:+.1%}, {x['ci90'][1]:+.1%}]")
    for name, ok in rank["checks"].items():
        print(f"  [{'x' if ok else ' '}] {name}")
    print("  Wynik: " + ("PRZECHODZI" if rank["go"] else "ODPADA"))

    out = Path(config.DATA_DIR) / "research" / "gpw_macro.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.concat({k: pd.concat([res[k]["effect"].add_suffix("_effect"), res[k]["tstat"].add_suffix("_t"),
                             res[k]["r2"].rename("r2")], axis=1) for k in ("sectors", "companies")}).to_csv(out)
    print(f"\nPełna tabela: {out}")


if __name__ == "__main__":
    main()
