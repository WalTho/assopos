// Thèmes : Clair, Vert encre (sombre par défaut), Graphite (sombre neutre).
// Choix de l'appareil (localStorage "pos-theme"), sinon réglage de la caisse, sinon préférence du système (sombre = Vert encre).
(function () {
  var root = document.documentElement;
  var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  var ORDER = ["light", "ink", "graphite"];
  var META = {
    light: { label: "Clair", icon: "#i-sun", color: "#ffc22e", mode: "light" },
    ink: { label: "Vert encre", icon: "#i-moon", color: "#0a110f", mode: "dark" },
    graphite: { label: "Graphite", icon: "#i-half", color: "#1b1a18", mode: "dark" }
  };
  function norm(t) { return t === "dark" ? "ink" : (META[t] ? t : null); }
  function stored() { try { return norm(localStorage.getItem("pos-theme")); } catch (e) { return null; } }
  function resolve(force) {
    var f = norm(force); if (f) return f;
    var s = stored(); if (s) return s;
    var d = norm(root.getAttribute("data-theme-default")); if (d) return d;
    return mq && mq.matches ? "ink" : "light";
  }
  function paint(t) {
    var m = META[t];
    root.setAttribute("data-theme", t);
    root.setAttribute("data-mode", m.mode);
    var mc = document.getElementById("meta-theme-color"); if (mc) mc.content = m.color;
    var next = META[ORDER[(ORDER.indexOf(t) + 1) % ORDER.length]];
    document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
      var use = b.querySelector("[data-theme-icon] use"); if (use) use.setAttribute("href", m.icon);
      var lab = b.querySelector("[data-theme-label]"); if (lab) lab.textContent = m.label;
      b.setAttribute("aria-label", "Thème actuel : " + m.label + ". Passer à " + next.label);
      b.title = b.getAttribute("aria-label");
    });
  }
  window.posTheme = {
    apply: function (force) { paint(resolve(force)); },
    set: function (t) { try { if (t) localStorage.setItem("pos-theme", t); else localStorage.removeItem("pos-theme"); } catch (e) {} },
    toggle: function () {
      var cur = root.getAttribute("data-theme");
      var next = ORDER[(ORDER.indexOf(cur) + 1) % ORDER.length];
      this.set(next); paint(next);
    }
  };
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-theme-toggle]");
    if (b) window.posTheme.toggle();
  });
  if (mq && mq.addEventListener) mq.addEventListener("change", function () { if (!stored()) paint(resolve()); });
  window.addEventListener("storage", function (e) { if (e.key === "pos-theme") paint(resolve()); });
  paint(resolve());
})();
