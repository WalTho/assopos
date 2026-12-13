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
      <td>${escapeHtml(p.name)} ${hasIngredients ? `<button type="button" class="btn btn-ghost-ink btn-sm py-0 px-1" data-ing-detail="${escapeHtml(p.name)}" title="Voir le détail du coût">🧾</button>` : ""}</td>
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
