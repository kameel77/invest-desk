/* Backtest view — walks the stored candles and renders the metrics.
   The runs are CPU-bound on the server, so the buttons disable while running. */

function renderBacktestPortfolio(p) {
  if (!p || p.error) {
    $("#btStats").innerHTML = `<p class="muted">${p && p.error ? p.error : "brak danych"}</p>`;
    return;
  }
  $("#btStats").innerHTML = [
    statBox("Transakcje", p.trades, `${p.wins} wygranych / ${p.losses} przegranych`),
    statBox("Zwrot", pct(p.total_return_pct), `kapitał ${fmt(p.final_equity)}`,
      p.total_return_pct > 0 ? "pos" : "neg"),
    statBox("Trafność", fmt(p.hit_rate_pct, 1) + "%", `wygrana ${fmt(p.avg_win_pct, 2)}% / strata ${fmt(p.avg_loss_pct, 2)}%`),
    statBox("Zysk do straty", p.profit_factor ?? "—", p.profit_factor >= 1 ? "zyskowny" : "stratny",
      (p.profit_factor ?? 0) >= 1 ? "pos" : "neg"),
    statBox("Największy spadek", fmt(p.max_drawdown_pct, 2) + "%", "od szczytu"),
    statBox("Sharpe", fmt(p.sharpe, 2), `średnio ${fmt(p.avg_bars_held, 1)} dni w pozycji`, p.sharpe > 0 ? "pos" : "neg"),
  ].join("");
}

function renderBacktestSymbols(bySymbol) {
  table($("#btSymbols"), [
    { label: "Symbol", render: (r) => `<b>${r.symbol}</b>` },
    { label: "Transakcje", num: true, render: (r) => r.trades },
    { label: "Zwrot", num: true, cls: (r) => sign(r.total_return_pct), render: (r) => pct(r.total_return_pct) },
    { label: "Trafność", num: true, render: (r) => fmt(r.hit_rate_pct, 1) + "%" },
    { label: "Zysk do straty", num: true, cls: (r) => sign((r.profit_factor ?? 1) - 1), render: (r) => r.profit_factor ?? "—" },
    { label: "Spadek", num: true, render: (r) => fmt(r.max_drawdown_pct, 2) + "%" },
    { label: "Sharpe", num: true, cls: (r) => sign(r.sharpe), render: (r) => fmt(r.sharpe, 2) },
    { label: "Wyjścia", render: (r) => `<span class="muted">${Object.entries(r.exit_reasons || {}).map(([k, v]) => `${k}:${v}`).join(" ")}</span>` },
  ], bySymbol, { onRow: showChart });
}

function renderSweep(s) {
  $("#sweepMeta").textContent = `${s.variants.length} wariantów · ${s.symbols} instrumentów`;
  table($("#btSweep"), [
    { label: "#", num: true, render: (r, i) => (r._i ?? "") },
    { label: "Konfiguracja", render: (r) => `<b>${r.label}</b>` },
    { label: "Transakcje", num: true, render: (r) => r.trades },
    { label: "Zwrot", num: true, cls: (r) => sign(r.total_return_pct), render: (r) => pct(r.total_return_pct) },
    { label: "Trafność", num: true, render: (r) => fmt(r.hit_rate_pct, 1) + "%" },
    { label: "Zysk do straty", num: true, cls: (r) => sign((r.profit_factor ?? 1) - 1), render: (r) => r.profit_factor ?? "—" },
    { label: "Spadek", num: true, render: (r) => fmt(r.max_drawdown_pct, 2) + "%" },
    { label: "Sharpe", num: true, cls: (r) => sign(r.sharpe), render: (r) => fmt(r.sharpe, 2) },
  ], s.variants);
}

async function runBacktest() {
  const b = $("#btnBacktest");
  b.disabled = true; b.textContent = "Liczę…";
  toast("Symulacja ruszyła, to chwilę potrwa");
  try {
    const r = await api("/api/backtest");
    renderBacktestPortfolio(r.portfolio);
    renderBacktestSymbols(r.by_symbol);
    toast(`Symulacja: ${r.symbols_with_trades} instrumentów, `
      + `${(r.portfolio && r.portfolio.trades) || 0} transakcji, `
      + `zwrot ${(r.portfolio && r.portfolio.total_return_pct) ?? "—"}%`);
  } catch (e) {
    toast("Symulacja: " + e.message, true);
  } finally {
    b.disabled = false; b.textContent = "Uruchom symulację";
  }
}

async function runSweep() {
  const b = $("#btnSweep");
  b.disabled = true; b.textContent = "Liczę…";
  toast("Liczę 19 ustawień, to może potrwać kilka minut");
  try {
    const s = await api("/api/backtest/sweep");
    s.variants.forEach((v, i) => (v._i = i + 1));
    renderSweep(s);
    const best = s.variants[0];
    toast(`Najlepsza: ${best.label} → ${best.total_return_pct}% (Sharpe ${best.sharpe})`);
  } catch (e) {
    toast("Porównanie: " + e.message, true);
  } finally {
    b.disabled = false; b.textContent = "Porównaj ustawienia";
  }
}

async function runWalkforward() {
  const b = $("#btnWalkforward");
  b.disabled = true; b.textContent = "Liczę…";
  toast("Test liczy 5 okien po 9 ustawień, to potrwa kilka minut");
  try {
    const r = await api("/api/walkforward?folds=5");
    if (r.error) { toast("Test: " + r.error, true); return; }
    renderWalkforward(r);
  } catch (e) {
    toast("Test: " + e.message, true);
  } finally {
    b.disabled = false; b.textContent = "Uruchom test";
  }
}

function renderWalkforward(r) {
  const oos = r.oos || {};
  const base = r.baseline_oos || {};
  $("#wfMeta").textContent = `${r.folds} okien · ${r.candidates} konfiguracji · ${r.symbols} instrumentów`;
  $("#wfStats").innerHTML = [
    statBox("Zwrot", pct(oos.avg_return_pct), "średnia z okien testowych",
      (oos.avg_return_pct || 0) > 0 ? "pos" : "neg"),
    statBox("Zyskowne okna", `${oos.profitable_folds}/${oos.folds}`,
      "spośród okien testowych", (oos.profitable_folds || 0) > (oos.folds || 0) / 2 ? "pos" : "neg"),
    statBox("Sharpe", fmt(oos.avg_sharpe, 2), "poza próbką", (oos.avg_sharpe || 0) > 0 ? "pos" : "neg"),
    statBox("Transakcje", oos.trades, "łącznie"),
    statBox("Domyślne ustawienia", pct(base.avg_return_pct), "bez dostrajania",
      (base.avg_return_pct || 0) > 0 ? "pos" : "neg"),
    statBox("Domyślne zyskowne", `${base.profitable_folds}/${r.folds}`, "liczba okien"),
  ].join("");

  table($("#wfFolds"), [
    { label: "Okno", num: true, render: (f) => f.fold },
    { label: "Wybrana konfiguracja", render: (f) => `<b>${f.chosen}</b>` },
    { label: "Trening, transakcje", num: true, render: (f) => f.train.trades },
    { label: "Trening, zwrot", num: true, cls: (f) => sign(f.train.total_return_pct), render: (f) => pct(f.train.total_return_pct) },
    { label: "Trening, Sharpe", num: true, cls: (f) => sign(f.train.sharpe), render: (f) => fmt(f.train.sharpe, 2) },
    { label: "Test, transakcje", num: true, render: (f) => f.test.trades },
    { label: "Test, zwrot", num: true, cls: (f) => sign(f.test.total_return_pct), render: (f) => pct(f.test.total_return_pct) },
    { label: "Test, Sharpe", num: true, cls: (f) => sign(f.test.sharpe), render: (f) => fmt(f.test.sharpe, 2) },
    { label: "Domyślne, zwrot", num: true, cls: (f) => sign(f.test_default.total_return_pct), render: (f) => pct(f.test_default.total_return_pct) },
  ], r.results);
}
