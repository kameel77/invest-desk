/* Trading Desk dashboard — vanilla JS, no build step. */
const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const fmt = (n, d = 2) => (n === null || n === undefined || Number.isNaN(n)) ? "—" : Number(n).toLocaleString("pl-PL", { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (n) => (n === null || n === undefined) ? "—" : `${n > 0 ? "+" : ""}${fmt(n)}%`;
const sign = (n) => (n > 0 ? "pos" : n < 0 ? "neg" : "");
const sideBadge = (s) => `<span class="badge ${s === "BUY" ? "buy" : "sell"}">${s === "BUY" ? "kupno" : "sprzedaż"}</span>`;
const hypothesis = (h) => `<span class="pill">${h === "reversion" ? "powrót do średniej" : "trend"}</span>`;
/* The signal engine writes its reasons in English; the journal keeps them as written. */
const REASONS_PL = [
  [/price above SMA50 \(long regime not yet confirmable\)/g, "kurs powyżej średniej z 50 sesji, za mało historii na pełną ocenę"],
  [/price below SMA50/g, "kurs poniżej średniej z 50 sesji"],
  [/price > SMA200 and SMA50 > SMA200 — confirmed uptrend/g, "potwierdzony trend wzrostowy"],
  [/price < SMA200 and SMA50 < SMA200 — confirmed downtrend/g, "potwierdzony trend spadkowy"],
  [/price above SMA200, MA stack not yet bullish/g, "kurs powyżej średniej z 200 sesji, trend jeszcze niepotwierdzony"],
  [/price below SMA200/g, "kurs poniżej średniej z 200 sesji"],
  [/(\d+)d ROC ([+-][\d.]+%)/g, "$2 w $1 sesji"],
  [/RSI (\d+) overbought/g, "RSI $1, wykupienie"], [/RSI (\d+) oversold/g, "RSI $1, wyprzedanie"],
  [/SMA50 slope rising/g, "średnia z 50 sesji rośnie"], [/SMA50 slope falling/g, "średnia z 50 sesji spada"],
  [/close above upper band \(.*?\) — stretched/g, "kurs nad górną wstęgą, mocno rozciągnięty"],
  [/close below lower band \(.*?\) — washed out/g, "kurs pod dolną wstęgą, mocno przeceniony"],
  [/volume ([\d.]+)x the 20d average/g, "obrót $1 raza średniej z 20 sesji"],
  [/ADV ([\d,]+) vs floor ([\d,]+)/g, (_, a, b) => `średni obrót dzienny ${a.replaceAll(",", "\u00a0")}, wymagane ${b.replaceAll(",", "\u00a0")}`],
];
const reasonPl = (t) => REASONS_PL.reduce((s, [en, pl]) => s.replace(en, pl), String(t ?? ""));
const cssColor = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const ts2date = (ts) => new Date(ts * 1000).toLocaleString("pl-PL", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

let chartSymbol = null;
let lastScan = null;
let chartBars = [];       // bars currently drawn
let chartGeom = null;     // {x(i), y(v), price(py), slot, n} — maps the mouse to a bar and a price
let hoverIndex = -1;
let chartRange = 250;
// "intl": a rise is green. "pl": a rise is red. The names are stored in the browser.
const PALETTES = { intl: ["--green", "--red"], pl: ["--red", "--green"] };
let paletteName = "intl", candlePalette = themedCandles();

/** The canvas needs plain colours, so read them again after every change of theme. */
function themedCandles() {
  const [up, down] = PALETTES[paletteName];
  return { up: cssColor(up), down: cssColor(down) };
}

function setPalette(name) {
  paletteName = PALETTES[name] ? name : "intl";
  candlePalette = themedCandles();
  try { localStorage.setItem("tdPalette", name); } catch (e) { /* private mode */ }
  drawPrice(chartBars);
}

/** "dark" or "light". The choice is kept in the browser and applied in <head> on the next visit. */
function setTheme(name) {
  const light = name === "light";
  if (light) document.documentElement.dataset.theme = "light"; else delete document.documentElement.dataset.theme;
  $("#themeToggle span").textContent = light ? "Ciemny widok" : "Jasny widok";
  candlePalette = themedCandles();
  if (!$("#chartModal").hidden) drawPrice(chartBars);
}

/** Open the fullscreen chart modal for `sym`. */
function showChart(sym) {
  chartSymbol = sym;
  hoverIndex = -1;
  chartBars = []; chartAverages = {}; chartLevels = null;     // never draw one company over another
  setPicking(false); renderAverages(); renderLevels();
  switchModalTab("price");
  $("#chartModal").hidden = false;
  document.body.style.overflow = "hidden";
  $("#modalTitle").textContent = sym;
  $("#modalSub").textContent = "wczytywanie…";
  loadChart();
}

function closeModal() {
  $("#chartModal").hidden = true;
  document.body.style.overflow = "";
}

function switchModalTab(name) {
  $$(".mtab").forEach((t) => t.classList.toggle("active", t.dataset.mtab === name));
  $$(".mtab-pane").forEach((p) => p.classList.toggle("active", p.id === `mpane-${name}`));
  if (name === "analysis") loadModalAnalysis();
  if (name === "fund" && typeof loadFundamentals === "function") loadFundamentals();
  // The canvas was hidden while another tab was active: clientWidth was 0,
  // so it must be redrawn once visible.
  if (name === "price") drawPrice(chartBars);
}

function compRow(name, value) {
  const v = Math.max(-1, Math.min(1, value || 0));
  const w = Math.abs(v) * 50;
  const left = v >= 0 ? 50 : 50 - w;
  return `<div class="comp">
    <span class="name">${name}</span>
    <div class="bar"><i class="${v >= 0 ? "p" : "n"}" style="left:${left}%;width:${w}%"></i><span class="mid"></span></div>
    <span class="num ${v >= 0 ? "pos" : "neg"}">${fmt(v, 2)}</span>
  </div>`;
}

async function loadModalAnalysis() {
  const box = $("#analysisBody");
  if (!chartSymbol) return;
  box.innerHTML = '<p class="muted">Ładowanie…</p>';
  try {
    const a = await api(`/api/analysis/${encodeURIComponent(chartSymbol)}`);
    const ev = await api("/api/fundamentals/" + encodeURIComponent(chartSymbol)).catch(() => ({}));
    const stat = (lab, val, sub) => `<div class="stat"><div class="lab">${lab}</div>`
      + `<div class="val">${val}</div>${sub ? `<div class="sub">${sub}</div>` : ""}</div>`;
    box.innerHTML = `
      <div class="stat-row">
        ${stat("Ocena", `<span class="${a.score >= 0 ? "pos" : "neg"}">${fmt(a.score, 1)}</span>`,
      "kupno od 35, wyjście od -25")}
        ${stat("RSI(14)", fmt(a.rsi, 1), a.rsi > 70 ? "wykupienie" : a.rsi < 30 ? "wyprzedanie" : "neutralnie")}
        ${stat("Zmiana, 20 sesji", `<span class="${a.roc_fast >= 0 ? "pos" : "neg"}">${pct(a.roc_fast)}</span>`, "momentum")}
        ${stat("Zmiana, 60 sesji", `<span class="${a.roc_slow >= 0 ? "pos" : "neg"}">${pct(a.roc_slow)}</span>`, "trend średni")}
        ${stat("Dzienne wahanie (ATR)", fmt(a.atr, 2), `${fmt((a.atr / a.price) * 100, 1)}% kursu`)}
        ${stat("Zmienność", fmt(a.vol_ann, 1) + "%", "w skali roku")}
      </div>
      <div class="split" style="margin-top:16px">
        <div class="fund-box">
          <h3>Z czego składa się ocena</h3>
          <div class="comps">
            ${compRow("Trend", a.components.trend)}
            ${compRow("Momentum", a.components.momentum)}
            ${compRow("Powrót", a.components.reversion)}
          </div>
        </div>
        <div class="fund-box">
          <h3>Średnie i poziomy</h3>
    <div class="row"><span>SMA20</span><b>${fmt(a.sma20)}</b></div>
          <div class="row"><span>SMA50</span><b>${fmt(a.sma50)}</b></div>
          <div class="row"><span>SMA200</span><b>${fmt(a.sma200)}</b></div>
          <div class="row"><span>Stop (2×ATR)</span><b>${fmt(a.suggested_stop)}</b></div>
          <div class="row"><span>Cel (3×ATR)</span><b>${fmt(a.suggested_target)}</b></div>
          <div class="row"><span>Płynność (ADV)</span><b class="${a.liquidity_ok ? "pos" : "neg"}">${a.liquidity_ok ? "OK" : "niska"}</b></div>
        </div>
      </div>
      <div class="fund-box" style="margin-top:16px">
        <h3>Uzasadnienie</h3>
        ${(a.reasons || []).map((r) => `<div class="row"><span>${reasonPl(r)}</span><b></b></div>`).join("")}
      </div>
      ${ev.available ? `<div class="fund-box" style="margin-top:16px">
        <h3>Kontekst fundamentalny</h3>
     <div class="row"><span>C/Z trailing</span><b>${fmt(ev.trailing_pe)}</b></div>
        <div class="row"><span>C/Z forward</span><b>${fmt(ev.forward_pe)}</b></div>
        <div class="row"><span>Marża netto</span><b>${ev.profit_margin != null ? fmt(ev.profit_margin * 100, 1) + "%" : "—"}</b></div>
        <div class="row"><span>Beta</span><b>${fmt(ev.beta, 2)}</b></div>
        <div class="row"><span>Rekomendacja</span><b>${ev.recommendation || "—"}</b></div>
        <div class="row"><span>Cel analityków</span><b>${fmt(ev.target_mean)}</b></div>
      </div>` : ""}`;
  } catch (e) {
    box.innerHTML = `<p class="muted">Brak analizy: ${e.message}</p>`;
  }
}

function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "show" + (isErr ? " err" : "");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.className = ""), 3800);
}

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (r.status === 401) { location.replace("/login"); return new Promise(() => {}); }   // session ended
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || data.message || `HTTP ${r.status}`);
  return data;
}

function table(el, cols, rows, opts = {}) {
  const head = cols.map((c) => `<th class="${c.num ? "num" : ""}">${c.label}</th>`).join("");
  const body = rows.map((r) => {
    const tds = cols.map((c) => {
      const v = c.render ? c.render(r) : (r[c.key] ?? "—");
      return `<td class="${c.num ? "num" : ""} ${c.cls ? c.cls(r) : ""}">${v}</td>`;
    }).join("");
    const attrs = opts.onRow && r.symbol ? ` class="clickable" data-sym="${r.symbol}"` : "";
    return `<tr${attrs}>${tds}</tr>`;
  }).join("");
  if (!el.parentElement.classList.contains("table-wrap")) {
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    el.replaceWith(wrap);
    wrap.append(el);
  }
  el.innerHTML = rows.length ? `<thead><tr>${head}</tr></thead><tbody>${body}</tbody>` : `<tbody><tr><td class="empty">${opts.empty || "Brak danych."}</td></tr></tbody>`;
  if (opts.onRow) el.querySelectorAll("tr[data-sym]").forEach((tr) => {
    tr.onclick = (e) => { if (!e.target.closest("button")) opts.onRow(tr.dataset.sym); };
  });
}

function scoreBar(score) {
  const pctv = Math.max(-100, Math.min(100, score || 0));
  const w = Math.abs(pctv) / 2;
  const left = pctv >= 0 ? 50 : 50 - w;
  return `<div class="bar"><i class="${pctv >= 0 ? "p" : "n"}" style="left:${left}%;width:${w}%"></i><span class="mid"></span></div>`;
}

/* --- rendering --------------------------------------------------------- */

async function loadAccount() {
  const a = await api("/api/account");
  renderAccountStats(a);
  return a;
}

/** Round axis steps: 1, 2 or 5 times a power of ten. */
function axisTicks(lo, hi, count = 4) {
  const raw = (hi - lo) / count, power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].find((m) => m * power >= raw) * power;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(v);
  return out;
}

let equityCurve = [];
function drawEquity(curve) {
  equityCurve = curve;
  const box = $("#equityChart"), W = box.clientWidth, H = box.clientHeight;
  const vals = curve.map((p) => p.equity), min = Math.min(...vals), max = Math.max(...vals);
  if (curve.length < 2 || min === max) {
    box.innerHTML = curve.length < 2
      ? '<div class="chart-empty"><b>Brak historii</b>Wykres pojawi się po pierwszym skanie.</div>'
      : `<div class="chart-empty"><b>Bez zmian od ${ts2date(curve[0].ts)}</b>Konto trzyma ${fmt(max, 0)} PLN. Wykres ruszy po pierwszej transakcji.</div>`;
    return;
  }
  if (!W) return;   // hidden tab, drawn again when it opens
  const pad = (max - min) * 0.12, lo = min - pad, hi = max + pad;
  const left = 58, right = W - 10, top = 8, bottom = H - 26;
  const t0 = curve[0].ts, t1 = curve[curve.length - 1].ts;
  const x = (i) => left + (t1 > t0 ? (curve[i].ts - t0) / (t1 - t0) : i / (curve.length - 1)) * (right - left);
  const y = (v) => bottom - ((v - lo) / (hi - lo)) * (bottom - top);
  const line = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
  const digits = hi - lo < 8 ? 2 : 0, day = (ts) => new Date(ts * 1000).toLocaleDateString("pl-PL", { day: "numeric", month: "short" });
  const last = curve.length - 1;
  box.innerHTML = `<svg role="img" aria-label="Wartość konta symulacji od ${ts2date(t0)} do ${ts2date(t1)}">
    ${axisTicks(lo, hi).map((v) => `<line class="grid-line" x1="${left}" x2="${right}" y1="${y(v)}" y2="${y(v)}"/><text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${fmt(v, digits)}</text>`).join("")}
    <path class="area" d="${line}L${right} ${bottom}L${left} ${bottom}Z"/><path class="line" d="${line}"/>
    <text x="${left}" y="${H - 6}">${day(t0)}</text><text x="${right}" y="${H - 6}" text-anchor="end">${day(t1)}</text>
    <line class="cross" y1="${top}" y2="${bottom}" visibility="hidden"/>
    <circle class="dot" r="5" cx="${x(last)}" cy="${y(vals[last])}"/>
  </svg><div class="tip" hidden></div>`;
  const cross = box.querySelector(".cross"), dot = box.querySelector(".dot"), tip = box.querySelector(".tip");
  const show = (i, hover) => {
    dot.setAttribute("cx", x(i)); dot.setAttribute("cy", y(vals[i]));
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i));
    cross.setAttribute("visibility", hover ? "visible" : "hidden");
    tip.hidden = !hover;
    if (!hover) return;
    tip.innerHTML = `<b>${fmt(vals[i])} PLN</b>${ts2date(curve[i].ts)}`;
    tip.style.left = `${Math.min(W - tip.offsetWidth, Math.max(0, x(i) + (x(i) > W / 2 ? -tip.offsetWidth - 12 : 12)))}px`;
  };
  box.onpointermove = (e) => {
    const at = e.clientX - box.getBoundingClientRect().left;
    let best = 0;
    for (let i = 1; i <= last; i++) if (Math.abs(x(i) - at) < Math.abs(x(best) - at)) best = i;
    show(best, true);
  };
  box.onpointerleave = () => show(last, false);
}

async function loadEquity() {
  const { curve } = await api("/api/equity?limit=500");
  drawEquity(curve);
}

/* --- what to do today ---------------------------------------------------- */

async function loadHome() {
  const [strategy, holdings, account] = await Promise.allSettled([api("/api/strategy"), api("/api/holdings"), api("/api/account")]);
  const tile = (view, what, main, more) => `<button data-go="${view}"><span class="what">${what}</span><span class="main">${main}</span><span class="more">${more}</span></button>`;
  const broken = (view, what) => tile(view, what, "Brak danych", "nie udało się wczytać");
  const out = [];
  if (strategy.status === "fulfilled") {
    const d = strategy.value, n = d.orders.length, ends = n === 1 ? "zlecenie" : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? "zlecenia" : "zleceń";
    const stop = d.guard.some((g) => g.state === "stop"), now = d.decision && d.decision.current, late = now && d.decision.late && n;
    out.push(tile("strategy", "Strategia GPW",
      stop ? '<span class="neg">Stop, nie kupuj</span>' : late ? "Poczekaj na decyzję" : n ? `${n} ${ends} do złożenia` : now ? "Nic do zrobienia" : d.ready ? "Czeka na decyzję" : "Nie uruchomiona",
      stop ? "przekroczony warunek przerwania" : late ? `minął termin zleceń z tego miesiąca (${n}), następna zapadnie na początku miesiąca` : now ? `w akcjach ${fmt(d.decision.brake.share * 100, 0)}%, trend WIG ${d.decision.brake.trend ? "w górę" : "w dół"}`
        : d.ready ? "zapadnie na początku miesiąca" : "brak notowań z zadania dziennego"));
  } else out.push(broken("strategy", "Strategia GPW"));
  if (holdings.status === "fulfilled") {
    const d = holdings.value, r = d.risk;
    out.push(tile("holdings", "Mój portfel", d.positions.length || d.cash ? `${fmt(d.total, 0)} PLN` : "Pusty",
      r ? (r.fits ? `ryzyko w normie, słaby miesiąc to -${fmt(r.bad_month_pln, 0)} PLN` : `<span class="neg">ryzyko ponad profil</span>, nadmiar ${fmt(r.to_cash_pln, 0)} PLN`)
        : "dodaj pozycje, żeby zobaczyć ryzyko"));
  } else out.push(broken("holdings", "Mój portfel"));
  if (account.status === "fulfilled") {
    const a = account.value;
    out.push(tile("positions", "Konto symulacji", `${fmt(a.equity, 0)} PLN`,
      `<span class="${sign(a.total_return_pct)}">${pct(a.total_return_pct)}</span> od startu, otwarte pozycje: ${a.open_positions}`));
  } else out.push(broken("positions", "Konto symulacji"));
  $("#homeSummary").innerHTML = out.join("");
  $$("#homeSummary [data-go]").forEach((b) => (b.onclick = () => switchView(b.dataset.go)));
}

async function loadSignals() {
  const side = $("#sigSideFilter") ? $("#sigSideFilter").value : "";
  const { signals: all } = await api("/api/signals?limit=200");
  const sigs = side ? all.filter((s) => s.side === side) : all;
  table($("#signalsTable"), [
    { label: "Czas", render: (s) => ts2date(s.ts) },
    { label: "Symbol", render: (s) => `<b>${s.symbol}</b>` },
    { label: "Pomysł", render: (s) => hypothesis((s.meta || {}).hypothesis) },
    { label: "Kierunek", render: (s) => sideBadge(s.side) },
    { label: "Ocena", num: true, render: (s) => `<span class="scorenum ${sign(s.score)}">${fmt(s.score, 1)}</span>` },
    { label: "Cena", num: true, render: (s) => fmt(s.price) },
    { label: "Powody", render: (s) => `<span class="muted">${(s.reasons || []).slice(0, 2).map(reasonPl).join("; ")}</span>`, cls: () => "long" },
    { label: "Wykonany", render: (s) => (s.acted ? "tak" : "nie") },
  ], sigs, { onRow: showChart, empty: "Brak sygnałów. Uruchom skan, żeby sprawdzić rynek." });

  const recent = sigs.slice(0, 8);
  $("#topSignalsMeta").textContent = recent.length ? `ostatnie ${recent.length}` : "";
  table($("#topSignals"), [
    { label: "Symbol", render: (s) => `<b>${s.symbol}</b>` },
    { label: "Kierunek", render: (s) => sideBadge(s.side) },
    { label: "Ocena", num: true, render: (s) => `<span class="scorenum ${sign(s.score)}">${fmt(s.score, 1)}</span>` },
    { label: "", render: (s) => scoreBar(s.score) },
    { label: "Czas", render: (s) => `<span class="muted">${ts2date(s.ts)}</span>` },
  ], recent, { onRow: showChart, empty: "Brak sygnałów z ostatnich skanów." });
}

async function loadPositions() {
  const a = await api("/api/account");
  renderAccountStats(a);
  // Lots are rendered first and separately: the aggregate position below is a
  // sum of these, so reading the position first hides which single call was
  // right — averaging a +11% tranche against two losers reads as "flat".
  const { lots, stats } = await api("/api/lots");
  const openLots = (a && a.lots) || [];
  const allLots = [...openLots, ...(lots || [])].sort((x, y) =>
    (y.opened_ts || 0) - (x.opened_ts || 0));
  table($("#lotsTable"), [
    { label: "#", render: (l) => `<span class="pill">${l.lot_id ?? "—"}</span>` },
    { label: "Symbol", render: (l) => `<b>${l.symbol}</b>` },
    { label: "Pomysł", render: (l) => hypothesis(l.hypothesis) },
    { label: "Wejście", num: true, render: (l) => fmt(l.entry_price) },
    { label: "Wyjście", num: true, render: (l) => l.exit_price ? fmt(l.exit_price) : "—" },
    { label: "Wynik", num: true, render: (l) => {
        const closed = l.closed_ts || l.exit_price;
        const v = closed ? l.realized_pnl : l.unrealized_pnl;
        const p = closed ? l.hold_pct : l.unrealized_pct;
        return `<span class="${sign(v)}">${fmt(v)} (${pct(p)})</span>`;
      } },
    { label: "Stop / Cel", num: true, render: (l) => `${fmt(l.stop)} / ${fmt(l.target)}` },
    { label: "Status", render: (l) => l.closed_ts
        ? `<span class="pill">${l.exit_reason || "zamknięta"}</span>`
        : `<span class="hint">${l.bars_held ?? 0}/${l.max_hold ?? 20} dni</span>` },
    { label: "", render: (l) => l.closed_ts
        ? ""
        : `<button class="btn ghost sm" onclick="closeLot(${l.lot_id})">Zamknij</button>` },
  ], allLots, { onRow: showChart, empty: "Brak transz." });

  const byHyp = (stats && stats.by_hypothesis) || [];
  const hint = $("#lotsHint");
  if (hint) {
    hint.textContent = byHyp.length
      ? byHyp.map(s => `${s.hypothesis === "reversion" ? "powrót do średniej" : "trend"}: ${s.trades} transz, trafne ${s.hit_rate_pct}%, wynik ${fmt(s.total_pnl)}`).join("; ")
      : "wynik liczony osobno dla każdego wejścia";
  }
  table($("#positionsTable"), [
    { label: "Symbol", render: (p) => `<b>${p.symbol}</b>` },
    { label: "Ilość", num: true, render: (p) => fmt(p.qty, 4) },
    { label: "Średnia", num: true, render: (p) => fmt(p.avg_price) },
    { label: "Ostatnia", num: true, render: (p) => fmt(p.last_price) },
    { label: "Wartość", num: true, render: (p) => fmt(p.value) },
    { label: "Wynik", num: true, render: (p) => `<span class="${sign(p.unrealized_pnl)}">${fmt(p.unrealized_pnl)} (${pct(p.unrealized_pct)})</span>` },
    { label: "Stop", num: true, render: (p) => fmt(p.stop) },
    { label: "Cel", num: true, render: (p) => fmt(p.target) },
    { label: "", render: (p) => `<button class="btn ghost sm" onclick="closePos('${p.symbol}')">Zamknij</button>` },
  ], a.positions, { onRow: showChart, empty: "Brak otwartych pozycji." });

  const { orders } = await api("/api/orders?limit=50");
  table($("#ordersTable"), [
    { label: "Czas", render: (o) => ts2date(o.ts) },
    { label: "Symbol", render: (o) => `<b>${o.symbol}</b>` },
    { label: "Kierunek", render: (o) => sideBadge(o.side) },
    { label: "Ilość", num: true, render: (o) => fmt(o.qty, 4) },
    { label: "Status", render: (o) => (o.status === "FILLED" ? "Wypełnione" : o.status) },
    { label: "Wynik", num: true, render: (o) => `<span class="${sign(o.realized_pnl)}">${fmt(o.realized_pnl)}</span>` },
    { label: "Powód", render: (o) => `<span class="muted">${o.reason || "—"}</span>` },
  ], orders, { empty: "Brak zleceń." });
}

async function loadEtfPaper() {
  const d = await api("/api/etf-paper");
  $("#etfPaperHint").textContent = d.started
    ? `osobny rachunek w USD, notowania do ${d.last_candle}`
    : "jeszcze nie wystartował, ruszy z zadaniem dziennym";
  const names = { model: "Model ryzyka", control: "Kontrolny (60 dni)" };
  const share = (w) => `${fmt(w * 100, 0)}%`;
  const weights = (w) => Object.entries(w).filter(([, v]) => v > 0).map(([s, v]) => `${s} ${share(v)}`).join(", ") || "gotówka";
  table($("#etfPaperTable"), [
    { label: "Rachunek", cls: () => "name", render: (b) => `<b>${names[b.name]}</b>` },
    { label: "Wartość", num: true, render: (b) => `${fmt(b.equity)} USD` },
    { label: "Zwrot", num: true, render: (b) => `<span class="${sign(b.return_pct)}">${pct(b.return_pct)}</span>` },
    { label: "Największy spadek", num: true, render: (b) => `${fmt(b.max_drawdown_pct)}%` },
    { label: "Prognoza zmienności", num: true, render: (b) => (b.last_decision.meta.portfolio_vol === undefined ? "—" : `${fmt(b.last_decision.meta.portfolio_vol * 100, 1)}%`) },
    { label: "Cel", cls: () => "long", render: (b) => `${weights(b.last_decision.weights)} <span class="muted">z ${b.last_decision.signal_date}${b.pending ? ", czeka na otwarcie sesji" : ""}</span>` },
  ], Object.entries(d.books).map(([name, b]) => ({ name, ...b })));
}

async function loadDaily() {
  const d = await api("/api/daily");
  const failed = d.steps.filter((s) => !s.ok).map((s) => `${s.name} (${s.message})`).join("; ");
  const last = d.last_run ? new Date(d.last_run).toLocaleString("pl-PL") : "";
  const text = {
    never: d.running ? "Pierwsze zadanie dzienne trwa. Pobranie notowań GPW zajmuje kilkanaście minut."
      : "Zadanie dzienne nie jest uruchomione, więc rachunki papierowe nie podejmą decyzji. Na Macu uruchom ./install_service.sh, na serwerze ustaw TD_DAILY=1.",
    late: d.running ? "" : `Zadanie dzienne nie działa. Ostatnie uruchomienie: ${last}. ${d.on_server ? "Sprawdź logi serwera." : "Napraw: ./install_service.sh"}`,
    failed: `Zadanie dzienne, ${last}: nie udało się: ${failed}`,
  }[d.status];
  const banner = $("#dailyBanner");
  banner.hidden = !text;
  banner.textContent = text || "";
  $("#dailyHint").textContent = d.running ? "Zadanie dzienne trwa." : d.status === "ok" ? `Zadanie dzienne i kopia bazy: ${last}, bez błędów` : "";
}

async function loadGpwPaper() {
  const esc = (t) => t.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  const d = await api("/api/gpw-paper");
  $("#gpwPaperHint").textContent = d.started
    ? `osobny rachunek w PLN, notowania do ${d.last_session}`
    : "czeka na pierwszą decyzję na początku miesiąca";
  const names = { ranking: "Ranking (po kosztach)", strategy: "Strategia z hamulcem ryzyka (po kosztach)", universe: "Całe uniwersum (bez kosztów)" };
  const picks = (b) => (b.name === "universe" ? `${Object.keys(b.last_decision.names).length} spółek po równo`
    : b.name === "strategy" ? `te same spółki co ranking, w akcjach ${fmt(b.last_decision.brake.share * 100, 0)}%`
    : Object.values(b.last_decision.names).map(esc).join(", "));
  table($("#gpwPaperTable"), [
    { label: "Rachunek", cls: () => "name", render: (b) => `<b>${names[b.name]}</b>` },
    { label: "Wartość", num: true, render: (b) => `${fmt(b.equity)} PLN` },
    { label: "Zwrot", num: true, render: (b) => `<span class="${sign(b.return_pct)}">${pct(b.return_pct)}</span>` },
    { label: "WIG w tym czasie", num: true, render: (b) => pct(b.wig_return_pct) },
    { label: "Największy spadek", num: true, render: (b) => `${fmt(b.max_drawdown_pct)}%` },
    { label: "Skład", cls: () => "long", render: (b) => `${picks(b)} <span class="muted">z ${b.last_decision.signal_date}${b.pending ? ", czeka na zamknięcie sesji" : ""}</span>` },
  ], Object.entries(d.books).map(([name, b]) => ({ name, ...b })));
}

window.closePos = async (sym) => {
  if (!confirm(`Zamknij pozycję ${sym}?`)) return;
  const r = await api("/api/orders", { method: "POST", body: JSON.stringify({ symbol: sym, side: "SELL" }) });
  toast(r.status === "FILLED" ? `Sprzedano ${sym}, PnL ${fmt(r.realized_pnl)}` : `Odrzucone: ${r.reason}`, r.status !== "FILLED");
  loadPositions(); loadAccount();
};

// Close exactly one transaction. The other lots of the same symbol stay open —
// each was a separate decision with its own stop and target, so closing one
// must not silently close the rest.
window.closeLot = async (lotId) => {
  if (!confirm(`Zamknąć transzę #${lotId}? Pozostałe transze tej spółki zostaną otwarte.`)) return;
  const r = await api("/api/orders", { method: "POST", body: JSON.stringify({ symbol: "", side: "SELL", lot_id: lotId, reason: "manual" }) });
  if (r.status === "FILLED") {
    toast(`Transza #${lotId} zamknięta: ${fmt(r.realized_pnl)} (${pct(r.hold_pct)})`);
  } else {
    toast(`Odrzucone: ${r.reason}`, true);
  }
  loadPositions(); loadAccount();
};

// Decision journal. Append-only and never reset: a declined call is as much a
// record of the strategy's thinking as one that became an order, and losing
// it would make the system impossible to audit after the fact.
const ACTION_LABEL = { SIGNAL: "sygnał", FILLED: "wykonane", REJECTED: "odrzucone",
                       EXIT: "wyjście", SKIPPED: "pominięte" };

async function loadDecisions() {
  const { decisions, total, counts } = await api("/api/decisions?limit=300");
  const hint = $("#decisionsHint");
  if (hint) {
    hint.textContent = `${total} wpisów, ` +
      Object.entries(counts).map(([k, v]) => `${ACTION_LABEL[k] || k}: ${v}`).join(", ");
  }
  table($("#decisionsTable"), [
    { label: "Czas", render: (d) => ts2date(d.ts) },
    { label: "Akcja", render: (d) => `<span class="pill">${ACTION_LABEL[d.action] || d.action}</span>` },
    { label: "Symbol", render: (d) => d.symbol ? `<b>${d.symbol}</b>` : "—" },
    { label: "Pomysł", render: (d) => hypothesis(d.hypothesis) },
    { label: "Kierunek", render: (d) => d.side ? sideBadge(d.side) : "—" },
    { label: "Cena", num: true, render: (d) => fmt(d.price) },
    { label: "Ilość", num: true, render: (d) => fmt(d.qty, 4) },
    { label: "Wynik", num: true, render: (d) => d.realized_pnl
        ? `<span class="${sign(d.realized_pnl)}">${fmt(d.realized_pnl)}</span>` : "—" },
    { label: "Uzasadnienie", render: (d) => {
        const r = (d.reasons && d.reasons.length) ? d.reasons.join("; ") : (d.reason || "");
        const z = d.state && d.state.z !== undefined && d.state.z !== null ? ` z=${d.state.z}` : "";
        return `<span class="muted">${reasonPl(r) + z}</span>`;
      }, cls: () => "long" },
  ], decisions, { onRow: showChart, empty: "Brak wpisów." });
}

async function loadMarket() {
  const { quotes } = await api("/api/quotes");
  table($("#quotesTable"), [
    { label: "Symbol", render: (q) => `<b>${q.symbol}</b>` },
    { label: "Rynek", render: (q) => `<span class="pill">${q.currency || "—"}</span>` },
    { label: "Giełda", render: (q) => `<span class="muted">${q.exchange || "—"}</span>` },
    { label: "Cena", num: true, render: (q) => fmt(q.price) },
    { label: "Zmiana", num: true, render: (q) => `<span class="${sign(q.change_pct)}">${pct(q.change_pct)}</span>` },
    { label: "Źródło", render: (q) => `<span class="muted">${q.source || "—"}</span>` },
    { label: "Aktualizacja", render: (q) => `<span class="muted">${ts2date(q.ts)}</span>` },
  ], quotes, { onRow: showChart });
  if (!chartSymbol && quotes.length) chartSymbol = quotes[0].symbol;
}

async function loadChart() {
  if (!chartSymbol) return;
  $("#modalSub").textContent = "wczytywanie…";
  try {
    const sym = chartSymbol;
    const d = await api(`/api/candles/${encodeURIComponent(sym)}?limit=${chartRange}${averagesQuery()}`);
    if (sym !== chartSymbol) return;                 // another chart was opened in the meantime
    chartBars = d.bars; chartAverages = d.averages;
    drawPrice(chartBars);
    setReadout(chartBars.length ? chartBars.length - 1 : -1);
    await loadLevels();
    const q = (await api("/api/quotes")).quotes.find((x) => x.symbol === chartSymbol);
    const bits = [];
    if (q) bits.push(`${fmt(q.price)} ${q.currency || ""} · ${pct(q.change_pct)} · ${q.exchange || ""} · ${ts2date(q.ts)}`);
    bits.push(`${d.count} świec dziennych`);
    $("#modalSub").textContent = bits.join("  ·  ");
  } catch (e) {
    $("#modalSub").textContent = "błąd wczytywania";
    drawPrice([]);
    toast(`Wykres ${chartSymbol}: ${e.message}`, true);
  }
}

function drawPrice(bars) {
  const c = $("#priceChart");
  const dpr = window.devicePixelRatio || 1;
  const H = Math.max(300, Math.min(500, window.innerHeight - 430));
  c.width = c.clientWidth * dpr; c.height = H * dpr;
  const ctx = c.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const W = c.clientWidth;
  ctx.clearRect(0, 0, W, H);
  chartGeom = null;
  if (!bars || bars.length < 2) {
    ctx.fillStyle = cssColor("--muted"); ctx.font = "14px Geist, sans-serif";
    ctx.fillText("Brak danych historycznych dla tego instrumentu.", 16, 30);
    return;
  }

  const VOL_H = Math.round(H * 0.17);
  const PRICE_H = H - VOL_H - 34;
  const VOL_TOP = PRICE_H + 18;
  const n = bars.length;
  const highs = bars.map((b) => b.h), lows = bars.map((b) => b.l);
  const maxVol = Math.max(...bars.map((b) => b.v || 0)) || 1;
  let [lo, hi] = overlayRange(Math.min(...lows), Math.max(...highs));
  const pad = (hi - lo) * 0.06 || hi * 0.02 || 1;
  hi += pad; lo -= pad;

  // Right margin for the names of averages and levels.
  const labels = overlayLabels(lo, hi, W < 700);
  ctx.font = "12px Geist, sans-serif";
  const PW = W - (labels.length ? Math.ceil(Math.max(...labels.map((l) => ctx.measureText(l.text).width))) + 18 : 0);

  const slot = (PW - 4) / n;
  const bw = Math.max(1, Math.min(9, slot * 0.62));
  const x = (i) => 4 + i * slot + slot / 2;
  const y = (v) => PRICE_H - 6 - ((v - lo) / (hi - lo)) * (PRICE_H - 26);
  const price = (py) => lo + ((PRICE_H - 6 - py) / (PRICE_H - 26)) * (hi - lo);     // inverse of y
  chartGeom = { x, y, price, slot, n, lo, hi, PRICE_H, VOL_TOP, VOL_H, PW };

  // grid + price axis
  ctx.strokeStyle = cssColor("--border"); ctx.lineWidth = 1;
  ctx.fillStyle = cssColor("--muted"); ctx.font = "12px Geist, sans-serif";
  for (const val of axisTicks(lo, hi, 8)) {
    const gy = y(val);
    if (gy < 16) continue;
    ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(PW, gy); ctx.stroke();
    ctx.fillText(fmt(val, hi - lo < 8 ? 2 : 0), 3, gy - 4);
  }

  drawLevels(ctx, chartGeom);

  // Candles are coloured by their own open→close direction, which is what
  // a green/red convention means. The palette decides which colour is "up":
  // the owner picks the convention in the chart window.
  bars.forEach((b, i) => {
    const col = b.c >= b.o ? candlePalette.up : candlePalette.down;
    ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x(i), y(b.h)); ctx.lineTo(x(i), y(b.l));
    ctx.stroke();
    const top = y(Math.max(b.o, b.c)), bot = y(Math.min(b.o, b.c));
    ctx.fillRect(x(i) - bw / 2, top, bw, Math.max(1, bot - top));
  });

  drawAverages(ctx, chartGeom, labels);

  // volume
  bars.forEach((b, i) => {
    const base = b.c >= b.o ? candlePalette.up : candlePalette.down;
    ctx.fillStyle = base + "59";  // ~35% alpha
    const vh = (b.v / maxVol) * VOL_H;
    ctx.fillRect(x(i) - bw / 2, VOL_TOP + VOL_H - vh, bw, vh);
  });
  ctx.strokeStyle = cssColor("--border");
  ctx.beginPath(); ctx.moveTo(0, VOL_TOP + VOL_H + 1); ctx.lineTo(PW, VOL_TOP + VOL_H + 1); ctx.stroke();
  ctx.fillStyle = cssColor("--muted"); ctx.font = "12px Geist, sans-serif";
  ctx.fillText("Wolumen", 4, VOL_TOP + 10);

  // date axis: first, middle, last
  ctx.fillStyle = cssColor("--muted"); ctx.font = "12px Geist, sans-serif";
  const label = (i, anchor) => {
    const d = new Date(bars[i].ts * 1000);
    const t = `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`;
    ctx.textAlign = anchor;
    ctx.fillText(t, i === 0 ? 4 : (i === n - 1 ? PW - 4 : PW / 2), H - 6);
    ctx.textAlign = "left";
  };
  label(0, "left"); label(Math.floor(n / 2), "center"); label(n - 1, "right");
  if (hoverIndex >= 0 && hoverIndex < n) drawCrosshair(ctx, hoverIndex);
  drawPick(ctx, chartGeom);
}

/** Vertical crosshair + price tag on the hovered bar. */
function drawCrosshair(ctx, i) {
  const g = chartGeom;
  if (!g) return;
  const b = chartBars[i];
  if (!b) return;
  const cx = g.x(i);
  ctx.save();
  ctx.strokeStyle = cssColor("--muted");
  ctx.lineWidth = 1;
  ctx.setLineDash([3, 3]);
  ctx.beginPath(); ctx.moveTo(cx, 6); ctx.lineTo(cx, g.VOL_TOP + g.VOL_H); ctx.stroke();
  ctx.setLineDash([]);

  const cy = g.y(b.c);
  ctx.beginPath(); ctx.arc(cx, cy, 3.5, 0, Math.PI * 2);
  ctx.fillStyle = b.c >= b.o ? candlePalette.up : candlePalette.down; ctx.fill();
  // price tag at the right edge of the plot, clear of the names in the margin
  const tag = fmt(b.c);
  ctx.font = "12px Geist, sans-serif";
  const w = ctx.measureText(tag).width + 10;
  ctx.fillStyle = cssColor("--raised");
  ctx.fillRect(g.PW - w - 2, cy - 8, w, 16);
  ctx.strokeStyle = cssColor("--border");
  ctx.strokeRect(g.PW - w - 2, cy - 8, w, 16);
  ctx.fillStyle = cssColor("--fg");
  ctx.textAlign = "center";
  ctx.fillText(tag, g.PW - w / 2 - 2, cy + 3.5);
  ctx.textAlign = "left";
  ctx.restore();
}

/** Fill the OHLCV readout strip for bar `i` (or clear it with -1). */
function setReadout(i) {
  renderAverages(i);
  const b = chartBars[i];
  if (!b) {
    ["rdDate", "rdO", "rdH", "rdL", "rdC", "rdV", "rdChg", "rdChgPct", "rdChgPrev"]
      .forEach((id) => ($("#" + id).textContent = "—"));
    $("#rdChg").className = "rd-chg";
    return;
  }
  const d = new Date(b.ts * 1000);
  const dd = `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`;
  const chg = b.c - b.o;
  const chgPct = b.o ? (chg / b.o) * 100 : 0;
  const up = chg >= 0;
  // The header % is vs the previous close, the session % is vs this bar's
  // open — two different numbers that read as a bug unless both are labelled.
  const prev = chartBars[i - 1];
  const chgPrev = prev ? (b.c - prev.c) / prev.c * 100 : null;
  $("#rdDate").textContent = dd;
  $("#rdO").textContent = fmt(b.o);
  $("#rdH").textContent = fmt(b.h);
  $("#rdL").textContent = fmt(b.l);
  $("#rdC").textContent = fmt(b.c);
  $("#rdV").textContent = fmt(b.v, 0);
  const chgEl = $("#rdChg");
  chgEl.textContent = `${up ? "+" : ""}${fmt(chg)}`;
  chgEl.className = "rd-chg " + (up ? "up" : "down");
  const pctEl = $("#rdChgPct");
  pctEl.textContent = `${up ? "+" : ""}${fmt(chgPct)}%`;
  pctEl.className = up ? "up" : "down";
  const prevEl = $("#rdChgPrev");
  if (chgPrev === null) {
    prevEl.textContent = "—";
    prevEl.className = "";
  } else {
    prevEl.textContent = `${chgPrev >= 0 ? "+" : ""}${fmt(chgPrev)}%`;
    prevEl.className = chgPrev >= 0 ? "pos" : "neg";
  }
}

function barIndexAt(clientX) {
  const g = chartGeom;
  if (!g || !chartBars.length) return -1;
  const rect = $("#priceChart").getBoundingClientRect();
  return Math.max(0, Math.min(g.n - 1, Math.floor((clientX - rect.left - 4) / g.slot)));
}

function initChartHover() {
  const c = $("#priceChart");
  c.addEventListener("mousemove", (e) => {
    const i = barIndexAt(e.clientX);
    if (i === hoverIndex) return;
    hoverIndex = i;
    setReadout(i);
    drawPrice(chartBars);
  });
  c.addEventListener("mouseleave", () => {
    hoverIndex = chartBars.length ? chartBars.length - 1 : -1;
    setReadout(hoverIndex);
    drawPrice(chartBars);
  });
}

function notifyScanResult(scan) {
  if (!scan) return;
  const sigs = scan.signals || [];
  const skipped = scan.skipped || [];
  if (sigs.length > 0) {
    const syms = sigs.map((s) => `${s.symbol} (${s.side})`).join(", ");
    toast(`Skan: wygenerowano ${sigs.length} nowych sygnałów: ${syms}.`);
  } else if (skipped.length > 0) {
    const dedup = skipped.filter((s) => s.reason && s.reason.includes("Deduplikacja"));
    const other = skipped.filter((s) => !s.reason || !s.reason.includes("Deduplikacja"));
    let parts = [];
    if (dedup.length > 0) {
      const symList = dedup.slice(0, 3).map((x) => x.symbol).join(", ");
      parts.push(`${dedup.length} przez deduplikację 12h (${symList}${dedup.length > 3 ? "…" : ""})`);
    }
    if (other.length > 0) {
      const otherList = other.slice(0, 2).map((x) => `${x.symbol}: ${x.reason}`).join("; ");
      parts.push(`${other.length} przez filtry ryzyka/płynności (${otherList})`);
    }
    toast(`Skan: 0 nowych sygnałów (${scan.analyzed || 0} zbadanych). Odrzucono: ${parts.join(" · ")}.`);
  } else {
    toast(`Skan: ${scan.analyzed || 0} zbadanych instrumentów. 0 sygnałów spełniających kryteria wejścia.`);
  }
}

function renderScanStatus(scan) {
  const banner = $("#scanStatusBanner");
  if (!banner || !scan) return;
  const sigCount = (scan.signals || []).length;
  const skipped = scan.skipped || [];
  const timeStr = scan.ts ? ts2date(scan.ts) : "—";

  const items = skipped.map((s) => `<li><b>${s.symbol}</b>, ${s.hypothesis === "reversion" ? "powrót do średniej" : "trend"}: ${s.reason}</li>`).join("");
  banner.innerHTML = `<div class="card">
    <div class="stat-row">
      ${statBox("Ostatni skan", timeStr, scan.duration ? `trwał ${fmt(scan.duration, 0)} s` : "")}
      ${statBox("Przeanalizowane", scan.analyzed || 0, "instrumenty")}
      ${statBox("Nowe sygnały", sigCount, "")}
      ${statBox("Odrzucone", skipped.length, "przez filtry")}
    </div>
    ${skipped.length ? `<details><summary>Dlaczego odrzucone</summary><ul>${items}</ul></details>` : ""}
  </div>`;
}

async function loadAnalysis() {
  let scan = lastScan;
  if (!scan) {
    const latest = await api("/api/scan/latest").catch(() => null);
    if (latest && latest.results && latest.results.length > 0) {
      scan = latest;
      lastScan = latest;
    }
  }
  if (!scan) {
    scan = await api("/api/scan").catch(() => null);
    if (scan && scan.status === "busy") { toast("Skan w toku…", true); return; }
    lastScan = scan;
  }
  if (!scan || !scan.results || !scan.results.length) {
    const banner = $("#scanStatusBanner");
    if (banner) banner.innerHTML = '<p class="muted">Brak danych ostatniego skanu. Kliknij „Pełny skan”, aby przeanalizować watchlistę.</p>';
    return;
  }

  const rows = scan.results || [];
  table($("#analysisTable"), [
    { label: "Symbol", render: (a) => `<b>${a.symbol}</b> <span class="pill">${a.market}</span>`, cls: () => "nowrap" },
    { label: "Cena", num: true, render: (a) => fmt(a.price) },
    { label: "Ocena", num: true, render: (a) => `<span class="scorenum ${sign(a.score)}">${fmt(a.score, 1)}</span>` },
    { label: "", render: (a) => scoreBar(a.score) },
    { label: "Trend", num: true, render: (a) => fmt(a.components.trend, 2) },
    { label: "Momentum", num: true, render: (a) => fmt(a.components.momentum, 2) },
    { label: "Powrót do średniej", num: true, render: (a) => fmt(a.components.reversion, 2) },
    { label: "RSI", num: true, render: (a) => fmt(a.rsi, 0) },
    { label: "20 sesji", num: true, cls: (a) => sign(a.roc_fast), render: (a) => pct(a.roc_fast) },
    { label: "Obrót dzienny", num: true, render: (a) => bigNum(a.adv) },
    { label: "Płynność", render: (a) => (a.liquidity_ok ? "dobra" : '<span class="neg">niska</span>') },
    { label: "Stop", num: true, render: (a) => fmt(a.suggested_stop) },
    { label: "Cel", num: true, render: (a) => fmt(a.suggested_target) },
    { label: "", render: (a) => `<button class="btn ghost sm" onclick="buySym('${a.symbol}')">Kup</button>` },
  ], rows, { onRow: showChart });

  renderScanStatus(scan);
}

window.buySym = async (sym) => {
  const r = await api("/api/orders", { method: "POST", body: JSON.stringify({ symbol: sym, side: "BUY" }) });
  toast(r.status === "FILLED" ? `Kup ${r.qty} ${sym} @ ${fmt(r.price)}` : `Odrzucone: ${r.reason}`, r.status !== "FILLED");
  loadAccount();
};

/* --- nav / wiring ------------------------------------------------------ */

function switchView(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.view === name));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));
  $(".tab.active").scrollIntoView({ block: "nearest", inline: "center" });
  history.replaceState(null, "", name === "dashboard" ? location.pathname : `#${name}`);
  window.scrollTo(0, 0);
  if (name === "dashboard") { drawEquity(equityCurve); loadHome(); }
  if (name === "decisions") loadDecisions();
  if (name === "scanner") loadAnalysis();
  if (name === "signals") loadSignals();
  if (name === "strategy") loadStrategy().catch((e) => toast(`Strategia: ${e.message}`, true));
  if (name === "holdings") loadHoldings().catch((e) => toast(`Portfel: ${e.message}`, true));
}

$$(".tab").forEach((t) => (t.onclick = () => switchView(t.dataset.view)));

// --- light and dark theme ---
setTheme(document.documentElement.dataset.theme);
$("#themeToggle").onclick = () => {
  const name = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  setTheme(name);
  try { localStorage.setItem("tdTheme", name); } catch (e) { /* private mode */ }
};

// --- modal wiring ---
$$("[data-close-modal]").forEach((b) => (b.onclick = closeModal));
$$(".mtab").forEach((t) => (t.onclick = () => switchModalTab(t.dataset.mtab)));
$$("#rangeSeg .seg-btn").forEach((b) => (b.onclick = () => {
  $$("#rangeSeg .seg-btn").forEach((x) => x.classList.remove("active"));
  b.classList.add("active");
  chartRange = parseInt(b.dataset.range, 10);
  loadChart();
}));
$$("#colorSeg .seg-btn").forEach((b) => (b.onclick = () => {
  $$("#colorSeg .seg-btn").forEach((x) => x.classList.remove("active"));
  b.classList.add("active");
  setPalette(b.dataset.color);
}));
$("#sigSideFilter").onchange = () => loadSignals();
$("#btnBacktest").onclick = () => runBacktest();
$("#btnSweep").onclick = () => runSweep();
$("#btnWalkforward").onclick = () => runWalkforward();
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("#chartModal").hidden) closeModal();
});
window.addEventListener("resize", () => {
  if (!$("#chartModal").hidden) drawPrice(chartBars);
  if ($("#view-dashboard").classList.contains("active")) drawEquity(equityCurve);
});

$("#btnScanNow").onclick = async () => {
  const b = $("#btnScanNow"); b.disabled = true; b.textContent = "Skanuję…";
  try {
    lastScan = await api("/api/scan");
    notifyScanResult(lastScan);
    await refreshAll();
  }
  catch (e) { toast(e.message, true); }
  finally { b.disabled = false; b.textContent = "Uruchom skan"; }
};

$("#btnRunFullScan").onclick = async () => {
  const b = $("#btnRunFullScan"); b.disabled = true; b.textContent = "Skanuję…";
  try {
    lastScan = await api(`/api/scan?execute=${$("#autoExecute").checked}`);
    notifyScanResult(lastScan);
    await refreshAll();
  }
  catch (e) { toast(e.message, true); }
  finally { b.disabled = false; b.textContent = "Pełny skan"; }
};

$("#btnRefreshQuotes").onclick = async () => {
  const b = $("#btnRefreshQuotes"); b.disabled = true;
  try { await api("/api/quotes?refresh=true"); await loadMarket(); toast("Kursy odświeżone"); }
  catch (e) { toast(e.message, true); }
  finally { b.disabled = false; }
};

$("#btnAddSymbol").onclick = async () => {
  const v = $("#newSymbol").value.trim();
  if (!v) return;
  try {
    await api("/api/watchlist", { method: "POST", body: JSON.stringify({ symbol: v }) });
    $("#newSymbol").value = "";
    const scan = await api("/api/scan?symbols=" + encodeURIComponent(v));
    notifyScanResult(scan);
    await loadMarket();
    await refreshAll();
    toast(`${v.toUpperCase()} dodany`);
  } catch (e) { toast(e.message, true); }
};

async function refreshAll() {
  await Promise.allSettled([loadAccount(), loadEquity(), loadSignals(), loadPositions(), loadEtfPaper(), loadGpwPaper(), loadDaily(), loadMarket(), loadAnalytics(), loadAnalysis(), loadHome()]);
}

// The screens live in scripts loaded after this one, so wait for all of them.
document.addEventListener("DOMContentLoaded", async () => {
  try {
    initChartHover();
    api("/api/health").then((h) => { $("#logoutForm").hidden = !h.login; }).catch(() => {});
    if (location.protocol === "http:" && !["localhost", "127.0.0.1", "[::1]"].includes(location.hostname)) $$("[data-public]").forEach((p) => {
      p.hidden = false;
      p.textContent = "To połączenie nie jest szyfrowane. Hasło i dane może podejrzeć ktoś w tej samej sieci lub po drodze do serwera. Zanim wpiszesz prawdziwe kwoty, włącz HTTPS.";
    });
    const start = location.hash.slice(1);
    if ($$(".tab").some((t) => t.dataset.view === start)) switchView(start);
    // Restore the saved candle-colour convention before the first draw.
    try {
      const saved = localStorage.getItem("tdPalette") || "intl";
      setPalette(saved);
      $$("#colorSeg .seg-btn").forEach((x) => x.classList.toggle("active", x.dataset.color === saved));
    } catch (e) { /* localStorage unavailable */ }
    await loadAccount();
    await Promise.allSettled([loadEquity(), loadSignals(), loadPositions(), loadEtfPaper(), loadGpwPaper(), loadDaily(), loadMarket(), loadAnalytics(), loadAnalysis(), loadHome()]);
  } catch (e) { toast("Błąd startu: " + e.message, true); }
  setInterval(() => { loadAccount().catch(() => {}); }, 30000);
  setInterval(() => { loadDaily().catch(() => {}); }, 600000);
  setInterval(() => { if ($("#view-market").classList.contains("active")) loadMarket().catch(() => {}); }, 60000);
});
