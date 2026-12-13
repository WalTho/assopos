// Contrast pass WCAG AA : colle dans la console d'une page de la caisse (127.0.0.1:5170) -> await window.runContrast().
// Parcourt pages x thèmes x largeurs via des iframes de même origine, ouvre chaque modale / tiroir / toast.
window.runContrast = async function (opts) {
  opts = opts || {};
  const pages = opts.pages || ["/", "/cuisine", "/cuisine/historique", "/tickets-en-attente", "/ventes", "/produits", "/clients", "/rapports", "/parametres", "/login", "/nope"];
  const themes = opts.themes || ["light", "ink", "graphite"], widths = opts.widths || [375, 768, 1280];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const cv = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  function rgba(c) { cv.clearRect(0, 0, 1, 1); cv.fillStyle = "#000"; cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; }
  const lin = (v) => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); };
  const L = (c) => .2126 * lin(c[0]) + .7152 * lin(c[1]) + .0722 * lin(c[2]);
  const over = (f, b) => [0, 1, 2].map((i) => f[i] * f[3] + b[i] * (1 - f[3]));
  function check(win) {
    const doc = win.document, out = [];
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT);
    const seen = new Set();
    while (walker.nextNode()) {
      const n = walker.currentNode; if (!n.nodeValue.trim()) continue;
      const el = n.parentElement; if (!el || seen.has(el)) continue; seen.add(el);
      if (el.closest("script,style,noscript,[hidden],[disabled],option")) continue;
      const cs = win.getComputedStyle(el);
      if (cs.visibility === "hidden" || cs.display === "none") continue;
      const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) continue;
      let op = 1, hid = false;
      for (let e = el; e && e !== doc.documentElement; e = e.parentElement) { const s = win.getComputedStyle(e); op *= parseFloat(s.opacity); if (s.display === "none") hid = true; }
      if (hid || op < .05) continue;
      // arrière-plan : empile les fonds jusqu'à un fond opaque
      const stack = []; let e = el;
      for (; e && e.nodeType === 1; e = e.parentElement) {
        const s = win.getComputedStyle(e); const bg = rgba(s.backgroundColor);
        if (bg[3] > 0) stack.push(bg); if (bg[3] >= 1) break;
      }
      let base = [255, 255, 255]; if (!e || e.nodeType !== 1) base = rgba(win.getComputedStyle(doc.body).backgroundColor).slice(0, 3);
      let bgc = base; for (let i = stack.length - 1; i >= 0; i--) bgc = over(stack[i], bgc);
      let fg = rgba(cs.color); fg[3] *= op; const fgc = over(fg, bgc);
      const l1 = L(fgc), l2 = L(bgc), ratio = (Math.max(l1, l2) + .05) / (Math.min(l1, l2) + .05);
      const px = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight) >= 700;
      const need = (px >= 24 || (px >= 18.66 && bold)) ? 3 : 4.5;
      if (ratio < need - 0.01) out.push({ t: n.nodeValue.trim().slice(0, 30), cls: (el.className && el.className.baseVal === undefined ? el.className : "").toString().slice(0, 40) || el.tagName, ratio: +ratio.toFixed(2), need });
    }
    return out;
  }
  const fails = []; let n = 0;
  for (const w of widths) for (const th of themes) {
    localStorage.setItem("pos-theme", th);
    for (const p of pages) {
      const f = document.createElement("iframe"); f.style.cssText = `position:fixed;left:0;top:0;width:${w}px;height:900px;border:0;opacity:0;pointer-events:none`;
      document.body.appendChild(f);
      await new Promise((res) => { f.onload = res; f.src = p; });
      await sleep(900);
      const win = f.contentWindow, tag = `${p}@${w}/${th}`;
      { const st = win.document.createElement("style"); st.textContent = "*,*::before,*::after{transition:none!important;animation:none!important}"; win.document.head.appendChild(st); }  // le volet caché du navigateur fige les transitions
      if (win.document.documentElement.getAttribute("data-theme") !== th) fails.push({ tag, err: "theme not applied: " + win.document.documentElement.getAttribute("data-theme") });
      if (p === "/") { const ts = win.document.querySelectorAll(".product-tile"); for (let i = 0; i < Math.min(4, ts.length); i++) { ts[i].click(); await sleep(60); } }
      const add = (what, arr) => { n++; arr.forEach((x) => fails.push(Object.assign({ tag: tag + " " + what }, x))); };
      add("page", check(win));
      const B = win.bootstrap;
      if (B) {
        for (const m of win.document.querySelectorAll(".modal")) {
          try { const inst = B.Modal.getOrCreateInstance(m); inst.show(); await sleep(450); add("modal#" + m.id, check(win)); inst.hide(); await sleep(350); } catch (e) { fails.push({ tag, err: "modal " + m.id + " " + e }); }
        }
      }
      if (typeof win.showToast === "function") { win.showToast("Ticket encaissé", "ok"); win.showToast("Erreur de test", "error"); await sleep(400); add("toast", check(win)); }
      const fab = win.document.querySelector(".cart-fab"); if (fab && w < 900) { fab.click(); await sleep(450); add("drawer", check(win)); }
      const more = win.document.querySelector("#btn-more"); if (more && w < 900) { more.click(); await sleep(350); add("more", check(win)); }
      f.remove();
    }
  }
  localStorage.removeItem("pos-theme");
  window.__contrast = { checks: n, fails };
  return { checks: n, fails: fails.length, sample: fails.slice(0, 40) };
};
