let SETTINGS = {};
let PRODUCTS_BY_NAME = {};
const ingredientsDetailModal = () => new bootstrap.Modal(document.getElementById("ingredientsDetailModal"));

function toISODate(d) { return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); }

async function init() {
  SETTINGS = await apiFetch("/api/settings");
  const products = await apiFetch("/api/products");
  products.forEach(p => { PRODUCTS_BY_NAME[p.name] = p; });

  const today = new Date();
  document.getElementById("range-start").value = toISODate(today);
  document.getElementById("range-end").value = toISODate(today);

  document.getElementById("btn-run-report").onclick = runReport;
  document.getElementById("btn-export-csv").onclick = exportCsv;
  document.querySelectorAll("#quick-range button").forEach(btn => {
    btn.addEventListener("click", () => {
      const days = parseInt(btn.dataset.days);
      const end = new Date();
      const start = new Date();
      start.setDate(start.getDate() - (days - 1));
      document.getElementById("range-start").value = toISODate(start);
      document.getElementById("range-end").value = toISODate(end);
      runReport();
    });
  });
  runReport();
}

async function runReport() {
  const start = document.getElementById("range-start").value;
  const end = document.getElementById("range-end").value;
  if (start && end && start > end) { showToast("La date de début doit précéder la date de fin.", "error"); return; }
  let data;
  try {
    data = await apiFetch(`/api/reports/summary?start=${start}&end=${end}`);
  } catch (e) { showToast(e.message, "error"); return; }

  document.getElementById("stat-ca").textContent = formatMoney(data.total_ca, SETTINGS.currency_symbol);
  document.getElementById("stat-nb").textContent = data.nb_ventes;
  document.getElementById("stat-avg").textContent = formatMoney(data.panier_moyen, SETTINGS.currency_symbol);
  document.getElementById("stat-margin").textContent =
    data.total_margin != null ? formatMoney(data.total_margin, SETTINGS.currency_symbol) : "—";

  renderCharts(data, start, end);

  document.getElementById("by-category").innerHTML = data.by_category.map(c =>
    `<tr><td>${escapeHtml(c.name)}</td><td class="text-end price">${formatMoney(c.total, SETTINGS.currency_symbol)}</td>
     <td class="text-end price">${c.margin != null ? formatMoney(c.margin, SETTINGS.currency_symbol) : '<span class="text-muted">—</span>'}</td></tr>`
  ).join("") || `<tr><td colspan="3" class="text-muted text-center">Aucune donnée</td></tr>`;

  document.getElementById("by-payment").innerHTML = data.by_payment.map(c =>
    `<tr><td>${escapeHtml(paymentLabel(c.name))}</td><td class="text-end price">${formatMoney(c.total, SETTINGS.currency_symbol)}</td></tr>`
  ).join("") || `<tr><td colspan="2" class="text-muted text-center">Aucune donnée</td></tr>`;

  document.getElementById("by-product").innerHTML = data.by_product.map(p => {
    const product = PRODUCTS_BY_NAME[p.name];
    const hasIngredients = product && product.ingredients && product.ingredients.length > 0;
    return `
    <tr>
      <td>${escapeHtml(p.name)} ${hasIngredients ? `<button type="button" class="btn btn-ghost-ink btn-sm py-0 px-1" data-ing-detail="${escapeHtml(p.name)}" title="Voir le détail du coût" aria-label="Voir le détail du coût">${ic("receipt", "ic-sm")}</button>` : ""}</td>
      <td class="text-end">${p.qty}</td>
      <td class="text-end price">${formatMoney(p.total, SETTINGS.currency_symbol)}</td>
      <td class="text-end">${p.cost != null ? formatMoney(p.cost, SETTINGS.currency_symbol) : '<span class="text-muted">—</span>'}</td>
      <td class="text-end price">${p.margin != null ? formatMoney(p.margin, SETTINGS.currency_symbol) : '<span class="text-muted">—</span>'}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="5" class="text-muted text-center">Aucune donnée</td></tr>`;

  document.querySelectorAll("[data-ing-detail]").forEach(btn => {
    btn.addEventListener("click", () => openIngredientsDetail(PRODUCTS_BY_NAME[btn.dataset.ingDetail]));
  });

  const byIngredient = data.by_ingredient || [];
  document.getElementById("by-ingredient").innerHTML = byIngredient.map(i => `
    <tr>
      <td>${escapeHtml(i.name)}</td>
      <td class="text-end mono">${formatQty(i.quantity)}${i.unit ? " " + escapeHtml(i.unit) : ""}</td>
      <td class="text-end price">${formatMoney(i.cost, SETTINGS.currency_symbol)}</td>
    </tr>`
  ).join("");
  document.getElementById("by-ingredient-empty").style.display = byIngredient.length === 0 ? "block" : "none";
}

// ------------------------------------------------------------------ charts --
// Petit moteur SVG maison (aucune dépendance). Couleurs = variables CSS (--c1..--c6),
// donc thème clair/sombre automatique. Chaque graphique a un résumé texte (aria-label)
// et, quand utile, un tableau de données repliable.
const SVGNS = "http://www.w3.org/2000/svg";
let LAST = null;
const cur = () => SETTINGS.currency_symbol || "€";
const money = v => formatMoney(v, cur());
const short = v => (Math.abs(v) >= 1000 ? (v / 1000).toFixed(1).replace(".", ",") + " k" : String(Math.round(v))) + " " + cur();
const MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const pct = (v, t) => t > 0 ? Math.round(v / t * 100) + " %" : "0 %";

function svgEl(name, attrs, text) {
  const e = document.createElementNS(SVGNS, name);
  for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
  if (text != null) e.textContent = text;
  return e;
}
function emptyChart(box, label) {
  box.innerHTML = emptyState("receipt", "Aucune vente", "Rien à tracer sur cette période.", "in-chart");
  box.removeAttribute("role"); box.removeAttribute("aria-label");
}
function niceMax(v) {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
}
function parseDay(s) { const [y, m, d] = s.split("-").map(Number); return Date.UTC(y, m - 1, d); }
function dayStr(ms) { return new Date(ms).toISOString().slice(0, 10); }
function dayLabel(s, withYear) { const [y, m, d] = s.split("-"); return `${+d} ${MONTHS[+m - 1]}${withYear ? " " + y : ""}`; }

function columnChart(box, bars, opt) {
  // bars: [{label, sub, value, aux}] ; opt: {fmtValue, ariaLabel, every}
  const W = Math.max(box.clientWidth, 240), H = opt.height || (W < 480 ? 200 : 250);
  const padL = 46, padR = 8, padT = 12, padB = 30;
  const iw = W - padL - padR, ih = H - padT - padB;
  const rawMax = Math.max(...bars.map(b => b.value));
  const max = opt.integer ? Math.max(4, Math.ceil(rawMax / 4) * 4) : niceMax(rawMax);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "chart-svg", "aria-hidden": "true", focusable: "false" });
  for (let i = 0; i <= 4; i++) {
    const y = padT + ih - ih * i / 4;
    svg.appendChild(svgEl("line", { x1: padL, x2: W - padR, y1: y, y2: y, class: i ? "ch-grid" : "ch-axis" }));
    svg.appendChild(svgEl("text", { x: padL - 6, y: y + 4, "text-anchor": "end", class: "ch-tick" }, opt.fmtTick(max * i / 4)));
  }
  const step = iw / bars.length, bw = Math.max(2, Math.min(step * 0.7, 56));
  const every = Math.max(1, Math.ceil(bars.length / Math.max(2, Math.floor(iw / (opt.labelW || 52)))));
  bars.forEach((b, i) => {
    const x = padL + step * i + (step - bw) / 2;
    const h = ih * b.value / max;
    if (b.value > 0) {
      const r = svgEl("rect", { x, y: padT + ih - h, width: bw, height: Math.max(h, 1), rx: Math.min(3, bw / 2), class: "ch-bar" });
      r.appendChild(svgEl("title", {}, `${b.title}: ${b.tip}`));
      svg.appendChild(r);
    }
    if (i % every === 0) svg.appendChild(svgEl("text", { x: padL + step * i + step / 2, y: H - 10, "text-anchor": "middle", class: "ch-tick" }, b.label));
  });
  box.innerHTML = "";
  box.setAttribute("role", "img");
  box.setAttribute("aria-label", opt.ariaLabel);
  box.appendChild(svg);
}

function hbars(box, rows, opt) {
  // rows: [{name, value, text, color}] — barres HTML (étiquettes qui passent à la ligne)
  const max = Math.max(...rows.map(r => r.value), 0.0001);
  box.removeAttribute("role"); box.removeAttribute("aria-label");
  box.innerHTML = `<ol class="hbars" aria-label="${escapeHtml(opt.ariaLabel)}">` + rows.map(r =>
    `<li><div class="hb-top"><span class="hb-name">${escapeHtml(r.name)}</span><span class="hb-val price">${escapeHtml(r.text)}</span></div>
     <div class="hb-track" aria-hidden="true"><span class="hb-fill" style="width:${Math.max(r.value / max * 100, 1.5).toFixed(1)}%;${r.color ? `background:${r.color}` : ""}"></span></div></li>`
  ).join("") + `</ol>`;
}

function donut(box, rows, total, ariaLabel) {
  const R = 54, C = 2 * Math.PI * R, GAP = rows.length > 1 ? 2 : 0;
  let off = 0;
  const segs = rows.map((r, i) => {
    const len = Math.max(C * r.value / total - GAP, 0.5);
    const el = `<circle cx="70" cy="70" r="${R}" fill="none" stroke="var(--c${(i % 6) + 1})" stroke-width="22" stroke-dasharray="${len.toFixed(2)} ${(C - len).toFixed(2)}" stroke-dashoffset="${(-off).toFixed(2)}" transform="rotate(-90 70 70)"><title>${escapeHtml(r.name)} : ${pct(r.value, total)}</title></circle>`;
    off += C * r.value / total;
    return el;
  }).join("");
  box.removeAttribute("role"); box.removeAttribute("aria-label");
  box.innerHTML = `<div class="donut-wrap">
    <svg viewBox="0 0 140 140" class="donut" role="img" aria-label="${escapeHtml(ariaLabel)}"><circle cx="70" cy="70" r="${R}" fill="none" stroke="var(--line)" stroke-width="22"/>${segs}
      <text x="70" y="68" text-anchor="middle" class="donut-n">${escapeHtml(short(total))}</text><text x="70" y="84" text-anchor="middle" class="ch-tick">total</text></svg>
    <ul class="legend">${rows.map((r, i) => `<li><span class="sw" style="background:var(--c${(i % 6) + 1})"></span><span class="lg-name">${escapeHtml(r.name)}</span><span class="lg-val price">${pct(r.value, total)}<span class="lg-abs"> · ${money(r.value)}</span></span></li>`).join("")}</ul></div>`;
}

function renderCharts(data, start, end) {
  LAST = { data, start, end };
  // --- Ventes par jour (jours locaux, jours sans vente = 0) ---
  const byDay = {}; data.by_day.forEach(d => { byDay[d.date] = d.total; });
  const counts = data.by_day_count || {};
  const s0 = parseDay(start), e0 = parseDay(end);
  const nDays = Math.round((e0 - s0) / 864e5) + 1;
  let bars = [], unit = "jour";
  if (nDays <= 92) {
    for (let t = s0; t <= e0; t += 864e5) {
      const k = dayStr(t), v = byDay[k] || 0;
      bars.push({ key: k, label: nDays <= 8 ? new Date(t).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", timeZone: "UTC" }) : dayLabel(k), title: dayLabel(k), value: v, tip: money(v), n: counts[k] || 0 });
    }
  } else {
    unit = "mois";
    const m = {}; const order = [];
    for (let t = s0; t <= e0; t += 864e5) { const k = dayStr(t).slice(0, 7); if (!(k in m)) { m[k] = { n: 0, v: 0 }; order.push(k); } }
    data.by_day.forEach(d => { const k = d.date.slice(0, 7); if (m[k]) { m[k].v += d.total; m[k].n += counts[d.date] || 0; } });
    bars = order.map(k => ({ key: k, label: MONTHS[+k.slice(5) - 1] + " " + k.slice(2, 4), title: `${MONTHS[+k.slice(5) - 1]} ${k.slice(0, 4)}`, value: m[k].v, tip: money(m[k].v), n: m[k].n }));
  }
  const dayBox = document.getElementById("ch-day");
  document.querySelectorAll(".chart-data").forEach(d => { d.hidden = !data.nb_ventes; });
  if (!data.nb_ventes) { emptyChart(dayBox); document.getElementById("ch-day-tbl").innerHTML = ""; }
  else {
    const best = bars.reduce((a, b) => b.value > a.value ? b : a, bars[0]);
    columnChart(dayBox, bars, { fmtTick: short, labelW: nDays <= 8 ? 60 : (nDays > 92 ? 64 : 56), ariaLabel: `Chiffre d'affaires par ${unit}, ${bars.length} ${unit === "jour" ? "jours" : "mois"} du ${dayLabel(start, nDays > 92)} au ${dayLabel(end, nDays > 92)}. Total ${money(data.total_ca)}. Meilleur ${unit} : ${best.title}, ${money(best.value)}.` });
    document.getElementById("ch-day-tbl").innerHTML = bars.map(b => `<tr><td>${escapeHtml(b.title)}</td><td class="text-end">${b.n}</td><td class="text-end price">${money(b.value)}</td></tr>`).join("");
  }

  // --- Catégories (part) ---
  const catBox = document.getElementById("ch-cat");
  const cats = data.by_category.filter(c => c.total > 0);
  if (!cats.length) emptyChart(catBox);
  else {
    let rows = cats.map(c => ({ name: c.name, value: c.total }));
    if (rows.length > 6) { const rest = rows.slice(5).reduce((s, r) => s + r.value, 0); rows = rows.slice(0, 5).concat([{ name: "Autres", value: rest }]); }
    const tot = rows.reduce((s, r) => s + r.value, 0);
    donut(catBox, rows, tot, "Part du chiffre d'affaires par catégorie : " + rows.map(r => `${r.name} ${pct(r.value, tot)}`).join(", "));
  }

  // --- Paiements ---
  const payBox = document.getElementById("ch-pay");
  const pays = data.by_payment.filter(p => p.total > 0).sort((a, b) => b.total - a.total);
  if (!pays.length) emptyChart(payBox);
  else {
    const tot = pays.reduce((s, p) => s + p.total, 0);
    hbars(payBox, pays.map((p, i) => ({ name: paymentLabel(p.name), value: p.total, text: `${money(p.total)} · ${pct(p.total, tot)}`, color: `var(--c${(i % 6) + 1})` })),
      { ariaLabel: "Total par moyen de paiement : " + pays.map(p => `${paymentLabel(p.name)} ${money(p.total)}`).join(", ") });
  }

  // --- Top produits ---
  const prodBox = document.getElementById("ch-prod");
  const prods = data.by_product.slice(0, 8);
  if (!prods.length) emptyChart(prodBox);
  else hbars(prodBox, prods.map(p => ({ name: p.name, value: p.total, text: `${money(p.total)} · ${p.qty}×` })),
    { ariaLabel: `${prods.length} produits les plus vendus par chiffre d'affaires : ` + prods.map(p => `${p.name} ${money(p.total)}`).join(", ") });

  // --- Heures de pointe (heure locale) ---
  const hourBox = document.getElementById("ch-hour");
  const hrs = data.by_hour || [];
  if (!hrs.length) { emptyChart(hourBox); document.getElementById("ch-hour-tbl").innerHTML = ""; }
  else {
    const lo = Math.min(...hrs.map(h => h.hour)), hi = Math.max(...hrs.map(h => h.hour));
    const map = {}; hrs.forEach(h => { map[h.hour] = h; });
    const hb = [];
    for (let h = lo; h <= hi; h++) { const x = map[h] || { count: 0, total: 0 }; hb.push({ label: h + " h", title: `${h} h – ${h + 1} h`, value: x.count, tip: `${x.count} vente${x.count > 1 ? "s" : ""}`, total: x.total, n: x.count }); }
    const peak = hb.reduce((a, b) => b.value > a.value ? b : a, hb[0]);
    columnChart(hourBox, hb, { integer: true, fmtTick: v => String(Math.round(v)), labelW: 36, ariaLabel: `Nombre de ventes par heure, de ${lo} h à ${hi + 1} h. Heure de pointe : ${peak.title}, ${peak.value} ventes.` });
    document.getElementById("ch-hour-tbl").innerHTML = hb.map(b => `<tr><td>${b.title}</td><td class="text-end">${b.n}</td><td class="text-end price">${money(b.total)}</td></tr>`).join("");
  }
}

let _rz;
if (window.ResizeObserver) {
  let lastW = 0;
  new ResizeObserver(es => {
    const w = Math.round(es[0].contentRect.width);
    if (w === lastW) return; lastW = w;
    clearTimeout(_rz); _rz = setTimeout(() => { if (LAST) renderCharts(LAST.data, LAST.start, LAST.end); }, 120);
  }).observe(document.querySelector(".main-content") || document.body);
}

function formatQty(v) {
  // Évite d'afficher des décimales inutiles (ex. "12" plutôt que "12.000")
  return Number(v % 1 === 0 ? v : v.toFixed(2)).toString();
}

function openIngredientsDetail(product) {
  if (!product) return;
  document.getElementById("idm-product-name").textContent = product.name;
  document.getElementById("idm-ingredients").innerHTML = product.ingredients.map(i =>
    `<div class="cr-line"><span>${formatQty(i.quantity)}${i.unit ? " " + escapeHtml(i.unit) : ""} — ${escapeHtml(i.name)}</span><span>${formatMoney(i.cost, SETTINGS.currency_symbol)}</span></div>`
  ).join("");
  const total = product.ingredients.reduce((s, i) => s + i.cost, 0);
  document.getElementById("idm-total").textContent = formatMoney(total, SETTINGS.currency_symbol);
  ingredientsDetailModal().show();
}

function exportCsv() {
  const start = document.getElementById("range-start").value;
  const end = document.getElementById("range-end").value;
  window.location = `/api/reports/export.csv?start=${start}&end=${end}`;
}

init();
