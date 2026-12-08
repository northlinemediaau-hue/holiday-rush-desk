"""Writes kpi-debug.txt: the product's KPI API answers for our two definitions, in full (FIRST-RUN-UNKNOWNS.md U8).

usage: python3 scripts/ci/kpi_debug.py <folder>      (used by the discover workflow after setup; never fails)
"""
import base64
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("RUSH_BASE", "http://localhost:52773")
AUTH = "Basic " + base64.b64encode(b"SuperUser:SYS").decode()
DEFS = "/api/SC/scbi/v1/kpi/definitions"
VALUES = "/api/SC/scbi/v1/kpi/values/"
REAL = ("RushSupplierOnTimeCommitted", "RushSupplierOnTimeRequested")


def get(path):
    req = urllib.request.Request(BASE + path)
    req.add_header("Authorization", AUTH)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001 - this script must never stop
        return 0, "%s: %s" % (type(e).__name__, e)


def main(argv):
    folder = argv[1] if len(argv) > 1 else "discovery"
    os.makedirs(folder, exist_ok=True)
    paths = [DEFS] + [DEFS + "/" + n for n in REAL] + [VALUES + n for n in REAL] + [VALUES + n + "?expandDimension=supplier" for n in REAL]
    out = []
    for p in paths:
        st, text = get(p)
        out.append("GET %s -> HTTP %s" % (p, st))
        out.append(text)
        out.append("")
    with open(os.path.join(folder, "kpi-debug.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    print("wrote kpi-debug.txt")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as exc:  # noqa: BLE001
        print("kpi_debug failed: %s" % exc)
        sys.exit(0)
