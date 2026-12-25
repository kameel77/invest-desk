/* Real money run by the GPW strategy: this month's orders, fills and the result against WIG. */
const sEsc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const sNumber = (t) => Number(String(t).replace(/\s/g, "").replace(",", "."));
const sPct = (v) => `${v > 0 ? "+" : ""}${fmt(v * 100, 0)}%`;
const sStat = (lab, val, sub) => `<div class="stat"><div class="lab">${lab}</div><div class="val">${val}</div><div class="sub">${sub}</div></div>`;
const sMoney = (v) => `<span class="${sign(v)}">${v > 0 ? "+" : ""}${fmt(v, 0)} PLN</span>`;
const sEmpty = (el, text) => { $(el).innerHTML = `<tbody><tr><td class="muted">${text}</td></tr></tbody>`; };

function renderStrategy(d) {
  table($("#strategyEvidence"), [
    { label: "Okres", render: (p) => p.label },
    { label: "Strategia", num: true, render: (p) => `<b>${sPct(p.strategy)}</b> (${sPct(p.strategy_mdd)})` },
    { label: "Średnia małych i średnich spółek", num: true, render: (p) => sPct(p.segment) },
    { label: "WIG", num: true, render: (p) => `${sPct(p.wig)} (${sPct(p.wig_mdd)})` },
  ], d.evidence.periods);
  $("#strategyVerdict").textContent = d.evidence.verdict;

  const shown = d.decision || (d.preview ? { ...d.preview, preview: true } : null);
  $("#strategyHint").textContent = !shown ? "" : shown.preview
    ? `podgląd na danych z ${shown.day}; prawdziwa decyzja zapadnie na początku miesiąca, więc jeszcze nic nie kupuj`
    : `na danych z ${shown.signal_date}, notowania do ${d.last_session}`;
  $("#strategyStats").innerHTML = shown ? [
    sStat("Trend WIG", shown.brake.trend ? '<span class="pos">w górę</span>' : '<span class="neg">w dół</span>', "wobec średniej z 10 miesięcy"),
    sStat("Udział akcji", `${fmt(shown.brake.share * 100, 0)}%`, "reszta w gotówce"),
    sStat("Prognoza wahań spółek", `${fmt(shown.brake.vol * 100, 0)}% rocznie`, "strategia celuje w najwyżej 16%"),
    sStat("Spółek", Object.keys(shown.names).length, Object.values(shown.names).map(sEsc).join(", ")),
  ].join("") : "";
  $("#strategyNotes").innerHTML = d.notes.map((n) => `<li>${sEsc(n)}</li>`).join("");

  const share = (v) => `${v > 0 ? "+" : ""}${fmt(v * 100, 1)}%`;
  table($("#strategyGuard"), [
    { label: "Warunek", render: (g) => g.label },
    { label: "Teraz", num: true, render: (g) => (g.value === null ? `<span class="muted">${sEsc(g.wait)}</span>` : share(g.value)) },
    { label: "Granica", num: true, render: (g) => share(g.limit) },
    { label: "", render: (g) => ({ ok: '<span class="pos">w normie</span>', stop: '<b class="neg">STOP</b>', wait: '<span class="muted">za wcześnie</span>' }[g.state]) },
  ], d.guard);

  const a = d.account;
  table($("#strategyOrders"), [
    { label: "Ruch", render: (o) => `<b class="${o.side === "kup" ? "pos" : "neg"}">${o.side}</b>` },
    { label: "Spółka", render: (o) => `<b>${sEsc(o.name)}</b> <span class="muted">${sEsc(o.company)}</span>` },
    { label: "Ostatni kurs", num: true, render: (o) => fmt(o.price) },
    { label: "Kwota (PLN)", num: true, render: (o) => fmt(o.amount, 0) },
    { label: "Rozłóż na", num: true, render: (o) => (o.days === null ? "brak obrotu" : o.days === 1 ? "1 sesję" : `${o.days} sesji`) },
    { label: "Sztuk", num: true, render: (o) => `<input class="cell-input" data-f="qty" value="${o.qty}" inputmode="numeric">` },
    { label: "Cena", num: true, render: (o) => `<input class="cell-input" data-f="price" value="${String(o.price).replace(".", ",")}" inputmode="decimal">` },
    { label: "Prowizja", num: true, render: () => '<input class="cell-input" data-f="fee" value="0" inputmode="decimal">' },
    { label: "", render: (o) => `<button class="btn sm" data-company="${sEsc(o.company)}" data-side="${o.side}">Wykonane</button>` },
  ], d.orders);
  $$("#strategyOrders [data-company]").forEach((b) => (b.onclick = () => recordFill(b)));
  if (!d.orders.length) {
    sEmpty("#strategyOrders", !d.decision ? "Zlecenia pojawią się po pierwszej decyzji, na początku miesiąca."
      : !d.decision.current ? "Brak zleceń: nie ma decyzji na ten miesiąc."
      : !(a && a.value > 0) ? "Wpisz niżej wpłatę, a pojawią się zlecenia dopasowane do kwoty."
      : d.guard.some((g) => g.state === "stop") ? "Zakupy wyłączone, bo przekroczony jest warunek przerwania."
      : "Nic do zrobienia. Portfel zgadza się z decyzją.");
  }

  $("#strategyAccount").innerHTML = a ? [
    sStat("Wartość", `${fmt(a.value, 0)} PLN`, `w tym gotówka ${fmt(a.cash, 0)}`),
    sStat("Wpłacone", `${fmt(a.paid, 0)} PLN`, "po odjęciu wypłat"),
    sStat("Wynik strategii", sMoney(a.gain), "przed podatkiem"),
    sStat("Te same wpłaty w WIG", a.wig_gain === null ? "—" : sMoney(a.wig_gain), "indeks, bez kosztów"),
  ].join("") : "";
  table($("#strategyPositions"), [
    { label: "Spółka", render: (p) => `<b>${sEsc(p.name)}</b>` },
    { label: "Sztuk", num: true, render: (p) => fmt(p.qty, 0) },
    { label: "Kurs", num: true, render: (p) => fmt(p.price) },
    { label: "Wartość (PLN)", num: true, render: (p) => fmt(p.value, 0) },
    { label: "Wynik na spółce", num: true, render: (p) => sMoney(p.result) },
    { label: "Notowanie z", render: (p) => p.date || "brak" },
  ], d.positions);
  if (!d.positions.length) sEmpty("#strategyPositions", "Brak akcji.");
  table($("#strategyLedger"), [
    { label: "Data", render: (r) => r.day },
    { label: "Wpis", render: (r) => (r.company ? `${r.qty > 0 ? "kupno" : "sprzedaż"} <b>${sEsc(r.name)}</b>, ${fmt(Math.abs(r.qty), 0)} szt. po ${fmt(r.price)}` : r.cash > 0 ? "wpłata" : "wypłata") },
    { label: "Prowizja", num: true, render: (r) => (r.company ? fmt(r.fee) : "") },
    { label: "Gotówka", num: true, render: (r) => fmt(r.cash) },
    { label: "", render: (r) => `<button class="btn ghost sm" data-entry="${r.id}">Usuń</button>` },
  ], d.ledger);
  $$("#strategyLedger [data-entry]").forEach((b) => (b.onclick = () => removeEntry(b.dataset.entry)));
  if (!d.ledger.length) sEmpty("#strategyLedger", "Brak wpisów.");
}

async function loadStrategy() {
  renderStrategy(await api("/api/strategy"));
}

async function recordFill(button) {
  const get = (f) => sNumber(button.closest("tr").querySelector(`[data-f="${f}"]`).value);
  const qty = get("qty"), price = get("price"), fee = get("fee");
  button.disabled = true;
  try {
    if (!Number.isInteger(qty) || qty <= 0 || !(price > 0) || !(fee >= 0)) throw new Error("sprawdź liczbę sztuk, cenę i prowizję");
    await api("/api/strategy/trade", { method: "POST", body: JSON.stringify({ company: button.dataset.company, qty: button.dataset.side === "kup" ? qty : -qty, price, fee }) });
    toast("Zapisano w dzienniku");
    await loadStrategy();
  } catch (err) { toast(`Nie zapisano: ${err.message}`, true); button.disabled = false; }
}

async function removeEntry(id) {
  if (!confirm("Usunąć ten wpis z dziennika?")) return;
  try {
    await api(`/api/strategy/entry/${id}`, { method: "DELETE" });
    await loadStrategy();
  } catch (err) { toast(`Nie usunięto: ${err.message}`, true); }
}

$("#strategyDeposit").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const amount = sNumber($("#strategyAmount").value);
    if (!amount) throw new Error("podaj kwotę");
    await api("/api/strategy/deposit", { method: "POST", body: JSON.stringify({ amount, day: $("#strategyDay").value || null }) });
    e.target.reset();
    toast("Zapisano");
    await loadStrategy();
  } catch (err) { toast(`Nie zapisano: ${err.message}`, true); }
};
