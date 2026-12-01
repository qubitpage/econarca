/* The world map of the town design: drag to move, wheel or pinch to zoom, tap a country to see it and enter. */
(function () {
  var box = document.querySelector("[data-wmap]"); if (!box) return;
  var view = box.querySelector("[data-wview]"), card = box.querySelector("[data-wcard]");
  var D = JSON.parse(document.getElementById("w-data").textContent), T = D.t;
  var CONT = { eu: [880, 140, 260, 170], na: [60, 20, 700, 330], ca: [470, 270, 230, 130], sa: [480, 400, 380, 420], af: [840, 280, 520, 430], as: [1180, 60, 760, 470], oc: [1560, 440, 440, 300] };
  var vb = [0, 0, 2000, 1000], svg, sel = null;
  function set(v) { vb = clamp(v); if (!svg) return; svg.setAttribute("viewBox", vb.join(" ")); var cw = view.getBoundingClientRect().width; var r = (4 * vb[2] / (cw > 200 ? cw : 1000)).toFixed(2); if (r !== set.r) { set.r = r; svg.querySelectorAll(".pin").forEach(function (c) { c.setAttribute("r", r); }); } }
  function clamp(v) { var w = Math.max(60, Math.min(2000, v[2])), h = w / 2; return [Math.max(-200, Math.min(2200 - w, v[0])), Math.max(-100, Math.min(1100 - h, v[1])), w, h]; }
  function fit(r) { var w = Math.max(r[2], r[3] * 2) * 1.25; set([r[0] + r[2] / 2 - w / 2, r[1] + r[3] / 2 - w / 4, w, w / 2]); }
  function animate(to) { var from = vb.slice(), t0 = performance.now(), dur = 450;
    (function step(t) { var k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); set(from.map(function (a, i) { return a + (to[i] - a) * e; })); if (k < 1) requestAnimationFrame(step); })(t0); }
  function zoomAt(f, cx, cy) { var w = vb[2] * f, h = w / 2; set([cx - (cx - vb[0]) * f, cy - (cy - vb[1]) * f, w, h]); }
  function pt(e) { var r = view.getBoundingClientRect(); return [vb[0] + (e.clientX - r.left) / r.width * vb[2], vb[1] + (e.clientY - r.top) / r.height * vb[3]]; }
  function choose(code, fly) {
    var d = D.c[code]; if (!d) return;
    if (sel) svg.querySelectorAll('[data-c="' + sel + '"]').forEach(function (p) { p.classList.remove("on"); });
    sel = code; svg.querySelectorAll('[data-c="' + code + '"]').forEach(function (p) { p.classList.add("on"); });
    var land = svg.querySelector('path[data-c="' + code + '"]');
    if (fly && land) { var b = land.getBBox(); var w = Math.max(b.width, b.height * 2, 120) * 2.2; animate(clamp([b.x + b.width / 2 - w / 2, b.y + b.height / 2 - w / 4, w, w / 2])); }
    card.innerHTML = '<button type="button" class="wcard-x" aria-label="' + T.close + '">&times;</button>' +
      '<p class="wcard-head">' + (d.f ? '<img src="' + d.f + '" alt="" width="44" height="33">' : "") + '<span><b>' + esc(d.n) + '</b>' + (d.v && d.v !== d.n ? '<small>' + esc(d.v) + '</small>' : "") + '</span></p>' +
      '<dl><div><dt>' + T.capital + '</dt><dd>' + esc(d.cap || "-") + '</dd></div><div><dt>' + T.language + '</dt><dd>' + esc(d.l) + '</dd></div>' +
      '<div><dt>' + T.citizens + '</dt><dd>' + d.cz + '</dd></div><div><dt>' + T.tax + '</dt><dd>' + d.ts + '%</dd></div></dl>' +
      '<a class="t-btn" href="/enter/' + code.toLowerCase() + '">' + T.enter + ' ' + esc(d.n) + '</a>';
    card.hidden = false;
    card.querySelector(".wcard-x").onclick = function () { card.hidden = true; };
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  fetch("/static/world.svg").then(function (r) { return r.text(); }).then(function (txt) {
    view.innerHTML = txt; svg = view.querySelector("svg"); svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    svg.querySelectorAll("[data-c]").forEach(function (p) { if (!D.c[p.getAttribute("data-c")]) p.classList.add("off"); });
    if (window.ResizeObserver) new ResizeObserver(function () { set.r = null; set(vb); }).observe(view);
    var s = box.getAttribute("data-sel"); if (s && D.c[s]) { choose(s, true); } else { set(vb); }
  });
  /* drag, pinch, wheel */
  var ptrs = {}, last = null, moved = 0, pinch = 0;
  view.addEventListener("pointerdown", function (e) { ptrs[e.pointerId] = e; view.setPointerCapture(e.pointerId); last = pt(e); moved = 0; });
  view.addEventListener("pointermove", function (e) {
    if (!ptrs[e.pointerId]) return; ptrs[e.pointerId] = e; var ids = Object.keys(ptrs);
    if (ids.length === 2) { var a = ptrs[ids[0]], b = ptrs[ids[1]], dist = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      if (pinch) { var m = pt({ clientX: (a.clientX + b.clientX) / 2, clientY: (a.clientY + b.clientY) / 2 }); zoomAt(pinch / dist, m[0], m[1]); } pinch = dist; moved = 99; return; }
    var r = view.getBoundingClientRect(), dx = e.movementX / r.width * vb[2], dy = e.movementY / r.height * vb[3]; moved += Math.abs(e.movementX) + Math.abs(e.movementY);
    set([vb[0] - dx, vb[1] - dy, vb[2], vb[3]]);
  });
  function up(e) { delete ptrs[e.pointerId]; if (Object.keys(ptrs).length < 2) pinch = 0;
    if (moved < 6 && e.type === "pointerup") { var el = document.elementFromPoint(e.clientX, e.clientY); var c = el && el.closest && el.closest("[data-c]"); if (c && !c.classList.contains("off")) choose(c.getAttribute("data-c"), true); } }
  view.addEventListener("pointerup", up); view.addEventListener("pointercancel", up);
  view.addEventListener("wheel", function (e) { e.preventDefault(); var p = pt(e); zoomAt(e.deltaY > 0 ? 1.18 : 1 / 1.18, p[0], p[1]); }, { passive: false });
  box.querySelectorAll("[data-z]").forEach(function (b) { b.onclick = function () { var z = +b.getAttribute("data-z"); if (!z) animate([0, 0, 2000, 1000]); else zoomAt(z > 0 ? 0.7 : 1.4, vb[0] + vb[2] / 2, vb[1] + vb[3] / 2); }; });
  box.querySelectorAll("[data-cont]").forEach(function (b) { b.onclick = function () { var r = CONT[b.getAttribute("data-cont")]; var w = Math.max(r[2], r[3] * 2); animate(clamp([r[0] + r[2] / 2 - w / 2, r[1] + r[3] / 2 - w / 4, w, w / 2])); }; });
  var find = box.querySelector("[data-wfind]");
  find.addEventListener("change", function () { var q = find.value.trim().toLowerCase(); for (var k in D.c) { if (D.c[k].n.toLowerCase() === q || (D.c[k].v || "").toLowerCase() === q) { choose(k, true); find.blur(); return; } } });
})();
