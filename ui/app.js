/*! CrunchCo warehouse dashboard. MIT License. Copyright (c) 2026 mruniverse
 *
 * One plain script. No framework, no build step, no network use except the
 * API calls listed in API-CONTRACT.md.
 *
 * Part 1: settings.
 * Part 2: rules and small pure functions (also loaded by the tests in node).
 * Part 3: everything that touches the page.
 */
"use strict";

/* ====================================================================
 * Part 1. Settings. This is the only block you change to go live.
 * ==================================================================== */
const CONFIG = {
  USE_MOCK: false,            // true: read mock/mock-data.js (works from disk). false: call the API.
  API_BASE: "/rush/api",         // where the real endpoints live, no trailing slash
  MOCK_SCRIPT: "mock/mock-data.js",
  TIMEOUT_MS: 8000,          // real calls give up after this long
  MOCK_DELAY_MS: 150,        // pretend network delay in mock mode (add ?delay=1500 to the page URL to slow it)
};

/* ====================================================================
 * Part 2. Rules and pure functions.
 * ==================================================================== */
const DEFAULTS = {
  shelf_cutoff_days: 21,        // a lot must expire MORE than this many days from today to ship
  humidity_threshold_pct: 70,
  on_time_target_pct: 90,
  min_deliveries: 5,            // fewer deliveries than this in the period: flagged as a small sample
  period_days: 30,
  max_actions: 5,
};

/* The ranking rule. This text is shown on the page under "Why this order?". */
const RANK_RULE = [
  "Every action says how many days are left before it starts to cost us (days_until_hurt). Zero means it already does.",
  "Sort by that number, smallest first. Actions with no deadline go last.",
  "If two actions tie, the one that touches more units goes first. If that ties too, the lower id goes first.",
  "For a supplier, the days are until its next shipment on the road is due (0 if one is already overdue). A supplier with a lower on-time percentage is never ranked below a better one: if two supplier actions tie on days, the lower percentage goes first.",
  "The page shows the first five, but at most two of the same kind (supplier, stock, humidity). The others stay in this list, with a line saying how many more of that kind there are.",
  "The humidity action counts all stock in the building that has not expired as units affected (stock exposed), so an open high-humidity spell wins ties on units.",
];

function isNum(x) { return typeof x === "number" && isFinite(x); }

/* Order for two actions. Negative means a comes first. */
function compareActions(a, b) {
  const da = isNum(a.days_until_hurt) ? Math.max(0, a.days_until_hurt) : Infinity;
  const db = isNum(b.days_until_hurt) ? Math.max(0, b.days_until_hurt) : Infinity;
  if (da !== db) return da < db ? -1 : 1;
  const ua = isNum(a.units_affected) ? a.units_affected : 0;
  const ub = isNum(b.units_affected) ? b.units_affected : 0;
  if (ua !== ub) return ub - ua;
  const ia = String(a.id), ib = String(b.id);
  return ia < ib ? -1 : ia > ib ? 1 : 0;
}

/* All actions in rank order. The input list is not changed.
 * Supplier actions that tie on days are put in on-time percentage order, lowest first. */
function rankActions(list) {
  const out = (Array.isArray(list) ? list.slice() : []).sort(compareActions);
  const dayOf = (a) => (isNum(a.days_until_hurt) ? Math.max(0, a.days_until_hurt) : Infinity);
  let i = 0;
  while (i < out.length) {
    let j = i;
    while (j < out.length && dayOf(out[j]) === dayOf(out[i])) j++;
    const slots = [];
    for (let k = i; k < j; k++) if (out[k].kind === "supplier") slots.push(k);
    if (slots.length > 1) {
      const group = slots.map((k) => out[k]).sort((a, b) => {
        const pa = isNum(a.number) ? a.number : Infinity, pb = isNum(b.number) ? b.number : Infinity;
        if (pa !== pb) return pa < pb ? -1 : 1;
        return String(a.id) < String(b.id) ? -1 : String(a.id) > String(b.id) ? 1 : 0;
      });
      slots.forEach((k, n) => { out[k] = group[n]; });
    }
    i = j;
  }
  return out;
}

/* The top N actions. */
function topActions(list, max) {
  return topDiverse(rankActions(list), max > 0 ? max : DEFAULTS.max_actions).top;
}
/* The shown actions: the first n of the ranked list, at most perKind of one kind. Same rule as core/ranking.py top_n_diverse. */
function topDiverse(ranked, n, perKind) {
  perKind = perKind || 2;
  const top = [], taken = {};
  for (const a of ranked) {
    if (top.length < n && (taken[a.kind] || 0) < perKind) { top.push(a); taken[a.kind] = (taken[a.kind] || 0) + 1; }
  }
  const more = {};
  for (const a of ranked) if (top.indexOf(a) < 0) more[a.kind] = (more[a.kind] || 0) + 1;
  return { top: top, more: more };
}

/* ---- dates. All day maths is done on UTC day numbers, so no time zone or clock change can move a date. ---- */
function dayNum(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s));
  if (!m) return NaN;
  return Math.round(Date.UTC(+m[1], +m[2] - 1, +m[3]) / 86400000);
}
function dayStr(n) { return new Date(n * 86400000).toISOString().slice(0, 10); }
function localToday() {
  const d = new Date();
  return dayStr(Math.round(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000));
}
function daysBetween(fromStr, toStr) { return dayNum(toStr) - dayNum(fromStr); }

/* Timestamps may be "YYYY-MM-DD HH:MM:SS" (no zone), or with T, or with a trailing Z. Returns ms on a UTC scale. */
function parseTs(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/.exec(String(s));
  return m ? Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0)) : NaN;
}
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function fmtDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s));
  return m ? (+m[3]) + " " + MONTHS[+m[2] - 1] : String(s);
}
function fmtDateTime(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(String(s));
  if (!m) return fmtDate(s);
  return (+m[3]) + " " + MONTHS[+m[2] - 1] + " " + m[4] + ":" + m[5] + (/Z$/.test(s) ? " UTC" : "");
}
/* A lot id is a UUID. Show the first 8 characters; the full id stays in the title and in the JSON. */
function shortId(id) { return String(id).slice(0, 8); }
function fmtMoney(x, cur) {
  if (!isNum(x)) return "";
  return (cur === "USD" || !cur ? "$" : cur + " ") + fmtInt(x);
}
/* Shares of stock units for the stacked bar. They add up to 100 (the last one takes the rounding). */
function expiryShares(sm) {
  const total = sm.total_units > 0 ? sm.total_units : 0;
  if (!total) return { expired: 0, too_soon: 0, shippable: 0 };
  const e = Math.round(sm.expired_units / total * 1000) / 10;
  const t = Math.round(sm.too_soon_units / total * 1000) / 10;
  return { expired: e, too_soon: t, shippable: Math.round((100 - e - t) * 10) / 10 };
}
function plural(n, one, many) { return fmtInt(n) + " " + (n === 1 ? one : (many || one + "s")); }
/* One formatter for whole numbers: 4250 becomes 4,250. */
function fmtInt(n) {
  if (!isNum(n)) return "";
  const r = Math.round(n);
  return String(Math.abs(r)).replace(/\B(?=(\d{3})+(?!\d))/g, ",").replace(/^/, r < 0 ? "-" : "");
}
function daysText(d) {
  if (d < 0) return plural(-d, "day") + " ago";
  if (d === 0) return "today";
  return "in " + plural(d, "day");
}

/* ---- lots ----
 * A lot can ship only if it is in stock (qty > 0) and expires MORE than
 * `cutoff` days after today. Expired lots and lots expiring in 0..cutoff
 * days are skipped. Of what is left, the earliest expiry wins. */
function classifyLot(lot, today, cutoff) {
  const c = isNum(cutoff) ? cutoff : DEFAULTS.shelf_cutoff_days;
  if (!(lot.qty > 0)) return "empty";
  const d = daysBetween(today, lot.expires);
  if (!isFinite(d)) return "empty";
  if (d < 0) return "expired";
  if (d <= c) return "too_soon";
  return "ok";
}
function compareLots(a, b) {
  if (a.expires !== b.expires) return a.expires < b.expires ? -1 : 1;
  return a.lot_id < b.lot_id ? -1 : a.lot_id > b.lot_id ? 1 : 0;
}
function fefoSort(lots) { return (Array.isArray(lots) ? lots.slice() : []).sort(compareLots); }
/* The lot the API returns, or null when nothing can ship. */
function nextLot(lots, today, cutoff) {
  for (const l of fefoSort(lots)) if (classifyLot(l, today, cutoff) === "ok") return l;
  return null;
}
/* The other reading of the cut-off: a lot that expires exactly on day `cutoff` may ship. */
function nextLotOtherReading(lots, today, cutoff) {
  const c = isNum(cutoff) ? cutoff : DEFAULTS.shelf_cutoff_days;
  for (const l of fefoSort(lots)) if (l.qty > 0 && daysBetween(today, l.expires) >= c) return l;
  return null;
}
function lotObj(l, today) {
  return { lot_id: l.lot_id, qty: l.qty, expires: l.expires, days_to_expiry: daysBetween(today, l.expires) };
}
/* The exact answer shape of GET /api/lots/next. */
function nextAnswer(item, lots, today, cutoff) {
  const base = { item: item, as_of: today };
  if (!Array.isArray(lots) || !lots.length) {
    return Object.assign(base, { found: false, reason: "no_lot_rows", cutoff_edge: false, other_reading_lot: null, lot: null });
  }
  const l = nextLot(lots, today, cutoff);
  const alt = nextLotOtherReading(lots, today, cutoff);
  const edge = !!alt && alt !== l;
  return Object.assign(base, {
    found: !!l, reason: l ? null : "no_eligible_lot",
    cutoff_edge: edge, other_reading_lot: edge ? lotObj(alt, today) : null,
    lot: l ? lotObj(l, today) : null,
  });
}

/* ---- suppliers ---- */
function pct(part, whole) { return whole > 0 ? Math.round(part / whole * 1000) / 10 : null; }
function isSmall(deliveries, min) { return !(deliveries >= (isNum(min) ? min : DEFAULTS.min_deliveries)); }
/* One decimal, always, for on-time percentages: 56.5%, 67.0%. Same rule as core/fmt.py (halves go up). */
function fmtPct1(p) { return p == null ? "none" : (Math.round(p * 10) / 10).toFixed(1) + "%"; }
function fmtNumber(n, unit, kind) {
  if (!isNum(n)) return "";
  if (unit === "%") return (kind === "supplier" ? fmtPct1(n) : (Number.isInteger(n) ? String(n) : (Math.round(n * 10) / 10).toFixed(1)) + "%");
  const t = unit === "%" ? String(Math.round(n)) : (Math.round(n) === n ? fmtInt(n) : String(n));
  return unit === "%" ? t + "%" : t + (unit ? " " + unit : "");
}
/* The sentence under the supplier table: all of it only when the window holds every delivered shipment (counted, per basis). */
function coverageText(d, days, bs) {
  if (!isNum(d.window_deliveries) || !isNum(d.all_deliveries)) return "";
  if (d.window_deliveries === d.all_deliveries) return " Every delivery in the data falls in these " + days + " days, so this is all of it.";
  return " " + fmtInt(d.window_deliveries) + " of " + fmtInt(d.all_deliveries) + " delivered shipments have their " + bs + " inside these " + days + " days.";
}
/* Hours with no reading between the first and last reading (a gap of more than one hour), and the line split into runs. */
function missingHours(times) {
  let n = 0;
  for (let i = 1; i < times.length; i++) n += Math.max(0, Math.round((times[i] - times[i - 1]) / 3600000) - 1);
  return n;
}
function lineRuns(pts) {
  const runs = [];
  pts.forEach((q, i) => {
    if (i === 0 || q.t - pts[i - 1].t > 3600000 + 1000) runs.push([]);
    runs[runs.length - 1].push(q);
  });
  return runs;
}
function fmtPct(p) { return p == null ? "none" : (Math.round(p) === p ? String(p) : p.toFixed(1)) + "%"; }

/* 'ok' at or above target, 'watch' within 15 points below it, otherwise 'bad'. */
function rateBand(p, target) {
  const t = isNum(target) ? target : DEFAULTS.on_time_target_pct;
  if (p == null) return "none";
  if (p >= t) return "ok";
  if (p >= t - 15) return "watch";
  return "bad";
}
/* Trend against the previous period. Only given when BOTH periods have enough deliveries. */
function trendOf(s, min) {
  if (s.on_time_pct == null || s.prev_on_time_pct == null ||
      isSmall(s.deliveries, min) || isSmall(s.prev_deliveries, min)) return { kind: "unknown", delta: null };
  const delta = Math.round(s.on_time_pct - s.prev_on_time_pct);
  if (Math.abs(delta) < 2) return { kind: "same", delta: delta };
  return { kind: delta > 0 ? "up" : "down", delta: delta };
}
function summarizeSuppliers(list) {
  let deliveries = 0, onTime = 0;
  for (const s of list) { deliveries += s.deliveries || 0; onTime += s.on_time || 0; }
  return { deliveries: deliveries, on_time: onTime, pct: pct(onTime, deliveries) };
}
/* Sort a copy. Small samples and missing values always go to the bottom. */
function sortSuppliers(list, key, dir, min) {
  const sign = dir === "desc" ? -1 : 1;
  const val = (s) => {
    if (key === "name") return s.name.toLowerCase();
    if (key === "pct") return isSmall(s.deliveries, min) ? null : s.on_time_pct;
    if (key === "deliveries") return s.deliveries;
    if (key === "late_so_far") return s.late_so_far || 0;
    if (key === "late_days") return s.late_days;
    if (key === "trend") return trendOf(s, min).delta;
    return null;
  };
  return list.slice().sort((a, b) => {
    const va = val(a), vb = val(b);
    if (va == null && vb == null) return a.name < b.name ? -1 : 1;
    if (va == null) return 1;
    if (vb == null) return -1;
    if (va < vb) return -sign;
    if (va > vb) return sign;
    return a.name < b.name ? -1 : 1;
  });
}

/* ---- mock dates: move every date in the mock so that its "today" is the real today. ---- */
const DATE_RE = /^(\d{4}-\d{2}-\d{2})((?:[T ][\d:.]+Z?)?)$/;
function shiftDates(v, delta) {
  if (typeof v === "string") {
    const m = DATE_RE.exec(v);
    return m ? dayStr(dayNum(m[1]) + delta) + m[2] : v;
  }
  if (Array.isArray(v)) return v.map((x) => shiftDates(x, delta));
  if (v && typeof v === "object") {
    const o = {};
    for (const k of Object.keys(v)) o[k] = shiftDates(v[k], delta);
    return o;
  }
  return v;
}

function parseStockTarget(t) {
  const m = /^#stock\?item=(.+)$/.exec(String(t || ""));
  if (!m) return null;
  try { return decodeURIComponent(m[1]); } catch (e) { return m[1]; }
}

class ApiError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    CONFIG, DEFAULTS, RANK_RULE, compareActions, rankActions, topActions,
    fmtInt, plural, shortId, fmtMoney, expiryShares, parseTs, nextLotOtherReading, dayNum, dayStr, daysBetween, fmtDate, fmtDateTime, classifyLot, compareLots, fefoSort, nextLot, nextAnswer,
    pct, isSmall, fmtPct, fmtPct1, fmtNumber, coverageText, missingHours, lineRuns, rateBand, trendOf, summarizeSuppliers, sortSuppliers, shiftDates, parseStockTarget, ApiError,
  };
}

/* ====================================================================
 * Part 3. The page.
 * ==================================================================== */
if (typeof document !== "undefined") {
(function () {

const SVGNS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);

/* ---------- tiny element helpers (text only, never innerHTML, so data cannot inject markup) ---------- */
function h(tag, attrs) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const k of Object.keys(attrs)) {
      const v = attrs[k];
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
  }
  for (let i = 2; i < arguments.length; i++) addKids(el, arguments[i]);
  return el;
}
function addKids(el, kid) {
  if (kid == null || kid === false) return;
  if (Array.isArray(kid)) { kid.forEach((k) => addKids(el, k)); return; }
  el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
}
function s(tag, attrs) {
  const el = document.createElementNS(SVGNS, tag);
  if (attrs) for (const k of Object.keys(attrs)) if (attrs[k] != null) el.setAttribute(k, attrs[k]);
  for (let i = 2; i < arguments.length; i++) addKids(el, arguments[i]);
  return el;
}

/* ---------- icons, drawn here on a 16 by 16 grid ---------- */
const ICON_PATHS = {
  check: ["M3 8.5l3.2 3.2L13 4.8"],
  cross: ["M4 4l8 8M12 4l-8 8"],
  warn: ["M8 2.2L14.5 13.5H1.5Z", "M8 6.5v3.2M8 11.8v.1"],
  clock: ["M8 2a6 6 0 1 0 .01 0Z", "M8 5v3.3l2.2 1.4"],
  drop: ["M8 2C8 2 3.5 7 3.5 10a4.5 4.5 0 0 0 9 0C12.5 7 8 2 8 2Z"],
  truck: ["M1.5 4h8v7h-8Z", "M9.5 6.5h3l2 2.2V11h-5Z", "M3.8 12.6a1.2 1.2 0 1 0 2.4 0a1.2 1.2 0 1 0-2.4 0", "M10 12.6a1.2 1.2 0 1 0 2.4 0a1.2 1.2 0 1 0-2.4 0"],
  box: ["M2 5l6-3 6 3v6.5l-6 3-6-3Z", "M2 5l6 3 6-3", "M8 8v6.5"],
  up: ["M8 13V3M3.5 7.5L8 3l4.5 4.5"],
  down: ["M8 3v10M3.5 8.5L8 13l4.5-4.5"],
  flat: ["M3 8h10"],
  flag: ["M4 14V2.5", "M4 3h8l-1.8 3L12 9H4"],
  arrow: ["M3 8h9M8.5 4l4 4-4 4"],
  info: ["M8 2a6 6 0 1 0 .01 0Z", "M8 7.2v4M8 4.8v.1"],
  refresh: ["M13 8a5 5 0 1 1-1.6-3.7", "M13 2.5v3h-3"],
  sortnone: ["M4 6l4-3 4 3", "M4 10l4 3 4-3"],
  sortasc: ["M4 10l4-4 4 4"],
  sortdesc: ["M4 6l4 4 4-4"],
};
function icon(name, cls) {
  const svg = s("svg", { viewBox: "0 0 16 16", class: "icon" + (cls ? " " + cls : ""), "aria-hidden": "true", focusable: "false" });
  (ICON_PATHS[name] || []).forEach((d) => svg.appendChild(s("path", { d: d })));
  return svg;
}
const KIND = {
  supplier: { icon: "truck", label: "Supplier" },
  lot: { icon: "box", label: "Stock" },
  humidity: { icon: "drop", label: "Humidity" },
  issue: { icon: "flag", label: "Issue" },
  stock: { icon: "box", label: "Stock" },
  other: { icon: "flag", label: "Issue" },
};
function kindOf(k) { return KIND[k] || KIND.other; }

/* ---------- state ---------- */
const state = {};
["meta", "actions", "suppliers", "expiry", "sales", "revenue", "humidity", "issues"].forEach((k) => { state[k] = { status: "idle", value: null, error: null }; });
const stock = { item: "", lots: { status: "idle", value: null, error: null }, next: { status: "idle", value: null, error: null } };
let sortState = { key: "pct", dir: "asc" };
let basis = "committed";
let mockData = null;
let loadedAt = null;
let chartWidth = 0;

function today() {
  const m = state.meta.value && state.meta.value.as_of;
  return m || localToday();
}
function rules() {
  return Object.assign({}, DEFAULTS, (state.meta.value && state.meta.value.rules) || {});
}

/* ---------- API access ---------- */
const FAIL_NAME = { "suppliers/on-time": "suppliers", "lots/next": "lots", "inventory/expiry-summary": "expiry", "sales/late": "sales", "revenue/by-product": "revenue" };
const MOCK_KEY = { "suppliers/on-time": "suppliers_on_time", "lots/next": "lots_next", "inventory/expiry-summary": "expiry_summary", "sales/late": "sales_late", "revenue/by-product": "revenue_by_product" };

function wait(ms) { return new Promise((r) => setTimeout(r, ms)); }

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const el = document.createElement("script");
    el.src = src;
    el.onload = resolve;
    el.onerror = () => reject(new ApiError("mock_missing", "Could not read " + src + ". Run mock/make_mock.py to make it."));
    document.head.appendChild(el);
  });
}

async function mockGet(path, params) {
  const q = new URLSearchParams(location.search);
  const delay = Number(q.get("delay"));
  await wait(isFinite(delay) && delay > 0 ? delay : CONFIG.MOCK_DELAY_MS);
  const failName = FAIL_NAME[path] || path;
  if ((q.get("fail") || "").split(",").indexOf(failName) >= 0) {
    throw new ApiError("simulated_failure", "This failure was asked for with ?fail=" + failName + " in the page address.");
  }
  if (!mockData) throw new ApiError("mock_missing", "Mock data is not loaded.");
  const data = mockData[MOCK_KEY[path] || path];
  if (data === undefined) throw new ApiError("not_found", "The mock has no data for " + path + ".");
  if (path === "suppliers/on-time") {
    const hit = data[(params && params.basis) || "committed"];
    if (!hit) throw new ApiError("bad_request", "basis must be committed or requested.");
    return hit;
  }
  if (path === "lots" || path === "lots/next") {
    const id = String((params && params.item) || "").trim().toUpperCase();
    const hit = data[id];
    if (!hit) throw new ApiError("unknown_item", "No item with code " + (id || "(empty)") + ".");
    return hit;
  }
  return data;
}

async function apiGet(path, params) {
  if (CONFIG.USE_MOCK) return mockGet(path, params);
  const query = params ? "?" + new URLSearchParams(params).toString() : "";
  const url = CONFIG.API_BASE.replace(/\/+$/, "") + "/" + path + query;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), CONFIG.TIMEOUT_MS);
  let res;
  try {
    res = await fetch(url, { headers: { Accept: "application/json" }, signal: ctl.signal });
  } catch (e) {
    throw new ApiError(e.name === "AbortError" ? "timeout" : "network",
      e.name === "AbortError" ? "The server took too long to answer." : "Could not reach the server.");
  } finally {
    clearTimeout(timer);
  }
  let body = null;
  try { body = await res.json(); } catch (e) { body = null; }
  if (!res.ok) {
    const err = body && body.error;
    throw new ApiError((err && err.code) || "http_" + res.status, (err && err.message) || "The server answered " + res.status + ".");
  }
  if (body === null) throw new ApiError("bad_json", "The answer was not valid JSON.");
  return body;
}

function need(obj, field, type) {
  const v = obj && obj[field];
  const ok = type === "array" ? Array.isArray(v) : type === "object" ? (v && typeof v === "object") : typeof v === type;
  if (!ok) throw new ApiError("bad_shape", "The answer has no usable '" + field + "'.");
}
const SHAPE = {
  meta: (v) => need(v, "as_of", "string"),
  actions: (v) => need(v, "actions", "array"),
  suppliers: (v) => { need(v, "suppliers", "array"); need(v, "basis", "string"); },
  expiry: (v) => { need(v, "total_units", "number"); need(v, "expired_units", "number"); need(v, "too_soon_units", "number"); },
  sales: (v) => { need(v, "late_count", "number"); need(v, "orders", "array"); },
  revenue: (v) => { need(v, "products", "array"); need(v, "total", "number"); },
  humidity: (v) => { need(v, "readings", "array"); need(v, "threshold_pct", "number"); need(v, "current", "object"); },
  issues: (v) => need(v, "issues", "array"),
  lots: (v) => need(v, "lots", "array"),
  next: (v) => need(v, "found", "boolean"),
};
const PATH = { meta: "meta", actions: "actions", suppliers: "suppliers/on-time", expiry: "inventory/expiry-summary", sales: "sales/late", revenue: "revenue/by-product", humidity: "humidity", issues: "issues" };
const WHAT = {
  meta: "the page settings", actions: "the list of actions", suppliers: "supplier on-time delivery",
  expiry: "the expiring stock share", sales: "late sales orders", revenue: "revenue by product", humidity: "humidity", issues: "open issues",
};

async function load(key) {
  const st = state[key];
  st.status = "loading"; st.error = null;
  render(key);
  try {
    const v = await apiGet(PATH[key], key === "suppliers" ? { basis: basis } : undefined);
    SHAPE[key](v);
    st.value = v; st.status = "ok";
  } catch (e) {
    st.status = "error"; st.error = e;
  }
  render(key);
}

/* ---------- panels: loading, empty, error, ready ---------- */
function panel(id) {
  const el = $(id);
  return {
    loading(msg) {
      el.setAttribute("aria-busy", "true");
      el.replaceChildren(h("p", { class: "state state-loading" }, h("span", { class: "spin", "aria-hidden": "true" }), msg || "Loading"));
    },
    empty(msg) {
      el.removeAttribute("aria-busy");
      el.replaceChildren(h("p", { class: "state state-empty" }, icon("info"), msg));
    },
    error(what, err, retry) {
      el.removeAttribute("aria-busy");
      const msg = err && err.message ? err.message : "Something went wrong.";
      el.replaceChildren(h("div", { class: "state state-error", role: "alert" },
        h("p", null, icon("warn"), h("strong", null, "Could not load " + what + ". "), msg),
        retry ? h("button", { type: "button", class: "btn", onclick: retry }, "Try again") : null));
    },
    ready() {
      el.removeAttribute("aria-busy");
      el.replaceChildren.apply(el, Array.prototype.slice.call(arguments).flat().filter(Boolean));
    },
  };
}

function render(key) {
  if (key === "meta") { renderMeta(); renderFooter(); renderActions(); renderTiles(); }
  else if (key === "actions") { renderActions(); }
  else if (key === "suppliers") { renderSuppliers(); renderTiles(); }
  else if (key === "expiry") { renderTiles(); }
  else if (key === "sales") { renderSales(); }
  else if (key === "revenue") { renderRevenue(); }
  else if (key === "humidity") { renderHumidity(); renderTiles(); }
  else if (key === "issues") { renderIssues(); renderHumidity(); renderTiles(); }
}

/* ---------- top strip ---------- */
function setTile(id, valueNode, noteNode) {
  const t = $(id);
  const v = t.querySelector(".tile-v"), n = t.querySelector(".tile-n");
  v.replaceChildren(valueNode);
  n.replaceChildren(noteNode || "");
}
function badgeWord(band) {
  if (band === "ok") return [icon("check"), " On target"];
  if (band === "watch") return [icon("warn"), " Below target"];
  if (band === "bad") return [icon("cross"), " Far below target"];
  return [icon("info"), " No data"];
}
function renderTiles() {
  const R = rules();
  // on-time: always named with the promised date it is measured against
  const sp = state.suppliers;
  const head = $("tile-ontime").querySelector(".tile-h");
  if (sp.status === "ok") {
    const bs = basisShort(sp.value.basis);
    head.textContent = "On-time deliveries, by " + bs;
    const sum = summarizeSuppliers(sp.value.suppliers);
    const target = isNum(sp.value.target_pct) ? sp.value.target_pct : R.on_time_target_pct;
    const band = rateBand(sum.pct, target);
    setTile("tile-ontime", sum.pct == null ? "No deliveries" : fmtPct1(sum.pct),
      h("span", null, h("span", { class: "band band-" + band }, badgeWord(band)), " target " + target + "%, " + plural(sum.deliveries, "delivery", "deliveries")));
  } else {
    head.textContent = "On-time deliveries";
    if (sp.status === "error") setTile("tile-ontime", "Not available", "See the supplier panel.");
    else setTile("tile-ontime", "Loading", "");
  }
  // expiring stock
  const ex = state.expiry;
  if (ex.status === "ok") {
    const v = ex.value, sh = expiryShares(v);
    const cut = isNum(v.shelf_cutoff_days) ? v.shelf_cutoff_days : R.shelf_cutoff_days;
    $("tile-expiry").querySelector(".tile-h").textContent = "Stock expired or within " + cut + " days";
    setTile("tile-expiry", v.at_risk_pct == null ? "No stock" : fmtPct(v.at_risk_pct),
      h("span", { class: "share" },
        shareBar(sh),
        h("span", { class: "share-key" },
          h("span", { class: "k k-exp" }, icon("cross"), "Expired " + fmtPct(sh.expired)),
          h("span", { class: "k k-soon" }, icon("clock"), "Within " + cut + " days " + fmtPct(sh.too_soon)),
          h("span", { class: "k k-ok" }, icon("check"), "Can ship " + fmtPct(sh.shippable))),
        h("span", { class: "share-n" }, "of " + fmtInt(v.total_units) + " units in stock")));
  } else if (ex.status === "error") setTile("tile-expiry", "Not available", "See the stock panel.");
  else setTile("tile-expiry", "Loading", "");
  // humidity
  const hu = state.humidity;
  if (hu.status === "ok") {
    const v = hu.value, high = v.current.pct >= v.threshold_pct && !v.stale;
    setTile("tile-humidity", v.stale ? "No reading" : fmtPct(v.current.pct),
      h("span", { class: "band " + (high ? "band-bad" : "band-ok") }, icon(high ? "warn" : "check"),
        v.stale ? " no reading for " + plural(Math.round(v.age_hours || 0), "hour") : (high ? " High, limit " + v.threshold_pct + "%" : " OK, limit " + v.threshold_pct + "%")));
  } else if (hu.status === "error") setTile("tile-humidity", "Not available", "See the humidity panel.");
  else setTile("tile-humidity", "Loading", "");
  // issues
  const is = state.issues;
  if (is.status === "ok") {
    const list = is.value.issues;
    let oldest = 0;
    list.forEach((i) => { oldest = Math.max(oldest, daysBetween(String(i.opened_at).slice(0, 10), today())); });
    setTile("tile-issues", String(list.length),
      list.length ? "Oldest is " + plural(oldest, "day") + " old" : "Nothing open");
  } else if (is.status === "error") setTile("tile-issues", "Not available", "See the issues panel.");
  else setTile("tile-issues", "Loading", "");
}
/* Stacked bar: expired, too soon (hatched), can ship. Shape and pattern, not colour alone. */
function shareBar(sh) {
  const svg = s("svg", { class: "sharebar", viewBox: "0 0 100 10", preserveAspectRatio: "none", role: "img",
      "aria-label": "Expired " + fmtPct(sh.expired) + ", within the cut-off " + fmtPct(sh.too_soon) + ", can ship " + fmtPct(sh.shippable), focusable: "false" },
    s("defs", null, s("pattern", { id: "hatch2", width: 4, height: 4, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" },
      s("line", { x1: 0, y1: 0, x2: 0, y2: 4, class: "hatch2-line" }))));
  let x = 0;
  [["seg-exp", sh.expired, null], ["seg-soon", sh.too_soon, "url(#hatch2)"], ["seg-ok", sh.shippable, null]].forEach((seg) => {
    if (seg[1] > 0) svg.appendChild(s("rect", { class: seg[0], x: x, y: 0, width: seg[1], height: 10, fill: seg[2] }));
    x += seg[1];
  });
  svg.appendChild(s("rect", { class: "seg-frame", x: 0, y: 0, width: 100, height: 10, rx: 1 }));
  return svg;
}

/* ---------- header and footer ---------- */
function renderMeta() {
  const m = state.meta.value;
  const dl = $("item-list");
  dl.replaceChildren();
  if (m && Array.isArray(m.items)) {
    m.items.forEach((it) => dl.appendChild(h("option", { value: it.id }, it.name)));
  }
  $("asof").textContent = m ? "Data as of " + fmtDate(m.as_of) + (m.warehouse ? ", " + m.warehouse + "." : ".") : "";
}

const DEFAULT_SOURCES = {
  actions: "Actions: built by the back end from the panels below, then ranked in this page by the rule under \"Why this order?\".",
  suppliers: "Supplier on-time delivery: supply shipments.",
  lots: "Stock by expiry: the lot table. A lot can ship only if it expires more than 21 days from today.",
  humidity: "Humidity: a weather source for the warehouse location.",
  issues: "Open issues: the issue list kept by the back end.",
  expiry: "Expiring stock share: the lot table, all items, by units.",
  sales: "Late sales orders: open sales orders past their due date.",
  revenue: "Revenue by product: sales order lines, price times units.",
};
function renderFooter() {
  const m = state.meta.value;
  const src = Object.assign({}, DEFAULT_SOURCES);
  const list = $("foot-list");
  list.replaceChildren();
  const names = { actions: "Do first today", suppliers: "Supplier on-time delivery", lots: "Stock by expiry", expiry: "Expiring stock share", sales: "Late sales orders", revenue: "Revenue by product", humidity: "Humidity", issues: "Open issues" };
  Object.keys(names).forEach((k) => {
    const text = m && m.sources && m.sources[k];
    list.appendChild(h("li", null, h("strong", null, names[k] + ": "), text || src[k].replace(/^[^:]+: /, "")));
  });
  const mode = CONFIG.USE_MOCK
    ? "Mode: mock data. Every name and number is invented."
    : "Mode: live. Reading " + CONFIG.API_BASE + ".";
  list.appendChild(h("li", null, h("strong", null, "Mode: "), mode.replace(/^Mode: /, "")));
  $("foot-loaded").textContent = loadedAt
    ? "Data loaded in this page at " + loadedAt.toLocaleString() + " (this computer's time)." + (m && m.generated_at ? " Back end stamp: " + fmtDateTime(m.generated_at) + "." : "")
    : "";
}

/* ---------- Do first today ---------- */
function urgencyChip(d) {
  if (!isNum(d)) return h("span", { class: "chip chip-none" }, icon("info"), "No deadline");
  if (d <= 0) return h("span", { class: "chip chip-now" }, icon("warn"), "Act now");
  return h("span", { class: "chip chip-soon" }, icon("clock"), "Within " + plural(d, "day"));
}
function renderActions() {
  const p = panel("actions-body");
  const st = state.actions;
  const whyBody = $("why-body");
  whyBody.replaceChildren();
  if (st.status === "idle" || st.status === "loading") return p.loading("Working out what to do first");
  if (st.status === "error") return p.error(WHAT.actions, st.error, () => load("actions"));
  const ranked = rankActions(st.value.actions);
  const max = rules().max_actions;
  const ids = Array.isArray(st.value.top) ? st.value.top : [];
  const fromApi = ids.map((id) => ranked.find((a) => a.id === id)).filter(Boolean);
  const shown = fromApi.length ? fromApi : topDiverse(ranked, max).top;
  const moreByKind = {};
  ranked.forEach((a) => { if (shown.indexOf(a) < 0) moreByKind[a.kind] = (moreByKind[a.kind] || 0) + 1; });
  // the rule, in words, and the full sorted list
  whyBody.appendChild(h("ol", { class: "rule" }, RANK_RULE.map((t) => h("li", null, t))));
  if (ranked.length) {
    whyBody.appendChild(h("div", { class: "table-wrap", role: "region", "aria-label": "All candidate actions in rank order", tabindex: "0" },
      h("table", { class: "tbl small" },
        h("caption", { class: "sr-only" }, "All candidate actions in rank order"),
        h("thead", null, h("tr", null,
          h("th", { scope: "col" }, "Rank"), h("th", { scope: "col" }, "Action"),
          h("th", { scope: "col", class: "num" }, "Days left"), h("th", { scope: "col", class: "num" }, "Units"),
          h("th", { scope: "col" }, "Shown"))),
        h("tbody", null, ranked.map((a, i) => h("tr", null,
          h("td", null, String(i + 1)), h("th", { scope: "row" }, a.title),
          h("td", { class: "num" }, isNum(a.days_until_hurt) ? String(Math.max(0, a.days_until_hurt)) : "none"),
          h("td", { class: "num" }, isNum(a.units_affected) ? fmtInt(a.units_affected) : "0"),
          h("td", null, shown.indexOf(a) >= 0 ? "Yes" : "No, not in the top " + max + " (at most two of a kind)")))))));
  }
  if (!shown.length) return p.empty("Nothing needs doing first. All clear.");
  const list = h("ol", { class: "actions" }, shown.map((a, i) => {
    const k = kindOf(a.kind);
    return h("li", { class: "action kind-" + (a.kind || "other") },
      h("span", { class: "rank", "aria-hidden": "true" }, String(i + 1)),
      h("div", { class: "act-main" },
        h("p", { class: "act-meta" },
          h("span", { class: "kind" }, icon(k.icon), k.label), urgencyChip(a.days_until_hurt),
          isNum(a.units_affected) && a.units_affected > 0 ? h("span", { class: "units" }, fmtInt(a.units_affected) + (a.units_affected === 1 ? " unit" : " units") + " affected") : null),
        h("h3", { class: "act-title" }, h("span", { class: "sr-only" }, "Number " + (i + 1) + ": "), a.title),
        h("p", { class: "reason" }, a.reason),
        a.target ? h("a", { class: "act-link", href: safeHref(a.target) }, "Show details", h("span", { class: "sr-only" }, " for " + a.title), icon("arrow")) : null),
      h("p", { class: "act-num" },
        h("strong", null, fmtNumber(a.number, a.unit, a.kind)), h("span", null, a.number_label || "")));
  }));
  const kinds = Object.keys(moreByKind);
  const more = ranked.length - shown.length;
  p.ready(list, more > 0 ? h("p", { class: "muted" }, kinds.map((k) => plural(moreByKind[k], "more " + kindOf(k).label.toLowerCase() + " action")).join(", ") + " not shown. Open \"Why this order?\" to see them.") : null);
}
function safeHref(t) {
  const x = String(t);
  return /^(#|\/|https?:\/\/)/i.test(x) ? x : "#";
}

/* ---------- supplier table ---------- */
function basisShort(b) { return b === "requested" ? "requested date" : "committed date"; }
function bar(p, target, small) {
  const w = p == null ? 0 : Math.max(0, Math.min(100, p));
  return s("svg", { class: "bar" + (small ? " bar-small" : ""), viewBox: "0 0 100 10", preserveAspectRatio: "none", "aria-hidden": "true", focusable: "false" },
    s("rect", { class: "bar-bg", x: 0, y: 0, width: 100, height: 10, rx: 2 }),
    small ? null : s("rect", { class: "bar-fill", x: 0, y: 0, width: w, height: 10, rx: 2 }),
    s("line", { class: "bar-target", x1: target, x2: target, y1: -1, y2: 11 }));
}
function trendCell(t, noEarlier) {
  if (noEarlier) return h("span", { class: "trend trend-none" }, icon("info"), "no earlier period to compare");
  if (t.kind === "unknown") return h("span", { class: "trend trend-none" }, icon("info"), "Too few deliveries to compare");
  const abs = Math.abs(t.delta);
  if (t.kind === "same") return h("span", { class: "trend trend-same" }, icon("flat"), "No change");
  if (t.kind === "up") return h("span", { class: "trend trend-up" }, icon("up"), "+" + abs + " pts, better");
  return h("span", { class: "trend trend-down" }, icon("down"), String.fromCharCode(8722) + abs + " pts, worse");
}
const SUP_COLS = [
  { key: "name", label: "Supplier", dir: "asc" },
  { key: "pct", label: "On time", dir: "asc", basis: true },
  { key: "deliveries", label: "Deliveries", dir: "desc", num: true },
  { key: "late_days", label: "Late days", dir: "desc", num: true },
  { key: "late_so_far", label: "Late so far", dir: "desc", num: true },
  { key: "trend", label: "Trend vs previous period", dir: "asc" },
];
function syncSortSelect() {
  const sel = $("sup-sort");
  const v = sortState.key + ":" + sortState.dir;
  const has = Array.prototype.some.call(sel.options, (o) => o.value === v);
  if (has) sel.value = v; else sel.selectedIndex = -1;
}
function renderSuppliers() {
  const p = panel("suppliers-body");
  const st = state.suppliers;
  if (st.status === "idle" || st.status === "loading") return p.loading("Loading suppliers");
  if (st.status === "error") return p.error(WHAT.suppliers, st.error, () => load("suppliers"));
  const d = st.value;
  const min = isNum(d.min_deliveries) ? d.min_deliveries : DEFAULTS.min_deliveries;
  const target = isNum(d.target_pct) ? d.target_pct : DEFAULTS.on_time_target_pct;
  const days = isNum(d.period_days) ? d.period_days : DEFAULTS.period_days;
  const bs = basisShort(d.basis);
  const label = d.basis_label || ("the " + bs);
  if (!d.suppliers.length) return p.empty("No supplier deliveries in this period.");
  const rows = sortSuppliers(d.suppliers, sortState.key, sortState.dir, min);
  const head = h("tr", null, SUP_COLS.map((c) => {
    const active = sortState.key === c.key;
    return h("th", { scope: "col", class: c.num ? "num" : null, "aria-sort": active ? (sortState.dir === "asc" ? "ascending" : "descending") : "none" },
      h("button", { type: "button", class: "sortbtn", onclick: () => {
        if (sortState.key === c.key) sortState.dir = sortState.dir === "asc" ? "desc" : "asc";
        else sortState = { key: c.key, dir: c.dir };
        syncSortSelect(); renderSuppliers();
      } }, c.basis ? "On time (" + bs + ")" : c.label, icon(active ? (sortState.dir === "asc" ? "sortasc" : "sortdesc") : "sortnone", "sorticon")));
  }));
  const body = rows.map((r) => {
    const small = isSmall(r.deliveries, min);
    const band = small ? "none" : rateBand(r.on_time_pct, target);
    const t = trendOf(r, min);
    let onTime;
    if (r.deliveries === 0) {
      onTime = h("div", { class: "ontime" }, h("span", { class: "muted" }, "No deliveries in this period"));
    } else if (small) {
      onTime = h("div", { class: "ontime" },
        h("div", { class: "ontime-top" },
          h("strong", null, r.on_time + " of " + r.deliveries + " on time"),
          h("span", { class: "flag-small" }, icon("info"), "Few deliveries, no percentage")),
        bar(null, target, true));
    } else {
      onTime = h("div", { class: "ontime" },
        h("div", { class: "ontime-top" },
          h("strong", null, fmtPct1(r.on_time_pct)),
          h("span", { class: "band band-" + band }, badgeWord(band)),
          h("span", { class: "basis-tag" }, "by " + bs)),
        bar(r.on_time_pct, target, false));
    }
    const so = r.late_so_far || 0;
    return h("tr", null,
      h("th", { scope: "row", "data-label": "Supplier" }, r.name, h("span", { class: "sub-n mono" }, r.id)),
      h("td", { "data-label": "On time" }, onTime),
      h("td", { class: "num", "data-label": "Deliveries" }, fmtInt(r.deliveries),
        h("span", { class: "sub-n" }, r.on_time + " on time, " + r.late + " late")),
      h("td", { class: "num", "data-label": "Late days" }, fmtInt(r.late_days)),
      h("td", { class: "num", "data-label": "Late so far" }, so ? h("span", { class: "sofar" }, icon("clock"), String(so)) : "0",
        so ? h("span", { class: "sub-n" }, "on the road, past date") : null),
      h("td", { "data-label": "Trend" }, trendCell(t, d.has_earlier_period === false)));
  });
  p.ready(
    h("p", { class: "basis-line" }, h("strong", null, "Basis: "), "promised date is " + label + ". A delivery is on time if it arrived on or before that date. Last " + days + " days." +
      coverageText(d, days, bs)),
    productKpiLine(d.product_kpi, d, days),
    h("div", { class: "table-wrap", role: "region", "aria-label": "Supplier on-time table", tabindex: "0" },
      h("table", { class: "tbl suppliers" },
        h("caption", { class: "sr-only" }, "On-time delivery by supplier against " + label + ", last " + days + " days, with trend against the " + days + " days before"),
        h("thead", null, head), h("tbody", null, body))),
    h("p", { class: "legend muted" },
      "Deliveries are shipments that arrived, counted by promised date. The tick on each bar marks the " + target + "% target. " +
      "With fewer than " + min + " deliveries we show the count, not a percentage. A trend needs " + min + " or more in both periods. " +
      "Late so far counts shipments still on the road that are already past the date. They are not in the percentage."));
  syncSortSelect();
}

/* One quiet line of proof: what the product's own KPI reports. Not shown when the product did not answer (product_kpi is null). */
function productKpiLine(k, d, days) {
  if (!k || !isNum(k.value) || !isNum(k.raw) || !isNum(k.base)) return null;
  const same = !d || !isNum(d.window_deliveries) || d.window_deliveries === k.base;
  const text = same
    ? "The product's own KPI " + k.name + " reports " + k.value + " (" + fmtInt(k.raw) + " of " + fmtInt(k.base) + ")."
    : "The product's own KPI " + k.name + " covers all " + fmtInt(k.base) + " delivered shipments: " + k.value + " (" + fmtInt(k.raw) + " of " + fmtInt(k.base) + "). This table covers the " + fmtInt(d.window_deliveries) + " inside the " + days + " days.";
  return h("p", { id: "product-kpi-line", class: "legend muted" }, text + " The product rounds up to a whole number; this page shows one decimal.");
}


/* ---------- stock by expiry ---------- */
function statusOf(cls, cutoff, d) {
  if (cls === "expired") return { icon: "cross", text: "Expired", note: "Do not ship" };
  if (cls === "too_soon") return { icon: "clock", text: "Too soon to ship", note: d === cutoff ? "Expires exactly on day " + cutoff + " (edge day)" : "Expires within " + cutoff + " days" };
  if (cls === "ok") return { icon: "check", text: "Can ship", note: "" };
  return { icon: "info", text: "Empty", note: "Not in stock" };
}
function resolveItem(text) {
  const t = String(text || "").trim();
  if (!t) return "";
  const items = (state.meta.value && state.meta.value.items) || [];
  const low = t.toLowerCase();
  const hit = items.find((i) => i.id.toLowerCase() === low) || items.find((i) => i.name.toLowerCase() === low) ||
    (low.length >= 3 ? items.find((i) => i.name.toLowerCase().indexOf(low) >= 0) : null);
  return hit ? hit.id : t.toUpperCase();
}
async function loadStock(raw) {
  const item = resolveItem(raw);
  const p = panel("stock-body");
  if (!item) { stock.item = ""; return p.empty("Type an item code or pick one from the list, then press the button."); }
  stock.item = item;
  $("item-input").value = item;
  stock.lots = { status: "loading", value: null, error: null };
  stock.next = { status: "loading", value: null, error: null };
  p.loading("Looking up " + item);
  const mine = item;
  const [a, b] = await Promise.allSettled([apiGet("lots", { item: item }), apiGet("lots/next", { item: item })]);
  if (mine !== stock.item) return; // a newer lookup took over
  const take = (r, slot, key) => {
    if (r.status === "fulfilled") {
      try { SHAPE[key](r.value); slot.status = "ok"; slot.value = r.value; return; } catch (e) { slot.error = e; slot.status = "error"; return; }
    }
    slot.status = "error"; slot.error = r.reason;
  };
  take(a, stock.lots, "lots");
  take(b, stock.next, "next");
  renderStock();
}
function renderStock() {
  const p = panel("stock-body");
  const L = stock.lots, N = stock.next;
  if (L.status === "idle" && N.status === "idle") return p.empty("Type an item code or pick one from the list, then press the button.");
  if (L.status === "loading" || N.status === "loading") return p.loading("Looking up " + stock.item);
  if (L.status === "error" && N.status === "error") {
    const unknown = (L.error && L.error.code === "unknown_item") || (N.error && N.error.code === "unknown_item");
    if (unknown) {
      const items = (state.meta.value && state.meta.value.items) || [];
      const sample = items.slice(0, 3).concat(items.filter((i) => i.id.slice(0, 4) !== (items[0] || { id: "" }).id.slice(0, 4)).slice(0, 1));
      return p.error("stock for " + stock.item, { message: "That item code is not known." + (sample.length ? " Try " + sample.map((i) => i.id).join(", ") + "." : "") }, null);
    }
    return p.error("stock for " + stock.item, L.error, () => loadStock(stock.item));
  }
  const cutoff = (L.status === "ok" && isNum(L.value.shelf_cutoff_days)) ? L.value.shelf_cutoff_days : rules().shelf_cutoff_days;
  const day = (L.status === "ok" && L.value.as_of) || (N.status === "ok" && N.value.as_of) || today();
  const nodes = [];

  // the API answer
  if (N.status === "ok") {
    const a = N.value;
    const url = (CONFIG.USE_MOCK ? "(mock) " : "") + "GET " + CONFIG.API_BASE + "/lots/next?item=" + encodeURIComponent(stock.item);
    let head;
    if (a.found && a.lot) {
      head = h("p", { class: "answer-line" }, icon("check"), h("strong", null, "Ship lot "),
        h("strong", { class: "lotid mono", title: a.lot.lot_id }, shortId(a.lot.lot_id)), h("strong", null, " next."),
        " " + fmtInt(a.lot.qty) + (a.lot.qty === 1 ? " unit" : " units") + ", expires " + fmtDate(a.lot.expires) + ", " + plural(a.lot.days_to_expiry, "day") + " left.");
    } else if (a.reason === "no_lot_rows") {
      head = h("p", { class: "answer-line info" }, icon("info"), h("strong", null, stock.item + " has no lots."),
        " It is a known item, but nothing is stocked as a lot for it (baskets are like this). There is nothing to ship from lots.");
    } else {
      head = h("p", { class: "answer-line none" }, icon("warn"), h("strong", null, "No lot can ship today."),
        " Every lot is expired, too close to expiry, or empty.");
    }
    const edge = a.cutoff_edge && a.other_reading_lot
      ? h("p", { class: "edge-note" }, icon("info"),
          "Edge case: a lot expires exactly " + cutoff + " days from today. If that day counted as shippable, the answer would be lot ",
          h("span", { class: "lotid mono", title: a.other_reading_lot.lot_id }, shortId(a.other_reading_lot.lot_id)),
          " (" + fmtInt(a.other_reading_lot.qty) + " units, expires " + fmtDate(a.other_reading_lot.expires) + "). We use: more than " + cutoff + " days.")
      : null;
    nodes.push(h("div", { class: "answer", role: "group", "aria-label": "Answer of the next-lot API" },
      h("p", { class: "answer-tag" }, "What the lot API returns for " + stock.item),
      head, edge,
      h("details", { class: "raw" }, h("summary", null, "Show the exact JSON (full lot ids)"),
        h("p", { class: "muted mono" }, url), h("pre", { class: "mono", tabindex: "0" }, JSON.stringify(a, null, 2)))));
  } else {
    nodes.push(h("div", { class: "state state-error", role: "alert" },
      h("p", null, icon("warn"), h("strong", null, "Could not load the next-lot answer. "), (N.error && N.error.message) || ""),
      h("button", { type: "button", class: "btn", onclick: () => loadStock(stock.item) }, "Try again")));
  }

  // the lots, first-expiring-first-out
  if (L.status === "ok") {
    const lots = fefoSort(L.value.lots);
    const winner = N.status === "ok" && N.value.found && N.value.lot ? N.value.lot.lot_id : null;
    const other = N.status === "ok" && N.value.cutoff_edge && N.value.other_reading_lot ? N.value.other_reading_lot.lot_id : null;
    if (!lots.length) {
      nodes.push(h("p", { class: "state state-empty" }, icon("info"), "This item has no lot rows."));
    } else {
      const cnt = { expired: 0, too_soon: 0, ok: 0, empty: 0 }, units = { expired: 0, too_soon: 0, ok: 0, empty: 0 };
      lots.forEach((l) => { const c = classifyLot(l, day, cutoff); cnt[c]++; units[c] += l.qty > 0 ? l.qty : 0; });
      const name = L.value.item_name ? L.value.item_name + " (" + L.value.item + ")" : L.value.item;
      nodes.push(h("p", { class: "lot-sum" }, h("strong", null, name + ": "),
        plural(lots.length, "lot") + ". " + cnt.ok + " can ship (" + fmtInt(units.ok) + " units), " +
        cnt.too_soon + " too soon to ship, " + cnt.expired + " expired" + (cnt.expired ? " (" + fmtInt(units.expired) + " units)" : "") +
        (cnt.empty ? ", " + cnt.empty + " empty" : "") + "."));
      nodes.push(h("div", { class: "table-wrap", role: "region", "aria-label": "Lots in first-expiring-first-out order", tabindex: "0" },
        h("table", { class: "tbl lots" },
          h("caption", { class: "sr-only" }, "Lots for " + stock.item + ", earliest expiry first"),
          h("thead", null, h("tr", null,
            h("th", { scope: "col", class: "num" }, "Order"), h("th", { scope: "col" }, "Lot (first 8 characters)"),
            h("th", { scope: "col", class: "num" }, "Units"), h("th", { scope: "col" }, "Expires"),
            h("th", { scope: "col" }, "Days left"), h("th", { scope: "col" }, "Status"))),
          h("tbody", null, lots.map((l, i) => {
            const c = classifyLot(l, day, cutoff), d = daysBetween(day, l.expires), st = statusOf(c, cutoff, d);
            const isNext = l.lot_id === winner;
            return h("tr", { class: "lot lot-" + c + (isNext ? " is-next" : "") },
              h("td", { class: "num", "data-label": "Order" }, String(i + 1)),
              h("th", { scope: "row", "data-label": "Lot" },
                h("span", { class: "lotid mono", title: l.lot_id }, shortId(l.lot_id)), h("span", { class: "sr-only" }, " full id " + l.lot_id)),
              h("td", { class: "num", "data-label": "Units" }, fmtInt(l.qty)),
              h("td", { "data-label": "Expires" }, fmtDate(l.expires)),
              h("td", { "data-label": "Days left" }, daysText(d)),
              h("td", { "data-label": "Status" },
                h("span", { class: "status st-" + c }, icon(st.icon), st.text),
                st.note ? h("span", { class: "sub-n" }, st.note) : null,
                l.lot_id === other ? h("span", { class: "sub-n edge-tag" }, icon("info"), "The other reading would pick this lot") : null,
                isNext ? h("span", { class: "next-badge" }, icon("arrow"), "Next to ship: the API answer") : null));
          })))));
      nodes.push(h("p", { class: "legend muted" },
        "First-expiring-first-out: the earliest expiry is listed first. A lot can ship only if it expires more than " + cutoff +
        " days from today (" + fmtDate(day) + "). Expired lots and lots inside the " + cutoff + " days are skipped. Hover a lot id for the full id."));
    }
  } else {
    nodes.push(h("div", { class: "state state-error", role: "alert" },
      h("p", null, icon("warn"), h("strong", null, "Could not load the lots. "), (L.error && L.error.message) || ""),
      h("button", { type: "button", class: "btn", onclick: () => loadStock(stock.item) }, "Try again")));
  }
  p.ready(nodes);
}

/* ---------- humidity ---------- */
function niceTicks(lo, hi) {
  const step = hi - lo > 50 ? 20 : 10;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(v);
  return out;
}
function lineChart(readings, threshold, width) {
  const W = Math.max(300, width), H = 230, L = 40, R = 74, T = 12, B = 30;
  const pts = readings.map((r) => ({ t: parseTs(r.at), v: r.pct, at: r.at }))
    .filter((q) => isFinite(q.t) && isFinite(q.v)).sort((a, b) => a.t - b.t);
  if (pts.length < 2) return null;
  const vmin = Math.min(threshold, Math.min.apply(null, pts.map((q) => q.v)));
  const vmax = Math.max(threshold, Math.max.apply(null, pts.map((q) => q.v)));
  let y0 = Math.max(0, Math.floor((vmin - 5) / 10) * 10), y1 = Math.min(100, Math.ceil((vmax + 5) / 10) * 10);
  if (y1 - y0 < 20) y1 = y0 + 20;
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
  const X = (t) => L + (t - t0) / (t1 - t0) * (W - L - R);
  const Y = (v) => T + (y1 - v) / (y1 - y0) * (H - T - B);
  const above = pts.filter((q) => q.v > threshold);
  const hi = pts.reduce((m, q) => (q.v > m.v ? q : m), pts[0]);
  const svg = s("svg", { class: "chart", viewBox: "0 0 " + W + " " + H, width: W, height: H, role: "img", "aria-labelledby": "chart-t chart-d" },
    s("title", { id: "chart-t" }, "Humidity over the last 14 days"),
    s("desc", { id: "chart-d" }, "Line chart of humidity readings with the " + threshold + " percent limit. " +
      above.length + " of " + pts.length + " readings are above the limit. Highest " + hi.v + " percent on " + fmtDateTime(hi.at) + ". Latest " + pts[pts.length - 1].v + " percent."),
    s("defs", null, s("pattern", { id: "hatch", width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" },
      s("line", { x1: 0, y1: 0, x2: 0, y2: 6, class: "hatch-line" }))));
  // alert zone above the limit
  svg.appendChild(s("rect", { class: "zone", x: L, y: T, width: W - L - R, height: Y(threshold) - T, fill: "url(#hatch)" }));
  // grid and y labels
  niceTicks(y0, y1).forEach((v) => {
    svg.appendChild(s("line", { class: "grid", x1: L, x2: W - R, y1: Y(v), y2: Y(v) }));
    svg.appendChild(s("text", { class: "axis", x: L - 6, y: Y(v) + 4, "text-anchor": "end" }, v + "%"));
  });
  // x labels at UTC midnights
  const d0 = Math.ceil(t0 / 86400000), d1 = Math.floor(t1 / 86400000);
  const stepD = Math.max(1, Math.ceil((d1 - d0 + 1) / Math.max(2, Math.floor((W - L - R) / 64))));
  for (let d = d0; d <= d1; d += stepD) {
    const x = X(d * 86400000);
    svg.appendChild(s("line", { class: "tick", x1: x, x2: x, y1: H - B, y2: H - B + 4 }));
    svg.appendChild(s("text", { class: "axis", x: x, y: H - B + 17, "text-anchor": "middle" }, fmtDate(dayStr(d))));
  }
  // limit line
  svg.appendChild(s("line", { class: "limit", x1: L, x2: W - R, y1: Y(threshold), y2: Y(threshold) }));
  svg.appendChild(s("text", { class: "limit-label", x: L + 6, y: Y(threshold) - 5 }, "Limit " + threshold + "%"));
  // the line
  svg.appendChild(s("path", { class: "line", d: lineRuns(pts).map((run) => run.map((q, i) => (i ? "L" : "M") + X(q.t).toFixed(1) + " " + Y(q.v).toFixed(1)).join(" ")).join(" ") }));
  // diamonds for readings above the limit (shape, not colour, tells them apart)
  above.forEach((q) => {
    const x = X(q.t), y = Y(q.v);
    svg.appendChild(s("path", { class: "mark-high", d: "M" + x + " " + (y - 4.5) + "L" + (x + 4.5) + " " + y + "L" + x + " " + (y + 4.5) + "L" + (x - 4.5) + " " + y + "Z" }));
  });
  const last = pts[pts.length - 1];
  svg.appendChild(s("circle", { class: "mark-now", cx: X(last.t), cy: Y(last.v), r: 5 }));
  svg.appendChild(s("text", { class: "now-label", x: X(last.t) + 10, y: Y(last.v) + 4, "text-anchor": "start" }, "Now " + Math.round(last.v) + "%"));
  return svg;
}
function renderHumidity() {
  const p = panel("humidity-body");
  const st = state.humidity;
  if (st.status === "idle" || st.status === "loading") return p.loading("Loading humidity");
  if (st.status === "error") return p.error(WHAT.humidity, st.error, () => load("humidity"));
  const v = st.value;
  if (!v.readings.length) return p.empty("No humidity readings yet.");
  const stale = v.stale === true;
  const high = v.current.pct >= v.threshold_pct && !stale;
  const sorted = v.readings.slice().sort((a, b) => (a.at < b.at ? -1 : 1));
  const over = sorted.filter((r) => r.pct > v.threshold_pct).length;
  const peak = sorted.reduce((m, r) => (r.pct > m.pct ? r : m), sorted[0]);
  let staleNote = null;
  if (!CONFIG.USE_MOCK) {
    const fetched = /Z$/.test(v.fetched_at) ? parseTs(v.fetched_at) : parseTs(v.fetched_at) + new Date().getTimezoneOffset() * 60000;
    const ageH = (Date.now() - fetched) / 3600000;
    if (isFinite(ageH) && ageH > 12) staleNote = h("p", { class: "state state-warn" }, icon("warn"), "These readings are " + Math.round(ageH) + " hours old.");
  }
  const w = Math.max(300, $("humidity-body").clientWidth || 700);
  chartWidth = w;
  const chart = lineChart(v.readings, v.threshold_pct, w);

  // humidity issues
  const is = state.issues;
  let issuesNode;
  if (is.status === "ok") {
    const mine = is.value.issues.filter((i) => i.kind === "humidity");
    issuesNode = mine.length
      ? h("ul", { class: "issue-list" }, mine.map((i) => h("li", null, icon("drop"), h("span", { class: "issue-text" }, h("strong", null, i.title), h("span", { class: "sub-n" }, "Open " + plural(Math.max(0, daysBetween(String(i.opened_at).slice(0, 10), today())), "day") + ".")),
          i.target ? h("a", { href: safeHref(i.target) }, "Details") : null)))
      : h("p", { class: "muted" }, icon("check"), "No open humidity issue.");
  } else if (is.status === "error") {
    issuesNode = h("p", { class: "muted" }, icon("warn"), "Open humidity issues could not be loaded.");
  } else issuesNode = h("p", { class: "muted" }, "Loading open humidity issues");

  const recent = sorted.slice(-24).reverse();
  p.ready(
    h("div", { class: "hum-top" },
      h("p", { class: "hum-now" }, h("span", { class: "big" }, stale ? "No reading" : fmtPct(v.current.pct)),
        h("span", { class: "band " + (stale ? "band-bad" : high ? "band-bad" : "band-ok") }, icon(stale || high ? "warn" : "check"),
          stale ? " No reading for " + plural(Math.round(v.age_hours || 0), "hour") + ". The last one was " + fmtPct(v.current.pct) + "."
            : high ? " High: at or above the " + v.threshold_pct + "% alert level" : " OK: below the " + v.threshold_pct + "% alert level")),
      h("p", { class: "hum-meta" },
        "Last reading " + fmtDateTime(v.current.at) + ". ",
        "Fetched " + fmtDateTime(v.fetched_at) + " from " + v.source + ". ",
        v.location ? "Location: " + v.location + "." : "")),
    staleNote,
    chart ? h("div", { class: "chart-wrap" }, chart) : h("p", { class: "muted" }, "Not enough readings to draw a line."),
    h("p", { class: "legend muted" },
      "The chart and the table show the last 14 days up to now. Earlier spells are in the open issues list. Dashed line and hatched area: the " + v.threshold_pct + "% limit and the zone above it. Diamonds mark readings above the limit. " +
      over + " of " + sorted.length + " readings are above it. Highest " + fmtPct(peak.pct) + ", " + fmtDateTime(peak.at) + "." +
      (missingHours(sorted.map((r) => parseTs(r.at))) ? " " + plural(missingHours(sorted.map((r) => parseTs(r.at))), "hour") + " in this period have no reading, so the line is broken there." : "")),
    h("details", { class: "raw" }, h("summary", null, "Show the latest readings as a table"),
      h("div", { class: "table-wrap", role: "region", "aria-label": "Latest humidity readings", tabindex: "0" },
        h("table", { class: "tbl small" },
          h("caption", { class: "sr-only" }, "Latest humidity readings, newest first"),
          h("thead", null, h("tr", null, h("th", { scope: "col" }, "Time"), h("th", { scope: "col", class: "num" }, "Humidity"), h("th", { scope: "col" }, "Against the limit"))),
          h("tbody", null, recent.map((r) => h("tr", null, h("th", { scope: "row" }, fmtDateTime(r.at)), h("td", { class: "num" }, fmtPct(r.pct)),
            h("td", null, r.pct > v.threshold_pct ? "Above" : "Within"))))))),
    h("h3", { class: "sub-h" }, "Open humidity issues"),
    issuesNode);
}

/* ---------- open issues ---------- */
function renderIssues() {
  const p = panel("issues-body");
  const st = state.issues;
  if (st.status === "idle" || st.status === "loading") return p.loading("Loading issues");
  if (st.status === "error") return p.error(WHAT.issues, st.error, () => load("issues"));
  const list = st.value.issues.slice().sort((a, b) => (a.opened_at < b.opened_at ? -1 : 1));
  if (!list.length) return p.empty("No open issues.");
  p.ready(h("ul", { class: "issue-list big-list" }, list.map((i) => {
    const k = kindOf(i.kind);
    const age = Math.max(0, daysBetween(String(i.opened_at).slice(0, 10), today()));
    return h("li", null, icon(k.icon),
      h("span", { class: "issue-text" }, h("strong", null, i.title),
        h("span", { class: "sub-n" }, k.label + ". Open " + (age === 0 ? "since today" : plural(age, "day")) + ". Opened " + fmtDateTime(i.opened_at) + ".")),
      i.target ? h("a", { class: "act-link", href: safeHref(i.target) }, "Go to details", h("span", { class: "sr-only" }, " for " + i.title)) : null);
  })));
}

/* ---------- late sales orders and revenue by product ---------- */
function renderSales() {
  const p = panel("sales-body");
  const st = state.sales;
  if (st.status === "idle" || st.status === "loading") return p.loading("Loading sales orders");
  if (st.status === "error") return p.error(WHAT.sales, st.error, () => load("sales"));
  const d = st.value;
  if (!d.late_count) return p.empty("No late sales orders. " + (isNum(d.open_count) ? plural(d.open_count, "open order") + " in total." : ""));
  p.ready(
    h("p", { class: "sales-head" }, h("span", { class: "big" }, fmtInt(d.late_count)),
      h("span", null, " late sales " + (d.late_count === 1 ? "order" : "orders") + (isNum(d.open_count) ? ", out of " + plural(d.open_count, "open order") : ""))),
    isNum(d.delivered_late_count) ? h("p", { class: "legend muted" },
      plural(d.delivered_late_count, "order") + " arrived after the committed date and are already delivered.",
      isNum(d.late_any_time_count) ? " Late at any time, past or still late: " + fmtInt(d.late_any_time_count) + "." : "") : null,
    d.orders.length ? h("div", { class: "table-wrap", role: "region", "aria-label": "Latest late sales orders", tabindex: "0" },
      h("table", { class: "tbl small sales" },
        h("caption", { class: "sr-only" }, "The " + d.orders.length + " most overdue sales orders"),
        h("thead", null, h("tr", null,
          h("th", { scope: "col" }, "Order"), h("th", { scope: "col" }, "Customer"), h("th", { scope: "col" }, "Due"),
          h("th", { scope: "col", class: "num" }, "Days late"), h("th", { scope: "col", class: "num" }, "Units"))),
        h("tbody", null, d.orders.map((o) => h("tr", null,
          h("th", { scope: "row", "data-label": "Order" }, o.order_id, h("span", { class: "sub-n" }, o.status)),
          h("td", { "data-label": "Customer" }, o.customer),
          h("td", { "data-label": "Due" }, fmtDate(o.due_date)),
          h("td", { class: "num", "data-label": "Days late" }, h("span", { class: "status st-expired" }, icon("clock"), plural(o.days_late, "day"))),
          h("td", { class: "num", "data-label": "Units" }, fmtInt(o.units))))))) : null,
    h("p", { class: "legend muted" }, h("strong", null, "Basis: "), d.basis, " Showing the " + d.orders.length + " most overdue."));
}
function renderRevenue() {
  const p = panel("revenue-body");
  const st = state.revenue;
  if (st.status === "idle" || st.status === "loading") return p.loading("Loading revenue");
  if (st.status === "error") return p.error(WHAT.revenue, st.error, () => load("revenue"));
  const d = st.value;
  const rows = d.products.slice().sort((a, b) => b.revenue - a.revenue || (a.id < b.id ? -1 : 1));
  if (!rows.length) return p.empty("No sales in this period.");
  const max = rows[0].revenue > 0 ? rows[0].revenue : 1;
  p.ready(
    h("p", { class: "sales-head" }, h("span", { class: "big" }, fmtMoney(d.total, d.currency)),
      h("span", null, " total, last " + plural(d.period_days || 30, "day"))),
    h("ol", { class: "revlist", "aria-label": "Revenue by product, highest first" }, rows.map((r, i) => h("li", null,
      h("span", { class: "rev-name" }, h("span", { class: "rev-rank" }, String(i + 1)), r.name, h("span", { class: "sub-n mono" }, r.id)),
      s("svg", { class: "revbar", viewBox: "0 0 100 8", preserveAspectRatio: "none", "aria-hidden": "true", focusable: "false" },
        s("rect", { class: "bar-bg", x: 0, y: 0, width: 100, height: 8, rx: 1 }),
        s("rect", { class: "bar-fill", x: 0, y: 0, width: Math.max(0.8, r.revenue / max * 100), height: 8, rx: 1 })),
      h("span", { class: "rev-val" }, fmtMoney(r.revenue, d.currency), h("span", { class: "sub-n" }, fmtInt(r.units) + " units"))))),
    h("p", { class: "legend muted" }, h("strong", null, "Basis: "), d.basis));
}

/* ---------- start-up ---------- */
function applyHash() {
  const item = parseStockTarget(location.hash);
  if (item) {
    loadStock(item);
    const sec = $("stock");
    if (sec && sec.scrollIntoView) sec.scrollIntoView({ block: "start" });
  }
}
let stockStarted = false;
function initStock() {
  if (stockStarted) return;
  stockStarted = true;
  const fromHash = parseStockTarget(location.hash);
  if (fromHash) return; // applyHash already did it
  if ($("item-input").value.trim()) return;
  let item = "";
  if (state.actions.status === "ok") {
    const a = rankActions(state.actions.value.actions).find((x) => parseStockTarget(x.target));
    if (a) item = parseStockTarget(a.target);
  }
  if (!item && state.meta.value && state.meta.value.items && state.meta.value.items.length) item = state.meta.value.items[0].id;
  if (item) loadStock(item); else renderStock();
}
function loadAll() {
  loadedAt = new Date();
  const keys = ["meta", "actions", "suppliers", "expiry", "sales", "revenue", "humidity", "issues"];
  const jobs = keys.map((k) => load(k));
  Promise.all(jobs).then(() => { renderFooter(); initStock(); });
}

async function start() {
  document.querySelectorAll("[data-icon]").forEach((el) => el.appendChild(icon(el.getAttribute("data-icon"))));
  const badge = $("mode-badge");
  badge.hidden = false;
  badge.textContent = CONFIG.USE_MOCK ? "Mock data: all numbers are invented" : "Live data";
  badge.className = "badge " + (CONFIG.USE_MOCK ? "badge-mock" : "badge-live");

  $("reload").addEventListener("click", () => { stockStarted = true; loadAll(); if (stock.item) loadStock(stock.item); });
  $("item-form").addEventListener("submit", (e) => { e.preventDefault(); loadStock($("item-input").value); });
  document.querySelectorAll('input[name="basis"]').forEach((r) => r.addEventListener("change", (e) => {
    if (e.target.checked) { basis = e.target.value; load("suppliers"); }
  }));
  $("sup-sort").addEventListener("change", (e) => {
    const parts = e.target.value.split(":");
    sortState = { key: parts[0], dir: parts[1] };
    renderSuppliers();
  });
  window.addEventListener("hashchange", applyHash);
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest('a[href^="#stock?item="]');
    if (!a) return;
    e.preventDefault();
    history.replaceState(null, "", a.getAttribute("href"));
    loadStock(parseStockTarget(a.getAttribute("href")));
    $("stock").scrollIntoView({ block: "start" });
  });
  let timer = null;
  window.addEventListener("resize", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const w = $("humidity-body").clientWidth;
      if (state.humidity.status === "ok" && Math.abs(w - chartWidth) > 30) renderHumidity();
    }, 150);
  });

  ["actions", "suppliers", "expiry", "sales", "revenue", "humidity", "issues"].forEach((k) => render(k));
  panel("stock-body").loading("Getting the item list");
  renderFooter();

  if (CONFIG.USE_MOCK) {
    try {
      await loadScript(CONFIG.MOCK_SCRIPT);
      const raw = window.CRUNCHCO_MOCK;
      const delta = daysBetween(raw.generated_on, localToday());
      mockData = shiftDates(raw.endpoints, delta);
    } catch (e) {
      mockData = null; // every panel will say what failed
    }
  }
  applyHash();
  if (parseStockTarget(location.hash)) stockStarted = true;
  loadAll();
}
start();

})();
}
