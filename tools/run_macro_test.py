"""Sprawdza, czy ropa, waluty, stopy i VIX wpływają na ceny akcji i czy je przewidują.

    python -m tools.research_fetch DCOILBRENTEU PCOPPUSDM DTWEXBGS DFII10 T10Y3M BAA10Y VIXCLS
    python -m tools.run_macro_test

49 branż US (z upadłymi spółkami) i dane FRED. Zasady: research/macro_study.py.
"""
from __future__ import annotations

import httpx

from app import config
from research import factor_study, macro_study
from research.validation import trials

NAMES = {"oil": "ropa", "copper": "miedź", "usd": "dolar", "real_rate": "stopa realna",
         "curve": "krzywa stóp", "credit": "spread kredytowy", "vix": "VIX"}


def main() -> None:
    with httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": config.USER_AGENT}) as client:
        industries = factor_study.fetch("49_Industry_Portfolios", client)
        factors = factor_study.fetch(factor_study.MARKET, client)
    res = macro_study.run(industries, factors, macro_study.monthly_drivers(False), macro_study.monthly_drivers(True))
    inf, rank, timing = res["influence"], res["ranking"], res["timing"]
    trials.log_trial("macro", {"last_month": str(industries.index[-1]), "n_variants": 2},
                     {"ranking_excess": rank["vs_industries"]["annual"], "ranking_go": rank["go"],
                      "timing_oos_r2": timing["oos_r2"], "timing_go": timing["go"]})

    print(f"\n1. Wpływ w tym samym miesiącu · {inf['start']} – {inf['end']}")
    print(f"   Wskaźniki wyjaśniają typowo {inf['median_r2']:.0%} ruchów branży względem rynku; najwięcej: "
          + ", ".join(f"{k} {v:.0%}" for k, v in inf["best_r2"].items()))
    line = lambda d: ", ".join(f"{k} {v:+.1%}" for k, v in d.items())  # noqa: E731
    for d, v in inf["drivers"].items():
        print(f"   {NAMES[d]:<17} istotny dla {v['share_significant']:>4.0%} branż · zyskują: {line(v['helped'])} "
              f"· tracą: {line(v['hurt'])}")

    x = rank["vs_industries"]
    print(f"\n2. Ranking branż na następny miesiąc · {rank['start']} – {rank['end']}")
    print(f"   strategia {rank['strategy']['cagr']:.1%} · wszystkie branże {rank['industries']['cagr']:.1%} · "
          f"rynek {rank['market']['cagr']:.1%} · obrót {rank['turnover_year']:.1f}x")
    print(f"   nadwyżka nad branżami {x['annual']:+.1%} rocznie, 90% CI [{x['ci90'][0]:+.1%}, {x['ci90'][1]:+.1%}], "
          f"połowy {x['halves'][0]:+.1%} / {x['halves'][1]:+.1%}")
    print(f"\n3. Prognoza całego rynku na następny miesiąc · {timing['start']} – {timing['end']}")
    print(f"   R² poza próbką {timing['oos_r2']:+.1%}, 90% CI [{timing['ci90'][0]:+.1%}, {timing['ci90'][1]:+.1%}], "
          f"połowy {timing['halves'][0]:+.1%} / {timing['halves'][1]:+.1%}")
    for title, part in (("ranking branż", rank), ("prognoza rynku", timing)):
        print(f"\n{title}: " + ("PRZECHODZI" if part["go"] else "ODPADA"))
        for name, ok in part["checks"].items():
            print(f"  [{'x' if ok else ' '}] {name}")


if __name__ == "__main__":
    main()
