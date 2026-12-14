// Utilitaires communs : appels API + toasts
async function apiFetch(url, options = {}) {
  // Données déjà fournies par le serveur avec la page : affichage immédiat, sans aller-retour réseau.
  // Chaque entrée ne sert qu'une fois ; les rafraîchissements suivants interrogent bien l'API.
  const pre = window.__PRELOAD;
  if (pre && (!options.method || options.method === "GET") && Object.prototype.hasOwnProperty.call(pre, url)) {
    const data = pre[url];
    delete pre[url];
    return data;
  }
  const opts = Object.assign({ headers: {} }, options);
  if (opts.body && !(opts.body instanceof FormData)) {
    opts.headers["Content-Type"] = "application/json";
  }
  let res;
  try {
    res = await fetch(url, opts);
  } catch (e) {
    throw new Error("Connexion au serveur impossible — vérifiez le réseau.");
  }
  if (res.status === 401) {
    // Session absente ou expirée : direction la page de connexion.
    window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname);
    throw new Error("Authentification requise.");
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* pas de JSON (ex: fichier) */ }
  if (!res.ok) {
    const msg = (data && data.error) ? data.error : `Erreur ${res.status}`;
    throw new Error(msg);
  }
  return data;
}

// Icône du sprite SVG défini dans base.html
function ic(name, cls) {
  return `<svg class="ic${cls ? " " + cls : ""}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
}

// État vide : icône, titre, aide
function emptyState(icon, title, hint, extraClass) {
  return `<div class="empty-state ${extraClass || ""}">${ic(icon)}<strong>${escapeHtml(title)}</strong>${hint ? `<small>${escapeHtml(hint)}</small>` : ""}</div>`;
}

function showToast(message, type = "ok") {
  const el = document.createElement("div");
  const isError = type === "error";
  el.className = "toast-mini" + (isError ? " error" : "");
  el.innerHTML = ic(isError ? "warn" : "check");
  const span = document.createElement("span");
  span.textContent = message;
  el.appendChild(span);
  if (isError) el.setAttribute("role", "alert");
  document.getElementById("toast-container").appendChild(el);
  setTimeout(() => el.classList.add("leaving"), isError ? 4600 : 3000);
  setTimeout(() => el.remove(), isError ? 4900 : 3300);
}

function formatMoney(v, symbol) {
  symbol = symbol || "€";
  return `${Number(v).toFixed(2)} ${symbol}`;
}

function escapeHtml(str) {
  if (str == null) return "";
  return String(str)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Le serveur envoie des dates ISO sans fuseau (ex: "2026-08-09T07:00:23") qui
// représentent en réalité l'heure UTC. Sans indication de fuseau, le navigateur
// les interprète à tort comme des heures LOCALES, ce qui décale l'affichage
// (et fausse tous les calculs de durée écoulée). On force donc l'UTC ici.
function parseApiDate(str) {
  if (!str) return null;
  if (!/[Zz]$|[+-]\d{2}:?\d{2}$/.test(str)) str += "Z";
  return new Date(str);
}

// Date d'évènement ("2026-12-20" ou "2026-12-20 20:30", heure locale) -> "20/12/2026 20:30"
function formatEventDate(str) {
  if (!str) return "";
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}:\d{2}))?/.exec(str);
  if (!m) return str;
  return `${m[3]}/${m[2]}/${m[1]}` + (m[4] ? ` ${m[4]}` : "");
}

// Boîte de confirmation commune (remplace window.confirm) : renvoie une Promise<boolean>.
// confirmDialog({ title, message, confirmLabel, cancelLabel, danger })
function confirmDialog(opts) {
  opts = typeof opts === "string" ? { message: opts } : (opts || {});
  const el = document.getElementById("confirmModal");
  document.getElementById("confirm-title").textContent = opts.title || "Confirmer";
  document.getElementById("confirm-message").textContent = opts.message || "";
  const ok = document.getElementById("confirm-ok");
  const cancel = document.getElementById("confirm-cancel");
  ok.textContent = opts.confirmLabel || "Confirmer";
  cancel.textContent = opts.cancelLabel || "Annuler";
  ok.classList.toggle("btn-danger", !!opts.danger);
  ok.classList.toggle("btn-accent", !opts.danger);
  const modal = bootstrap.Modal.getOrCreateInstance(el);
  return new Promise(resolve => {
    let result = false;
    const onOk = () => { result = true; modal.hide(); };
    const onCancel = () => { modal.hide(); };
    const onShow = () => {
      // au-dessus d'une éventuelle autre fenêtre modale déjà ouverte
      el.style.zIndex = 1080;
      const bds = document.querySelectorAll(".modal-backdrop");
      if (bds.length) bds[bds.length - 1].style.zIndex = 1075;
      ok.focus();
    };
    const onHidden = () => {
      ok.removeEventListener("click", onOk);
      cancel.removeEventListener("click", onCancel);
      el.removeEventListener("shown.bs.modal", onShow);
      el.removeEventListener("hidden.bs.modal", onHidden);
      if (document.querySelector(".modal.show")) document.body.classList.add("modal-open");
      resolve(result);
    };
    ok.addEventListener("click", onOk);
    cancel.addEventListener("click", onCancel);
    el.addEventListener("shown.bs.modal", onShow);
    el.addEventListener("hidden.bs.modal", onHidden);
    modal.show();
  });
}

// Câble un bouton plein écran (affiché/masqué selon le réglage "fullscreen_button_enabled",
// utilisé à la fois sur la Caisse et l'écran Cuisine). Appeler une fois SETTINGS chargé.
function setupFullscreenButton(buttonId, settings) {
  const btn = document.getElementById(buttonId);
  if (!btn) return;
  if (settings.fullscreen_button_enabled === "0") {
    btn.style.display = "none";
    return;
  }
  btn.style.display = "";
  btn.style.display = "inline-flex";
  btn.addEventListener("click", () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {
        showToast("Le plein écran n'est pas disponible sur ce navigateur.", "error");
      });
    } else {
      document.exitFullscreen();
    }
  });
  document.addEventListener("fullscreenchange", () => {
    btn.innerHTML = ic("expand") + `<span>${document.fullscreenElement ? "Quitter le plein écran" : "Plein écran"}</span>`;
  });
}

// Libellés français des moyens de paiement (la base stocke "especes", "carte"...)
const PAYMENT_LABELS = { especes: "Espèces", carte: "Carte bancaire", cheque: "Chèque", virement: "Virement", autre: "Autre" };
function paymentLabel(code) { return PAYMENT_LABELS[code] || code || "—"; }

// Exécute une action asynchrone en désactivant le bouton pendant ce temps :
// évite les doubles clics (ex. deux encaissements du même ticket).
async function withBusy(btn, fn) {
  if (btn.disabled) return;
  const wasDisabled = btn.disabled;
  btn.disabled = true;
  try { return await fn(); } finally { btn.disabled = wasDisabled; }
}

// Accessibilité : nom accessible pour les boutons de fermeture des fenêtres modales.
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".btn-close").forEach(b => { if (!b.getAttribute("aria-label")) b.setAttribute("aria-label", "Fermer"); });
});

// Erreur réseau (serveur arrêté, Wi-Fi coupé) : message clair plutôt que "Failed to fetch".
window.addEventListener("unhandledrejection", (e) => {
  const msg = e.reason && e.reason.message;
  if (msg && /Failed to fetch|NetworkError|Load failed/i.test(msg)) {
    showToast("Connexion au serveur impossible — vérifiez le réseau.", "error");
    e.preventDefault();
  } else if (msg && msg !== "Authentification requise.") {
    showToast(msg, "error");
  }
});

// Accessibilité : relie chaque <label> sans attribut "for" au champ qui le suit.
document.addEventListener("DOMContentLoaded", () => {
  let n = 0;
  document.querySelectorAll("label.form-label:not([for])").forEach(label => {
    let scope = label.parentElement;
    const field = scope && scope.querySelector("input:not([type=hidden]), select, textarea");
    if (!field) return;
    if (!field.id) field.id = "auto-field-" + (++n);
    label.setAttribute("for", field.id);
  });
});


// Choix segmenté lié à un <select> caché (moyen de paiement...)
function syncSeg(selectId) {
  const sel = document.getElementById(selectId);
  document.querySelectorAll(`[data-seg-for="${selectId}"] button`).forEach(b => {
    b.setAttribute("aria-pressed", String(sel && b.dataset.value === sel.value));
  });
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-seg-for] button");
  if (!b) return;
  const id = b.parentElement.dataset.segFor;
  const sel = document.getElementById(id);
  sel.value = b.dataset.value;
  sel.dispatchEvent(new Event("change", { bubbles: true }));
  syncSeg(id);
});
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-seg-for]").forEach(el => syncSeg(el.dataset.segFor));
});

// Menu "Plus" de la barre du bas (téléphone / tablette portrait)
document.addEventListener("DOMContentLoaded", () => {
  const btn = document.getElementById("btn-more");
  const sheet = document.getElementById("more-sheet");
  const back = document.getElementById("more-backdrop");
  if (!btn || !sheet) return;
  const setOpen = (open) => {
    sheet.hidden = !open; back.hidden = !open;
    btn.setAttribute("aria-expanded", String(open));
  };
  btn.addEventListener("click", () => setOpen(sheet.hidden));
  back.addEventListener("click", () => setOpen(false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !sheet.hidden) { setOpen(false); btn.focus(); } });
  const lock = document.getElementById("btn-lock-caisse-mobile");
  if (lock) lock.addEventListener("click", () => setOpen(false));
});

// Pastille "En attente" dans la navigation
async function refreshParkedBadge() {
  const badges = document.querySelectorAll("[data-parked-count]");
  if (!badges.length) return;
  try {
    const res = await fetch("/api/sales/parked");
    if (!res.ok) return;
    const list = await res.json();
    badges.forEach(b => { b.textContent = list.length; b.hidden = list.length === 0; b.setAttribute("aria-label", `${list.length} ticket(s) en attente`); });
  } catch (e) { /* silencieux : simple confort */ }
}
document.addEventListener("DOMContentLoaded", () => { refreshParkedBadge(); setInterval(refreshParkedBadge, 30000); });
