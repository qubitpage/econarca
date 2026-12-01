/* World entry: pick a continent on the arc, a country on the map or in the list, then enter. Without this script the list links still work. */
(function () {
  var gate = document.querySelector("[data-gate]");
  if (!gate) return;
  var D = JSON.parse(document.getElementById("gate-data").textContent), C = D.c, T = D.t;
  var mapBox = gate.querySelector(".gate-map"), doc = gate.querySelector(".gate-doc"), hint = gate.querySelector(".gate-hint"),
      back = gate.querySelector(".gate-back"), arc = gate.querySelector(".arc"), body = gate.querySelector(".gate-body"),
      chips = [].slice.call(gate.querySelectorAll(".cchip")), stations = [].slice.call(gate.querySelectorAll(".station"));
  var sel = null, vb = null, raf = 0, cache = {};
  var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function svg() { return mapBox.querySelector("svg"); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function fact(k, v) { return "<div><dt>" + esc(k) + "</dt><dd>" + esc(v) + "</dd></div>"; }
  function full() { return [0, 0, 1000, +svg().dataset.h]; }
  function setVB(a) { var s = svg(); if (!s) return; vb = a; s.setAttribute("viewBox", a.map(function (v) { return v.toFixed(1); }).join(" ")); s.style.setProperty("--u", (a[2] / 1000).toFixed(4)); s.classList.toggle("zoomed", a[2] < 640); }
  function zoom(to) {
    var s = svg(); if (!s) return;
    cancelAnimationFrame(raf);
    var from = vb || full();
    if (calm) { setVB(to); return; }
    var t0 = performance.now();
    (function step(now) {
      var k = Math.min(1, (now - t0) / 560), e = 1 - Math.pow(1 - k, 3);
      setVB(from.map(function (v, i) { return v + (to[i] - v) * e; }));
      if (k < 1) raf = requestAnimationFrame(step);
    })(t0);
  }
  function box(code) {
    var s = svg(), H = +s.dataset.h, x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    s.querySelectorAll('[data-c="' + code + '"]').forEach(function (el) {
      var b = el.getBBox(); x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y); x1 = Math.max(x1, b.x + b.width); y1 = Math.max(y1, b.y + b.height);
    });
    if (x1 < x0) return full();
    var ar = 1000 / H, w = Math.max((x1 - x0) * 1.45, 170), h = Math.max((y1 - y0) * 1.45, 170 / ar), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    if (w / h < ar) w = h * ar; else h = w / ar;
    if (w >= 1000) return full();
    return [Math.min(Math.max(cx - w / 2, 0), 1000 - w), Math.min(Math.max(cy - h / 2, 0), H - h), w, h];
  }
  function mark(code) {
    var s = svg(); if (!s) return;
    s.querySelectorAll(".sel").forEach(function (e) { e.classList.remove("sel"); });
    if (!code) return;
    var top = s.querySelector(".dot,.cities");
    s.querySelectorAll('[data-c="' + code + '"],[data-for="' + code + '"]').forEach(function (e) {
      e.classList.add("sel");
      if (e.tagName === "path") s.insertBefore(e, top);
    });
  }
  function pick(code, quiet) {
    var c = C[code]; if (!c) return;
    sel = code; mark(code);
    if (!quiet && svg()) { var bx = box(code); zoom(bx); back.hidden = bx[2] >= 1000; }
    chips.forEach(function (a) { a.classList.toggle("sel", a.dataset.c === code); });
    doc.innerHTML = '<header class="doc-head">' + (c.f ? '<img src="' + c.f + '" alt="" width="64" height="48">' : "") + "<div><h3>" + esc(c.n) + "</h3>" +
      (c.v && c.v !== c.n ? "<small>" + esc(c.v) + "</small>" : "") + "</div></header>" +
      '<dl class="facts">' + fact(T.capital, c.cap) + fact(T.language, c.l) + fact(T.citizens, c.cz) + fact(T.taxs, c.ts + "%") + fact(T.taxg, c.tg + "%") + "</dl>" +
      (c.ct.length ? '<p class="doc-cities">' + c.ct.map(function (n) { return '<span class="tag">' + esc(n) + "</span>"; }).join("") + "</p>" : "") +
      '<a class="btn" href="/enter/' + code.toLowerCase() + '">' + esc(T.enter) + " " + esc(c.n) + "</a>";
    doc.hidden = false; hint.hidden = true;
    if (!quiet && window.matchMedia("(max-width: 899px)").matches) body.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  }
  function centre(b, smooth) { arc.scrollTo({ left: b.offsetLeft - arc.clientWidth / 2, behavior: smooth && !calm ? "smooth" : "auto" }); }
  function bind() {
    var s = svg(); if (!s) return;
    s.addEventListener("click", function (e) { var el = e.target.closest("[data-c]"); if (el) pick(el.dataset.c); });
  }
  function load(k, done) {
    var cur = svg();
    if (cur && cur.dataset.cont === k) { done(false); return; }
    function put(h) { mapBox.innerHTML = h; vb = null; bind(); done(true); }
    if (cache[k]) { put(cache[k]); return; }
    mapBox.classList.add("loading");
    fetch("/world/map/" + k).then(function (r) { if (!r.ok) throw 0; return r.text(); })
      .then(function (h) { cache[k] = h; mapBox.classList.remove("loading"); put(h); })
      .catch(function () { mapBox.classList.remove("loading"); });
  }
  function setCont(k) {
    stations.forEach(function (b) { var on = b.dataset.cont === k; b.setAttribute("aria-pressed", on ? "true" : "false"); if (on) centre(b, true); });
    chips.forEach(function (a) { a.hidden = a.dataset.k !== k; a.classList.remove("sel"); });
    sel = null; doc.hidden = true; hint.hidden = false; back.hidden = true;
    load(k, function (fresh) { if (!fresh) { mark(null); zoom(full()); } });
  }
  gate.addEventListener("click", function (e) {
    var a = e.target.closest(".cchip");
    if (a) { e.preventDefault(); pick(a.dataset.c); return; }
    var b = e.target.closest(".station");
    if (b && !b.disabled && b.getAttribute("aria-pressed") !== "true") setCont(b.dataset.cont);
  });
  back.addEventListener("click", function () { zoom(full()); back.hidden = true; });
  bind();
  stations.forEach(function (b) { if (b.getAttribute("aria-pressed") === "true") centre(b, false); });
  if (gate.dataset.sel) pick(gate.dataset.sel, true);
})();