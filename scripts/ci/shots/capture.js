// Takes real screenshots of the running dashboard. Run on the CI runner after the stack is up and set up.
//   usage: node capture.js <output folder>
// Needs: playwright-core (installed by the workflow, pinned), the Chrome that ubuntu-latest already has.
// env: SHOTS_BASE (default http://localhost:52773), SCO_USER and SCO_PASSWORD (default SuperUser / SYS, the same as scripts/selfcheck.py)
"use strict";
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright-core");

const BASE = (process.env.SHOTS_BASE || "http://localhost:52773").replace(/\/+$/, "");
const PAGE_URL = BASE + "/rush/";
const USER = process.env.SCO_USER || "SuperUser";
const PASS = process.env.SCO_PASSWORD || "SYS";
const OUT = path.resolve(process.argv[2] || "shots-out");
const SEQ = path.join(OUT, "seq");
fs.mkdirSync(SEQ, { recursive: true });

const notes = [];       // results, one line per shot
const logLines = [];    // console errors and failed requests, per shot
let buffer = [];        // events since the last flush
let failures = 0;

function note(line) { notes.push(line); console.log(line); }
function flush(label) {
  logLines.push("== " + label);
  if (!buffer.length) logLines.push("   (no console errors, no failed requests)");
  buffer.forEach((l) => logLines.push("   " + l));
  buffer = [];
}
function watch(page) {
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") buffer.push("console." + m.type() + ": " + m.text()); });
  page.on("pageerror", (e) => buffer.push("pageerror: " + e.message));
  page.on("requestfailed", (r) => buffer.push("request failed: " + r.method() + " " + r.url() + " " + (r.failure() ? r.failure().errorText : "")));
  page.on("response", (r) => { if (r.status() >= 400) buffer.push("HTTP " + r.status() + ": " + r.url()); });
}

// Run one shot. A failure prints one clear line and the run goes on with the next shot.
async function shot(name, fn) {
  try {
    await fn();
    note("OK      " + name);
  } catch (e) {
    failures++;
    note("FAILED  " + name + " :: " + String(e && e.message || e).split("\n")[0]);
  }
  flush(name);
}
function skip(name, why) { note("SKIPPED " + name + " :: " + why); }

// The page has finished its first round of API calls: every panel left "loading".
async function waitReady(page) {
  await page.waitForSelector("#actions-body .action, #actions-body .state-empty, #actions-body .state-error", { timeout: 120000 });
  await page.waitForSelector("#suppliers-body table tbody tr, #suppliers-body .state-empty, #suppliers-body .state-error", { timeout: 60000 });
  await page.waitForSelector("#humidity-body .hum-now, #humidity-body .state-error", { timeout: 60000 });
  await page.waitForSelector("#issues-body .issue-list, #issues-body .state", { timeout: 60000 });
  await page.waitForSelector("#sales-body .sales-head, #sales-body .state-error", { timeout: 60000 });
  await page.waitForSelector("#revenue-body .revlist, #revenue-body .state-error", { timeout: 60000 });
  await page.waitForSelector("#stock-body .answer, #stock-body .state-error, #stock-body .state-empty", { timeout: 60000 });
  await page.waitForFunction(() => {
    const t = Array.from(document.querySelectorAll(".tile-v")).map((e) => e.textContent.trim());
    return t.length === 4 && t.every((x) => x && x !== "Loading") && !document.querySelector("[aria-busy='true']");
  }, null, { timeout: 60000 });
}

// Wait until the stack answers at all (the compose "setup" container has already exited when we get here).
async function waitForStack() {
  const deadline = Date.now() + 180000;
  let last = "";
  while (Date.now() < deadline) {
    try {
      const r = await fetch(PAGE_URL);
      if (r.ok) return;
      last = "HTTP " + r.status;
    } catch (e) { last = String(e.message || e); }
    await new Promise((res) => setTimeout(res, 5000));
  }
  throw new Error("the page " + PAGE_URL + " did not answer: " + last);
}

async function lookup(page, item) {
  const done = page.waitForResponse((r) => r.url().includes("/lots/next") && r.url().toUpperCase().includes(item.toUpperCase()), { timeout: 60000 });
  await page.fill("#item-input", item);
  await page.click("#item-form button[type=submit]");
  await done;
  await page.waitForFunction((it) => {
    const b = document.getElementById("stock-body");
    return b && !b.hasAttribute("aria-busy") && b.textContent.indexOf(it) >= 0 && (b.querySelector(".answer") || b.querySelector(".state-error"));
  }, item, { timeout: 60000 });
}

async function el(page, sel, file) {
  const loc = page.locator(sel).first();
  await loc.scrollIntoViewIfNeeded();
  await loc.screenshot({ path: path.join(OUT, file) });
}

function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }

function issuesHtml(status, url, text) {
  let body = "";
  let data = null;
  try { data = JSON.parse(text); } catch (e) { data = null; }
  let rows = null;
  if (Array.isArray(data)) rows = data;
  else if (data && typeof data === "object") {
    const k = Object.keys(data).find((x) => Array.isArray(data[x]));
    if (k) rows = data[k];
  }
  if (rows && rows.length && typeof rows[0] === "object") {
    const cols = Object.keys(rows[0]).filter((c) => rows.some((r) => r[c] !== null && typeof r[c] !== "object")).slice(0, 8);
    body = "<table><thead><tr>" + cols.map((c) => "<th>" + esc(c) + "</th>").join("") + "</tr></thead><tbody>" +
      rows.map((r) => "<tr>" + cols.map((c) => "<td>" + esc(r[c] === undefined ? "" : r[c]) + "</td>").join("") + "</tr>").join("") +
      "</tbody></table><p>" + rows.length + " rows in this answer.</p>";
  } else {
    body = "<pre>" + esc(text.slice(0, 3000)) + "</pre>";
  }
  return "<!doctype html><meta charset=utf-8><title>Issues in the product</title><style>" +
    "body{font:16px/1.4 system-ui,sans-serif;margin:32px;color:black}h1{font-size:22px;margin:0 0 4px}p.u{color:dimgray;margin:0 0 16px;font-family:monospace}" +
    "table{border-collapse:collapse;width:100%}th,td{border:1px solid silver;padding:6px 10px;text-align:left;font-size:14px;vertical-align:top}th{background:gainsboro}pre{font-size:13px;white-space:pre-wrap}" +
    "</style><h1>The product's own issue list (InterSystems Supply Chain Orchestrator)</h1><p class=u>GET " + esc(url) + " &rarr; HTTP " + status + "</p>" + body;
}

async function main() {
  await waitForStack();
  const launchOpts = { args: ["--no-sandbox", "--disable-dev-shm-usage"], headless: true };
  let browser;
  try { browser = await chromium.launch(Object.assign({ channel: "chrome" }, launchOpts)); }
  catch (e) {
    note("note: channel chrome failed (" + String(e.message).split("\n")[0] + "), trying /usr/bin/google-chrome");
    browser = await chromium.launch(Object.assign({ executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome" }, launchOpts));
  }

  // ---------- numbered shots, desktop 1440 wide ----------
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  watch(page);
  let loaded = false;
  await shot("00 page loads and every panel answers", async () => {
    await page.goto(PAGE_URL, { waitUntil: "domcontentloaded" });
    await waitReady(page);
    loaded = true;
  });
  if (!loaded) { note("The page never became ready. Trying the shots anyway; most will fail."); }

  await shot("01 whole dashboard, full page", async () => {
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: path.join(OUT, "01-dashboard-full.png"), fullPage: true });
  });
  await shot("02 top action list", async () => { await el(page, "#actions-body", "02-action-list.png"); });
  if (await page.locator("#why summary").count()) {
    await shot("03 Why this order? open", async () => {
      await page.click("#why summary");
      await page.waitForSelector("#why[open] .why-body li, #why[open] .why-body .table-wrap", { timeout: 15000 });
      await el(page, "#actions", "03-why-this-order.png");
      await page.click("#why summary");
    });
  } else skip("03 Why this order?", "no #why element on the page");
  await shot("04 supplier on-time table", async () => { await el(page, "#suppliers", "04-supplier-on-time.png"); });
  await shot("05 next lot for PART004", async () => { await lookup(page, "PART004"); await el(page, "#stock", "05-next-lot-PART004.png"); });
  await shot("06 next lot for DEMO-EDGE", async () => { await lookup(page, "DEMO-EDGE"); await el(page, "#stock", "06-next-lot-DEMO-EDGE.png"); });
  await shot("07 humidity section with the open spell", async () => { await el(page, "#humidity", "07-humidity.png"); });
  await shot("08a expiry summary (the four tiles)", async () => { await el(page, ".strip", "08a-expiry-and-tiles.png"); });
  await shot("08b late sales and revenue", async () => { await el(page, ".pair", "08b-late-sales-and-revenue.png"); });
  await shot("08c open issues panel of the page", async () => { await el(page, "#issues", "08c-open-issues-panel.png"); });
  await shot("08d data health (failures grouped by cause)", async () => {
    await page.waitForSelector("#health-body .health-line, #health-body .state-error", { timeout: 30000 });
    await el(page, "#health", "08d-data-health.png");
  });
  await ctx.close();

  // ---------- 09 phone width ----------
  const mctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true });
  const mpage = await mctx.newPage();
  watch(mpage);
  await shot("09 phone width 390, full page", async () => {
    await mpage.goto(PAGE_URL, { waitUntil: "domcontentloaded" });
    await waitReady(mpage);
    await mpage.screenshot({ path: path.join(OUT, "09-phone-390.png"), fullPage: true });
  });
  await mctx.close();

  // ---------- 10 the product's own issue list ----------
  await shot("10 the product's own issues as JSON and as a table", async () => {
    const url = BASE + "/api/SC/scdata/v1/issues?pageSize=1000";
    const res = await fetch(url, { headers: { Authorization: "Basic " + Buffer.from(USER + ":" + PASS).toString("base64") } });   // no Accept header: the product answers 406 to it on some paths
    const text = await res.text();
    fs.writeFileSync(path.join(OUT, "10-product-issues.json"), text);
    if (!res.ok) throw new Error("GET " + url + " answered HTTP " + res.status);
    const n = (text.match(/"rush-hum-/g) || []).length;
    note("        the issues answer holds " + n + " entries with an id starting rush-hum-");
    const p = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const tp = await p.newPage();
    await tp.setContent(issuesHtml(res.status, "/api/SC/scdata/v1/issues", text));
    await tp.screenshot({ path: path.join(OUT, "10-product-issues-table.png"), fullPage: true });
    await p.close();
  });

  // ---------- the sequence for the video, 1920 by 1080, in the order of VIDEO-SCRIPT.md ----------
  const sctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  const sp = await sctx.newPage();
  watch(sp);
  let n = 0;
  const frame = async (label, sel, action) => {
    n++;
    const file = "s" + String(n).padStart(2, "0") + "-" + label + ".png";
    await shot("seq " + file, async () => {
      if (action) await action();
      if (sel) await sp.locator(sel).first().evaluate((e) => e.scrollIntoView({ block: "start", behavior: "instant" }));
      else await sp.evaluate(() => window.scrollTo(0, 0));
      await sp.screenshot({ path: path.join(SEQ, file) });
    });
  };
  let ready = false;
  await shot("seq page load", async () => { await sp.goto(PAGE_URL, { waitUntil: "domcontentloaded" }); await waitReady(sp); ready = true; });
  if (ready) {
    await frame("top-of-dashboard", null);
    await frame("do-first-today", "#actions");
    await frame("why-this-order-open", "#actions", async () => { await sp.click("#why summary"); await sp.waitForSelector("#why[open] .why-body li", { timeout: 15000 }); });
    await frame("why-this-order-closed", "#actions", async () => { await sp.click("#why summary"); await sp.waitForSelector("#why:not([open])", { timeout: 15000 }); });
    await frame("suppliers-committed", "#suppliers");
    await frame("suppliers-requested", "#suppliers", async () => {
      const r = sp.waitForResponse((x) => x.url().includes("suppliers/on-time") && x.url().includes("requested"), { timeout: 60000 });
      await sp.check('input[name="basis"][value="requested"]');
      await r;
      await sp.waitForFunction(() => !document.getElementById("suppliers-body").hasAttribute("aria-busy"), null, { timeout: 30000 });
    });
    await frame("suppliers-most-late-days", "#suppliers", async () => { await sp.selectOption("#sup-sort", "late_days:desc"); });
    await frame("suppliers-back-to-committed", "#suppliers", async () => {
      const r = sp.waitForResponse((x) => x.url().includes("suppliers/on-time") && x.url().includes("committed"), { timeout: 60000 });
      await sp.check('input[name="basis"][value="committed"]');
      await r;
      await sp.waitForFunction(() => !document.getElementById("suppliers-body").hasAttribute("aria-busy"), null, { timeout: 30000 });
    });
    await frame("stock-PART004", "#stock", async () => { await lookup(sp, "PART004"); });
    await frame("stock-PART004-json", "#stock", async () => { await sp.click("#stock-body details.raw summary"); await sp.waitForSelector("#stock-body details.raw[open] pre", { timeout: 15000 }); });
    await frame("stock-PART001", "#stock", async () => { await lookup(sp, "PART001"); });
    await frame("stock-PROD001", "#stock", async () => { await lookup(sp, "PROD001"); });
    await frame("stock-DEMO-EDGE", "#stock", async () => { await lookup(sp, "DEMO-EDGE"); });
    await frame("expiry-tiles", null);
    await frame("humidity", "#humidity");
    await frame("humidity-readings-table", "#humidity", async () => { await sp.click("#humidity-body details.raw summary"); await sp.waitForSelector("#humidity-body details.raw[open] table", { timeout: 15000 }); });
    await frame("open-issues", "#issues");
    await frame("late-sales-and-revenue", "#sales");
    await frame("back-to-actions", "#actions", async () => { await sp.click("#why summary"); await sp.waitForSelector("#why[open] .why-body li", { timeout: 15000 }); });
  }
  await sctx.close();
  await browser.close();

  note("");
  note(failures ? ("DONE with " + failures + " failed shot(s). See the FAILED lines above.") : "DONE, every shot worked.");
  note("Not on the page, so not shot: the page has no date picker (the date comes from the server, RUSH_AS_OF).");
  fs.writeFileSync(path.join(OUT, "notes.txt"), notes.join("\n") + "\n");
  fs.writeFileSync(path.join(OUT, "console-and-network.txt"), logLines.join("\n") + "\n");
}

main().catch((e) => {
  note("FAILED  whole run :: " + String(e && e.stack || e).split("\n").slice(0, 4).join(" | "));
  try { fs.writeFileSync(path.join(OUT, "notes.txt"), notes.join("\n") + "\n"); fs.writeFileSync(path.join(OUT, "console-and-network.txt"), logLines.join("\n") + "\n"); } catch (x) { /* nothing more to do */ }
  process.exit(0); // the push step must still run; the notes file tells what failed
});
