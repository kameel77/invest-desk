/* The owner's real portfolio: entry form and risk report. */
const hEsc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const hNumber = (t) => Number(String(t).replace(/\s/g, "").replace(",", "."));
const hShare = (v) => (v === undefined || v === null ? "—" : `${fmt(v * 100, 0)}%`);

function renderHoldings(d) {
  $("#holdingProfile").innerHTML = Object.entries(d.profiles)
    .map(([k, p]) => `<option value="${k}" ${k === d.profile ? "selected" : ""}>${p.label}, do ${fmt(p.vol * 100, 0)}% wahań rocznie</option>`).join("");
  $("#holdingCash").value = fmt(d.cash);
  const stat = (lab, val, sub) => `<div class="stat"><div class="lab">${lab}</div><div class="val">${val}</div><div class="sub">${sub}</div></div>`;
  const r = d.risk;
  $("#holdingStats").innerHTML = stat("Wartość", `${fmt(d.total, 0)} PLN`, `w tym gotówka ${fmt(d.cash, 0)}`) + (r ? [
    stat("Prognoza wahań", `<span class="${r.fits ? "pos" : "neg"}">${fmt(r.vol * 100, 0)}% rocznie</span>`, `profil dopuszcza ${fmt(d.target_vol * 100, 0)}%`),
    stat("Słaby miesiąc", `-${fmt(r.bad_month_pln, 0)} PLN`, `większa strata mniej więcej raz na 20 miesięcy (-${fmt(r.bad_month * 100, 0)}%)`),
    stat("Najgorszy miesiąc", `${fmt(r.stress.worst_month * 100, 0)}%`, `dzisiejszy skład, do ${r.stress.worst_month_end}`),
    stat("Najgłębszy spadek", `${fmt(r.stress.max_drawdown * 100, 0)}%`, `dzisiejszy skład od ${r.stress.since}`),
    stat("Żeby wrócić do profilu", r.fits ? "nic, mieści się" : `${fmt(r.to_cash_pln, 0)} PLN`, r.fits ? "" : "tyle przenieść do gotówki, proporcjonalnie z każdej pozycji"),
  ].join("") : "");
  $("#holdingNotes").innerHTML = d.notes.map((n) => `<li>${hEsc(n)}</li>`).join("");
  table($("#holdingTable"), [
    { label: "Instrument", render: (p) => `<b>${hEsc(p.symbol)}</b> <span class="muted">${hEsc(p.name)}</span>` },
    { label: "Sztuk", num: true, render: (p) => p.qty.toLocaleString("pl-PL", { maximumFractionDigits: 6 }) },
    { label: "Wartość (PLN)", num: true, render: (p) => fmt(p.value, 0) },
    { label: "Udział w wartości", num: true, render: (p) => hShare(p.share) },
    { label: "Udział w ryzyku", num: true, render: (p) => hShare(p.risk_share) },
    { label: "Notowanie z", render: (p) => p.last || "brak" },
    { label: "", render: (p) => `<button class="btn ghost sm" data-remove="${hEsc(p.symbol)}">Usuń</button>` },
  ], d.positions);
  $$("#holdingTable [data-remove]").forEach((b) => (b.onclick = () => removeHolding(b.dataset.remove)));
  table($("#holdingDrivers"), [
    { label: "Gdy", render: (x) => `${x.driver} ${x.move}` },
    { label: "Portfel zmieniał się o", num: true, render: (x) => `<span class="${sign(x.effect)}">${pct(x.effect * 100)}</span>` },
    { label: "W złotych", num: true, render: (x) => `<span class="${sign(x.effect)}">${fmt(x.effect * d.total, 0)}</span>` },
  ], r ? r.drivers : []);
  if (r && !r.drivers.length) $("#holdingDrivers").innerHTML = '<tbody><tr><td class="muted">Brak wyraźnej zależności od miedzi, ropy, złota, walut i obligacji USA.</td></tr></tbody>';
}

async function loadHoldings() {
  renderHoldings(await api("/api/holdings"));
}

async function removeHolding(symbol) {
  if (!confirm(`Usunąć ${symbol} z listy?`)) return;
  await api(`/api/holdings/${encodeURIComponent(symbol)}`, { method: "DELETE" });
  await loadHoldings();
}

$("#holdingForm").onsubmit = async (e) => {
  e.preventDefault();
  const button = e.target.querySelector("button");
  button.disabled = true;
  try {
    const qty = hNumber($("#holdingQty").value);
    if (!(qty > 0)) throw new Error("podaj liczbę sztuk większą od zera");
    const got = await api("/api/holdings", { method: "POST", body: JSON.stringify({ symbol: $("#holdingSymbol").value.trim(), qty }) });
    toast(`Zapisano: ${got.symbol}, ${got.name} (${got.currency})`);
    e.target.reset();
    await loadHoldings();
  } catch (err) { toast(`Nie zapisano: ${err.message}`, true); }
  button.disabled = false;
};

$("#holdingSettings").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const cash = hNumber($("#holdingCash").value || 0);
    if (!(cash >= 0)) throw new Error("gotówka musi być liczbą");
    await api("/api/holdings/settings", { method: "POST", body: JSON.stringify({ cash, profile: $("#holdingProfile").value }) });
    await loadHoldings();
    toast("Zapisano");
  } catch (err) { toast(`Nie zapisano: ${err.message}`, true); }
};
