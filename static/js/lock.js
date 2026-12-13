// Verrouillage de caisse : purement côté navigateur. La session reste valide
// côté serveur (rien n'est perdu — le panier en cours n'est pas touché), on
// affiche juste un écran de saisie de mot de passe par-dessus tout le reste.
function showLockOverlay() {
  const overlay = document.getElementById("lock-overlay");
  if (!overlay) return;
  overlay.style.display = "flex";
  document.getElementById("lock-error").style.display = "none";
  document.getElementById("lock-password").value = "";
  setTimeout(() => document.getElementById("lock-password").focus(), 100);
}

function hideLockOverlay() {
  const overlay = document.getElementById("lock-overlay");
  if (overlay) overlay.style.display = "none";
}

async function attemptUnlock() {
  const password = document.getElementById("lock-password").value;
  const errorEl = document.getElementById("lock-error");
  if (!password) return;
  try {
    const res = await fetch("/api/auth/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    });
    const data = await res.json();
    if (res.ok && data.ok) {
      hideLockOverlay();
    } else {
      errorEl.textContent = data.error || "Mot de passe incorrect.";
      errorEl.style.display = "block";
      document.getElementById("lock-password").value = "";
      document.getElementById("lock-password").focus();
    }
  } catch (e) {
    errorEl.textContent = "Erreur réseau — réessayez.";
    errorEl.style.display = "block";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const lockBtn = document.getElementById("btn-lock-caisse");
  const lockBtnMobile = document.getElementById("btn-lock-caisse-mobile");
  if (lockBtn) lockBtn.addEventListener("click", showLockOverlay);
  if (lockBtnMobile) lockBtnMobile.addEventListener("click", showLockOverlay);

  const unlockBtn = document.getElementById("btn-unlock");
  if (unlockBtn) unlockBtn.addEventListener("click", attemptUnlock);
  const passwordInput = document.getElementById("lock-password");
  if (passwordInput) {
    passwordInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") attemptUnlock();
    });
  }
});
