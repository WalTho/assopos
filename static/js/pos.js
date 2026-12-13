let ALL_PRODUCTS = [];
let ALL_CATEGORIES = [];
let ALL_CLIENTS = [];
let CART = []; // {product_id, name, price, qty, stock_enabled, stock_qty}
let ACTIVE_CATEGORY = null;
let SETTINGS = {};
let LAST_SALE = null;
let DISCOUNT_PCT = 0;
let EDIT_SALE_ID = null;

const checkoutModal = () => new bootstrap.Modal(document.getElementById("checkoutModal"));
const successModal = () => new bootstrap.Modal(document.getElementById("successModal"));

async function init() {
  SETTINGS = await apiFetch("/api/settings");
  const [products, categories, clients] = await Promise.all([
    apiFetch("/api/products?active_only=1"),
    apiFetch("/api/categories"),
    apiFetch("/api/clients"),
  ]);
  ALL_PRODUCTS = products;
  ALL_CATEGORIES = categories;
  ALL_CLIENTS = clients;
  renderCategoryPills();
  renderProductGrid();
  renderClientSelect(clients);

  document.getElementById("product-search").addEventListener("input", renderProductGrid);
  document.getElementById("cart-fab").addEventListener("click", () => setCartSheet(true));
  document.getElementById("btn-close-sheet").addEventListener("click", () => setCartSheet(false));
  document.getElementById("cart-backdrop").addEventListener("click", () => setCartSheet(false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.classList.contains("cart-open")) setCartSheet(false); });
  document.getElementById("btn-clear-cart").addEventListener("click", async () => {
    if (CART.length === 0) return;
    if (!await confirmDialog({ title: "Vider le ticket", message: "Vider le ticket en cours ?", confirmLabel: "Vider", danger: true })) return;
    CART = []; DISCOUNT_PCT = EDIT_SALE_ID ? DISCOUNT_PCT : 0; renderCart();
  });
  document.getElementById("btn-checkout").addEventListener("click", openCheckoutModal);
  document.getElementById("btn-park").addEventListener("click", (e) => withBusy(e.currentTarget, parkCart));
  document.getElementById("btn-next-checkout").addEventListener("click", goToConfirmStep);
  document.getElementById("btn-back-checkout").addEventListener("click", goToDetailsStep);
  document.getElementById("btn-confirm-checkout").addEventListener("click", (e) => withBusy(e.currentTarget, confirmCheckout));
  document.getElementById("payment-method").addEventListener("change", onPaymentMethodChange);
  document.getElementById("cash-received").addEventListener("input", updateCashChange);
  document.getElementById("discount-range").addEventListener("input", onDiscountRangeChange);
  document.getElementById("discount-input").addEventListener("input", onDiscountInputChange);
  document.getElementById("success-email").addEventListener("input", updateMailtoLink);
  document.getElementById("btn-cancel-last-sale").addEventListener("click", cancelLastSale);
  document.getElementById("btn-new-client-quick").addEventListener("click", openQuickClientModal);
  document.getElementById("btn-save-quick-client").addEventListener("click", saveQuickClient);
  document.getElementById("btn-cashier").addEventListener("click", openCashierModal);
  document.getElementById("btn-set-custom-cashier").addEventListener("click", () => {
    const name = document.getElementById("cashier-custom-name").value.trim();
    if (!name) { showToast("Saisissez un nom.", "error"); return; }
    setCashierName(name);
    bootstrap.Modal.getInstance(document.getElementById("cashierModal")).hide();
  });
  document.getElementById("cashier-label").textContent = getCashierName() || "Choisir…";
  setupFullscreenButton("btn-fullscreen", SETTINGS);
  document.querySelectorAll("#checkout-step-1 .quick-cash-row button[data-pct]").forEach(btn => {
    btn.addEventListener("click", () => setDiscount(parseInt(btn.dataset.pct)));
  });
  document.getElementById("btn-confirm-free-price").addEventListener("click", confirmFreePrice);
  document.getElementById("fp-amount").addEventListener("keydown", (e) => { if (e.key === "Enter") confirmFreePrice(); });
  document.getElementById("qc-name").addEventListener("keydown", (e) => { if (e.key === "Enter") saveQuickClient(); });
  document.getElementById("cashier-custom-name").addEventListener("keydown", (e) => { if (e.key === "Enter") document.getElementById("btn-set-custom-cashier").click(); });

  const editId = new URLSearchParams(window.location.search).get("edit");
  if (editId) {
    await loadSaleForEditing(parseInt(editId));
  } else {
    document.getElementById("edit-mode-banner").style.display = "none";
    setParkLabel(false);
  }
}

// Tiroir "ticket en cours" (petits écrans) : ouvert/fermé
function setCartSheet(open) {
  document.body.classList.toggle("cart-open", open);
}
function setParkLabel(editing) {
  document.getElementById("btn-park").innerHTML = editing
    ? ic("save") + "Enregistrer les modifications"
    : ic("clock") + "Mettre en attente";
}

/* ------------------------------------------------------- édition d'un ticket */
async function loadSaleForEditing(saleId) {
  let sale;
  try {
    sale = await apiFetch(`/api/sales/${saleId}`);
  } catch (e) {
    showToast("Ticket introuvable.", "error");
    return;
  }
  if (sale.status !== "parked") {
    showToast("Ce ticket n'est plus en attente, modification impossible.", "error");
    return;
  }
  EDIT_SALE_ID = sale.id;
  CART = sale.items.map(i => {
    const product = ALL_PRODUCTS.find(p => p.id === i.product_id);
    return {
      line_id: NEXT_LINE_ID++, product_id: i.product_id, name: i.name, price: i.price, qty: i.qty,
      stock_enabled: product ? product.stock_enabled : false, stock_qty: product ? product.stock_qty : 0,
      note: i.note || "",
    };
  });
  document.getElementById("cart-client").value = sale.client_id || "";
  DISCOUNT_PCT = sale.discount_percent || 0;
  renderCart();

  document.getElementById("edit-mode-banner").style.display = "flex";
  document.getElementById("edit-mode-sale-id").textContent = sale.id;
  setParkLabel(true);
}

function renderCategoryPills() {
  const wrap = document.getElementById("category-pills");
  wrap.innerHTML = "";
  const allPill = document.createElement("button");
  allPill.className = "category-pill" + (ACTIVE_CATEGORY === null ? " active" : "");
  allPill.textContent = "Tout";
  allPill.onclick = () => { ACTIVE_CATEGORY = null; renderCategoryPills(); renderProductGrid(); };
  wrap.appendChild(allPill);

  ALL_CATEGORIES.forEach(c => {
    const pill = document.createElement("button");
    pill.className = "category-pill" + (ACTIVE_CATEGORY === c.id ? " active" : "");
    pill.innerHTML = `<span class="swatch" style="background:${c.color}"></span> ${escapeHtml(c.name)}`;
    pill.onclick = () => { ACTIVE_CATEGORY = c.id; renderCategoryPills(); renderProductGrid(); };
    wrap.appendChild(pill);
  });
}

function renderProductGrid() {
  const grid = document.getElementById("product-grid");
  const search = document.getElementById("product-search").value.trim().toLowerCase();
  grid.innerHTML = "";

  let list = ALL_PRODUCTS;
  if (ACTIVE_CATEGORY !== null) list = list.filter(p => p.category_id === ACTIVE_CATEGORY);
  if (search) list = list.filter(p => p.name.toLowerCase().includes(search));

  if (list.length === 0) {
    grid.innerHTML = (search || ACTIVE_CATEGORY !== null)
      ? emptyState("search", "Aucun produit trouvé", "Essayez un autre mot, ou choisissez « Tout ».")
      : emptyState("box", "Aucun produit actif pour l'instant", "Ajoutez-en dans l'onglet « Produits ».");
    return;
  }

  list.forEach(p => {
    const outOfStock = p.stock_enabled && p.stock_qty <= 0;
    const tile = document.createElement("button");
    tile.className = "product-tile" + (outOfStock ? " out-of-stock" : "") + (p.image_url ? " has-image" : "") + (p.is_free_price ? " free-price" : "");
    tile.style.setProperty("--tile-color", p.category_color || "#eba800");
    tile.disabled = outOfStock;
    tile.dataset.pid = p.id;
    tile.innerHTML = `
      ${p.image_url ? `<img class="tile-image" src="${escapeHtml(p.image_url)}" alt="" loading="lazy">` : ""}
      <div class="tname">${escapeHtml(p.name)}</div>
      <div>
        <div class="tprice">${p.is_free_price ? ic("pencil", "ic-sm") + "Prix libre" : formatMoney(p.price, SETTINGS.currency_symbol)}</div>
        ${p.is_event_ticket && p.event_date ? `<div class="tstock">${ic("cal", "ic-sm")}${escapeHtml(formatEventDate(p.event_date))}</div>` : ""}
        ${p.stock_enabled ? `<div class="tstock">${outOfStock ? "Rupture de stock" : p.stock_qty + " en stock"}</div>` : ""}
      </div>
      <span class="tqty" aria-hidden="true"></span>`;
    tile.onclick = () => addToCart(p);
    grid.appendChild(tile);
  });
  updateTileBadges();
}

// Pastille "quantité dans le ticket" sur chaque produit
function updateTileBadges() {
  const qty = {};
  CART.forEach(i => { qty[i.product_id] = (qty[i.product_id] || 0) + i.qty; });
  document.querySelectorAll("#product-grid .product-tile").forEach(t => {
    const n = qty[t.dataset.pid] || 0;
    const badge = t.querySelector(".tqty");
    const was = badge.textContent;
    t.classList.toggle("in-cart", n > 0);
    badge.textContent = n > 0 ? n : "";
    if (n > 0 && String(n) !== was) { badge.style.animation = "none"; void badge.offsetWidth; badge.style.animation = ""; }
  });
}

function addToCart(product) {
  if (product.is_free_price) {
    openFreePriceModal(product);
    return;
  }
  const existing = CART.find(i => i.product_id === product.id && !i.note);
  if (existing) {
    if (product.stock_enabled && existing.qty + 1 > product.stock_qty) {
      showToast("Stock insuffisant pour cet article.", "error");
      return;
    }
    existing.qty += 1;
  } else {
    CART.push({
      line_id: NEXT_LINE_ID++, product_id: product.id, name: product.name, price: product.price, qty: 1,
      stock_enabled: product.stock_enabled, stock_qty: product.stock_qty, note: "",
    });
  }
  renderCart();
}

/* ------------------------------------------------------------- prix libre */
let FREE_PRICE_PRODUCT = null;
const freePriceModal = () => new bootstrap.Modal(document.getElementById("freePriceModal"));

function openFreePriceModal(product) {
  FREE_PRICE_PRODUCT = product;
  document.getElementById("fp-product-name").textContent = product.name;
  document.getElementById("fp-amount").value = product.price > 0 ? product.price.toFixed(2) : "";
  freePriceModal().show();
  setTimeout(() => document.getElementById("fp-amount").focus(), 300);
}

function confirmFreePrice() {
  const amount = parseFloat(document.getElementById("fp-amount").value);
  if (isNaN(amount) || amount < 0) {
    showToast("Montant invalide.", "error");
    return;
  }
  const product = FREE_PRICE_PRODUCT;
  CART.push({
    line_id: NEXT_LINE_ID++, product_id: product.id, name: product.name, price: round2(amount), qty: 1,
    stock_enabled: product.stock_enabled, stock_qty: product.stock_qty, note: "",
  });
  renderCart();
  bootstrap.Modal.getInstance(document.getElementById("freePriceModal")).hide();
}

function setItemNote(lineId, note) {
  const item = CART.find(i => i.line_id === lineId);
  if (item) item.note = note;
}

function changeQty(lineId, delta) {
  const item = CART.find(i => i.line_id === lineId);
  if (!item) return;
  item.qty += delta;
  if (item.qty <= 0) {
    CART = CART.filter(i => i.line_id !== lineId);
  } else if (item.stock_enabled && item.qty > item.stock_qty) {
    showToast("Stock insuffisant.", "error");
    item.qty -= delta;
  }
  renderCart();
}

let NEXT_LINE_ID = 1;

function cartSubtotal() {
  return CART.reduce((s, i) => s + i.price * i.qty, 0);
}

function renderCart() {
  const wrap = document.getElementById("cart-items");
  const total = cartSubtotal();
  document.getElementById("cart-total").textContent = formatMoney(total, SETTINGS.currency_symbol);
  document.getElementById("btn-checkout").disabled = CART.length === 0;
  document.getElementById("btn-park").disabled = CART.length === 0;
  const fab = document.getElementById("cart-fab");
  fab.style.display = CART.length === 0 ? "none" : "";
  const nbArticles = CART.reduce((n, i) => n + i.qty, 0);
  document.getElementById("cart-fab-count").textContent = nbArticles;
  const cc = document.getElementById("cart-count");
  cc.textContent = nbArticles; cc.classList.toggle("on", nbArticles > 0);
  document.getElementById("pos-layout").classList.toggle("has-cart", CART.length > 0);
  if (CART.length === 0) setCartSheet(false);
  updateTileBadges();
  document.getElementById("cart-fab-total").textContent = formatMoney(total, SETTINGS.currency_symbol);

  if (CART.length === 0) {
    wrap.innerHTML = `<div class="receipt-empty" id="cart-empty">${ic("receipt")}<strong>Le ticket est vide</strong>Touchez un produit pour l'ajouter.</div>`;
    return;
  }

  wrap.innerHTML = "";
  CART.forEach(item => {
    const line = document.createElement("div");
    line.className = "receipt-line receipt-line-full";
    line.innerHTML = `
      <div class="receipt-line-top">
        <div class="rl-name">${escapeHtml(item.name)}</div>
        <div class="price">${formatMoney(item.price * item.qty, SETTINGS.currency_symbol)}</div>
        <div class="rl-sub">${formatMoney(item.price, SETTINGS.currency_symbol)} l'unité</div>
        <div class="qty-stepper">
          <button type="button" data-delta="-1" aria-label="Retirer un ${escapeHtml(item.name)}">${ic(item.qty === 1 ? "trash" : "minus")}</button>
          <span class="mono" aria-live="polite">${item.qty}</span>
          <button type="button" data-delta="1" aria-label="Ajouter un ${escapeHtml(item.name)}">${ic("plus")}</button>
        </div>
      </div>
      <input type="text" class="cart-note-input" data-note-line="${item.line_id}"
             placeholder="Ajouter une note pour la cuisine (sans oignons…)" aria-label="Note pour ${escapeHtml(item.name)}"
             value="${escapeHtml(item.note || "")}">
    `;
    line.querySelectorAll("button").forEach(btn => {
      btn.addEventListener("click", () => changeQty(item.line_id, parseInt(btn.dataset.delta)));
    });
    line.querySelector("[data-note-line]").addEventListener("input", (e) => setItemNote(item.line_id, e.target.value));
    wrap.appendChild(line);
  });
}

function renderClientSelect(clients) {
  const sel = document.getElementById("cart-client");
  sel.innerHTML = `<option value="">— Aucun —</option>`;
  clients.forEach(c => {
    const opt = document.createElement("option");
    opt.value = c.id;
    const tag = c.category && c.category !== "client" ? ` (${c.category === "staff" ? "Staff" : "Artiste"})` : "";
    opt.textContent = c.name + tag;
    sel.appendChild(opt);
  });
}

function currentCartPayload() {
  return {
    items: CART.map(i => ({ product_id: i.product_id, name: i.name, price: i.price, qty: i.qty, note: i.note || null })),
    client_id: document.getElementById("cart-client").value || null,
    cashier_name: getCashierName() || null,
  };
}

/* -------------------------------------------------------- checkout flow */
function openCheckoutModal() {
  goToDetailsStep();
  document.getElementById("payment-method").value = "especes";
  document.getElementById("cash-received").value = "";
  document.getElementById("sale-note").value = "";
  // En modification d'un ticket en attente, on conserve la réduction déjà accordée.
  setDiscount(EDIT_SALE_ID ? DISCOUNT_PCT : 0);
  onPaymentMethodChange();
  checkoutModal().show();
}

function goToDetailsStep() {
  document.getElementById("checkout-step-1").style.display = "block";
  document.getElementById("checkout-step-2").style.display = "none";
  document.getElementById("dot-1").className = "step-dot active";
  document.getElementById("dot-2").className = "step-dot";
  document.getElementById("btn-next-checkout").style.display = "inline-block";
  document.getElementById("btn-confirm-checkout").style.display = "none";
  document.getElementById("btn-back-checkout").style.display = "none";
  document.getElementById("btn-cancel-checkout").style.display = "inline-block";
}

function goToConfirmStep() {
  if (document.getElementById("payment-method").value === "especes") {
    const received = parseFloat(document.getElementById("cash-received").value || "0");
    const total = discountedTotal();
    if (document.getElementById("cash-received").value && received < total) {
      showToast("Le montant reçu est inférieur au total.", "error");
      return;
    }
  }
  buildConfirmRecap();
  document.getElementById("checkout-step-1").style.display = "none";
  document.getElementById("checkout-step-2").style.display = "block";
  document.getElementById("dot-1").className = "step-dot done";
  document.getElementById("dot-2").className = "step-dot active";
  document.getElementById("btn-next-checkout").style.display = "none";
  document.getElementById("btn-confirm-checkout").style.display = "inline-block";
  document.getElementById("btn-back-checkout").style.display = "inline-block";
  document.getElementById("btn-cancel-checkout").style.display = "none";
}

function onPaymentMethodChange() {
  const isCash = document.getElementById("payment-method").value === "especes";
  document.getElementById("cash-section").style.display = isCash ? "block" : "none";
  syncSeg("payment-method");
  if (isCash) renderCashQuickButtons();
  updateCashChange();
}

function renderCashQuickButtons() {
  const wrap = document.getElementById("cash-quick-buttons");
  const total = discountedTotal();
  const rounded = Math.ceil(total) || 1;
  const suggestions = Array.from(new Set([
    total, rounded,
    rounded % 5 === 0 ? rounded : rounded + (5 - rounded % 5),
    rounded % 10 === 0 ? rounded : rounded + (10 - rounded % 10),
    Math.ceil(total / 20) * 20,
  ])).filter(v => v >= total && v > 0).sort((a, b) => a - b).slice(0, 4);
  wrap.innerHTML = "";
  suggestions.forEach(v => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = formatMoney(v, SETTINGS.currency_symbol);
    btn.onclick = () => { document.getElementById("cash-received").value = v.toFixed(2); updateCashChange(); };
    wrap.appendChild(btn);
  });
}

function updateCashChange() {
  const total = discountedTotal();
  const received = parseFloat(document.getElementById("cash-received").value || "");
  const box = document.getElementById("cash-change-box");
  const valueEl = document.getElementById("cash-change");
  if (isNaN(received)) {
    valueEl.textContent = "—";
    box.classList.remove("insufficient");
    return;
  }
  const diff = received - total;
  if (diff < 0) {
    box.classList.add("insufficient");
    valueEl.textContent = `manque ${formatMoney(-diff, SETTINGS.currency_symbol)}`;
  } else {
    box.classList.remove("insufficient");
    valueEl.textContent = formatMoney(diff, SETTINGS.currency_symbol);
  }
}

function setDiscount(pct) {
  DISCOUNT_PCT = pct;
  document.getElementById("discount-range").value = pct;
  document.getElementById("discount-input").value = pct;
  updateRecap();
  if (document.getElementById("payment-method").value === "especes") renderCashQuickButtons();
  updateCashChange();
}

function onDiscountRangeChange(e) { setDiscount(parseInt(e.target.value || 0)); }
function onDiscountInputChange(e) {
  let v = parseInt(e.target.value || 0);
  if (isNaN(v)) v = 0;
  v = Math.max(0, Math.min(100, v));
  setDiscount(v);
}

function discountedTotal() {
  const sub = cartSubtotal();
  return Math.max(0, round2(sub * (1 - DISCOUNT_PCT / 100)));
}
function round2(v) { return Math.round(v * 100) / 100; }

function updateRecap() {
  const sub = cartSubtotal();
  const total = discountedTotal();
  document.getElementById("recap-subtotal").textContent = formatMoney(sub, SETTINGS.currency_symbol);
  document.getElementById("recap-total").textContent = formatMoney(total, SETTINGS.currency_symbol);
  const discLine = document.getElementById("recap-discount-line");
  if (DISCOUNT_PCT > 0) {
    discLine.style.display = "flex";
    document.getElementById("recap-discount").textContent = `− ${DISCOUNT_PCT}% (${formatMoney(sub - total, SETTINGS.currency_symbol)})`;
  } else {
    discLine.style.display = "none";
  }
}

/* ------------------------------------------------ jetons à remettre (BBQ...) */
function getKitchenTokens(cartLines) {
  const catIds = (SETTINGS.kitchen_category_ids || "").split(",").map(v => v.trim()).filter(Boolean);
  if (catIds.length === 0) return [];
  const totals = {};
  cartLines.forEach(line => {
    const product = ALL_PRODUCTS.find(p => p.id === line.product_id);
    if (product && catIds.includes(String(product.category_id))) {
      totals[line.name] = (totals[line.name] || 0) + line.qty;
    }
  });
  return Object.entries(totals).map(([name, qty]) => ({ name, qty }));
}

function renderTokenBox(boxId, listId, tokens) {
  const box = document.getElementById(boxId);
  if (tokens.length === 0) {
    box.style.display = "none";
    return;
  }
  box.style.display = "block";
  document.getElementById(listId).innerHTML = tokens.map(t =>
    `<div class="token-reminder-line"><span>${escapeHtml(t.name)}</span><span>${t.qty}×</span></div>`
  ).join("");
}

function buildConfirmRecap() {
  const sub = cartSubtotal();
  const total = discountedTotal();
  const itemsWrap = document.getElementById("confirm-items-list");
  itemsWrap.innerHTML = CART.map(i => `
    <div class="cr-line" style="align-items:flex-start;">
      <span>${i.qty}× ${escapeHtml(i.name)}${i.note ? `<span class="cr-note">${escapeHtml(i.note)}</span>` : ""}</span>
      <span>${formatMoney(i.price * i.qty, SETTINGS.currency_symbol)}</span>
    </div>
  `).join("");
  renderTokenBox("confirm-tokens-box", "confirm-tokens-list", getKitchenTokens(CART));

  document.getElementById("confirm-subtotal").textContent = formatMoney(sub, SETTINGS.currency_symbol);
  document.getElementById("confirm-total").textContent = formatMoney(total, SETTINGS.currency_symbol);
  const discLine = document.getElementById("confirm-discount-line");
  if (DISCOUNT_PCT > 0) {
    discLine.style.display = "flex";
    document.getElementById("confirm-discount").textContent = `− ${DISCOUNT_PCT}% (${formatMoney(sub - total, SETTINGS.currency_symbol)})`;
  } else {
    discLine.style.display = "none";
  }

  const paymentLabels = { especes: "Espèces", carte: "Carte bancaire", cheque: "Chèque", virement: "Virement", autre: "Autre" };
  const method = document.getElementById("payment-method").value;
  document.getElementById("confirm-payment").textContent = paymentLabels[method] || method;

  const cashLine = document.getElementById("confirm-cash-line");
  if (method === "especes" && document.getElementById("cash-received").value) {
    const received = parseFloat(document.getElementById("cash-received").value);
    cashLine.style.display = "flex";
    document.getElementById("confirm-cash").textContent =
      `${formatMoney(received, SETTINGS.currency_symbol)} / ${formatMoney(round2(received - total), SETTINGS.currency_symbol)}`;
  } else {
    cashLine.style.display = "none";
  }

  const clientLine = document.getElementById("confirm-client-line");
  const clientId = document.getElementById("cart-client").value;
  if (clientId) {
    const client = ALL_CLIENTS.find(c => String(c.id) === String(clientId));
    clientLine.style.display = "flex";
    document.getElementById("confirm-client").textContent = client ? client.name : "—";
  } else {
    clientLine.style.display = "none";
  }
}

async function confirmCheckout() {
  const payload = currentCartPayload();
  payload.payment_method = document.getElementById("payment-method").value;
  payload.note = document.getElementById("sale-note").value;
  payload.discount_percent = DISCOUNT_PCT;
  if (payload.payment_method === "especes" && document.getElementById("cash-received").value) {
    payload.amount_received = parseFloat(document.getElementById("cash-received").value);
  }
  try {
    let sale;
    if (EDIT_SALE_ID) {
      // On enregistre d'abord les modifications du ticket en attente, puis on l'encaisse.
      await apiFetch(`/api/sales/${EDIT_SALE_ID}`, { method: "PUT", body: JSON.stringify(payload) });
      sale = await apiFetch(`/api/sales/${EDIT_SALE_ID}/complete`, { method: "POST", body: JSON.stringify(payload) });
    } else {
      sale = await apiFetch("/api/sales/checkout", { method: "POST", body: JSON.stringify(payload) });
    }
    bootstrap.Modal.getInstance(document.getElementById("checkoutModal")).hide();
    setCartSheet(false);
    LAST_SALE = sale;
    const tokens = getKitchenTokens(CART);
    CART = [];
    DISCOUNT_PCT = 0;
    document.getElementById("cart-client").value = "";
    exitEditMode();
    renderCart();
    document.getElementById("success-sale-id").textContent = sale.id;
    document.getElementById("success-total").textContent = formatMoney(sale.total, SETTINGS.currency_symbol);
    document.getElementById("btn-download-pdf").href = `/api/sales/${sale.id}/ticket.pdf`;
    document.getElementById("success-email").value = (sale.client_id && ALL_CLIENTS.find(c => c.id === sale.client_id)?.email) || "";
    renderTokenBox("success-tokens-box", "success-tokens-list", tokens);
    updateMailtoLink();
    successModal().show();
    // refresh stock display
    const products = await apiFetch("/api/products?active_only=1");
    ALL_PRODUCTS = products;
    renderProductGrid();
    showToast("Vente encaissée avec succès.");
  } catch (e) {
    showToast(e.message, "error");
  }
}

async function parkCart() {
  const payload = currentCartPayload();
  payload.discount_percent = EDIT_SALE_ID ? DISCOUNT_PCT : 0;
  try {
    if (EDIT_SALE_ID) {
      const sale = await apiFetch(`/api/sales/${EDIT_SALE_ID}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast(`Ticket n°${sale.id} mis à jour.`);
      window.location.href = "/tickets-en-attente";
      return;
    }
    const sale = await apiFetch("/api/sales/park", { method: "POST", body: JSON.stringify(payload) });
    CART = [];
    DISCOUNT_PCT = 0;
    document.getElementById("cart-client").value = "";
    renderCart();
    showToast(`Ticket n°${sale.id} mis en attente.`);
    setCartSheet(false);
    refreshParkedBadge();
  } catch (e) {
    showToast(e.message, "error");
  }
}

function exitEditMode() {
  EDIT_SALE_ID = null;
  document.getElementById("edit-mode-banner").style.display = "none";
  setParkLabel(false);
  window.history.replaceState({}, "", window.location.pathname);
}

/* -------------------------------------------------- envoi mail (mailto) */
function updateMailtoLink() {
  const btn = document.getElementById("btn-mailto");
  const email = document.getElementById("success-email").value.trim();
  if (!LAST_SALE) return;
  const subject = encodeURIComponent(`Votre ticket ${SETTINGS.asso_name || ""} n°${LAST_SALE.id}`);
  const body = encodeURIComponent(
    `Bonjour,\n\nVeuillez trouver ci-joint (à ajouter en pièce jointe) votre ticket de caisse n°${LAST_SALE.id} ` +
    `d'un montant de ${formatMoney(LAST_SALE.total, SETTINGS.currency_symbol)}.\n\n` +
    `Merci pour votre soutien !\n\n${SETTINGS.asso_name || ""}`
  );
  btn.href = `mailto:${email}?subject=${subject}&body=${body}`;
}

/* -------------------------------------------------------------- annulation */
async function cancelLastSale() {
  if (!LAST_SALE) return;
  if (!await confirmDialog({ title: "Annuler la vente", message: `Annuler la vente n°${LAST_SALE.id} ? Le stock éventuellement décompté sera restitué.`, confirmLabel: "Annuler la vente", cancelLabel: "Retour", danger: true })) return;
  try {
    await apiFetch(`/api/sales/${LAST_SALE.id}/cancel`, { method: "POST", body: JSON.stringify({ reason: "Annulée juste après encaissement" }) });
    showToast("Vente annulée.");
    bootstrap.Modal.getInstance(document.getElementById("successModal")).hide();
    const products = await apiFetch("/api/products?active_only=1");
    ALL_PRODUCTS = products;
    renderProductGrid();
  } catch (e) {
    showToast(e.message, "error");
  }
}

/* --------------------------------------------------------- ajout rapide client */
const quickClientModal = () => new bootstrap.Modal(document.getElementById("quickClientModal"));

function openQuickClientModal() {
  document.getElementById("qc-name").value = "";
  document.getElementById("qc-category").value = "client";
  document.getElementById("qc-email").value = "";
  document.getElementById("qc-phone").value = "";
  quickClientModal().show();
}

async function saveQuickClient() {
  const name = document.getElementById("qc-name").value.trim();
  if (!name) { showToast("Le nom est requis.", "error"); return; }
  const payload = {
    name,
    category: document.getElementById("qc-category").value,
    email: document.getElementById("qc-email").value.trim(),
    phone: document.getElementById("qc-phone").value.trim(),
  };
  try {
    const client = await apiFetch("/api/clients", { method: "POST", body: JSON.stringify(payload) });
    ALL_CLIENTS.push(client);
    renderClientSelect(ALL_CLIENTS);
    document.getElementById("cart-client").value = client.id;
    bootstrap.Modal.getInstance(document.getElementById("quickClientModal")).hide();
    showToast(`Client "${client.name}" ajouté.`);
  } catch (e) {
    showToast(e.message, "error");
  }
}

/* --------------------------------------------------------- bénévole caisse */
const CASHIER_STORAGE_KEY = "pos_cashier_name";
const cashierModal = () => new bootstrap.Modal(document.getElementById("cashierModal"));

function getCashierName() {
  try { return localStorage.getItem(CASHIER_STORAGE_KEY) || ""; } catch (e) { return ""; }
}

function setCashierName(name) {
  try { localStorage.setItem(CASHIER_STORAGE_KEY, name); } catch (e) { /* stockage indisponible, on continue sans */ }
  document.getElementById("cashier-label").textContent = name || "Choisir…";
}

function openCashierModal() {
  const names = (SETTINGS.volunteer_names || "").split("\n").map(v => v.trim()).filter(Boolean);
  const current = getCashierName();
  const wrap = document.getElementById("cashier-quick-list");
  if (names.length === 0) {
    wrap.innerHTML = `<p class="text-muted mb-0">Aucun bénévole configuré pour l'instant — ajoutez des noms dans Paramètres, ou saisissez-en un ci-dessous.</p>`;
  } else {
    wrap.innerHTML = "";
    names.forEach(name => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cashier-quick-btn" + (name === current ? " active" : "");
      btn.textContent = name;
      btn.onclick = () => { setCashierName(name); bootstrap.Modal.getInstance(document.getElementById("cashierModal")).hide(); };
      wrap.appendChild(btn);
    });
  }
  document.getElementById("cashier-custom-name").value = "";
  cashierModal().show();
}

init();
