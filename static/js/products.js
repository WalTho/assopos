let CATEGORIES = [];
let PRODUCTS = [];
let SETTINGS = {};

const productModal = () => new bootstrap.Modal(document.getElementById("productModal"));
const categoryModal = () => new bootstrap.Modal(document.getElementById("categoryModal"));

async function init() {
  SETTINGS = await apiFetch("/api/settings");
  await loadAll();

  document.getElementById("btn-new-product").onclick = () => openProductModal(null);
  document.getElementById("btn-new-category").onclick = () => openCategoryModal(null);
  document.getElementById("btn-save-product").onclick = saveProduct;
  document.getElementById("btn-save-category").onclick = saveCategory;
  document.getElementById("btn-delete-product").onclick = deleteProduct;
  document.getElementById("btn-delete-category").onclick = deleteCategory;
  document.getElementById("p-stock-enabled").addEventListener("change", (e) => {
    document.getElementById("p-stock-qty-wrap").style.display = e.target.checked ? "block" : "none";
  });
  document.getElementById("p-free-price").addEventListener("change", (e) => {
    document.getElementById("p-price-label").textContent = e.target.checked
      ? "Montant suggéré (optionnel)" : "Prix de vente";
  });
  document.getElementById("p-event-ticket").addEventListener("change", (e) => {
    document.getElementById("p-event-wrap").style.display = e.target.checked ? "flex" : "none";
  });
  document.getElementById("p-category").addEventListener("change", (e) => {
    // Catégorie « évènement » : propose directement les champs billet (nouveau produit seulement)
    const cat = CATEGORIES.find(c => String(c.id) === e.target.value);
    const box = document.getElementById("p-event-ticket");
    if (cat && cat.kind === "evenement" && !document.getElementById("p-id").value && !box.checked) {
      box.checked = true;
      box.dispatchEvent(new Event("change"));
    }
  });
  document.getElementById("p-image-file").addEventListener("change", onImageFileSelected);
  document.getElementById("btn-remove-image").addEventListener("click", () => {
    document.getElementById("p-image-url").value = "";
    document.getElementById("p-image-preview").style.display = "none";
    document.getElementById("btn-remove-image").style.display = "none";
    document.getElementById("p-image-file").value = "";
  });
  document.getElementById("btn-toggle-ingredients").addEventListener("click", () => {
    const section = document.getElementById("ingredients-section");
    section.style.display = section.style.display === "none" ? "block" : "none";
  });
  document.getElementById("btn-add-ingredient").addEventListener("click", () => addIngredientRow("", 1, "", ""));
}

/* --------------------------------------------------- détail des ingrédients */
function addIngredientRow(name, quantity, unit, cost) {
  const list = document.getElementById("ingredients-list");
  const row = document.createElement("div");
  row.className = "d-flex gap-2 align-items-center mb-2 ingredient-row";
  row.innerHTML = `
    <input type="text" class="form-control form-control-sm ing-name" placeholder="Ex. Saucisse" value="${escapeHtml(name)}" style="flex:2;">
    <input type="number" step="0.01" min="0" class="form-control form-control-sm ing-qty" placeholder="Qté" style="max-width:70px;" value="${quantity != null ? quantity : 1}" title="Quantité utilisée pour une portion">
    <input type="text" class="form-control form-control-sm ing-unit" placeholder="unité" style="max-width:70px;" value="${escapeHtml(unit || '')}" title="Unité (pièce, g, cl...)">
    <input type="number" step="0.01" min="0" class="form-control form-control-sm ing-cost" placeholder="0.00 €" style="max-width:90px;" value="${cost}" title="Coût pour cette quantité">
    <button type="button" class="btn btn-ghost-ink btn-sm ing-remove" title="Retirer l'ingrédient" aria-label="Retirer l'ingrédient">${ic("x")}</button>
  `;
  row.querySelector(".ing-remove").addEventListener("click", () => { row.remove(); updateIngredientsTotal(); });
  row.querySelector(".ing-cost").addEventListener("input", updateIngredientsTotal);
  list.appendChild(row);
  updateIngredientsTotal();
}

function updateIngredientsTotal() {
  const rows = document.querySelectorAll("#ingredients-list .ingredient-row");
  let total = 0;
  rows.forEach(r => { total += parseFloat(r.querySelector(".ing-cost").value || 0); });
  document.getElementById("ingredients-total").textContent = total.toFixed(2);
  const costField = document.getElementById("p-cost-price");
  if (rows.length > 0) {
    costField.value = total.toFixed(2);
    costField.disabled = true;
  } else {
    costField.disabled = false;
  }
}

function collectIngredients() {
  const rows = document.querySelectorAll("#ingredients-list .ingredient-row");
  const list = [];
  rows.forEach(r => {
    const name = r.querySelector(".ing-name").value.trim();
    const quantity = parseFloat(r.querySelector(".ing-qty").value || 1);
    const unit = r.querySelector(".ing-unit").value.trim();
    const cost = parseFloat(r.querySelector(".ing-cost").value || 0);
    if (name) list.push({ name, quantity, unit, cost });
  });
  return list;
}

async function onImageFileSelected(e) {
  const file = e.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await apiFetch("/api/upload/product-image", { method: "POST", body: fd });
    document.getElementById("p-image-url").value = res.url;
    document.getElementById("p-image-preview").src = res.url;
    document.getElementById("p-image-preview").style.display = "inline-block";
    document.getElementById("btn-remove-image").style.display = "inline-block";
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadAll() {
  const [cats, prods] = await Promise.all([apiFetch("/api/categories"), apiFetch("/api/products")]);
  CATEGORIES = cats;
  PRODUCTS = prods;
  renderCategories();
  renderProducts();
}

function renderCategories() {
  const wrap = document.getElementById("category-list");
  wrap.innerHTML = "";
  if (CATEGORIES.length === 0) {
    wrap.innerHTML = `<span class="text-muted">Aucune catégorie pour l'instant — créez-en une avec « Catégorie ».</span>`;
  }
  CATEGORIES.forEach(c => {
    const pill = document.createElement("button");
    pill.className = "category-pill";
    pill.innerHTML = `<span class="swatch" style="background:${c.color}"></span> ${escapeHtml(c.name)}`;
    pill.onclick = () => openCategoryModal(c);
    wrap.appendChild(pill);
  });
}

function renderProducts() {
  const tbody = document.getElementById("products-tbody");
  tbody.innerHTML = "";
  if (PRODUCTS.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">${emptyState("box", "Aucun produit pour l'instant", "Créez le premier avec le bouton « Produit ».", "in-table")}</td></tr>`;
    return;
  }
  PRODUCTS.forEach(p => {
    const tr = document.createElement("tr");
    tr.dataset.row = "1";
    tr.tabIndex = 0;
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openProductModal(p); } });
    const margin = (p.cost_price != null) ? (p.price - p.cost_price) : null;
    tr.innerHTML = `
      <td class="wrap" style="min-width:140px;">
        <div class="d-flex align-items-center gap-2">
          ${p.image_url ? `<img src="${escapeHtml(p.image_url)}" alt="" style="width:32px;height:32px;object-fit:cover;border-radius:6px;">` : ""}
          <div><strong>${escapeHtml(p.name)}</strong>
          ${p.is_event_ticket && p.event_date ? `<div class="small text-muted" title="Billet d'évènement">${ic("cal", "ic-sm")} ${escapeHtml(formatEventDate(p.event_date))}</div>` : ""}</div>
        </div>
      </td>
      <td class="d-none d-md-table-cell">${p.category_name ? escapeHtml(p.category_name) : '<span class="text-muted">—</span>'}</td>
      <td class="price">${p.is_free_price ? '<span class="badge-soft badge-amber">Prix libre</span>' : formatMoney(p.price, SETTINGS.currency_symbol)}</td>
      <td class="d-none d-md-table-cell">${margin != null ? `<span class="badge-soft badge-teal">${formatMoney(margin, SETTINGS.currency_symbol)}</span>` : '<span class="text-muted">—</span>'}${p.ingredients && p.ingredients.length ? ` <span title="Coût détaillé par ingrédients (${p.ingredients.length})">${ic("receipt", "ic-sm")}</span>` : ""}</td>
      <td>${p.stock_enabled ? p.stock_qty : '<span class="text-muted">—</span>'}${p.active ? "" : ' <span class="badge-soft badge-grey d-sm-none">Masqué</span>'}</td>
      <td class="d-none d-sm-table-cell">${p.active ? '<span class="badge-soft badge-teal">Actif</span>' : '<span class="badge-soft badge-grey">Masqué</span>'}</td>
      <td class="text-end row-go d-none d-lg-table-cell" aria-hidden="true">${ic("pencil", "ic-sm")}</td>
    `;
    tr.onclick = () => openProductModal(p);
    tbody.appendChild(tr);
  });
}

function fillCategorySelect() {
  const sel = document.getElementById("p-category");
  sel.innerHTML = `<option value="">— Aucune —</option>`;
  CATEGORIES.forEach(c => {
    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = c.name;
    sel.appendChild(opt);
  });
}

function openProductModal(p) {
  fillCategorySelect();
  document.getElementById("productModalTitle").textContent = p ? "Modifier le produit" : "Nouveau produit";
  document.getElementById("p-id").value = p ? p.id : "";
  document.getElementById("p-name").value = p ? p.name : "";
  document.getElementById("p-price").value = p ? p.price : "";
  document.getElementById("p-cost-price").value = (p && p.cost_price != null) ? p.cost_price : "";
  document.getElementById("p-category").value = p && p.category_id ? p.category_id : "";
  document.getElementById("p-image-url").value = (p && p.image_url) ? p.image_url : "";
  document.getElementById("p-image-file").value = "";
  const preview = document.getElementById("p-image-preview");
  if (p && p.image_url) {
    preview.src = p.image_url;
    preview.style.display = "inline-block";
    document.getElementById("btn-remove-image").style.display = "inline-block";
  } else {
    preview.style.display = "none";
    document.getElementById("btn-remove-image").style.display = "none";
  }
  document.getElementById("p-stock-enabled").checked = p ? p.stock_enabled : false;
  document.getElementById("p-stock-qty-wrap").style.display = (p && p.stock_enabled) ? "block" : "none";
  document.getElementById("p-stock-qty").value = p ? p.stock_qty : 0;
  document.getElementById("p-active").checked = p ? p.active : true;
  document.getElementById("p-free-price").checked = p ? !!p.is_free_price : false;
  document.getElementById("p-price-label").textContent = (p && p.is_free_price) ? "Montant suggéré (optionnel)" : "Prix de vente";
  document.getElementById("btn-delete-product").style.display = p ? "inline-block" : "none";
  const isEvent = !!(p && p.is_event_ticket);
  const [evDate, evTime] = ((p && p.event_date) || "").split(/[ T]/);
  document.getElementById("p-event-ticket").checked = isEvent;
  document.getElementById("p-event-wrap").style.display = isEvent ? "flex" : "none";
  document.getElementById("p-event-date").value = evDate || "";
  document.getElementById("p-event-time").value = evTime || "";

  document.getElementById("ingredients-list").innerHTML = "";
  const hasIngredients = p && p.ingredients && p.ingredients.length > 0;
  if (hasIngredients) {
    p.ingredients.forEach(i => addIngredientRow(i.name, i.quantity, i.unit, i.cost));
  }
  document.getElementById("ingredients-section").style.display = hasIngredients ? "block" : "none";
  updateIngredientsTotal();

  productModal().show();
}

function eventDateValue() {
  if (!document.getElementById("p-event-ticket").checked) return null;
  const d = document.getElementById("p-event-date").value;
  const t = document.getElementById("p-event-time").value;
  return d ? (t ? `${d} ${t}` : d) : null;
}

async function saveProduct() {
  const id = document.getElementById("p-id").value;
  const costVal = document.getElementById("p-cost-price").value;
  const payload = {
    name: document.getElementById("p-name").value.trim(),
    price: parseFloat(document.getElementById("p-price").value || 0),
    cost_price: costVal === "" ? null : parseFloat(costVal),
    category_id: document.getElementById("p-category").value || null,
    stock_enabled: document.getElementById("p-stock-enabled").checked,
    stock_qty: parseInt(document.getElementById("p-stock-qty").value || 0),
    active: document.getElementById("p-active").checked,
    is_free_price: document.getElementById("p-free-price").checked,
    image_url: document.getElementById("p-image-url").value || null,
    is_event_ticket: document.getElementById("p-event-ticket").checked,
    event_date: eventDateValue(),
    ingredients: collectIngredients(),
  };
  if (!payload.name) { showToast("Le nom est requis.", "error"); return; }
  if (payload.is_event_ticket && !payload.event_date) { showToast("Indiquez la date de l'évènement.", "error"); return; }
  if (isNaN(payload.price) || payload.price < 0) { showToast("Le prix doit être un nombre positif.", "error"); return; }
  try {
    if (id) {
      await apiFetch(`/api/products/${id}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
      await apiFetch("/api/products", { method: "POST", body: JSON.stringify(payload) });
    }
    bootstrap.Modal.getInstance(document.getElementById("productModal")).hide();
    await loadAll();
    showToast("Produit enregistré.");
  } catch (e) { showToast(e.message, "error"); }
}

async function deleteProduct() {
  const id = document.getElementById("p-id").value;
  const name = document.getElementById("p-name").value.trim();
  if (!id || !await confirmDialog({ title: "Supprimer le produit", message: `Supprimer « ${name} » ? Si ce produit figure déjà dans des ventes, il sera simplement masqué (archivé) pour conserver l'historique.`, confirmLabel: "Supprimer", danger: true })) return;
  try {
    const res = await apiFetch(`/api/products/${id}`, { method: "DELETE" });
    bootstrap.Modal.getInstance(document.getElementById("productModal")).hide();
    await loadAll();
    showToast(res.archived ? "Produit déjà vendu : archivé (masqué en caisse)." : "Produit supprimé.");
  } catch (e) { showToast(e.message, "error"); }
}

function openCategoryModal(c) {
  document.getElementById("categoryModalTitle").textContent = c ? "Modifier la catégorie" : "Nouvelle catégorie";
  document.getElementById("c-id").value = c ? c.id : "";
  document.getElementById("c-name").value = c ? c.name : "";
  document.getElementById("c-kind").value = c ? c.kind : "boisson";
  document.getElementById("c-color").value = c ? c.color : "#ff5a36";
  document.getElementById("btn-delete-category").style.display = c ? "inline-block" : "none";
  categoryModal().show();
}

async function saveCategory() {
  const id = document.getElementById("c-id").value;
  const payload = {
    name: document.getElementById("c-name").value.trim(),
    kind: document.getElementById("c-kind").value,
    color: document.getElementById("c-color").value,
  };
  if (!payload.name) { showToast("Le nom est requis.", "error"); return; }
  try {
    if (id) {
      await apiFetch(`/api/categories/${id}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
      await apiFetch("/api/categories", { method: "POST", body: JSON.stringify(payload) });
    }
    bootstrap.Modal.getInstance(document.getElementById("categoryModal")).hide();
    await loadAll();
    showToast("Catégorie enregistrée.");
  } catch (e) { showToast(e.message, "error"); }
}

async function deleteCategory() {
  const id = document.getElementById("c-id").value;
  if (!id || !await confirmDialog({ title: "Supprimer la catégorie", message: "Supprimer cette catégorie ? (Impossible si des produits y sont rattachés.)", confirmLabel: "Supprimer", danger: true })) return;
  try {
    await apiFetch(`/api/categories/${id}`, { method: "DELETE" });
    bootstrap.Modal.getInstance(document.getElementById("categoryModal")).hide();
    await loadAll();
    showToast("Catégorie supprimée.");
  } catch (e) { showToast(e.message, "error"); }
}

init();
