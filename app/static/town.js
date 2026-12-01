/* Town: on touch screens the first tap on a building shows its card, the second goes in. The wide town starts centred. */
(function () {
  var town = document.querySelector("[data-town]");
  if (!town) return;
  if (town.scrollWidth > town.clientWidth) town.scrollLeft = (town.scrollWidth - town.clientWidth) / 2;
  var touch = window.matchMedia("(hover: none)").matches;
  town.querySelectorAll(".t-spot").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (!touch || a.classList.contains("show")) return;
      e.preventDefault();
      town.querySelectorAll(".t-spot.show").forEach(function (o) { o.classList.remove("show"); });
      a.classList.add("show");
    });
  });
})();
/* Share buttons: the phone's own share sheet when there is one, else copy the link. */
document.addEventListener("click", function (e) {
  var b = e.target.closest && e.target.closest("[data-share]"); if (!b) return;
  var url = location.origin + b.getAttribute("data-share"), w = {};
  try { w = JSON.parse((document.getElementById("share-words") || {}).textContent || "{}"); } catch (x) {}
  if (navigator.share) { navigator.share({ title: b.getAttribute("data-title") || document.title, url: url }).catch(function () {}); return; }
  (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(function () { b.textContent = w.copied || "Link copied."; },
    function () { prompt("", url); });
});
/* Photo gallery: arrows, keyboard, swipe, numbered position and a full-screen view. */
document.querySelectorAll("[data-gallery]").forEach(function (g) {
  var main = g.querySelector(".g-main"), th = [].slice.call(g.querySelectorAll(".g-th")), n = g.querySelector("[data-gi]");
  var srcs = th.length ? th.map(function (b) { return b.dataset.src; }) : [main.src], i = 0;
  function go(k) { i = (k + srcs.length) % srcs.length; main.src = srcs[i]; if (n) n.textContent = i + 1;
    th.forEach(function (b, j) { b.classList.toggle("on", j === i); }); if (box) box.querySelector("img").src = srcs[i]; }
  th.forEach(function (b, j) { b.addEventListener("click", function () { go(j); }); });
  var p = g.querySelector(".g-prev"), q = g.querySelector(".g-next");
  if (p) p.onclick = function () { go(i - 1); }; if (q) q.onclick = function () { go(i + 1); };
  var x0 = null;
  main.addEventListener("touchstart", function (e) { x0 = e.touches[0].clientX; }, { passive: true });
  main.addEventListener("touchend", function (e) { if (x0 === null) return; var d = e.changedTouches[0].clientX - x0; if (Math.abs(d) > 40) go(i + (d < 0 ? 1 : -1)); x0 = null; });
  var box = null;
  function full() {
    box = document.createElement("div"); box.className = "g-box"; box.setAttribute("role", "dialog");
    box.innerHTML = '<img alt=""><button type="button" class="g-nav g-prev" aria-label="&#8249;">&#8249;</button><button type="button" class="g-nav g-next" aria-label="&#8250;">&#8250;</button><button type="button" class="g-close" aria-label="&times;">&times;</button>';
    box.querySelector("img").src = srcs[i]; document.body.appendChild(box); document.body.style.overflow = "hidden";
    box.querySelector(".g-prev").onclick = function () { go(i - 1); }; box.querySelector(".g-next").onclick = function () { go(i + 1); };
    box.querySelector(".g-close").onclick = shut; box.addEventListener("click", function (e) { if (e.target === box) shut(); });
    if (srcs.length < 2) box.querySelectorAll(".g-nav").forEach(function (b) { b.hidden = true; });
  }
  function shut() { if (box) { box.remove(); box = null; document.body.style.overflow = ""; } }
  var f = g.querySelector(".g-full"); if (f) f.onclick = full; main.addEventListener("click", full);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") shut(); else if (e.key === "ArrowLeft" && (box || g.contains(document.activeElement))) go(i - 1);
    else if (e.key === "ArrowRight" && (box || g.contains(document.activeElement))) go(i + 1); });
});
