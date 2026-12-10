#!/usr/bin/env python3
"""Self check: PASS or FAIL, with expected and actual, for each of the four contest tasks.

  python scripts/selfcheck.py                         against http://localhost:52773/rush (the running stack)
  python scripts/selfcheck.py --local <csv folder>    in process, no product needed (what the unit tests do)

Expected values come from tests/fixtures/expected.json, which an independent script made from the organiser's
files (as of 2026-12-11), and from tools/oracle.py. Every call passes asOf so the check does not depend on the
date it is run. Exit code 0 only when nothing FAILED. A check that needs the product and cannot run says SKIP.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)

with open(os.path.join(ROOT, "tests", "fixtures", "expected.json"), encoding="utf-8") as _f:
    EXPECTED = json.load(_f)
AS_OF = EXPECTED["as_of"]


class Http:
    def __init__(self, base, prefix, user="SuperUser", password="SYS"):
        import base64
        self.base, self.prefix = base.rstrip("/"), prefix
        self.auth = "Basic " + base64.b64encode(("%s:%s" % (user, password)).encode()).decode()

    def get(self, path, raw=False, **q):
        from urllib.parse import urlencode
        url = self.base + path + (("?" + urlencode(q)) if q else "")
        req = urllib.request.Request(url, headers={"Authorization": self.auth})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                text = r.read().decode("utf-8", "replace")
                return r.status, text if raw else json.loads(text)
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            try:
                return e.code, json.loads(text)
            except ValueError:
                return e.code, text
        except Exception as e:
            return 0, "%s: %s" % (type(e).__name__, e)

    def api(self, path, **q):
        return self.get(self.prefix + "/api" + path, asOf=AS_OF, **q)


class Local:
    def __init__(self, data):
        from datetime import date, datetime, timezone
        from bridge.backend import MemoryBackend
        from bridge.service import Service
        from core.settings import Settings
        be = MemoryBackend.from_csv_dir(data, os.path.join(ROOT, "data", "own"), os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json"))
        self.svc = Service(be, Settings(as_of=date.fromisoformat(AS_OF)).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))

    def api(self, path, **q):
        q.setdefault("asOf", AS_OF)
        return self.svc.dispatch("GET", "/api" + path, q)

    def get(self, path, raw=False, **q):
        return 0, "needs the product"


class Report:
    def __init__(self):
        self.lines, self.fail = [], 0

    def check(self, task, name, expected, actual, ok=None):
        ok = (expected == actual) if ok is None else ok
        self.fail += 0 if ok else 1
        self.lines.append("%s  %s | %s | expected %s | actual %s" % (
            "PASS" if ok else "FAIL", task, name, _s(expected), _s(actual, 160 if ok else 600)))   # a FAIL line shows up to 600 characters

    def skip(self, task, name, why):
        self.lines.append("SKIP  %s | %s | %s" % (task, name, why))


def _s(v, limit=160):
    t = json.dumps(v, default=str) if not isinstance(v, str) else v
    return t if len(t) <= limit else t[:limit - 3] + "..."


def run(api, http, rep: Report):
    # ---- Task 1: on-time delivery KPI by supplier
    st, ans = api.api("/suppliers/on-time", basis="committed", detail="1")
    t = "1 on-time KPI"
    rep.check(t, "endpoint answers", 200, st)
    if st == 200:
        rich = {r["id"]: r for r in ans["detail"]["suppliers"]}
        for sid, w in sorted(EXPECTED["supplier_on_time"].items()):
            r = rich.get(sid, {})
            rep.check(t, "%s delivered/on_time/late" % sid, [w["delivered"], w["on_time"], w["late"]],
                      [r.get("all_delivered"), r.get("all_on_time"), r.get("all_late")])
        tot = ans["detail"]["all_time"]
        want_total = round(100.0 * sum(w["on_time"] for w in EXPECTED["supplier_on_time"].values()) /
                           sum(w["delivered"] for w in EXPECTED["supplier_on_time"].values()), 1)
        rep.check(t, "all-time on-time % (all suppliers)", want_total, tot["on_time_pct"])
        for sid in ("SUP-0001",):
            rep.check(t, "contract fields on the plain answer", True, "deliveries" in ans["suppliers"][0] and "detail" in ans)
    for basis in ("committed", "requested"):
        bst, ba = api.api("/suppliers/on-time", basis=basis, detail="1")
        if bst == 200:
            rows = ba["detail"]["suppliers"]
            win, allt = sum(r["orders"] for r in rows), sum(r["all_delivered"] for r in rows)
            flag = ba.get("covers_all")
            rep.check(t, "%s: 'all of it' flag matches the counts (%d in the window, %d delivered)" % (basis, win, allt),
                      win == allt, flag, ok=(flag is (win == allt) and ba.get("window_deliveries") == win and ba.get("all_deliveries") == allt))
    if http is None:
        rep.skip(t, "KPI RushSupplierOnTimeCommitted in the product", "needs the running product")
    else:
        names = {r["id"]: r["name"] for r in ans["suppliers"]} if st == 200 else {}
        by_name = {names.get(sid, sid): w for sid, w in EXPECTED["supplier_on_time"].items()}
        kst, text = http.get("/api/SC/scbi/v1/kpi/values/RushSupplierOnTimeCommitted", raw=True)
        est, etext = http.get("/api/SC/scbi/v1/kpi/values/RushSupplierOnTimeCommitted?expandDimension=supplier", raw=True)
        check_product_kpi(rep, t, kst, text, est, etext, by_name)

    # ---- Task 2: the lot that expires next
    t = "2 next lot"
    bad = 0
    for item, e in sorted(EXPECTED["next_lot"].items()):
        st, a = api.api("/lots/next", item=item)
        want = e["next_lot"]
        got = None if (st != 200 or not a["found"]) else {"lot_id": a["lot"]["lot_id"], "days_to_expiry": a["lot"]["days_to_expiry"]}
        exp = None if want is None else {"lot_id": want["lot_id"], "days_to_expiry": want["days_to_expiry"]}
        if got != exp:
            bad += 1
            rep.check(t, item, exp, got)
    rep.check(t, "%d items match the independent answer" % len(EXPECTED["next_lot"]), 0, bad)
    st, a = api.api("/lots/next", item="DEMO-EDGE")
    rep.check(t, "demo item around the 21 day line", "demo-edge-06", a["lot"]["lot_id"] if st == 200 and a["lot"] else None)
    st, a = api.api("/lots/next", item="NOPE-1")
    rep.check(t, "unknown item gives 404", 404, st)

    # ---- Task 3: humidity and issues
    t = "3 humidity issues"
    st, h = api.api("/humidity", detail="1")
    rep.check(t, "humidity endpoint answers with readings", True, st == 200 and len(h["readings"]) > 24)
    if st == 200:
        wins = [w for w in h["detail"]["windows"]]
        st2, iss = api.api("/issues")
        mine = [i for i in iss["issues"] if i["kind"] == "humidity"] if st2 == 200 else []
        if http is None:
            rep.skip(t, "issues in the product match the windows", "needs the running product (issues are created by the ingest step)")
        else:
            rep.check(t, "one open issue per window", len(wins), len(mine))
            ist, text = http.get("/api/SC/scdata/v1/issues", raw=True, pageSize=1000)
            n = text.count('"rush-hum-') if ist == 200 else None
            rep.check(t, "issues visible in the product's own issue API", True, n is not None and n >= len(wins), ok=(n is not None and n >= len(wins)))

    # ---- Task 4: dashboard
    t = "4 dashboard"
    st, m = api.api("/meta")
    rep.check(t, "meta endpoint answers", 200, st)
    for path in ("/inventory/expiry-summary", "/sales/late", "/revenue/by-product", "/actions"):
        st, _ = api.api(path)
        rep.check(t, path + " answers", 200, st)
    if http is None:
        rep.skip(t, "the page itself", "needs the running product")
    else:
        pst, text = http.get(http.prefix + "/", raw=True)
        rep.check(t, "page is served at %s/" % http.prefix, True, pst == 200 and "<html" in str(text).lower())

    # ---- Bonus idea DPI-I-772: failures grouped by cause. Passes with or without failures.
    t = "5 data health"
    st, a = api.api("/health/errors")
    rep.check(t, "/health/errors answers, and its totals agree with its groups", [200, []], [st, health_problems(a) if st == 200 else ["no answer"]])
    if http is None:
        rep.skip(t, "the load and the humidity run were recorded", "needs the running product")
    else:
        # On the running product the load and the humidity job have run, so both must have left their record.
        a = a if st == 200 and isinstance(a, dict) else {}
        ll, lh = a.get("last_load") or {}, a.get("last_humidity_run") or {}
        seen = [bool(ll), ll.get("rows_read", 0) > 0, bool(lh)]
        rep.check(t, "the load and the humidity run were recorded (rows read %s, refused %s, failures shown %s)" % (
            ll.get("rows_read"), ll.get("rows_refused"), a.get("total_errors")), [True, True, True], seen)


HEALTH_FIELDS = {"as_of", "source", "total_errors", "cause_count", "top3_share_pct", "capped", "summary", "tell_admin",
                 "last_load", "last_humidity_run", "groups"}
GROUP_FIELDS = {"cause", "count", "share_pct", "sources", "tables", "example", "first_at", "last_at"}


def health_problems(a):
    """What is wrong with an /api/health/errors answer: the shape, and the totals agreeing with the groups.
    An empty list is a pass. It does not need any failure to exist."""
    if not isinstance(a, dict):
        return ["answer is not an object"]
    bad = ["fields: " + ",".join(sorted(HEALTH_FIELDS ^ set(a)))] if set(a) != HEALTH_FIELDS else []
    groups = a.get("groups")
    if bad or not isinstance(groups, list):
        return bad or ["groups is not a list"]
    for g in groups:
        if not isinstance(g, dict) or set(g) != GROUP_FIELDS:
            return ["group fields"]
    counts = [g["count"] for g in groups]
    if a["total_errors"] != sum(counts):
        bad.append("total_errors %s is not the sum of the groups %s" % (a["total_errors"], sum(counts)))
    if a["cause_count"] != len(groups):
        bad.append("cause_count %s is not the number of groups %s" % (a["cause_count"], len(groups)))
    if counts != sorted(counts, reverse=True):
        bad.append("groups are not biggest first")
    if any(sum(x["count"] for x in g["sources"]) != g["count"] or sum(x["count"] for x in g["tables"]) != g["count"] for g in groups):
        bad.append("sources or tables do not add up to the group count")
    if groups and abs(sum(g["share_pct"] for g in groups) - 100.0) > 0.5 + 0.05 * len(groups):
        bad.append("shares do not add up to 100")
    if groups and a["top3_share_pct"] is None or (not groups and a["top3_share_pct"] is not None):
        bad.append("top3_share_pct does not match the groups")
    if not isinstance(a["summary"], str) or not a["summary"]:
        bad.append("summary is empty")
    return bad


def _json(text):
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


def _value_ok(value, raw, base):
    """The product answers a whole number and rounds up (67.03 gives 68). Accept the ceiling or the usual rounding of our percentage."""
    import math
    if not isinstance(value, (int, float)) or not base:
        return False
    p = raw * 100.0 / base
    return value in (math.ceil(p), math.floor(p + 0.5)) and abs(value - p) <= 1.0


def _entry(e):
    d = (e or {}).get("details") or {}
    return (e or {}).get("value"), d.get("rawValue"), d.get("baseValue")


def check_product_kpi(rep, t, kst, text, est, etext, by_name):
    """Compares the product's KPI answer with our own counts. by_name: {supplier name: {delivered, on_time, ...}}.
    Counts must match exactly. The value must be our percentage rounded up or normally rounded (one point at most)."""
    want_raw = sum(w["on_time"] for w in by_name.values())
    want_base = sum(w["delivered"] for w in by_name.values())
    body = _json(text) if kst == 200 else None
    vals = (body or {}).get("values") or []
    if not vals:
        rep.check(t, "product KPI answers", "a value", "no value; HTTP %s %s" % (kst, " ".join(str(text).split())[:560]))
    else:
        value, raw, base = _entry(vals[0])
        rep.check(t, "product KPI counts (on time, delivered)", [want_raw, want_base], [raw, base])
        rep.check(t, "product KPI value (whole number, rounded up or normally)", "%s or %s" % (-(-want_raw * 100 // want_base), int(want_raw * 100.0 / want_base + 0.5)),
                  value, ok=_value_ok(value, want_raw, want_base))
    ebody = _json(etext) if est == 200 else None
    got = {e.get("label"): _entry(e) for e in (ebody or {}).get("values") or []}
    if not got:
        rep.check(t, "product KPI by supplier", "six suppliers", "no values; HTTP %s %s" % (est, " ".join(str(etext).split())[:560]))
    for name, w in sorted(by_name.items()):
        if got:
            value, raw, base = got.get(name, (None, None, None))
            rep.check(t, "product KPI %s (on time, delivered)" % name, [w["on_time"], w["delivered"]], [raw, base],
                      ok=([raw, base] == [w["on_time"], w["delivered"]] and _value_ok(value, w["on_time"], w["delivered"])))


def _first_number(obj):
    """The KPI answer's shape is not known yet (FIRST-RUN-UNKNOWNS.md U8): take the first number named value, else the first number."""
    stack = [obj]
    first = None
    while stack:
        x = stack.pop(0)
        if isinstance(x, dict):
            for k, v in x.items():
                if k.lower() in ("value", "kpivalue") and isinstance(v, (int, float)):
                    return float(v)
                stack.append(v)
        elif isinstance(x, list):
            stack.extend(x)
        elif isinstance(x, (int, float)) and not isinstance(x, bool) and first is None:
            first = float(x)
    return first


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:52773")
    ap.add_argument("--prefix", default="/rush")
    ap.add_argument("--local", metavar="CSV_FOLDER", help="run in process on the CSV files, no product")
    ap.add_argument("--data", help="(setup uses this) folder with the CSV files; only needed with --local")
    a = ap.parse_args(argv)
    rep = Report()
    if a.local:
        run(Local(a.local), None, rep)
    else:
        http = Http(a.base, a.prefix)
        run(http, http, rep)
    print("\n".join(rep.lines))
    print("RESULT: %s (%d failed)" % ("FAIL" if rep.fail else "PASS", rep.fail))
    return 1 if rep.fail else 0


if __name__ == "__main__":
    sys.exit(main())
