#!/usr/bin/env python3
"""The setup sidecar: runs once after `docker compose up -d`, then exits. Standard library only.
LAYER 2, compiled and run on a GitHub runner (FIRST-RUN-UNKNOWNS.md U5 to U10).

Steps, each printed with its result; a failed step is printed and the rest still run where they can:
  1. wait until the product answers on its web address AND our web application /rush answers
  2. put the organiser's CSV files in /data/raw: copied from the bundled data/organiser files, each checked against
     its size and SHA-256 (only a missing or damaged file is fetched from the pinned commit)
  3. ask the service to load them (and our own dataset) into the product, one request per table, so no single
     request runs long
  4. build the BI cube
  5. register the two KPIs through the product's KPI API
  6. run the humidity ingest once (this also raises the first issues)
  7. run the self check
It ends with one of three lines and an exit code:
  SETUP COMPLETE                      every step passed, exit 0
  SETUP COMPLETE WITH FAILURES: ...   steps 1 to 3 passed but a later step failed, exit 1
  SETUP INCOMPLETE ...                the product did not answer, or the data did not load, exit 1
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

APP = os.environ.get("RUSH_APP_DIR", "/app")
sys.path.insert(0, APP)
from bridge import assumptions      # noqa: E402
from core import mapping           # noqa: E402
from scripts import fetch_dataset   # noqa: E402

CFG = assumptions.load()
BASE = os.environ.get("RUSH_BASE_URL", CFG["web_base_url"]).rstrip("/")
AUTH = "Basic " + base64.b64encode(("%s:%s" % (CFG["credentials"]["user"], CFG["credentials"]["password"])).encode()).decode()
DATA = CFG["paths"]["data_dir"]
steps = []


def call(method, path, body=None, timeout=600):
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Authorization": AUTH}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, "%s: %s" % (type(e).__name__, e)


def step(name, ok, detail=""):
    steps.append((name, ok))
    print("%s  %s%s" % ("OK  " if ok else "FAIL", name, ("  " + detail) if detail else ""), flush=True)
    return ok


def wait_ready():
    """Two stages, one timeout. First the product's own API answers (200). Then our web application answers
    (/rush/api/meta, 200): the product is up a little before our classes are compiled and /rush exists."""
    r = CFG["readiness"]
    end = time.time() + r["timeout_seconds"]
    last = ""
    product = False
    while time.time() < end:
        if not product:
            for p in r["paths"]:
                st, text = call("GET", p, timeout=20)
                last = "%s -> %s" % (p, st)
                if st == 200:
                    product = True
                    print("product is answering (%s), waiting for the web application" % last, flush=True)
                    break
        if product:
            codes = []
            for p in r.get("app_paths", []):
                st, text = call("GET", p, timeout=60)
                codes.append(st)
                last = "%s -> %s" % (p, st)
            if all(c == 200 for c in codes):
                return step("product and web application are answering", True, last)
        time.sleep(r["poll_seconds"])
    return step("product and web application are answering", False,
                "gave up after %ds, product %s, last: %s" % (r["timeout_seconds"], "answered" if product else "silent", last))


def get_data():
    local = os.environ.get("RUSH_DATA_DIR")
    target = local or os.path.join(DATA, "raw")
    probs = fetch_dataset.fetch_all(target, log=lambda m: None)
    return step("organiser dataset present and verified (pinned commit)", not probs, "; ".join(probs[:3]) or target)


def load():
    """One request per part (every table in foreign-key order, then our own tables, then the history). A table the
    product cannot do without stops the load; any other part that fails is reported and the load goes on."""
    total = {"tables": [], "own": [], "failed": [], "history": None}
    problems = []
    for t in mapping.TABLES:
        if not run_part(t.sco_table, total, problems) and t.required:
            break
    else:
        run_part("own", total, problems)
        run_part("history", total, problems)
    rows = total["tables"] + total["own"]
    ins = sum(x["inserted"] for x in rows)
    skip = sum(x["skipped_existing"] for x in rows)
    bad = sum(x["rejected_count"] for x in rows)
    total["ok"] = not problems
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, "load-report.json"), "w", encoding="utf-8") as f:
            json.dump(total, f, indent=1)
    except OSError:
        pass
    detail = "inserted %d rows, skipped %d already there, rejected %d, failures %d (report: %s/load-report.json)" % (
        ins, skip, bad, len(total["failed"]) + len(problems), DATA)
    if problems:
        detail += "; " + "; ".join(problems[:3])
    optional = [f for f in total["failed"] if not f.get("required", True)]
    ok = step("load dataset into the product", total["ok"], detail)
    if optional:                       # a table that is not required failed: setup goes on, but the end line says so
        step("load the optional tables", False, "; ".join("%s: %s" % (f["table"], f["error"][:80]) for f in optional[:3]))
    return ok


def run_part(part, total, problems) -> bool:
    st, text = call("POST", "/rush/api/admin/load?table=" + part, timeout=900)
    try:
        rep = json.loads(text) if st == 200 else None
    except ValueError:
        rep = None
    if rep is None:
        problems.append("%s: HTTP %s %s" % (part, st, text[:160].replace("\n", " ")))
        print("  load %s: FAILED (HTTP %s)" % (part, st), flush=True)
        return False
    for k in ("tables", "own", "failed"):
        total[k].extend(rep.get(k, []))
    if rep.get("history") is not None:
        total["history"] = rep["history"]
    n = sum(x["inserted"] for x in rep.get("tables", []) + rep.get("own", []))
    print("  load %s: %s, inserted %d%s" % (part, "ok" if rep.get("ok") else "FAILED", n, "" if not rep.get("failed") else ", " + rep["failed"][0]["error"][:120]), flush=True)
    if rep.get("error_log"):                # the load itself went on; the Data health record was not kept
        print("  load %s: error log %s" % (part, str(rep["error_log"])[:300]), flush=True)
    if not rep.get("ok"):
        problems.append("%s: %s" % (part, (rep.get("failed") or [{"error": "not ok"}])[0].get("error", "not ok")[:160]))
    return bool(rep.get("ok"))


def cube():
    st, text = call("POST", "/rush/api/admin/cube")
    ok = False
    try:
        ok = st == 200 and bool(json.loads(text).get("ok"))
    except ValueError:
        pass
    return step("build BI cube", ok, "HTTP %s %s" % (st, text[:200]))


def kpis():
    ok_all = True
    for rel in CFG["kpi"]["files"]:
        with open(os.path.join(APP, rel), encoding="utf-8") as f:
            body = json.load(f)
        st, text = call("POST", CFG["kpi"]["definitions_path"], body)
        if st in (409, 400) and "exist" in text.lower():
            st, text = call("PUT", CFG["kpi"]["definitions_path"] + "/" + body["name"], body)
        ok = st in (200, 201)
        ok_all = ok_all and ok
        step("register KPI " + body["name"], ok, "HTTP %s %s" % (st, "" if ok else text[:250]))
    return ok_all


def ingest():
    st, text = call("POST", "/rush/api/admin/ingest")
    detail = "HTTP %s" % st
    ok = st == 200
    if ok:
        rep = json.loads(text)
        detail = "source %s, %d readings added, %d windows, %d issues created, %d errors" % (
            rep["source"], rep["readings_added"], rep["windows_found"], len(rep["issues_created"]), len(rep["errors"]))
        ok = not rep["errors"]
        if rep.get("error_log"):
            detail += "; error log " + str(rep["error_log"])[:300]
    return step("humidity ingest", ok, detail)


def selfcheck():
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(APP, "scripts", "selfcheck.py"), "--base", BASE, "--prefix", "/rush"], capture_output=True, text=True)
    print(r.stdout, end="")
    return step("self check", r.returncode == 0, "see lines above" if r.returncode else "")


def main():
    if not wait_ready():
        print("SETUP INCOMPLETE. The product or the web application did not answer. Run: docker compose logs sco webgateway")
        return 1
    must = get_data() and load()
    if must:
        cube()
        kpis()
        ingest()
        selfcheck()
    failed = [name for name, ok in steps if not ok]
    if not must:
        print("SETUP INCOMPLETE. The data did not load. Read the FAIL lines above and FIRST-RUN-UNKNOWNS.md.")
        return 1
    if failed:
        print("SETUP COMPLETE WITH FAILURES: " + "; ".join(failed) + ". Read the FAIL lines above and FIRST-RUN-UNKNOWNS.md.")
        print("Open http://localhost:52773/rush/")
        return 1
    print("SETUP COMPLETE")
    print("Open http://localhost:52773/rush/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
