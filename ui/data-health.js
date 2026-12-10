/*! Data health section. MIT License. Copyright (c) 2026 mruniverse
 *
 * Idea DPI-I-772 (an "error stats" view): failures of the data load and of the humidity job, grouped by cause.
 * One plain script, loaded after app.js. It adds its own section to the page, reads GET api/health/errors, and
 * draws text and a bar list. It shows only what the server answered, never an invented error.
 * It adds its own small style block, so a fresh copy of styles.css (scripts/sync_ui.sh) does not remove it.
 */
(function () {
  "use strict";
  var MAX_ROWS = 6;
  var NAMES = { load: "data load", humidity: "humidity job" };
  var main = document.getElementById("main");
  if (!main) return;

  var css = document.createElement("style");
  css.id = "health-style";
  css.textContent =
    ".health-note { color: var(--muted); font-size: .9rem; margin-bottom: 8px; }" +
    ".health-line { font-weight: 600; }" +
    ".health-line .icon { color: var(--ok); }" +
    ".health-line.is-problem .icon { color: var(--watch); }" +
    ".health-line .icon[data-kind=info] { color: var(--muted); }" +
    ".hbars { display: grid; gap: 10px; margin: 10px 0 4px; }" +
    ".hbar-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 2px 12px; align-items: baseline; }" +
    ".hbar-cause { overflow-wrap: anywhere; }" +
    ".hbar-count { font-variant-numeric: tabular-nums; font-weight: 700; white-space: nowrap; }" +
    ".hbar-track { grid-column: 1 / -1; height: 10px; border: 1px solid var(--line); border-radius: 3px; overflow: hidden; }" +
    ".hbar-fill { height: 100%; background: var(--watch); }" +
    ".hbar-sub { grid-column: 1 / -1; color: var(--muted); font-size: .82rem; overflow-wrap: anywhere; }" +
    ".health-tell { margin-top: 10px; padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); }" +
    ".health-when { margin-top: 8px; font-size: .82rem; }";
  document.head.appendChild(css);

  var section = document.createElement("section");
  section.id = "health";
  section.className = "card";
  section.setAttribute("aria-labelledby", "h-health");
  var head = el("div", "card-head", el("h2", null, "Data health"));
  head.firstChild.id = "h-health";
  var body = el("div", "panel", "");
  body.id = "health-body";
  body.setAttribute("aria-live", "polite");
  section.appendChild(head);
  section.appendChild(el("p", "health-note",
    "Do this morning's numbers rest on all of the data? This shows what was refused when the data was loaded or the weather was read, grouped by cause."));
  section.appendChild(body);
  main.appendChild(section);

  function el(tag, cls, kid) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    for (var i = 2; i < arguments.length; i++) {
      var k = arguments[i];
      if (k == null || k === "") continue;
      e.appendChild(k.nodeType ? k : document.createTextNode(String(k)));
    }
    return e;
  }
  function icon(kind) {
    var NS = "http://www.w3.org/2000/svg";
    var s = document.createElementNS(NS, "svg");
    s.setAttribute("class", "icon");
    s.setAttribute("data-kind", kind);
    s.setAttribute("viewBox", "0 0 16 16");
    s.setAttribute("aria-hidden", "true");
    s.setAttribute("focusable", "false");
    var p = document.createElementNS(NS, "path");
    p.setAttribute("d", kind === "ok" ? "M3 8.5l3.2 3.2L13 4.8" :
      kind === "info" ? "M8 1.8a6.2 6.2 0 1 0 0 12.4 6.2 6.2 0 0 0 0-12.4z M8 7.2v3.6 M8 5v.1" : "M8 2.5l6 10.5H2z M8 7v3 M8 11.8v.1");
    s.appendChild(p);
    return s;
  }
  function num(n) { return Number(n).toLocaleString("en-US"); }
  function when(s) { return String(s).slice(0, 16) + " UTC"; }
  function apiUrl() {
    var path = location.pathname.replace(/\/index\.html$/, "").replace(/\/+$/, "");
    return path + "/api/health/errors";
  }

  function show(node) {
    body.textContent = "";
    body.appendChild(node);
  }
  function failed(message) {
    var box = el("div", "state state-error", el("p", null, message),
      el("button", "btn", "Try again"));
    box.lastChild.type = "button";
    box.lastChild.addEventListener("click", load);
    show(box);
  }

  function render(a) {
    var wrap = el("div", null);
    var problem = a.total_errors > 0;
    var known = !!(a.last_load || a.last_humidity_run);
    var line = el("p", "health-line" + (problem ? " is-problem" : ""), icon(problem ? "warn" : known ? "ok" : "info"), a.summary);
    wrap.appendChild(line);
    if (problem) {
      var top = a.groups.slice(0, MAX_ROWS);
      var biggest = top[0].count;
      var list = el("ul", "hbars");
      top.forEach(function (g) {
        var tables = g.tables.map(function (t) { return t.name + " (" + num(t.count) + ")"; }).join(", ");
        var from = g.sources.map(function (x) { return NAMES[x.name] || x.name; }).join(", ");
        var fill = el("div", "hbar-fill");
        fill.style.width = Math.max(1, Math.round(g.count / biggest * 100)) + "%";
        var row = el("li", "hbar-row",
          el("span", "hbar-cause", g.cause),
          el("span", "hbar-count", num(g.count) + " (" + g.share_pct + "%)"),
          el("div", "hbar-track", fill),
          el("span", "hbar-sub", "From the " + from + ". In: " + tables + ". Example: " + g.example));
        row.querySelector(".hbar-track").setAttribute("aria-hidden", "true");
        list.appendChild(row);
      });
      wrap.appendChild(list);
      if (a.groups.length > top.length) {
        var rest = a.groups.slice(MAX_ROWS).reduce(function (n, g) { return n + g.count; }, 0);
        wrap.appendChild(el("p", "muted", "and " + num(a.groups.length - top.length) + " more causes (" + num(rest) + " failures)."));
      }
      if (a.tell_admin) wrap.appendChild(el("p", "health-tell", a.tell_admin));
      if (a.capped) wrap.appendChild(el("p", "muted", "Only the newest failures are kept, so the counts may be lower than the real ones."));
    }
    var seen = [];
    if (a.last_load) seen.push("Last data load: " + when(a.last_load.at) + ", " + num(a.last_load.rows_read) + " rows read, " + num(a.last_load.rows_refused) + " refused.");
    if (a.last_humidity_run) seen.push("Last humidity run: " + when(a.last_humidity_run.at) + ".");
    if (seen.length) wrap.appendChild(el("p", "health-when muted", seen.join(" ")));
    show(wrap);
  }

  function load() {
    body.textContent = "";
    body.appendChild(el("div", "state", el("span", "spin"), "Loading data health"));
    var ctl = typeof AbortController === "function" ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, 8000);
    fetch(apiUrl(), { headers: { Accept: "application/json" }, signal: ctl ? ctl.signal : undefined })
      .then(function (res) {
        return res.json().catch(function () { return null; }).then(function (data) { return { ok: res.ok, data: data, status: res.status }; });
      })
      .then(function (r) {
        if (!r.ok || !r.data || !Array.isArray(r.data.groups)) {
          var msg = r.data && r.data.error && r.data.error.message;
          return failed(msg || "The server answered " + r.status + ", so the data health cannot be shown.");
        }
        render(r.data);
      })
      .catch(function () { failed("Could not reach the server to read the data health."); })
      .then(function () { clearTimeout(timer); });
  }

  var reload = document.getElementById("reload");
  if (reload) reload.addEventListener("click", load);
  load();
})();
