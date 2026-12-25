/* Overlays of the price chart: moving averages, support and resistance, the owner's own levels. */
const MA_COLORS = ["--line-1", "--line-2", "--line-3", "--line-4"];     // each theme has its own shades
const TOOL_DEFAULTS = { averages: [{ key: "sma50", color: 0 }, { key: "sma200", color: 1 }], zones: true, year: true };
let chartTools = TOOL_DEFAULTS;
let chartAverages = {};     // {sma50: [value per bar]} for the bars on screen
let chartLevels = null;     // answer of /api/levels for the open symbol
let pickingLevel = false, pickY = null;

try {
  const saved = JSON.parse(localStorage.getItem("tdChartTools"));
  if (saved && Array.isArray(saved.averages)) chartTools = saved;
} catch (e) { /* no storage or damaged entry: defaults */ }

const maName = (key) => `${key.slice(0, 3).toUpperCase()} ${key.slice(3)}`;
const levelPrice = (v) => fmt(v, v < 5 ? 3 : 2);
const averagesQuery = () => (chartTools.averages.length ? `&ma=${chartTools.averages.map((a) => a.key).join(",")}` : "");

function saveTools(change) {
  chartTools = { ...chartTools, ...change };
  try { localStorage.setItem("tdChartTools", JSON.stringify(chartTools)); } catch (e) { /* private mode */ }
}

/** Everything horizontal that is switched on: {name, price, low, high, own, color}. */
function activeLevels() {
  const d = chartLevels;
  if (!d) return [];
  return [
    ...(chartTools.zones ? d.zones.map((z) => ({ ...z, name: z.kind === "support" ? "Wsparcie" : "Opór", color: "--muted" })) : []),
    ...(chartTools.year && d.year ? [{ name: "Szczyt roku", price: d.year.high, color: "--muted", dash: [6, 4] },
      { name: "Dołek roku", price: d.year.low, color: "--muted", dash: [6, 4] }] : []),
    ...(d.purchase && d.purchase.comparable ? [{ name: "Mój zakup", price: d.purchase.price, color: "--fg", dash: [12, 5], strong: true }] : []),
    ...d.own.map((o) => ({ ...o, name: "Mój poziom", own: true, color: "--fg" })),
  ];
}

/** Widen the price range for overlays that are close to it. Distant ones would flatten the candles. */
function overlayRange(lo, hi) {
  const room = (hi - lo) * 0.25;
  const values = [...Object.values(chartAverages).flat().filter((v) => v !== null), ...activeLevels().map((l) => l.price)];
  const near = values.filter((v) => v >= lo - room && v <= hi + room);
  return [Math.min(lo, ...near), Math.max(hi, ...near)];
}

/** Names and prices in the right margin. */
function overlayLabels(lo, hi, narrow) {
  const inside = (v) => v !== null && v !== undefined && v >= lo && v <= hi;
  const text = (name, v) => (narrow ? levelPrice(v) : `${name} ${levelPrice(v)}`);
  return [
    ...chartTools.averages.map((a) => ({ v: (chartAverages[a.key] || []).at(-1), color: cssColor(MA_COLORS[a.color]), name: maName(a.key) })),
    ...activeLevels().map((l) => ({ v: l.price, color: cssColor(l.color), name: l.name })),
  ].filter((l) => inside(l.v)).map((l) => ({ ...l, text: text(l.name, l.v) }));
}

/** Zones and level lines go under the candles. */
function drawLevels(ctx, g) {
  for (const l of activeLevels()) {
    if (l.price < g.lo || l.price > g.hi) continue;
    ctx.save();
    ctx.strokeStyle = ctx.fillStyle = cssColor(l.color);
    if (l.touches) {
      const top = g.y(l.high), h = Math.max(3, g.y(l.low) - top);
      ctx.globalAlpha = 0.16;
      ctx.fillRect(0, top, g.PW, h);
    } else {
      ctx.lineWidth = l.strong ? 2 : l.own ? 1.5 : 1;
      if (l.dash) ctx.setLineDash(l.dash);
      ctx.beginPath(); ctx.moveTo(0, g.y(l.price)); ctx.lineTo(g.PW, g.y(l.price)); ctx.stroke();
    }
    ctx.restore();
  }
}

/** Averages go over the candles; the names stand in the right margin, pushed apart when they would collide. */
function drawAverages(ctx, g, labels) {
  ctx.save();
  ctx.beginPath(); ctx.rect(0, 0, g.PW, g.PRICE_H); ctx.clip();
  ctx.lineWidth = 2; ctx.lineJoin = "round";
  for (const a of chartTools.averages) {
    ctx.strokeStyle = cssColor(MA_COLORS[a.color]);
    ctx.beginPath();
    let started = false;
    (chartAverages[a.key] || []).forEach((v, i) => {
      if (v === null) return;
      if (started) ctx.lineTo(g.x(i), g.y(v)); else ctx.moveTo(g.x(i), g.y(v));
      started = true;
    });
    ctx.stroke();
  }
  ctx.restore();

  const GAP = 15, spots = labels.map((l) => ({ ...l, at: g.y(l.v) })).sort((a, b) => a.at - b.at);
  spots.forEach((s, i) => { s.y = Math.max(s.at, i ? spots[i - 1].y + GAP : 8); });
  for (let i = spots.length - 1, floor = g.PRICE_H - 4; i >= 0; i--) { spots[i].y = Math.min(spots[i].y, floor); floor = spots[i].y - GAP; }
  ctx.save();
  ctx.font = "12px Geist, sans-serif"; ctx.lineWidth = 2;
  for (const s of spots) {
    ctx.strokeStyle = s.color;
    ctx.beginPath(); ctx.moveTo(g.PW + 1, s.at); ctx.lineTo(g.PW + 10, s.y); ctx.stroke();
    ctx.fillStyle = cssColor("--fg");
    ctx.fillText(s.text, g.PW + 14, s.y + 4);
  }
  ctx.restore();
}

/** Horizontal line under the pointer while the owner picks a level. */
function drawPick(ctx, g) {
  if (!pickingLevel || pickY === null) return;
  ctx.save();
  ctx.strokeStyle = ctx.fillStyle = cssColor("--accent");
  ctx.beginPath(); ctx.moveTo(0, pickY); ctx.lineTo(g.PW, pickY); ctx.stroke();
  ctx.font = "600 13px Geist, sans-serif";
  ctx.fillText(levelPrice(g.price(pickY)), 48, pickY > 24 ? pickY - 6 : pickY + 16);
  ctx.restore();
}

/* --- controls ------------------------------------------------------------- */

function renderAverages(i = chartBars.length - 1) {
  $("#maList").innerHTML = chartTools.averages.map((a) => `<span class="ma-chip"><i style="background:var(${MA_COLORS[a.color]})"></i>${maName(a.key)}
    <b>${levelPrice((chartAverages[a.key] || [])[i])}</b><button type="button" data-ma="${a.key}" aria-label="Usuń ${maName(a.key)}">×</button></span>`).join("");
  $$("#maList [data-ma]").forEach((b) => (b.onclick = () => {
    saveTools({ averages: chartTools.averages.filter((a) => a.key !== b.dataset.ma) });
    delete chartAverages[b.dataset.ma];
    renderAverages(); drawPrice(chartBars);
  }));
}

/** What the owner paid and where the price is now. Quantities and prices come from the strategy ledger. */
function purchaseText(d) {
  const p = d && d.purchase;
  if (!p) return "";
  const held = `<b>Mój zakup:</b> ${fmt(p.qty, 0)} szt., średnio po ${levelPrice(p.price)} PLN z prowizją.`;
  if (!p.comparable) return `${held} Linii nie rysuję, bo cena z dziennika różni się od notowań z dnia zakupu o ponad 25%. Mógł być podział akcji albo pomyłka we wpisie.`;
  if (!d.price) return held;
  const gain = d.price / p.price - 1, money = (d.price - p.price) * p.qty;
  return `${held} Teraz <b class="${sign(gain)}">${pct(gain * 100)}</b>, czyli <b class="${sign(money)}">${money > 0 ? "+" : ""}${fmt(money, 0)} PLN</b> przed kosztem sprzedaży i podatkiem.`;
}

function renderLevels() {
  const d = chartLevels;
  $("#showZones").checked = chartTools.zones;
  $("#showYear").checked = chartTools.year;
  $("#purchaseInfo").innerHTML = purchaseText(d);
  const away = (l) => l.price / d.price - 1;
  table($("#levelTable"), [
    { label: "Poziom", render: (l) => l.name },
    { label: "Cena", num: true, render: (l) => levelPrice(l.price) },
    { label: "Od kursu", num: true, render: (l) => (d.price ? pct(away(l) * 100) : "—") },
    { label: "W dziennych wahaniach", num: true, render: (l) => (d.atr ? fmt(Math.abs(l.price - d.price) / d.atr, 1) : "—") },
    { label: "Zwroty kursu", num: true, render: (l) => l.touches || "—" },
    { label: "", render: (l) => (l.own ? `<button class="btn ghost sm" data-level="${l.id}">Usuń</button>` : "") },
  ], activeLevels().sort((a, b) => b.price - a.price), { empty: "Brak poziomów. Włącz je powyżej albo dodaj własny." });
  $$("#levelTable [data-level]").forEach((b) => (b.onclick = () => changeLevels(`/${b.dataset.level}`, { method: "DELETE" })));
}

function showLevels(d) {
  if (d && d.symbol !== chartSymbol) return;      // another chart was opened in the meantime
  chartLevels = d;
  renderLevels();
  drawPrice(chartBars);
}

async function changeLevels(path, opts) {
  try { showLevels(await api(`/api/levels/${encodeURIComponent(chartSymbol)}${path}`, opts)); }
  catch (e) { toast(`Poziom: ${e.message}`, true); }
}

const loadLevels = () => changeLevels("");

function addLevel(price) {
  if (!(price > 0)) { toast("Podaj cenę większą od zera", true); return; }
  changeLevels("", { method: "POST", body: JSON.stringify({ price: Number(price.toFixed(price < 5 ? 3 : 2)) }) });
}

function setPicking(on) {
  pickingLevel = on; pickY = null;
  $("#btnPickLevel").textContent = on ? "Kliknij cenę na wykresie" : "Wskaż na wykresie";
  $("#btnPickLevel").setAttribute("aria-pressed", on);
  drawPrice(chartBars);
}

$("#maForm").onsubmit = (e) => {
  e.preventDefault();
  const period = Number($("#maPeriod").value), key = $("#maKind").value + period, now = chartTools.averages;
  if (!Number.isInteger(period) || period < 2 || period > 400) { toast("Podaj liczbę sesji od 2 do 400", true); return; }
  if (now.some((a) => a.key === key)) { toast(`${maName(key)} już jest na wykresie`, true); return; }
  const color = MA_COLORS.findIndex((_, i) => !now.some((a) => a.color === i));
  if (color < 0) { toast("Najwyżej 4 średnie naraz. Usuń jedną.", true); return; }
  saveTools({ averages: [...now, { key, color }] });
  $("#maPeriod").value = "";
  loadChart();
};
$("#levelForm").onsubmit = (e) => {
  e.preventDefault();
  addLevel(hNumber($("#levelPrice").value));
  $("#levelPrice").value = "";
};
$("#showZones").onchange = (e) => { saveTools({ zones: e.target.checked }); showLevels(chartLevels); };
$("#showYear").onchange = (e) => { saveTools({ year: e.target.checked }); showLevels(chartLevels); };
$("#btnPickLevel").onclick = () => setPicking(!pickingLevel);

const chartY = (e) => e.clientY - $("#priceChart").getBoundingClientRect().top;
$("#priceChart").addEventListener("mousemove", (e) => {
  if (!pickingLevel || !chartGeom) return;
  pickY = Math.min(chartY(e), chartGeom.PRICE_H - 6);
  drawPrice(chartBars);
});
$("#priceChart").addEventListener("click", (e) => {
  if (!pickingLevel || !chartGeom || chartY(e) > chartGeom.PRICE_H) return;
  const price = chartGeom.price(chartY(e));
  setPicking(false);
  addLevel(price);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && pickingLevel) { setPicking(false); e.stopImmediatePropagation(); }     // before the window closes
}, true);
