let CLIENTS = [];
let SETTINGS = {};
let ACTIVE_CLIENT = null;
const clientModal = () => new bootstrap.Modal(document.getElementById("clientModal"));
const clientSaleModal = () => new bootstrap.Modal(document.getElementById("clientSaleModal"));

async function init() {
  SETTINGS = await apiFetch("/api/settings");
  await loadClients();
  document.getElementById("btn-new-client").onclick = () => openClientModal(null);
  document.getElementById("btn-save-client").onclick = saveClient;
  document.getElementById("btn-delete-client").onclick = deleteClient;
  document.getElementById("client-search").addEventListener("input", (e) => loadClients(e.target.value));
  // Le détail d'un ticket est ouvert par-dessus la fiche client ; en Bootstrap,
  // deux modales empilées ne s'assombrissent pas correctement entre elles (fond
  // blanc sur blanc). On ferme donc proprement la fiche client avant d'ouvrir le
  // détail, puis on la rouvre automatiquement à la fermeture du détail.
  document.getElementById("clientSaleModal").addEventListener("hidden.bs.modal", () => {
    if (ACTIVE_CLIENT) openClientModal(ACTIVE_CLIENT);
  });
}

async function loadClients(q) {
  try {
    CLIENTS = await apiFetch("/api/clients" + (q ? `?q=${encodeURIComponent(q)}` : ""));
  } catch (e) { showToast(e.message, "error"); return; }
  renderClients();
}

function renderClients() {
  const tbody = document.getElementById("clients-tbody");
  tbody.innerHTML = "";
  if (CLIENTS.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">${document.getElementById("client-search").value ? emptyState("search", "Aucun client trouvé", "Essayez un autre nom.", "in-table") : emptyState("users", "Aucun client pour l'instant", "Ajoutez-en avec le bouton « Client ».", "in-table")}</td></tr>`;
    return;
  }
  const catBadges = { staff: '<span class="badge-soft badge-amber">Staff</span>', artiste: '<span class="badge-soft badge-teal">Artiste</span>' };
  CLIENTS.forEach(c => {
    const tr = document.createElement("tr");
    tr.dataset.row = "1";
    tr.tabIndex = 0;
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openClientModal(c); } });
    tr.innerHTML = `
      <td><strong>${escapeHtml(c.name)}</strong></td>
      <td class="d-none d-sm-table-cell">${catBadges[c.category] || '<span class="badge-soft badge-grey">Client</span>'}</td>
      <td class="wrap d-none d-md-table-cell" style="word-break:break-word; min-width:150px;">${c.email ? escapeHtml(c.email) : '<span class="text-muted">—</span>'}</td>
      <td class="d-none d-lg-table-cell">${c.phone ? escapeHtml(c.phone) : '<span class="text-muted">—</span>'}</td>
      <td class="d-none d-sm-table-cell">${c.nb_achats}</td>
      <td class="price text-end">${formatMoney(c.total_depense, SETTINGS.currency_symbol)}</td>
      <td class="text-end row-go d-none d-lg-table-cell" aria-hidden="true">${ic("pencil", "ic-sm")}</td>
    `;
    tr.onclick = () => openClientModal(c);
    tbody.appendChild(tr);
  });
}

async function openClientModal(c) {
  ACTIVE_CLIENT = c;
  document.getElementById("clientModalTitle").textContent = c ? "Modifier le client" : "Nouveau client";
  document.getElementById("cl-id").value = c ? c.id : "";
  document.getElementById("cl-name").value = c ? c.name : "";
  document.getElementById("cl-category").value = c ? (c.category || "client") : "client";
  document.getElementById("cl-email").value = c ? (c.email || "") : "";
  document.getElementById("cl-phone").value = c ? (c.phone || "") : "";
  document.getElementById("cl-notes").value = c ? (c.notes || "") : "";
  document.getElementById("btn-delete-client").style.display = c ? "inline-block" : "none";
  const histWrap = document.getElementById("cl-history");
  histWrap.innerHTML = "";
  if (c) {
    const sales = await apiFetch(`/api/clients/${c.id}/historique`).catch(() => []);
    if (sales.length) {
      histWrap.innerHTML = `<label class="form-label">Historique d'achats</label>`;
      const list = document.createElement("div");
      sales.slice(0, 8).forEach(s => {
        const line = document.createElement("div");
        line.className = "d-flex justify-content-between small border-bottom py-1";
        line.style.cursor = "pointer";
        line.innerHTML = `
          <span>Ticket n°${s.id} — ${parseApiDate(s.completed_at).toLocaleDateString('fr-FR')}</span>
          <span class="price">${formatMoney(s.total, SETTINGS.currency_symbol)}</span>`;
        line.addEventListener("click", () => openSaleDetailModal(s));
        list.appendChild(line);
      });
      histWrap.appendChild(list);
    }
  }
  clientModal().show();
}

/* ------------------------------------------------------- détail d'un ticket */
function openSaleDetailModal(s) {
  fillSaleDetail(s);
  const clientModalEl = document.getElementById("clientModal");
  const clientModalInstance = bootstrap.Modal.getInstance(clientModalEl);
  if (clientModalInstance) {
    // On attend la fin de la fermeture de la fiche client avant d'ouvrir le
    // détail, pour ne jamais avoir deux modales empilées (fond mal assombri).
    clientModalEl.addEventListener("hidden.bs.modal", () => clientSaleModal().show(), { once: true });
    clientModalInstance.hide();
  } else {
    clientSaleModal().show();
  }
}

function fillSaleDetail(s) {
  document.getElementById("csm-id").textContent = s.id;
  document.getElementById("csm-items").innerHTML = s.items.map(i =>
    `<div class="cr-line" style="align-items:flex-start;"><span>${i.qty}× ${escapeHtml(i.name)}${i.note ? `<span class="cr-note">${escapeHtml(i.note)}</span>` : ""}</span><span>${formatMoney(i.subtotal, SETTINGS.currency_symbol)}</span></div>`
  ).join("");
  document.getElementById("csm-total").textContent = formatMoney(s.total, SETTINGS.currency_symbol);
  document.getElementById("csm-payment").textContent = paymentLabel(s.payment_method);
  document.getElementById("csm-date").textContent = parseApiDate(s.completed_at).toLocaleString('fr-FR');
  const discLine = document.getElementById("csm-discount-line");
  if (s.discount_percent) {
    discLine.style.display = "flex";
    document.getElementById("csm-discount").textContent = `− ${s.discount_percent}%`;
  } else {
    discLine.style.display = "none";
  }
  document.getElementById("csm-download-pdf").href = `/api/sales/${s.id}/ticket.pdf`;
}

async function saveClient() {
  const id = document.getElementById("cl-id").value;
  const payload = {
    name: document.getElementById("cl-name").value.trim(),
    category: document.getElementById("cl-category").value,
    email: document.getElementById("cl-email").value.trim(),
    phone: document.getElementById("cl-phone").value.trim(),
    notes: document.getElementById("cl-notes").value.trim(),
  };
  if (!payload.name) { showToast("Le nom est requis.", "error"); return; }
  try {
    if (id) {
      await apiFetch(`/api/clients/${id}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
      await apiFetch("/api/clients", { method: "POST", body: JSON.stringify(payload) });
    }
    ACTIVE_CLIENT = null;
    bootstrap.Modal.getInstance(document.getElementById("clientModal")).hide();
    await loadClients();
    showToast("Client enregistré.");
  } catch (e) { showToast(e.message, "error"); }
}

async function deleteClient() {
  const id = document.getElementById("cl-id").value;
  const name = document.getElementById("cl-name").value.trim();
  if (!id || !await confirmDialog({ title: "Supprimer le client", message: `Supprimer ${name || "ce client"} ? Ses achats passés sont conservés mais ne seront plus rattachés à une fiche. Cette action est irréversible.`, confirmLabel: "Supprimer", danger: true })) return;
  try {
    await apiFetch(`/api/clients/${id}`, { method: "DELETE" });
    ACTIVE_CLIENT = null;
    bootstrap.Modal.getInstance(document.getElementById("clientModal")).hide();
    await loadClients();
    showToast("Client supprimé.");
  } catch (e) { showToast(e.message, "error"); }
}

init();
