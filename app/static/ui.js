/* Small interface helpers. Show or hide a password. */
document.addEventListener("click", function (e) {
  var b = e.target.closest("[data-pw]");
  if (!b) return;
  var i = b.parentNode.querySelector("input");
  var show = i.type === "password";
  i.type = show ? "text" : "password";
  b.textContent = show ? b.dataset.hide : b.dataset.show;
  b.setAttribute("aria-pressed", show ? "true" : "false");
});/* Passport cover: opens once on the first visit. */
document.addEventListener("click", function (e) {
  var c = e.target.closest(".book-cover");
  if (c) c.parentNode.classList.remove("closed");
});
/* Listing gallery: tap a small photo to show it large. */
document.addEventListener("click", function (e) {
  var b = e.target.closest(".g-th");
  if (b) b.closest("[data-gallery]").querySelector(".g-main").src = b.dataset.src;
});
/* Conversation: keep the newest message in view and fetch new ones every few seconds. */
(function () {
  var chat = document.querySelector("[data-chat]");
  if (!chat) return;
  function last() { var m = chat.querySelectorAll(".msg"); return m.length ? m[m.length - 1].dataset.id : 0; }
  chat.scrollTop = chat.scrollHeight;
  setInterval(function () {
    if (document.hidden) return;
    fetch(chat.dataset.chat + "?part=1&after=" + last(), { credentials: "same-origin" }).then(function (r) { return r.ok ? r.text() : ""; }).then(function (h) {
      if (h.trim()) { chat.insertAdjacentHTML("beforeend", h); chat.scrollTop = chat.scrollHeight; }
    }).catch(function () {});
  }, 6000);
})();

/* Ask before an action that cannot be undone. */
document.addEventListener("submit", function (e) {
  var q = e.target.getAttribute && e.target.getAttribute("data-confirm");
  if (q && !e.target.dataset.sure) {
    e.preventDefault();
    var b = e.target.querySelector("button");
    if (b.dataset.asked) { e.target.dataset.sure = "1"; e.target.submit(); return; }
    b.dataset.asked = "1"; b.dataset.label = b.textContent; b.textContent = q; b.classList.add("warn");
    setTimeout(function () { delete b.dataset.asked; b.textContent = b.dataset.label; b.classList.remove("warn"); }, 5000);
  }
});

/* Listing form: show only the categories of the chosen market. */
(function () {
  var cats = document.querySelector("[data-cats]");
  if (!cats) return;
  var market = cats.form.querySelector("[name=market]");
  function sync() {
    [].forEach.call(cats.options, function (o) {
      var show = !o.dataset.m || o.dataset.m === market.value;
      o.hidden = !show; o.disabled = !show;
      if (!show && o.selected) cats.value = "";
    });
  }
  market.addEventListener("change", sync); sync();
})();
/* Copy a field (invitation link). */
document.addEventListener("click", function (e) {
  var b = e.target.closest("[data-copy]");
  if (!b) return;
  var i = document.getElementById(b.dataset.copy);
  i.select();
  if (navigator.clipboard) navigator.clipboard.writeText(i.value).catch(function () {}); else document.execCommand("copy");
});
/* City, town or village: suggestions from the country's full list of localities, down to villages. */
(function () {
  [].forEach.call(document.querySelectorAll("[data-place],[data-place-from]"), function (inp) {
    var hid = inp.parentNode.querySelector("[name=place_id]"), list = inp.parentNode.querySelector(".plist"), timer, seq = 0;
    if (!hid || !list) return;
    function cc() { var s = inp.dataset.placeFrom && document.getElementById(inp.dataset.placeFrom); return s ? s.value : inp.dataset.place; }
    function close() { list.hidden = true; list.innerHTML = ""; }
    function show(rows) {
      list.innerHTML = "";
      rows.forEach(function (r) {
        var b = document.createElement("button");
        b.type = "button"; b.dataset.id = r.id; b.dataset.label = r.label;
        var n = document.createElement("b"); n.textContent = r.name; b.appendChild(n);
        if (r.sub) { var s = document.createElement("span"); s.textContent = r.sub; b.appendChild(s); }
        list.appendChild(b);
      });
      list.hidden = !rows.length;
    }
    inp.addEventListener("input", function () {
      hid.value = "";
      clearTimeout(timer);
      var q = inp.value.trim(), mine = ++seq;
      if (q.length < 2 || !cc()) { close(); return; }
      timer = setTimeout(function () {
        fetch("/places?c=" + encodeURIComponent(cc()) + "&q=" + encodeURIComponent(q)).then(function (r) { return r.ok ? r.json() : []; })
          .then(function (rows) { if (mine === seq) show(rows); }).catch(function () {});
      }, 180);
    });
    list.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      inp.value = b.dataset.label; hid.value = b.dataset.id; close(); inp.focus();
    });
    inp.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
    var sel = inp.dataset.placeFrom && document.getElementById(inp.dataset.placeFrom);
    if (sel) sel.addEventListener("change", function () { inp.value = ""; hid.value = ""; close(); });
  });
})();
/* First-visit tour: points at each part of the menu in turn. Shown once; "Show me around" starts it again. */
(function () {
  var data = document.getElementById("tour-data");
  if (!data) return;
  var cfg = JSON.parse(data.textContent), i = 0, ring, card;
  function visible(el) { var r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden"; }
  function target(key) {
    if (!key) return null;
    var all = document.querySelectorAll('[data-t="' + key + '"]');
    for (var k = 0; k < all.length; k++) if (visible(all[k])) return all[k];
    return null;
  }
  var steps = cfg.steps.filter(function (s) { return !s[0] || target(s[0]); });
  function finish() {
    if (ring) ring.remove();
    if (card) card.remove();
    document.removeEventListener("keydown", onKey);
    var csrf = document.querySelector("input[name=csrf]");
    if (cfg.auth && csrf) fetch("/tour/done", { method: "POST", credentials: "same-origin", body: new URLSearchParams({ csrf: csrf.value }) }).catch(function () {});
    if (location.search.indexOf("tour=1") > -1 && history.replaceState) history.replaceState(null, "", location.pathname);
  }
  function onKey(e) { if (e.key === "Escape") finish(); }
  function show() {
    var s = steps[i], el = target(s[0]), last = i === steps.length - 1;
    card.innerHTML = "";
    var n = document.createElement("small"); n.textContent = (i + 1) + " / " + steps.length; card.appendChild(n);
    var h = document.createElement("b"); h.textContent = s[1]; card.appendChild(h);
    var p = document.createElement("p"); p.textContent = s[2]; card.appendChild(p);
    var row = document.createElement("div");
    if (!last) { var skip = document.createElement("button"); skip.type = "button"; skip.className = "alt small"; skip.textContent = cfg.skip; skip.onclick = finish; row.appendChild(skip); }
    var next = document.createElement("button"); next.type = "button"; next.className = "small"; next.textContent = last ? cfg.done : cfg.next;
    next.onclick = function () { if (last) finish(); else { i++; show(); } };
    row.appendChild(next); card.appendChild(row);
    card.style.top = card.style.bottom = "";
    if (el) {
      var r = el.getBoundingClientRect(), pad = 6;
      ring.style.cssText = "left:" + (r.left - pad) + "px;top:" + (r.top - pad) + "px;width:" + (r.width + 2 * pad) + "px;height:" + (r.height + 2 * pad) + "px";
      if (r.top > innerHeight / 2) card.style.bottom = (innerHeight - r.top + 18) + "px"; else card.style.top = (r.bottom + 18) + "px";
    } else {
      ring.style.cssText = "left:50%;top:50%;width:0;height:0";
      card.style.top = Math.max(90, innerHeight / 2 - 110) + "px";
    }
    next.focus();
  }
  function start() {
    if (!steps.length) return;
    ring = document.createElement("div"); ring.className = "tour-ring";
    card = document.createElement("div"); card.className = "tour-card"; card.setAttribute("role", "dialog");
    document.body.appendChild(ring); document.body.appendChild(card);
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", function () { if (card.isConnected) show(); });
    show();
  }
  var cover = document.querySelector(".closed .book-cover");          // the passport opens first, then the tour
  if (cover) cover.addEventListener("click", function () { setTimeout(start, 900); }, { once: true }); else start();
})();
/* Feedback: a message that just arrived is brought into view; photos are previewed before sending; every form shows that it is
   being sent and cannot be sent twice; forms with files show an upload bar. */
(function () {
  var W = {}; try { W = JSON.parse(document.getElementById("ui-words").textContent); } catch (e) {}
  var MAX = 20 * 1024 * 1024;
  var flash = document.querySelector("[data-flash]");
  if (flash) setTimeout(function () { flash.scrollIntoView({ block: "center", behavior: "smooth" }); flash.classList.add("shown"); }, 150);

  document.addEventListener("change", function (e) {
    var inp = e.target;
    if (!inp.matches || !inp.matches("input[type=file]")) return;
    var box = inp.nextElementSibling && inp.nextElementSibling.classList.contains("previews") ? inp.nextElementSibling : null;
    if (!box) { box = document.createElement("div"); box.className = "previews"; inp.insertAdjacentElement("afterend", box); }
    box.innerHTML = "";
    [].forEach.call(inp.files, function (f) {
      var item = document.createElement("figure"), cap = document.createElement("figcaption");
      if (/^image\//.test(f.type)) { var im = document.createElement("img"); im.src = URL.createObjectURL(f); im.alt = ""; item.appendChild(im); }
      cap.textContent = f.name + " (" + (f.size / 1048576).toFixed(1) + " MB)";
      if (/^image\//.test(f.type) && f.size > MAX) { cap.textContent += " - " + (W.big || ""); item.className = "toobig"; }
      item.appendChild(cap); box.appendChild(item);
    });
  });

  function busy(form, btn) {
    form.dataset.busy = "1";
    var b = btn || form.querySelector("button:not([type=button])");
    if (b) { b.dataset.label = b.textContent; b.classList.add("busy"); b.textContent = W.sending || "…"; }
    setTimeout(function () { [].forEach.call(form.querySelectorAll("button"), function (x) { x.disabled = true; }); }, 0);
  }
  function free(form) {
    delete form.dataset.busy;
    [].forEach.call(form.querySelectorAll("button"), function (x) { x.disabled = false; if (x.dataset.label) { x.textContent = x.dataset.label; x.classList.remove("busy"); } });
  }
  function hasFile(form) {
    return [].some.call(form.querySelectorAll("input[type=file]"), function (i) { return i.files && i.files.length; });
  }
  function note(form, text) {
    var n = form.querySelector(".upnote") || form.insertBefore(document.createElement("p"), form.firstChild);
    n.className = "upnote flash bad"; n.setAttribute("role", "alert"); n.textContent = text; n.scrollIntoView({ block: "center" });
  }

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (e.defaultPrevented || !form.matches || !form.matches("form") || form.classList.contains("thumbs") || (form.method || "").toLowerCase() !== "post") return;   // thumbs send themselves (below)
    if (form.dataset.busy) { e.preventDefault(); return; }
    var btn = e.submitter && e.submitter.tagName === "BUTTON" ? e.submitter : null;
    if (!hasFile(form) || !window.XMLHttpRequest || !window.FormData) { busy(form, btn); return; }
    var tooBig = [].some.call(form.querySelectorAll("input[type=file]"), function (i) {
      return [].some.call(i.files, function (f) { return /^image\//.test(f.type) && f.size > MAX; });
    });
    if (tooBig) { e.preventDefault(); note(form, W.big || "Too large."); return; }
    e.preventDefault();
    var data = new FormData(form);
    if (btn && btn.name) data.append(btn.name, btn.value);
    var bar = form.querySelector(".upbar");
    if (!bar) {
      bar = document.createElement("div"); bar.className = "upbar"; bar.setAttribute("role", "progressbar"); bar.setAttribute("aria-valuemin", "0"); bar.setAttribute("aria-valuemax", "100");
      bar.innerHTML = "<i></i><span></span>";
      (btn || form.lastElementChild).insertAdjacentElement("beforebegin", bar);
    }
    function set(p) { bar.firstChild.style.width = p + "%"; bar.lastChild.textContent = (W.uploading || "") + " " + p + "%"; bar.setAttribute("aria-valuenow", p); }
    set(0); busy(form, btn);
    var x = new XMLHttpRequest();
    x.open("POST", form.action);
    x.upload.onprogress = function (ev) { if (ev.lengthComputable) set(Math.min(99, Math.round(ev.loaded / ev.total * 100))); };
    x.onload = function () {
      set(100);
      if (x.status >= 200 && x.status < 400 && x.responseText.indexOf("<html") > -1) {
        if (history.replaceState && x.responseURL) history.replaceState(null, "", x.responseURL);
        document.open(); document.write(x.responseText); document.close();
      } else { free(form); bar.remove(); note(form, x.status === 413 ? (W.big || "") : (W.failed || "")); }
    };
    x.onerror = x.ontimeout = function () { free(form); bar.remove(); note(form, W.failed || ""); };
    x.send(data);
  }, false);
  window.addEventListener("pageshow", function (ev) { if (ev.persisted) [].forEach.call(document.querySelectorAll("form[data-busy]"), free); });
})();
/* The introduction of an institution stays closed once the citizen has closed it. */
(function () {
  var a = document.querySelector("details[data-about]");
  if (!a) return;
  var key = "about-" + a.dataset.about;
  try { if (localStorage.getItem(key) === "0") a.open = false; } catch (e) {}
  a.addEventListener("toggle", function () { try { localStorage.setItem(key, a.open ? "1" : "0"); } catch (e) {} });
})();
/* Thumbs on listings: send without leaving the page and update the counts in place.
   Without JavaScript the form still posts and the page reloads. */
document.addEventListener("submit", function (e) {
  var f = e.target;
  if (!f.classList || !f.classList.contains("thumbs") || !window.fetch) return;
  var b = e.submitter;
  if (!b || !b.classList.contains("th")) return;
  e.preventDefault();
  var data = new FormData(f);
  data.set(b.name, b.value);
  var btns = f.querySelectorAll("button.th");
  btns.forEach(function (x) { x.disabled = true; });
  fetch(f.action, { method: "POST", body: data, headers: { "x-fetch": "1" }, credentials: "same-origin" })
    .then(function (r) {
      if (r.redirected || (r.headers.get("content-type") || "").indexOf("json") < 0) { location.href = r.url || "/login"; return null; }
      return r.json();
    })
    .then(function (j) {
      btns.forEach(function (x) { x.disabled = false; });
      if (!j) return;
      var old = f.querySelector(".th-err"); if (old) old.remove();
      if (!j.ok) {
        var m = document.createElement("small"); m.className = "th-err"; m.setAttribute("role", "status"); m.textContent = j.error; f.appendChild(m); return;
      }
      var up = btns[0], dn = btns[1], nums = f.querySelectorAll("b");
      up.classList.toggle("on", j.mine === 1); up.value = j.mine === 1 ? "none" : "up"; up.setAttribute("aria-pressed", j.mine === 1);
      dn.classList.toggle("on", j.mine === -1); dn.value = j.mine === -1 ? "none" : "down"; dn.setAttribute("aria-pressed", j.mine === -1);
      if (nums.length >= 2) { nums[0].textContent = j.up; nums[1].textContent = j.down; } else if (nums.length) { nums[0].textContent = j.score; }
    })
    .catch(function () { btns.forEach(function (x) { x.disabled = false; }); f.submit(); });
});

/* Endless lists: the next page loads when the reader reaches the "Load more" link (it stays as a plain link without JavaScript). */
(function () {
  function hook(a) {
    if (!a || a.dataset.hooked) return;
    a.dataset.hooked = "1";
    var busy = false;
    function load() {
      if (busy) return; busy = true; a.classList.add("busy");
      var url = a.href + (a.href.indexOf("?") < 0 ? "?" : "&") + "part=1";
      fetch(url, { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" }).then(function (r) { return r.text(); }).then(function (html) {
        var box = document.createElement("div"); box.innerHTML = html;
        var list = document.querySelector(a.dataset.more || ".notes"), got = box.querySelector(a.dataset.more || ".notes");
        if (list && got) { while (got.firstElementChild) { var el = got.firstElementChild; list.appendChild(el); if (window.ecoSeal) window.ecoSeal(el); } }
        var next = box.querySelector("a[data-more]");
        if (next) { a.href = next.href; busy = false; a.classList.remove("busy"); if (io) { io.unobserve(a); io.observe(a); } }
        else { a.remove(); if (io) io.disconnect(); }
      }).catch(function () { busy = false; a.classList.remove("busy"); });
    }
    var io = "IntersectionObserver" in window ? new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) load(); }); }, { rootMargin: "600px" }) : null;
    if (io) io.observe(a);
    a.addEventListener("click", function (e) { e.preventDefault(); load(); });
  }
  document.querySelectorAll("a[data-more]").forEach(hook);
})();

/* My listings: tick all, ask for the value an action needs, confirm deletes. */
(function () {
  var f = document.getElementById("bulk"); if (!f) return;
  var w = JSON.parse((document.getElementById("bulk-words") || {}).textContent || "{}");
  var boxes = function () { return Array.prototype.slice.call(document.querySelectorAll('input[form="bulk"][name="id"]')); };
  var all = f.querySelector("[data-all]"), cnt = f.querySelector("[data-count]"), scope = f.querySelector('[name="scope"]');
  var act = f.querySelector("[data-action]"), val = f.querySelector("[data-value]"), pick = f.querySelector("[data-pickval]");
  function count() { var n = scope && scope.checked ? +((f.querySelector('[name="all_ids"]').value.split(",").length)) : boxes().filter(function (b) { return b.checked; }).length; cnt.textContent = n; return n; }
  if (all) all.addEventListener("change", function () { boxes().forEach(function (b) { b.checked = all.checked; }); count(); });
  boxes().forEach(function (b) { b.addEventListener("change", count); });
  if (scope) scope.addEventListener("change", count);
  act.addEventListener("change", function () {
    var o = act.options[act.selectedIndex];
    val.hidden = !o.dataset.ask; val.placeholder = o.dataset.ask || ""; val.disabled = !o.dataset.ask;
    pick.hidden = !o.dataset.pick; pick.disabled = !o.dataset.pick;
  });
  f.addEventListener("submit", function (e) {
    var n = count();
    if (!n) { e.preventDefault(); alert(w.none); return; }
    var o = act.options[act.selectedIndex];
    if (o && o.dataset.danger && !confirm((w.confirm || "").replace("{n}", n))) e.preventDefault();
  });
})();
