(function () {
  // year in footer
  var yr = document.getElementById("yr");
  if (yr) yr.textContent = new Date().getFullYear();

  // light / dark theme toggle (remembers the choice; follows the system until you choose)
  var tt = document.getElementById("themetoggle");
  if (tt) {
    var root = document.documentElement;
    var label = function () {
      var dark = root.getAttribute("data-theme") === "dark";
      tt.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
      tt.setAttribute("title", dark ? "Light theme" : "Dark theme");
    };
    label();
    tt.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.classList.add("theming");
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("theme", next); } catch (e) {}
      label();
      setTimeout(function () { root.classList.remove("theming"); }, 500);
    });
    try {
      matchMedia("(prefers-color-scheme: dark)").addEventListener("change", function (e) {
        var saved = null; try { saved = localStorage.getItem("theme"); } catch (x) {}
        if (!saved) { root.setAttribute("data-theme", e.matches ? "dark" : "light"); label(); }
      });
    } catch (e) {}
  }

  // mobile menu (hamburger)
  var burger = document.getElementById("burger"), navbar = document.querySelector(".nav");
  if (burger && navbar) {
    var setMenu = function (o) {
      navbar.classList.toggle("menu-open", o);
      burger.setAttribute("aria-expanded", String(o));
      burger.setAttribute("aria-label", o ? "Close menu" : "Open menu");
    };
    burger.addEventListener("click", function (e) { e.stopPropagation(); setMenu(!navbar.classList.contains("menu-open")); });
    navbar.querySelectorAll("#mainnav a").forEach(function (a) { a.addEventListener("click", function () { setMenu(false); }); });
    document.addEventListener("click", function (e) { if (!navbar.contains(e.target)) setMenu(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { setMenu(false); } });
    window.addEventListener("resize", function () { if (window.innerWidth > 700) setMenu(false); });
  }

  // recent highlights carousel: swipe or arrows; slow autoplay that stops on hover, focus, touch or reduced motion
  var nt = document.getElementById("newsTrack");
  if (nt) {
    // 3-month window (this month and the two before), so items expire even if the site is not rebuilt
    var now = new Date(), keep = function (ym) { return (now.getFullYear() - +ym.slice(0, 4)) * 12 + now.getMonth() + 1 - +ym.slice(5, 7) <= 2; };
    var allDots = document.querySelectorAll(".ndot");
    nt.querySelectorAll(".nc").forEach(function (c, i) { if (!keep(c.dataset.date)) { c.remove(); if (allDots[i]) allDots[i].remove(); } });
    if (!nt.querySelector(".nc")) { nt.closest("section").remove(); nt = null; }
  }
  if (nt) {
    var cards = nt.querySelectorAll(".nc"), dots = document.querySelectorAll(".ndot"), cur = 0, timer = null, manual = false;
    dots.forEach(function (b, i) { b.dataset.i = i; });
    if (cards.length < 2) document.querySelectorAll(".news-nav, .news-dots").forEach(function (e) { e.style.display = "none"; });
    var still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    var go = function (i) {
      cur = (i + cards.length) % cards.length;
      nt.scrollTo({ left: cards[cur].offsetLeft - nt.offsetLeft, behavior: still ? "auto" : "smooth" });
    };
    var mark = function () {
      var best = 0, d = Infinity;
      cards.forEach(function (c, i) { var x = Math.abs(c.offsetLeft - nt.offsetLeft - nt.scrollLeft); if (x < d) { d = x; best = i; } });
      cur = best;
      dots.forEach(function (b, i) { b.classList.toggle("on", i === best); b.setAttribute("aria-selected", String(i === best)); });
    };
    var stop = function () { if (timer) { clearInterval(timer); timer = null; } };
    var take = function () { manual = true; stop(); };
    var play = function () { if (!still && !manual && cards.length > 1 && !timer) timer = setInterval(function () { go(cur + 1); }, 7000); };
    nt.addEventListener("scroll", function () { requestAnimationFrame(mark); }, { passive: true });
    document.querySelectorAll(".nbtn").forEach(function (b) { b.addEventListener("click", function () { take(); go(cur + Number(b.dataset.dir)); }); });
    dots.forEach(function (b) { b.addEventListener("click", function () { take(); go(Number(b.dataset.i)); }); });
    nt.addEventListener("keydown", function (e) { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); take(); go(cur + (e.key === "ArrowRight" ? 1 : -1)); } });
    nt.addEventListener("mouseenter", stop);
    ["focusin", "touchstart", "pointerdown"].forEach(function (ev) { nt.addEventListener(ev, take, { passive: true }); });
    nt.addEventListener("mouseleave", play);
    mark(); play();
  }

  // reveal on scroll
  var rv = document.querySelectorAll("section:not(.hero), .card.media");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { threshold: 0.08 });
    rv.forEach(function (el) { el.classList.add("reveal"); io.observe(el); });
  }

  // scrollytelling badge: moves along the timeline and changes scene per job
  var tl = document.getElementById("timeline");
  if (tl) {
    var badge = tl.querySelector(".badge"), jobs = tl.querySelectorAll(".job"), ticking = false;
    var update = function () {
      ticking = false;
      var r = tl.getBoundingClientRect(), vh = window.innerHeight, mid = vh * 0.45, size = badge.offsetHeight;
      var y = Math.max(0, Math.min(r.height - size, mid - r.top - size / 2));
      badge.style.transform = "translateY(" + Math.round(y) + "px)";
      var best = null, bd = 1e9;
      jobs.forEach(function (j) {
        var jr = j.getBoundingClientRect(), d = mid < jr.top ? jr.top - mid : (mid > jr.bottom ? mid - jr.bottom : 0);
        if (d < bd) { bd = d; best = j; }
      });
      if (best) badge.setAttribute("data-scene", best.getAttribute("data-scene"));
    };
    var req = function () { if (!ticking) { ticking = true; requestAnimationFrame(update); } };
    window.addEventListener("scroll", req, { passive: true });
    window.addEventListener("resize", req);
    update();
  }

  // skills dialogs
  document.querySelectorAll(".sk-btn").forEach(function (b) {
    b.addEventListener("click", function () {
      var dlg = document.getElementById(b.getAttribute("aria-controls"));
      if (dlg && dlg.showModal) dlg.showModal();
    });
  });
  document.querySelectorAll("dialog.skdlg").forEach(function (dlg) {
    dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });
    var x = dlg.querySelector(".skx");
    if (x) x.addEventListener("click", function () { dlg.close(); });
  });

  // full / short mode and matching CV download
  var segBtns = document.querySelectorAll(".seg button");
  function setMode(m, save) {
    document.body.classList.toggle("mode-short", m === "short");
    segBtns.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-mode") === m)); });
    if (save) { try { localStorage.setItem("cvmode", m); } catch (e) {} }
    window.dispatchEvent(new Event("resize"));
  }
  segBtns.forEach(function (b) { b.addEventListener("click", function () { setMode(b.getAttribute("data-mode"), true); }); });
  try { var saved = localStorage.getItem("cvmode"); if (saved === "short" || saved === "full") setMode(saved, false); } catch (e) {}

  // radial CV download menu
  var menu = document.getElementById("dlmenu");
  if (menu) {
    var mb = menu.querySelector("button");
    var fan = menu.querySelector(".dlfan");
    var place = function () {
      var r = mb.getBoundingClientRect(), R = fan.getBoundingClientRect().width, vw = document.documentElement.clientWidth, rot = 0;
      if (r.right + R + 8 > vw) {
        var cx = r.left + r.width / 2;
        rot = cx - R * 0.87 >= 8 && cx + R * 0.87 <= vw - 8 ? 90 : 60;
      }
      menu.classList.toggle("down", rot !== 0);
      menu.style.setProperty("--rot", rot + "deg");
      menu.style.setProperty("--unrot", -rot + "deg");
    };
    var setOpen = function (o) { if (o) place(); menu.classList.toggle("open", o); mb.setAttribute("aria-expanded", String(o)); };
    mb.addEventListener("click", function (e) { e.stopPropagation(); setOpen(!menu.classList.contains("open")); });
    menu.querySelectorAll(".dlsec").forEach(function (a) { a.addEventListener("click", function () { setOpen(false); }); });
    document.addEventListener("click", function (e) { if (!menu.contains(e.target)) setOpen(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { setOpen(false); mb.focus(); } });
  }

  // skills mind map: Skills in the centre, branches around it, leaves open outward
  var mind = document.getElementById("mind");
  if (mind) {
    var svg = mind.querySelector(".m-lines");
    var NS = "http://www.w3.org/2000/svg";
    var drawLines = function () {
      while (svg.firstChild) svg.removeChild(svg.firstChild);
      if (getComputedStyle(svg).display === "none") return;
      var m = mind.getBoundingClientRect(), core = mind.querySelector(".m-core").getBoundingClientRect();
      svg.setAttribute("viewBox", "0 0 " + m.width + " " + m.height);
      var cx = core.left - m.left + core.width / 2, cy = core.top - m.top + core.height / 2, cr = core.width / 2;
      var add = function (d, open) {
        var p = document.createElementNS(NS, "path");
        p.setAttribute("d", d);
        p.setAttribute("class", "m-line" + (open ? " on" : ""));
        svg.appendChild(p);
      };
      mind.querySelectorAll(".m-branch").forEach(function (br) {
        var left = br.classList.contains("l"), open = br.classList.contains("open");
        var nr = br.querySelector(".m-node").getBoundingClientRect();
        var ny = nr.top - m.top + nr.height / 2;
        var nx = left ? nr.right - m.left : nr.left - m.left;      // node edge facing the core
        var sx = left ? cx - cr : cx + cr;
        var k = (nx - sx) * 0.5;
        add("M" + sx + " " + cy + " C" + (sx + k) + " " + cy + " " + (nx - k) + " " + ny + " " + nx + " " + ny, open);
        if (open) {
          var lr = br.querySelector(".m-leaves").getBoundingClientRect();
          var ox = left ? nr.left - m.left : nr.right - m.left;     // outer edge of the node
          var lx = left ? lr.right - m.left : lr.left - m.left;
          var ly = Math.min(Math.max(ny, lr.top - m.top + 18), lr.bottom - m.top - 18), kk = (lx - ox) * 0.5;
          add("M" + ox + " " + ny + " C" + (ox + kk) + " " + ny + " " + (lx - kk) + " " + ly + " " + lx + " " + ly, true);
        }
      });
    };
    mind.querySelectorAll(".m-node").forEach(function (b) {
      b.addEventListener("click", function () {
        var br = b.parentNode, o = !br.classList.contains("open");
        if (o && getComputedStyle(svg).display !== "none") {      // one open branch per side keeps the map balanced
          mind.querySelectorAll(".m-branch." + (br.classList.contains("l") ? "l" : "r") + ".open").forEach(function (x) {
            x.classList.remove("open"); x.querySelector(".m-node").setAttribute("aria-expanded", "false");
          });
        }
        br.classList.toggle("open", o);
        b.setAttribute("aria-expanded", String(o));
        drawLines();
      });
    });
    window.addEventListener("resize", drawLines);
    window.addEventListener("load", drawLines);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(drawLines);
    drawLines();
  }

  // publication filters
  var chips = document.querySelectorAll(".filters .chip");
  var items = document.querySelectorAll(".pubs li");
  chips.forEach(function (c) {
    c.addEventListener("click", function () {
      chips.forEach(function (x) { x.classList.remove("on"); });
      c.classList.add("on");
      var f = c.getAttribute("data-f");
      items.forEach(function (li) {
        var t = (li.getAttribute("data-topics") || "").split(" ");
        li.hidden = !(f === "all" || t.indexOf(f) !== -1);
      });
      document.querySelectorAll(".ygroup").forEach(function (g) {
        var n = g.querySelectorAll("li:not([hidden])").length;
        g.hidden = n === 0;
        g.querySelector(".yc").textContent = n + " publication" + (n === 1 ? "" : "s");
      });
    });
  });

  // repositories: live from GitHub, fallback to the snapshot built by the workflow
  var box = document.getElementById("repos");
  if (!box) return;
  var user = box.getAttribute("data-user");

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function render(repos) {
    repos = (repos || []).filter(function (r) { return !r.fork && !r.archived; })
      .sort(function (a, b) { return new Date(b.pushed_at) - new Date(a.pushed_at); })
      .slice(0, 6);
    if (!repos.length) { box.innerHTML = '<p class="muted">See <a href="https://github.com/' + esc(user) + '">GitHub</a> for code.</p>'; return; }
    box.innerHTML = repos.map(function (r) {
      var d = r.pushed_at ? new Date(r.pushed_at).toLocaleDateString("en", { year: "numeric", month: "short" }) : "";
      return '<article class="card"><h3><a href="' + esc(r.html_url) + '" rel="noopener">' + esc(r.name) + '</a></h3>' +
        '<p>' + esc(r.description || "") + '</p>' +
        '<p class="meta">' + esc(r.language || "") + (d ? " &middot; updated " + esc(d) : "") + '</p></article>';
    }).join("");
  }
  function fallback() {
    fetch("data.json").then(function (r) { return r.json(); })
      .then(function (d) { render(d.repos); })
      .catch(function () { render([]); });
  }
  fetch("https://api.github.com/users/" + encodeURIComponent(user) + "/repos?sort=pushed&per_page=100")
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(render)
    .catch(fallback);
})();
