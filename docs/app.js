(function () {
  // year in footer
  var yr = document.getElementById("yr");
  if (yr) yr.textContent = new Date().getFullYear();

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
      document.querySelectorAll(".year").forEach(function (h) {
        var ul = h.nextElementSibling;
        var any = ul && ul.querySelector("li:not([hidden])");
        h.hidden = !any;
        if (ul) ul.hidden = !any;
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
