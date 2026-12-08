"""Writes one plain-text file, kpi-debug.txt, that says why the product's KPI value fails (FIRST-RUN-UNKNOWNS.md U8).

usage: python3 scripts/ci/kpi_debug.py <folder>        (run on the CI runner after setup; the stack is up on port 52773)

It never stops on a failure and always exits 0: every step is wrapped, and what went wrong is written into the file.
Part 1: the full answers of the KPI API for our two real definitions.
Part 2: variants RushDbgA..D, registered and read back, to find which form of the definition the product accepts.
Part 3: the cube as the product sees it, through iris session (install/kpi-debug.script, install/KpiDump.cls).
The real two definitions are never changed or removed.
"""
import base64
import copy
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

APP = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
BASE = os.environ.get("RUSH_BASE", "http://localhost:52773")
AUTH = "Basic " + base64.b64encode(b"SuperUser:SYS").decode()
DEFS = "/api/SC/scbi/v1/kpi/definitions"
VALUES = "/api/SC/scbi/v1/kpi/values/"
REAL = ("RushSupplierOnTimeCommitted", "RushSupplierOnTimeRequested")


def call(method, path, body=None):
    """Returns (status, text). A network failure comes back as (0, message)."""
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", AUTH)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001 - this script must never stop
        return 0, "%s: %s" % (type(e).__name__, e)


def load_real(name):
    with open(os.path.join(APP, "product", "kpi", name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def variants():
    """Four variants of the committed-date KPI. Each changes one idea; the name says which (see the note in the file)."""
    real = load_real(REAL[0])
    out = []

    def make(suffix, note, edit):
        body = copy.deepcopy(real)
        body["name"] = "RushDbg" + suffix
        body["label"] = "Debug " + suffix
        spec = body["deepseeKpiSpec"]
        edit(spec)
        out.append((body["name"], note, body))

    # A: the measure written as a full MDX member name
    make("A", "kpiMeasure is [MEASURES].[%COUNT] (the real file uses %COUNT)",
         lambda s: s.update(kpiMeasure="[MEASURES].[%COUNT]"))
    # B: the simplest possible definition: one plain member, raw count, no base, no dimensions
    def b(s):
        s.update(valueType="raw", kpiConditions=["[delivery].[H1].[status].&[Delivered]"])
        s.pop("baseConditions", None)
        s.pop("kpiDimensions", None)
    make("B", "raw count of delivered shipments; no range level, no base condition, no dimensions", b)
    # C: the range level member (OnTime) with no base condition and no dimensions
    def c(s):
        s.update(valueType="raw")
        s.pop("baseConditions", None)
        s.pop("kpiDimensions", None)
    make("C", "raw count of the range-level member OnTime; no base condition, no dimensions", c)
    # D: the real percentage definition, but no dimensions
    make("D", "the real percentage definition without kpiDimensions", lambda s: s.pop("kpiDimensions", None))
    return out


def run_iris(out):
    """Part 3. The debug class is loaded and run through iris session in the SC namespace."""
    script = os.path.join(APP, "install", "kpi-debug.script")
    try:
        with open(script, "rb") as f:
            r = subprocess.run(["docker", "compose", "exec", "-T", "sco", "iris", "session", "IRIS", "-U", "SC"],
                               stdin=f, capture_output=True, timeout=600, cwd=APP)
        out.append(r.stdout.decode("utf-8", "replace"))
        if r.stderr:
            out.append("stderr: " + r.stderr.decode("utf-8", "replace"))
        out.append("exit code %s" % r.returncode)
    except Exception as e:  # noqa: BLE001
        out.append("iris session failed: %s: %s" % (type(e).__name__, e))


def section(out, title):
    out.append("")
    out.append("#" * 70)
    out.append("# " + title)
    out.append("#" * 70)


def get(out, path):
    st, text = call("GET", path)
    out.append("GET %s -> HTTP %s" % (path, st))
    out.append(text)
    out.append("")


def main(argv):
    folder = argv[1] if len(argv) > 1 else "logs"
    os.makedirs(folder, exist_ok=True)
    out = []

    section(out, "Part 1. The API answers for our two real definitions, in full")
    for step in (lambda: get(out, DEFS),
                 *[(lambda n=n: get(out, DEFS + "/" + n)) for n in REAL],
                 *[(lambda n=n: get(out, VALUES + n)) for n in REAL],
                 *[(lambda n=n: get(out, VALUES + n + "?expandDimension=supplier")) for n in REAL]):
        try:
            step()
        except Exception as e:  # noqa: BLE001
            out.append("step failed: %s: %s" % (type(e).__name__, e))

    section(out, "Part 2. Variants RushDbgA..D (the real two are not touched)")
    try:
        for name, note, body in variants():
            out.append("--- %s: %s" % (name, note))
            out.append("definition sent: " + json.dumps(body["deepseeKpiSpec"], sort_keys=True))
            st, text = call("POST", DEFS, body)
            if st in (400, 409) and "exist" in text.lower():
                st, text = call("PUT", DEFS + "/" + name, body)
            out.append("register -> HTTP %s %s" % (st, text))
            get(out, VALUES + name)
    except Exception as e:  # noqa: BLE001
        out.append("variants failed: %s: %s" % (type(e).__name__, e))

    section(out, "Part 3. The cube as the product sees it (iris session, namespace SC)")
    run_iris(out)

    with open(os.path.join(folder, "kpi-debug.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("wrote %s" % os.path.join(folder, "kpi-debug.txt"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as exc:  # noqa: BLE001
        print("kpi_debug failed: %s" % exc)
        sys.exit(0)
