"""Sprawdza klasyczny ranking na danych z upadłymi spółkami (Kenneth French, CRSP).

    python -m tools.run_factor_test

Darmowy test bez błędu przeżywalności. Zasady: research/factor_study.py.
"""
from __future__ import annotations

import httpx

from app import config
from research import factor_study
from research.validation import trials


def main() -> None:
    with httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": config.USER_AGENT}) as client:
        tables = {k: factor_study.fetch(v[0], client) for k, v in factor_study.SLEEVES.items()}
        factors = factor_study.fetch(factor_study.MARKET, client)
    params = {"source": "french", "last_month": str(factors.index[-1]), "n_variants": len(tables) + 1}
    res = factor_study.run(tables, factors, trials.count_variants("factor", params))
    trials.log_trial("factor", params, {k: res[k] for k in ("start", "end", "checks", "go")}
                     | {"excess": {n: p["vs_market"]["annual"] for n, p in res["portfolios"].items()}})

    print(f"\nKlasyczny ranking, duże spółki US · {res['start']} – {res['end']} · {res['months']} miesięcy")
    print(f"{'':<16}{'CAGR':>8}{'zmienność':>11}{'MDD':>8}{'nadwyżka':>10}{'90% CI':>18}{'IR':>7}{'DSR':>7}")
    for name, p in res["portfolios"].items():
        v = p["vs_market"]
        ci = f"[{v['ci90'][0]:+.1%},{v['ci90'][1]:+.1%}]"
        print(f"{name:<16}{p['cagr']:>8.1%}{p['vol']:>11.1%}{p['mdd']:>8.1%}{v['annual']:>+10.1%}{ci:>18}"
              f"{v['ir']:>7.2f}{p['deflated_sharpe']:>7.2f}")
    m = res["market"]
    print(f"{'rynek':<16}{m['cagr']:>8.1%}{m['vol']:>11.1%}{m['mdd']:>8.1%}\n")
    for name, ok in res["checks"].items():
        print(f"  [{'x' if ok else ' '}] {name}")
    print("\nWynik: " + ("PRZECHODZI" if res["go"] else "ODPADA"))


if __name__ == "__main__":
    main()
