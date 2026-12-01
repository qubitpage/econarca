/* Engraved seals: every citizen, nation and market gets its own rosette, drawn from its name. */
(function () {
  var n = 0;
  function rng(seed) {
    var h = 2166136261;
    for (var i = 0; i < seed.length; i++) { h ^= seed.charCodeAt(i); h = Math.imul(h, 16777619); }
    return function () { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 100000) / 100000; };
  }
  function seal(el) {
    var r = rng(String(el.dataset.seal || "econarca")), c = 100;
    var k = 5 + Math.floor(r() * 9), m = 2 * k + 1 + 2 * Math.floor(r() * 4);
    var layers = +(el.dataset.layers || 7), w = el.dataset.w || 0.7, paths = "";
    for (var i = 0; i < layers; i++) {
      var R = c * (0.5 + 0.4 * (layers > 1 ? i / (layers - 1) : 1)), a = c * (0.09 + 0.05 * r()), b = c * (0.03 + 0.035 * r());
      var ph = i * Math.PI / (layers * 1.5), d = "";
      for (var s = 0; s <= 360; s += 1) {
        var t = s * Math.PI / 180, rad = R + a * Math.sin(k * t + ph) + b * Math.sin(m * t - 2 * ph);
        d += (s ? "L" : "M") + (c + rad * Math.cos(t)).toFixed(1) + " " + (c + rad * Math.sin(t)).toFixed(1);
      }
      paths += '<path d="' + d + 'Z" pathLength="1"/>';
    }
    var stroke = "currentColor", defs = "";
    if (el.dataset.foil) {
      var id = "foil" + (n++);
      defs = '<defs><linearGradient id="' + id + '" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#54F0DC"/><stop offset=".35" stop-color="#9A85FF"/><stop offset=".65" stop-color="#FF86D8"/><stop offset="1" stop-color="#FFCF5C"/></linearGradient></defs>';
      stroke = "url(#" + id + ")";
    }
    el.innerHTML = '<svg viewBox="-22 -22 244 244" aria-hidden="true">' + defs + '<g fill="none" stroke="' + stroke + '" stroke-width="' + w + '">' + paths + "</g></svg>";
  }
  document.querySelectorAll("[data-seal]").forEach(seal);
  window.ecoSeal = function (root) { root.querySelectorAll("[data-seal]").forEach(seal); };
  var root = document.documentElement;
  function foil(v) { root.style.setProperty("--foil", (Math.round(v) % 300) + "%"); }
  addEventListener("scroll", function () { foil(scrollY / 6); }, { passive: true });
  addEventListener("pointermove", function (e) { foil(e.clientX / innerWidth * 100 + scrollY / 6); }, { passive: true });
})();
