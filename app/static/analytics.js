/* Dashboard + signals analytics rendering. Uses app.js helpers. */

function statBox(lab, val, sub, cls) {
  return `<div class="stat"><div class="lab">${lab}</div>`
    + `<div class="val ${cls || ""}">${val}</div>`
    + `${sub ? `<div class="sub">${sub}</div>` : ""}</div>`;
}

function renderMarketStats(m) {
  $("#mktStats").innerHTML = [
    statBox("Instrumenty", m.analyzed, `z ${m.universe} na liście`),
    statBox("Średnia ocena", fmt(m.avg_score, 1), "od -100 do 100", sign(m.avg_score)),
    statBox("Do kupna", m.above_buy_threshold, "ocena od 35"),
    statBox("Do sprzedaży", m.below_sell_threshold, "ocena do -25"),
  ].join("");
}

function renderAccountStats(a) {
  $("#accountStats").innerHTML = [
    statBox("Gotówka", fmt(a.cash), `${fmt((a.cash / a.equity) * 100, 0)}% konta`),
    statBox("W pozycjach", fmt(a.market_value), `liczba pozycji: ${a.open_positions}`),
    statBox("Zamknięty wynik", fmt(a.realized_pnl), "ze sprzedanych", sign(a.realized_pnl)),
    statBox("Zwrot", pct(a.total_return_pct), "od startu konta", sign(a.total_return_pct)),
  ].join("");
}

const BUCKET_LABELS = { ">=50": "od 50", "35-50": "35 do 50", "20-35": "20 do 35", "0-20": "0 do 20", "<0": "poniżej 0" };

function renderBuckets(buckets) {
  const total = Object.values(buckets).reduce((x, y) => x + y, 0) || 1;
  $("#scoreBuckets").parentElement.querySelector(".mini-h").hidden = !Object.values(buckets).some(Boolean);
  if (!Object.values(buckets).some(Boolean)) { $("#scoreBuckets").innerHTML = ""; return; }
  $("#scoreBuckets").innerHTML = Object.entries(buckets).map(([k, v]) => {
    const w = (v / total) * 100;
    return `<div class="bucket"><span>${BUCKET_LABELS[k] || k}</span>`
      + `<span class="track"><i style="width:${w}%"></i></span>`
      + `<span class="n">${v}</span></div>`;
  }).join("");
}

function renderSignalStats(s, targetId) {
  const box = $(targetId || "#sigStats");
  if (!box) return;
  box.innerHTML = [
    statBox("Sygnały", s.total, `ostatnie ${s.window_days} dni`),
    statBox("Kupno", s.by_side.BUY || 0, `ocena od ${fmt(s.thresholds.buy, 0)}`),
    statBox("Sprzedaż", s.by_side.SELL || 0, `ocena do ${fmt(s.thresholds.sell, 0)}`),
    statBox("Wykonane", s.executed, `${fmt(s.execution_rate, 0)}% sygnałów`),
  ].join("");
  const meta = $("#sigWindowMeta");
  if (meta) meta.textContent = `${s.window_days} dni`;
}

function renderByDay(byDay) {
  const box = $("#sigByDay");
  if (!box) return;
  if (!byDay.length) { box.innerHTML = '<p class="empty">Brak sygnałów w tym okresie.</p>'; return; }
  const max = Math.max(...byDay.map((d) => d.count)) || 1;
  box.innerHTML = byDay.slice(-10).map((d) => {
    const h = Math.max(3, (d.count / max) * 100);
    const label = `${Number(d.date.slice(8))}.${d.date.slice(5, 7)}`;
    return `<div class="sb" title="${d.date}: ${d.count} sygnałów">`
      + `<b>${d.count}</b><i style="height:${h}px"></i><span>${label}</span></div>`;
  }).join("");
}

function renderTopBottom(m) {
  const cols = [
    { label: "Symbol", render: (r) => `<b>${r.symbol}</b>` },
    { label: "Rynek", render: (r) => `<span class="pill">${r.market}</span>` },
    { label: "Ocena", num: true, render: (r) => `<span class="scorenum ${sign(r.score)}">${fmt(r.score, 1)}</span>` },
    { label: "RSI", num: true, render: (r) => fmt(r.rsi, 0) },
    { label: "20 sesji", num: true, cls: (r) => sign(r.roc_fast), render: (r) => pct(r.roc_fast) },
  ];
  table($("#topTable"), cols, m.top.slice(0, 8), { onRow: showChart });
  table($("#bottomTable"), cols, m.bottom.slice().sort((x, y) => x.score - y.score).slice(0, 8), { onRow: showChart });

  const mover = [
    { label: "Symbol", render: (x) => `<b>${x.symbol}</b>` },
    { label: "Kurs", num: true, render: (x) => fmt(x.price) },
    { label: "Zmiana", num: true, render: (x) => `<span class="${sign(x.change_pct)}">${pct(x.change_pct)}</span>` },
  ];
  table($("#gainersTable"), mover, m.gainers.slice(0, 3), { onRow: showChart });
  table($("#losersTable"), mover, m.losers.slice(0, 3), { onRow: showChart });
}

function renderReasons(s) {
  table($("#reasonsTable"), [
    { label: "Powód", render: (r) => reasonPl(r.reason) },
    { label: "Ile razy", num: true, render: (r) => r.count },
  ], s.top_reasons);
}

async function loadAnalytics() {
  const [m, s] = await Promise.allSettled([
    api("/api/market/stats"),
    api("/api/signals/stats?days=30"),
  ]);
  if (m.status === "fulfilled") {
    renderMarketStats(m.value);
    renderTopBottom(m.value);
  }
  if (s.status === "fulfilled") {
    renderSignalStats(s.value, "#sigStats");
    renderSignalStats(s.value, "#sigStats2");
    renderBuckets(s.value.score_buckets);
    renderByDay(s.value.by_day);
    renderReasons(s.value);
    table($("#symSignalsTable"), [
      { label: "Symbol", render: (r) => `<b>${r.symbol}</b>` },
      { label: "Sygnały", num: true, render: (r) => r.count },
      { label: "Średnia ocena", num: true, cls: (r) => sign(r.avg_score), render: (r) => fmt(r.avg_score, 1) },
    ], s.value.top_symbols, { onRow: showChart });
  }
}

window.resetAccount = async () => {
  if (!confirm("Wyzerować konto symulacji? Usunie pozycje, zlecenia i sygnały.")) return;
  const a = await api("/api/account/reset", { method: "POST" });
  renderAccountStats(a);
  toast("Konto wyzerowane");
  refreshAll();
};
