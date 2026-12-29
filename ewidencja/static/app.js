/* Ewidencja działalności nierejestrowanej. Bez zależności. Klawisze jak w MT940 Viewer i GNC kit (prawy Dvorak). */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const nf = new Intl.NumberFormat("pl-PL", { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: "always" });
const money = (c) => (c == null ? "—" : nf.format(c / 100));
const plain = (c) => (c / 100).toFixed(2).replace(".", ",");
const pl = (d) => (d ? `${d.slice(8, 10)}.${d.slice(5, 7)}.${d.slice(0, 4)}` : "");
const MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"];
const ROMAN = ["", "I", "II", "III", "IV"];

async function api(path, { method = "GET", json, body } = {}) {
  const res = await fetch(path, { method, credentials: "same-origin", headers: { "X-Requested-With": "ewidencja" },
    body: json ? JSON.stringify(json) : body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Błąd ${res.status}`);
  return data;
}
function toast(msg, err = false) {
  const el = document.createElement("div");
  el.className = "toast" + (err ? " err" : "");
  el.textContent = msg;
  $("#toasts").append(el);
  setTimeout(() => el.remove(), err ? 7000 : 3500);
}
const guard = (fn) => (...a) => Promise.resolve().then(() => fn(...a)).catch((e) => toast(e.message, true));

// ------------------------------------------------------------------ state
const S = { tab: "sales", year: null, st: null, ledger: null, costs: [], docs: [], quarter: 0, due: "", other: "", card: null };
const TABS = ["sales", "costs", "docs", "year", "duties"];

// ------------------------------------------------------------------ list
class List {
  constructor(table, cols, { open, empty, rowCls = () => "", foot }) {
    Object.assign(this, { table, cols, open, empty, rowCls, foot, rows: [], cursor: 0, trs: [] });
    table.addEventListener("click", (e) => {
      const tr = e.target.closest("tr[data-i]");
      if (!tr || e.target.closest("a")) return;
      this.set(+tr.dataset.i); this.open(this.rows[this.cursor]);
    });
  }
  render(rows) {
    this.rows = rows; this.cursor = Math.max(0, Math.min(this.cursor, rows.length - 1));
    const head = `<thead><tr>${this.cols.map((c) => `<th class="${c.cls || ""}" style="${c.w ? `width:${c.w}` : ""}">${c.label}</th>`).join("")}</tr></thead>`;
    const body = rows.length ? rows.map((r, i) => `<tr data-i="${i}" class="${this.rowCls(r)}" style="cursor:pointer">${this.cols.map((c) => `<td class="${c.cls || ""}">${c.html(r)}</td>`).join("")}</tr>`).join("")
      : `<tr><td colspan="${this.cols.length}" style="height:auto;white-space:normal">${this.empty()}</td></tr>`;
    this.table.innerHTML = head + `<tbody>${body}</tbody>`;
    this.trs = $$("tr[data-i]", this.table);
    this.table.classList.add("active-list");
    if (rows.length) this.trs[this.cursor].classList.add("cursor");
  }
  set(i) {
    if (!this.rows.length) return;
    this.trs[this.cursor]?.classList.remove("cursor");
    this.cursor = Math.max(0, Math.min(this.rows.length - 1, i));
    this.trs[this.cursor].classList.add("cursor");
    this.trs[this.cursor].scrollIntoView({ block: "nearest" });
  }
}

const saleState = (r) => r.voided_at ? `<span class="tag">unieważniona</span>`
  : r.type === "adj" ? (r.in_limit ? "" : `<span class="tag" title="Korekta z innego kwartału nie zmniejsza limitu">poza limitem</span>`)
  : r.due > 0 ? `<span class="tag due">do zapłaty ${money(r.due)}</span>` : `<span class="tag ok">zapłacona</span>`;
const sales = new List($("#sales-table"), [
  { label: "Lp.", cls: "lp", w: "52px", html: (r) => r.lp ?? "—" },
  { label: "Data", cls: "date", w: "106px", html: (r) => pl(r.date) },
  { label: "Opis", html: (r) => (r.type === "adj" ? `${esc(r.kind[0].toUpperCase() + r.kind.slice(1))}: ` : "") + esc(r.description) },
  { label: "Klient", cls: "col-opt", w: "17%", html: (r) => esc(r.client) || `<span class="sub">—</span>` },
  { label: "Dokument", cls: "col-opt sub", w: "116px", html: (r) => esc(r.docs) },
  { label: "Zapłata", cls: "state col-opt", w: "160px", html: saleState },
  { label: "Kwota", cls: "amt", w: "112px", html: (r) => `<span class="${r.amount < 0 ? "neg" : ""}">${money(r.amount)}</span>` },
  { label: "Suma kwartału", cls: "amt col-opt", w: "124px", html: (r) => `<span class="muted">${money(r.run_q)}</span>` },
], {
  open: (r) => openCard(r.sale_id),
  rowCls: (r) => (r.voided_at ? "void" : r.type === "adj" ? "adj" : ""),
  empty: () => S.ledger.rows.length ? `<div class="empty"><h2>Nic nie pasuje do filtrów</h2><p>Wyczyść filtry klawiszem <kbd>r</kbd>.</p></div>`
    : `<div class="empty"><h2>Brak sprzedaży w ${S.year} r.</h2><p>Wpisuj sprzedaż tego samego dnia. Limit i sumy policzą się same.</p><button class="btn primary" data-new>Dodaj sprzedaż</button></div>`,
});
const costs = new List($("#costs-table"), [
  { label: "Zapłacono", cls: "date", w: "106px", html: (r) => pl(r.date) },
  { label: "Sprzedawca", w: "24%", html: (r) => esc(r.vendor) },
  { label: "Opis", cls: "col-opt", html: (r) => esc(r.description) || `<span class="sub">—</span>` },
  { label: "Kategoria", cls: "col-opt sub", w: "170px", html: (r) => esc(r.category) },
  { label: "Dowód", cls: "state col-opt", w: "190px", html: (r) => (r.files.length ? `<span class="tag ok">plik</span> ` : `<span class="tag due">brak pliku</span> `) + (r.foreign_service ? `<span class="tag">import usług</span>` : "") },
  { label: "Kwota", cls: "amt", w: "116px", html: (r) => money(r.amount) },
], {
  open: (r) => costForm(r),
  empty: () => `<div class="empty"><h2>${S.costs.length ? "Nic nie pasuje" : `Brak kosztów w ${S.year} r.`}</h2><p>Koszt obniża podatek, gdy jest zapłacony i masz na niego dowód zakupu.</p><button class="btn primary" data-new>Dodaj koszt</button></div>`,
});
const KIND = { rachunek: "Rachunek", faktura: "Faktura", ksef: "Faktura w KSeF" };
const docs = new List($("#docs-table"), [
  { label: "Numer", w: "24%", html: (r) => esc(r.number) },
  { label: "Rodzaj", cls: "sub col-opt", w: "140px", html: (r) => KIND[r.kind] },
  { label: "Wystawiono", cls: "date", w: "110px", html: (r) => pl(r.issued) },
  { label: "Klient", cls: "col-opt", html: (r) => esc(r.client) },
  { label: "", cls: "state col-opt", w: "110px", html: (r) => (r.cancelled_at ? `<span class="tag">anulowany</span>` : "") },
  { label: "Kwota", cls: "amt", w: "116px", html: (r) => money(r.amount) },
], {
  open: (r) => openCard(r.sale_id), rowCls: (r) => (r.cancelled_at ? "void" : ""),
  empty: () => `<div class="empty"><h2>Brak dokumentów w ${S.year} r.</h2><p>Rachunek lub fakturę wystawiasz, gdy klient o to poprosi.</p></div>`,
});
const LISTS = { sales, costs, docs };

// ------------------------------------------------------------------ views
const gauge = (used, limit, label, crossed) => {
  const p = limit ? used / limit : 0;
  return `<div class="gauge"><div class="split-bar"><span class="fill ${crossed || p > 1 ? "bad" : p >= .8 ? "warn" : ""}" style="width:${Math.max(0, Math.min(100, p * 100))}%"></span></div>
    <div class="split-legend"><span>${label} <b>${money(used)}</b></span><span>z ${money(limit)}</span></div></div>`;
};
function heroQuarter() {
  if (S.quarter) return S.quarter;
  return +S.st.today.slice(0, 4) === S.year ? Math.ceil(+S.st.today.slice(5, 7) / 3) : +S.st.today.slice(0, 4) > S.year ? 4 : 1;
}
function renderHero() {
  const q = S.ledger.quarters[heroQuarter() - 1], k = S.ledger.register, name = `${ROMAN[q.quarter]} kwartał ${S.year}`;
  $("#hero").innerHTML = (q.limit == null
    ? `<div><div class="balance">${money(q.used)}<small>zł</small></div><div class="label">Sprzedaż, ${name}</div></div><p class="muted" style="margin:0">Limit kwartalny liczę od 2026 r., gdy znana jest płaca minimalna (Ustawienia).</p>`
    : `<div><div class="balance ${q.crossed ? "neg" : ""}">${money(Math.abs(q.left))}<small>zł</small></div><div class="label">${q.left < 0 ? "Ponad limit" : "Zostało do limitu"}, ${name}</div></div>
       ${gauge(q.used, q.limit, "Sprzedaż w kwartale", q.crossed)}`) + gauge(k.used, k.limit, "Osoby prywatne, próg kasy", k.crossed && k.other);
}
function renderSales() {
  renderHero();
  const q = $("#sales-q").value.trim().toLowerCase();
  sales.render(S.ledger.rows.filter((r) => (!S.quarter || r.quarter === S.quarter) && (!S.due || r.due > 0) &&
    (!q || [r.description, r.client, r.docs, r.note, plain(r.amount)].join(" ").toLowerCase().includes(q))).reverse());
}
function renderCosts() {
  const q = $("#costs-q").value.trim().toLowerCase();
  const rows = S.costs.filter((r) => !q || [r.vendor, r.description, r.category, r.doc_no, plain(r.amount)].join(" ").toLowerCase().includes(q)).reverse();
  $("#costs-sum").textContent = rows.length ? `Razem ${money(rows.reduce((a, r) => a + r.amount, 0))} zł` : "";
  costs.render(rows);
}
async function renderYear() {
  const y = await api(`/api/year?year=${S.year}&other=${encodeURIComponent(S.other)}`);
  $("#year-page").innerHTML = `
    <h2>PIT-36 za ${y.year}, działalność nierejestrowana</h2>
    <div class="pit"><div><div class="v">${money(y.revenue)}</div><div class="l">Przychód (otrzymane pieniądze)</div></div>
      <div><div class="v">${money(y.costs)}</div><div class="l">Koszty (zapłacone)</div></div>
      <div><div class="v ${y.income < 0 ? "neg" : ""}">${money(y.income)}</div><div class="l">${y.income < 0 ? "Strata" : "Dochód"}</div></div></div>
    <form class="estimate" id="estimate"><label for="other">Inne dochody w roku, np. z etatu</label><input id="other" inputmode="decimal" value="${esc(S.other)}" placeholder="0,00"><button class="btn">Przelicz</button>
      <span>Szacowany podatek od działalności: <b class="num">${money(y.tax)} zł</b></span></form>
    <p class="muted">Szacunek według skali 12% i 32% z kwotą wolną 30 000 zł, bez ulg i wspólnego rozliczenia. Termin zeznania i zapłaty: ${pl(y.pit_deadline)}. Ewidencję i dowody za ${y.year} r. trzymaj co najmniej do ${pl(y.keep_until)}.</p>
    <h2>Kwartały</h2>
    <table class="ledger"><thead><tr><th>Kwartał</th><th class="amt">Sprzedaż należna</th><th class="amt">Limit</th><th class="amt">Zostało</th><th class="col-opt"></th></tr></thead><tbody>
      ${y.quarters.map((q) => `<tr><td>${ROMAN[q.quarter]}</td><td class="amt">${money(q.used)}</td><td class="amt">${money(q.limit)}</td><td class="amt ${q.left < 0 ? "neg" : ""}">${money(q.left)}</td><td class="col-opt">${q.crossed ? `<span class="tag bad">przekroczony ${pl(q.crossed)}</span>` : ""}</td></tr>`).join("")}</tbody></table>
    <h2>Miesiące</h2>
    <table class="ledger"><thead><tr><th>Miesiąc</th><th class="amt">Sprzedaż należna</th><th class="amt">Otrzymano</th><th class="amt">Koszty</th><th class="amt col-opt">Dochód do PIT</th></tr></thead><tbody>
      ${y.months.map((m, i) => `<tr><td>${MONTHS[i]}</td><td class="amt">${money(m.due)}</td><td class="amt">${money(m.received)}</td><td class="amt">${money(m.costs)}</td><td class="amt col-opt">${money(m.received - m.costs)}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td>Razem</td><td class="amt">${money(y.due)}</td><td class="amt">${money(y.revenue)}</td><td class="amt">${money(y.costs)}</td><td class="amt col-opt">${money(y.income)}</td></tr></tfoot></table>
    <h2>Pliki dla księgowej i kopia zapasowa</h2>
    <div class="actions" style="margin-top:8px"><a class="btn" href="/druk/ewidencja?year=${S.year}" target="_blank" rel="noopener">Ewidencja do druku</a>
      <a class="btn" download href="/api/export/ewidencja.csv?year=${S.year}">Ewidencja CSV</a><a class="btn" download href="/api/export/wplaty.csv?year=${S.year}">Wpłaty CSV</a>
      <a class="btn" download href="/api/export/koszty.csv?year=${S.year}">Koszty CSV</a><a class="btn" download href="/api/backup">Kopia całej bazy</a></div>`;
}
async function renderDuties() {
  const groups = await api("/api/duties");
  $("#duties-page").innerHTML = `<p class="muted" style="margin-top:0">Stan przepisów: 29.12.2026. Zielona kropka oznacza, że aplikacja to liczy lub pomaga tego dopilnować. Resztę odhacz po sprawdzeniu. To nie jest porada podatkowa.</p>` +
    groups.map((g) => `<h2>${esc(g.group)}</h2>` + g.items.map((d) => `<div class="duty">
      ${d.who === "app" ? `<span class="dot" title="Pilnuje aplikacja"></span>` : `<input type="checkbox" id="d-${d.id}" data-duty="${d.id}" ${d.done_at ? "checked" : ""}>`}
      <h3><label for="d-${d.id}">${esc(d.title)}</label></h3><span class="who">${d.done_at ? `sprawdzone ${pl(d.done_at)}` : ""}</span>
      <p>${esc(d.text)}${d.url ? ` <a href="${esc(d.url)}" target="_blank" rel="noopener noreferrer">Źródło</a>` : ""}</p></div>`).join("")).join("");
}

// ------------------------------------------------------------------ load
async function load() {
  S.st = await api("/api/state");
  S.year ??= +S.st.today.slice(0, 4);
  const years = [...new Set([...S.st.years, S.year])].sort((a, b) => b - a);
  $("#year").innerHTML = years.map((y) => `<option ${y === S.year ? "selected" : ""}>${y}</option>`).join("");
  const al = [...S.st.alerts];
  $("#alerts").innerHTML = al.map((a) => `<div class="alert ${a.level === "bad" ? "bad" : ""}"><b>${esc(a.title)}</b><span>${esc(a.text)}</span></div>`).join("");
  [S.ledger, S.costs, S.docs] = await Promise.all(["ledger", "costs", "documents"].map((x) => api(`/api/${x}?year=${S.year}`)));
  $("#sales-print").href = `/druk/ewidencja?year=${S.year}`;
  $("#sales-csv").href = `/api/export/ewidencja.csv?year=${S.year}`;
  $("#costs-csv").href = `/api/export/koszty.csv?year=${S.year}`;
  renderSales(); renderCosts(); docs.render([...S.docs].reverse());
  if (S.tab === "year") await renderYear();
  if (S.tab === "duties") await renderDuties();
  if (S.card) await openCard(S.card.id);
}
function route() {
  const t = location.hash.slice(2);
  S.tab = TABS.includes(t) ? t : "sales";
  TABS.forEach((x) => { $(`#view-${x}`).hidden = x !== S.tab; });
  $$(".tabs a").forEach((a) => { a.classList.toggle("active", a.dataset.tab === S.tab); a.toggleAttribute("aria-current", a.dataset.tab === S.tab); });
  closeCard(); renderKeys();
  if (S.st && S.tab === "year") guard(renderYear)();
  if (S.st && S.tab === "duties") guard(renderDuties)();
}

// ------------------------------------------------------------------ dialogs
const modal = $("#modal");
let onSubmit = null;
function dialog({ title, body, submit, onsubmit, extra = "", ready }) {
  onSubmit = onsubmit;
  modal.innerHTML = `<form class="dlg" novalidate><header><h2>${esc(title)}</h2><button type="button" class="btn ghost square" data-close aria-label="Zamknij">✕</button></header>
    <div class="body">${body}<p class="form-err" role="alert"></p></div>
    <footer>${extra}<span style="flex:1"></span><button type="button" class="btn ghost" data-close>${submit ? "Anuluj" : "Zamknij"}</button>${submit ? `<button class="btn primary">${esc(submit)}</button>` : ""}</footer></form>`;
  if (!modal.open) modal.showModal();
  ready?.(modal);
  ($("[data-first]", modal) || $("input,select,button.primary", modal))?.focus();
}
modal.addEventListener("click", (e) => { if (e.target === modal && !onSubmit || e.target.closest("[data-close]")) modal.close(); });
modal.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!onSubmit) return modal.close();
  const btn = $("button.primary", modal);
  btn.disabled = true;
  const form = e.target, obj = Object.fromEntries(new FormData(form));
  $$("input[type=checkbox]", form).forEach((c) => { obj[c.name] = c.checked; });
  try { const msg = await onSubmit(obj, form); modal.close(); if (msg) toast(msg); await load(); }
  catch (err) { $(".form-err", modal).textContent = err.message; btn.disabled = false; }
});
modal.addEventListener("keydown", (e) => { if (!onSubmit && ["e", "q", "?"].includes(e.key)) { e.preventDefault(); modal.close(); } });

const F = (label, name, val = "", attrs = "", cls = "") => `<label class="${cls}">${label}<input name="${name}" value="${esc(val)}" ${attrs}></label>`;
const D = (label, name, val) => F(label, name, val, `type="date" max="${S.st.today}"`);
const opts = (list, cur) => list.map((o) => { const [v, l] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(l)}</option>`; }).join("");
const Sel = (label, name, list, cur, cls = "") => `<label class="${cls}">${label}<select name="${name}">${opts(list, cur)}</select></label>`;

const sellerField = () => (S.st.settings.seller_name ? "" : F("Twoje imię i nazwisko (na dokumencie)", "seller_name", "", "", "full"));
const ksefOnly = (type) => type === "firm" && S.st.today >= S.st.ksef_from;

function saleForm(s, wantDoc = "") {
  const clients = [...new Map(S.ledger.rows.filter((r) => r.client).map((r) => [r.client, r])).keys()];
  const titles = [...new Set([...S.st.services, ...S.ledger.rows.map((r) => r.description)])];
  dialog({
    title: s ? "Popraw sprzedaż" : "Nowa sprzedaż", submit: "Zapisz",
    body: `<div class="form">${D("Data sprzedaży lub zaliczki", "date", s?.date || S.st.today)}
      ${F("Kwota (zł)", "amount", s ? plain(s.amount) : "", `inputmode="decimal" autocomplete="off" data-first`)}
      ${F("Co sprzedano", "description", s?.description, `list="dl-t" autocomplete="off"`, "full")}
      <label class="check full"><input type="checkbox" name="goods" ${s?.goods ? "checked" : ""}> To towar, nie usługa (np. kamień, talizman)</label>
      ${F("Klient (nazwisko lub nazwa)", "client", s?.client, `list="dl-c" autocomplete="off"`)}
      ${Sel("Rodzaj klienta", "client_type", [["person", "Osoba prywatna"], ["firm", "Firma"]], s?.client_type)}
      <div class="full" id="firm" hidden><div class="form">${F("NIP klienta", "client_nip", s?.client_nip, `inputmode="numeric"`)}<p class="hint">Od 1.01.2027 fakturę dla firmy wystawia się w KSeF.</p></div></div>
      ${F("Adres klienta (tylko jeśli ma być na dokumencie)", "client_address", s?.client_address, "", "full")}
      ${s ? "" : `<label class="check"><input type="checkbox" name="paid" checked> Zapłacono od razu</label>${Sel("Metoda", "method", S.st.methods)}
        <div class="full" id="new-doc">${Sel("Dokument", "document", [["", "Bez dokumentu"], ["rachunek", "Wystaw rachunek"], ["faktura", "Wystaw fakturę (zwolnienie z VAT)"]], wantDoc)}</div>
        <div class="full" id="seller" hidden>${sellerField()}</div>`}
      <label class="full">Uwagi<textarea name="note">${esc(s?.note)}</textarea></label></div>
      <datalist id="dl-c">${opts(clients)}</datalist><datalist id="dl-t">${opts(titles)}</datalist>`,
    ready: (m) => { const t = $("[name=client_type]", m), dc = $("[name=document]", m), f = () => {
      $("#firm", m).hidden = t.value !== "firm";
      if (s) return;
      $("#new-doc", m).hidden = ksefOnly(t.value);
      if (ksefOnly(t.value)) dc.value = "";
      $("#seller", m).hidden = !dc.value;
    }; t.onchange = f; if (dc) dc.onchange = f; f(); },
    onsubmit: async (o) => {
      const r = await api(s ? `/api/sales/${s.id}` : "/api/sales", { method: s ? "PUT" : "POST", json: o });
      if (!s) S.year = +o.date.slice(0, 4);
      if (o.document) S.card = { id: r.id };   // po zapisie otwórz kartę z przyciskiem druku
      return s ? "Poprawiono" : o.document ? "Dodano sprzedaż i wystawiono dokument" : "Dodano sprzedaż";
    },
  });
}
function costForm(c) {
  dialog({
    title: c ? "Koszt" : "Nowy koszt", submit: "Zapisz",
    extra: c ? `<button type="button" class="btn danger" id="cost-del">Usuń</button>` : "",
    body: `<div class="form">${D("Data zapłaty", "date", c?.date || S.st.today)}
      ${F("Kwota (zł)", "amount", c ? plain(c.amount) : "", `inputmode="decimal" autocomplete="off" data-first`)}
      ${F("Sprzedawca", "vendor", c?.vendor)}${F("Numer faktury lub rachunku", "doc_no", c?.doc_no)}
      ${Sel("Kategoria", "category", S.st.categories, c?.category)}${F("Opis", "description", c?.description)}
      <label class="check full"><input type="checkbox" name="foreign_service" ${c?.foreign_service ? "checked" : ""}> Usługa od firmy z zagranicy (np. reklamy Meta, Google)</label>
      <p class="hint">Zaznaczenie włącza przypomnienie o VAT-9M. Zapłacony VAT od importu usług dodaj jako osobny koszt.</p>
      <label class="full">Dowód zakupu (PDF lub zdjęcie, do 10 MB)<input type="file" name="files" multiple accept=".pdf,.png,.jpg,.jpeg,.webp,.xml" style="height:auto;padding:7px"></label>
      <div class="full">${(c?.files || []).map((f) => `<div class="line"><a class="grow" style="color:var(--accent)" href="/api/files/${f.id}" target="_blank" rel="noopener">${esc(f.name)}</a><button type="button" class="btn ghost" data-delfile="${f.id}">Usuń plik</button></div>`).join("")}</div></div>`,
    ready: (m) => {
      $("#cost-del", m)?.addEventListener("click", guard(async () => {
        if (!confirm("Usunąć ten koszt razem z załącznikami?")) return;
        await api(`/api/costs/${c.id}`, { method: "DELETE" }); modal.close(); toast("Usunięto koszt"); await load();
      }));
      $$("[data-delfile]", m).forEach((b) => b.addEventListener("click", guard(async () => {
        if (!confirm("Usunąć plik?")) return;
        await api(`/api/files/${b.dataset.delfile}`, { method: "DELETE" }); b.closest(".line").remove(); await load();
      })));
    },
    onsubmit: async (o, form) => {
      const files = [...form.elements.files.files];
      if (files.some((f) => f.size > 10485760)) throw new Error("Plik jest większy niż 10 MB.");
      delete o.files;
      const id = c ? c.id : (await api("/api/costs", { method: "POST", json: o })).id;
      if (c) await api(`/api/costs/${id}`, { method: "PUT", json: o });
      c ??= { id, files: [] };   // ponowna próba po błędzie wysyłki pliku nie doda kosztu drugi raz
      for (const f of files) await api(`/api/costs/${id}/files?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
      S.year = +o.date.slice(0, 4);
      return "Zapisano koszt";
    },
  });
}
function settingsForm() {
  const s = S.st.settings, ys = [...new Set([...Object.keys(s.wages), String(+S.st.today.slice(0, 4) + 1)])].sort();
  dialog({
    title: "Ustawienia", submit: "Zapisz",
    body: `<div class="form"><h3>Dane na dokumentach</h3>${F("Imię i nazwisko", "seller_name", s.seller_name)}${F("Kontakt (nieobowiązkowo)", "seller_contact", s.seller_contact)}
      ${F("Adres (nieobowiązkowo)", "seller_address", s.seller_address, "", "full")}${F("NIP, jeśli masz", "seller_nip", s.seller_nip, `inputmode="numeric"`)}${F("Rachunek bankowy (nieobowiązkowo)", "seller_account", s.seller_account)}
      <h3>Limity</h3>${F("Początek sprzedaży", "start_date", s.start_date, `type="date"`)}<p class="hint">W roku rozpoczęcia próg kasy fiskalnej liczy się proporcjonalnie do dni.</p>
      ${ys.map((y) => F(`Płaca minimalna ${y} (zł, od 1 stycznia)`, `wage-${y}`, s.wages[y] ? plain(s.wages[y]) : "", `inputmode="decimal"`)).join("")}
      <label class="check full"><input type="checkbox" name="unemployed" ${s.unemployed ? "checked" : ""}> Mam status osoby bezrobotnej (pilnuj limitu miesięcznego)</label></div>`,
    onsubmit: async (o) => {
      o.wages = {};
      ys.forEach((y) => { o.wages[y] = o[`wage-${y}`]; delete o[`wage-${y}`]; });
      await api("/api/settings", { method: "PUT", json: o });
      return "Zapisano ustawienia";
    },
  });
}

// ------------------------------------------------------------------ sale card
const HIST = { sales: "sprzedaż", payments: "wpłatę", adjustments: "korektę", documents: "dokument" };
async function openCard(id) {
  const s = await api(`/api/sales/${id}`), el = $("#card"), live = !s.voided_at;
  S.card = s;
  const doc = s.documents.find((d) => !d.cancelled_at);
  el.innerHTML = `<div class="card-head"><h1>${esc(s.description)}</h1><button class="btn ghost square close" data-a="close" aria-label="Zamknij (e)">✕</button>
      <div class="card-meta"><span>${pl(s.date)}, ${esc(s.client) || "bez nazwy klienta"}${s.client_type === "firm" ? `, firma${s.client_nip ? ` (NIP ${s.client_nip})` : ""}` : ""}${s.goods ? ", towar" : ""}</span>${s.note ? `<span>${esc(s.note)}</span>` : ""}
      ${live ? "" : `<span class="neg">Unieważniona: ${esc(s.void_reason)}</span>`}</div></div>
    <div class="ledger-balance"><div class="balance">${money(s.amount - s.adjusted)}<small>zł</small></div><div class="balance-label">${s.adjusted ? `po korektach, pierwotnie ${money(s.amount)}` : "kwota sprzedaży"}</div>
      <div class="split"><div class="split-legend"><span>Zapłacono <b>${money(s.paid)}</b></span><span>Zostało <b class="${s.due > 0 ? "neg" : ""}">${money(s.due)}</b></span></div></div></div>
    <div class="sale-body">
      <h2>Wpłaty ${live && s.due > 0 ? `<button class="btn" data-a="pay">Dodaj wpłatę <kbd>p</kbd></button>` : ""}</h2>
      ${s.payments.map((p) => `<div class="line"><span>${pl(p.date)}</span><span class="grow muted">${p.amount < 0 ? "zwrot pieniędzy, " : ""}${esc(p.method)}</span><b>${money(p.amount)}</b>${live && p.amount > 0 ? `<button class="btn ghost" data-delpay="${p.id}">Usuń</button>` : ""}</div>`).join("") || `<p class="muted">Brak wpłat. Do limitu ta sprzedaż i tak się liczy, do PIT dopiero po zapłacie.</p>`}
      <h2>Zwroty i bonifikaty ${live && s.adjusted < s.amount ? `<button class="btn" data-a="adj">Dodaj korektę <kbd>c</kbd></button>` : ""}</h2>
      ${s.adjustments.map((a) => `<div class="line"><span>${pl(a.date)}</span><span class="grow muted">${esc(a.kind)}${a.note ? `, ${esc(a.note)}` : ""}</span><b class="neg">−${money(a.amount)}</b></div>`).join("") || `<p class="muted">Brak.</p>`}
      <h2>Dokument ${live && !doc ? `<button class="btn" data-a="doc">Wystaw <kbd>w</kbd></button>` : ""}</h2>
      ${s.documents.map((d) => `<div class="line"><span class="grow">${KIND[d.kind]} ${esc(d.number)} <span class="muted">${pl(d.issued)}</span>${d.cancelled_at ? ` <span class="tag">anulowany</span>` : ""}</span>
        ${d.kind === "ksef" ? "" : `<a class="btn" href="/druk/dokument/${d.id}" target="_blank" rel="noopener">Drukuj / PDF</a>`}${d.cancelled_at ? "" : `<button class="btn ghost" data-canceldoc="${d.id}">Anuluj</button>`}</div>`).join("") || `<p class="muted">Nie wystawiono. Potrzebny dopiero, gdy klient poprosi.</p>`}
      ${live ? `<div class="actions"><button class="btn" data-a="edit">Popraw <kbd>i</kbd></button><button class="btn danger" data-a="void">Unieważnij <kbd>k</kbd></button></div>` : ""}
      <h2>Historia zmian</h2>${s.history.map((h) => `<div class="line muted"><span>${pl(h.ts)} ${h.ts.slice(11, 16)}</span><span class="grow">${h.action} ${HIST[h.entity] || h.entity}</span></div>`).join("")}
    </div>`;
  el.hidden = $("#scrim").hidden = false;
  renderKeys();
}
function closeCard() { S.card = null; $("#card").hidden = $("#scrim").hidden = true; renderKeys(); }
const post = (path, msg) => async (o) => { await api(path, { method: "POST", json: o }); return msg; };
const cardActions = {
  close: closeCard,
  edit: () => saleForm(S.card),
  pay: () => S.card.due > 0 && dialog({ title: "Wpłata", submit: "Zapisz", onsubmit: post(`/api/sales/${S.card.id}/payments`, "Zapisano wpłatę"),
    body: `<div class="form">${F("Kwota (zł)", "amount", plain(S.card.due), `inputmode="decimal" data-first`)}${D("Data zapłaty", "date", S.st.today)}${Sel("Metoda", "method", S.st.methods)}</div>` }),
  adj: () => dialog({ title: "Zwrot lub bonifikata", submit: "Zapisz", onsubmit: post(`/api/sales/${S.card.id}/adjustments`, "Zapisano korektę"),
    body: `<div class="form">${Sel("Rodzaj", "kind", S.st.adj_kinds)}${F("O ile zmniejszyć (zł)", "amount", "", `inputmode="decimal" data-first`)}${D("Data", "date", S.st.today)}${Sel("Metoda zwrotu pieniędzy", "method", S.st.methods)}${F("Powód", "note", "", "", "full")}
      <p class="hint">Jeśli klient zapłacił więcej, niż teraz się należy, różnica zapisze się jako zwrot pieniędzy z tą datą. Korekta z późniejszego kwartału nie zmniejsza limitu.</p>
      ${S.card.documents.some((d) => !d.cancelled_at) ? `<p class="hint">Do tej sprzedaży jest wystawiony dokument na starą kwotę. Po korekcie anuluj go i wystaw nowy. Fakturę w KSeF skoryguj w KSeF.</p>` : ""}</div>` }),
  void: () => dialog({ title: "Unieważnić sprzedaż?", submit: "Unieważnij", onsubmit: post(`/api/sales/${S.card.id}/void`, "Unieważniono"),
    body: `<div class="form">${F("Powód", "reason", "", "data-first", "full")}<p class="hint">Wpis zostanie w ewidencji przekreślony i przestanie się liczyć.</p></div>` }),
  doc: () => {
    const firm = S.card.client_type === "firm", ksef = ksefOnly(S.card.client_type);
    const kinds = [["rachunek", "Rachunek"], ["faktura", "Faktura (zwolnienie z VAT)"], ["ksef", "Numer faktury wystawionej w KSeF"]].filter(([k]) => (k === "ksef" ? firm : !ksef));
    dialog({ title: "Dokument", submit: ksef ? "Zapisz numer" : "Wystaw", onsubmit: post(`/api/sales/${S.card.id}/documents`, "Zapisano dokument"),
      body: `<div class="form">${Sel("Rodzaj", "kind", kinds)}${D("Data wystawienia", "issued", S.st.today)}<div class="full" id="ksef-no">${F("Numer KSeF", "number")}</div>
        ${F("Nabywca", "client", S.card.client, "", "full")}${F("Adres nabywcy", "client_address", S.card.client_address, "", "full")}${ksef ? "" : sellerField()}
        <p class="hint">${ksef ? "Fakturę dla firmy wystaw w KSeF, a tutaj zapisz nadany numer. Do KSeF potrzebny jest NIP." : "Numer nada się automatycznie. Dane sprzedawcy pochodzą z Ustawień."}</p></div>`,
      ready: (m) => { const k = $("[name=kind]", m), f = () => { $("#ksef-no", m).hidden = k.value !== "ksef"; }; k.onchange = f; f(); } });
  },
};
$("#card").addEventListener("click", guard(async (e) => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.a) return cardActions[b.dataset.a]();
  if (b.dataset.delpay && confirm("Usunąć wpłatę? Zostanie ślad w historii zmian.")) { await api(`/api/payments/${b.dataset.delpay}`, { method: "DELETE" }); await load(); }
  if (b.dataset.canceldoc && confirm("Anulować dokument? Numer nie zostanie użyty ponownie.")) { await api(`/api/documents/${b.dataset.canceldoc}/cancel`, { method: "POST", json: {} }); await load(); }
}));
$("#scrim").addEventListener("click", closeCard);

// ------------------------------------------------------------------ help & events
const KEYS = [["h t", "w dół, w górę"], ["Enter d", "otwórz"], ["e q", "zamknij kartę"], ["n", "dodaj sprzedaż (w Kosztach: koszt, w Dokumentach: rachunek lub fakturę)"], ["[ ]", "poprzednia, następna zakładka"], ["/", "szukaj"], ["r", "wyczyść filtry"],
  ["b", "następny kwartał"], ["-", "tylko niezapłacone"], ["g", "początek listy"], ["w", "eksport CSV (na karcie: wystaw dokument)"], ["p", "karta: wpłata"], ["c", "karta: zwrot lub bonifikata"], ["i", "karta: popraw"], ["k", "karta: unieważnij"], ["?", "ta lista"]];
const kbd = (k) => k.split(" ").map((x) => `<kbd>${esc(x)}</kbd>`).join(" ");
function help() {
  dialog({ title: "Klawisze", body: `<p class="muted">Jedną ręką, bez Shifta i Alta, tak jak w MT940 Viewer.</p><table class="keytable">${KEYS.map(([k, v]) => `<tr><td>${kbd(k)}</td><td>${v}</td></tr>`).join("")}</table>` });
}
function renderKeys() {
  const k = S.card ? [["p", "wpłata"], ["c", "korekta"], ["w", "dokument"], ["i", "popraw"], ["k", "unieważnij"], ["e", "zamknij"]]
    : [["h t", "ruch"], ["d", "otwórz"], ["n", "dodaj"], ["/", "szukaj"], ["b", "kwartał"], ["-", "niezapłacone"], ["w", "CSV"], ["[ ]", "zakładki"], ["?", "pomoc"]];
  $("#keys").innerHTML = k.map(([a, b]) => `<span>${kbd(a)} ${b}</span>`).join("");
}
function pickSale() {
  const rows = S.ledger.rows.filter((r) => r.type === "sale" && !r.voided_at && !r.docs).reverse();
  dialog({ title: "Rachunek lub faktura", body: `<p class="muted" style="margin-top:0">Wybierz sprzedaż z ${S.year} r. albo dodaj nową.</p>
      <button type="button" class="btn primary" data-pick="new">Nowa sprzedaż</button>
      <div style="margin-top:10px">${rows.map((r) => `<div class="line"><span>${pl(r.date)}</span><span class="grow">${esc(r.description)}<span class="muted">${r.client ? `, ${esc(r.client)}` : ""}</span></span><b>${money(r.amount)}</b><button type="button" class="btn" data-pick="${r.sale_id}">Wystaw</button></div>`).join("") || `<p class="muted">Każda sprzedaż w tym roku ma już dokument.</p>`}</div>`,
    ready: (m) => $$("[data-pick]", m).forEach((b) => b.addEventListener("click", guard(async () => {
      modal.close();
      if (b.dataset.pick === "new") return saleForm(null, "rachunek");
      await openCard(+b.dataset.pick); cardActions.doc();
    }))) });
}
const addNew = () => (S.tab === "costs" ? costForm() : S.tab === "docs" ? pickSale() : saleForm());
function setQuarter(q) { S.quarter = q; $$("#sales-quarter button").forEach((b) => b.setAttribute("aria-pressed", +b.dataset.v === q)); sales.cursor = 0; renderSales(); }
function setDue(v) { S.due = v; $$("#sales-due button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.v === v)); sales.cursor = 0; renderSales(); }

$("#sales-quarter").innerHTML = ["Rok", "I", "II", "III", "IV"].map((l, i) => `<button data-v="${i}" aria-pressed="${!i}">${l}</button>`).join("");
$("#sales-quarter").onclick = (e) => { const b = e.target.closest("button"); if (b) setQuarter(+b.dataset.v); };
$("#sales-due").onclick = (e) => { const b = e.target.closest("button"); if (b) setDue(b.dataset.v); };
$("#sales-q").oninput = renderSales;
$("#costs-q").oninput = renderCosts;
$("#year").onchange = guard((e) => { S.year = +e.target.value; e.target.blur(); return load(); });
$("#btn-new").onclick = () => S.st && addNew();
$("#docs-new").onclick = () => S.st && pickSale();
$("#btn-settings").onclick = () => S.st && settingsForm();
$("#btn-help").onclick = help;
$("main").addEventListener("click", (e) => { if (e.target.closest("[data-new]")) addNew(); });
$("#duties-page").addEventListener("change", guard(async (e) => {
  if (!e.target.dataset.duty) return;
  await api(`/api/duties/${e.target.dataset.duty}`, { method: "PUT", json: { done: e.target.checked } }); await renderDuties();
}));
$("#year-page").addEventListener("submit", guard(async (e) => { e.preventDefault(); S.other = $("#other").value.trim(); await renderYear(); }));

document.addEventListener("keydown", (e) => {
  if (modal.open || !S.st) return;
  const t = e.target;
  if (t.matches?.("input:not([type=checkbox]), textarea, select")) {
    if (e.key === "Escape" || (e.key === "Enter" && t.type === "search")) { e.preventDefault(); t.blur(); }
    return;
  }
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === "Enter" && t.closest?.("a, button")) return;
  const run = (fn) => { e.preventDefault(); guard(fn)(); };
  if (S.card) {
    const a = { e: "close", q: "close", Escape: "close", p: "pay", c: "adj", w: "doc", i: "edit", k: "void" }[e.key];
    if (a && (a === "close" || $(`#card [data-a=${a}]`))) run(cardActions[a]);
    return;
  }
  const l = LISTS[S.tab];
  const map = {
    h: () => l?.set(l.cursor + 1), ArrowDown: () => l?.set(l.cursor + 1), t: () => l?.set(l.cursor - 1), ArrowUp: () => l?.set(l.cursor - 1),
    g: () => l?.set(0), d: () => l?.rows.length && l.open(l.rows[l.cursor]), Enter: () => map.d(), n: addNew,
    "[": () => { location.hash = "#/" + TABS[(TABS.indexOf(S.tab) + 4) % 5]; }, "]": () => { location.hash = "#/" + TABS[(TABS.indexOf(S.tab) + 1) % 5]; },
    "/": () => $(`#${S.tab}-q`)?.focus(), "?": help,
    r: () => { $("#sales-q").value = $("#costs-q").value = ""; S.due = ""; setDue(""); setQuarter(0); renderCosts(); },
    b: () => S.tab === "sales" && setQuarter((S.quarter + 1) % 5), "-": () => S.tab === "sales" && setDue(S.due ? "" : "1"),
    w: () => (S.tab === "costs" ? $("#costs-csv") : $("#sales-csv")).click(),
  };
  if (Object.hasOwn(map, e.key) && (l || !["ArrowDown", "ArrowUp", "Enter"].includes(e.key))) run(map[e.key]);
});
window.addEventListener("hashchange", route);
route();
guard(load)();
