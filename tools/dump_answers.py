#!/usr/bin/env python3
"""Writes every endpoint's answer (all items, both bases, error cases) as JSON files, so the UI's contract check
(tests/contract_runner.js with ui/tests/contract-spec.js) can validate them.

usage: python tools/dump_answers.py <data folder with the organiser's CSV files> <output folder> [as_of]
"""
import json
import os
import sys
from datetime import date, datetime, timezone

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)

from bridge.backend import MemoryBackend          # noqa: E402
from bridge.service import Service                # noqa: E402
from core.settings import Settings                # noqa: E402


def main(data, out, as_of="2026-12-11"):
    os.makedirs(out, exist_ok=True)
    be = MemoryBackend.from_csv_dir(data, os.path.join(ROOT, "data", "own"),
                                    os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json"))
    svc = Service(be, Settings(as_of=date.fromisoformat(as_of)).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
    n = 0

    def put(name, path, **q):
        nonlocal n
        status, body = svc.dispatch("GET", path, q)
        n += 1
        with open(os.path.join(out, "%03d__%s.json" % (n, name)), "w", encoding="utf-8") as f:
            json.dump(body, f, indent=1)
        return status, body

    put("meta", "/api/meta")
    put("actions", "/api/actions")
    put("suppliers_on_time__committed", "/api/suppliers/on-time", basis="committed")
    put("suppliers_on_time__requested", "/api/suppliers/on-time", basis="requested")
    put("expiry_summary", "/api/inventory/expiry-summary")
    put("sales_late", "/api/sales/late")
    put("revenue_by_product", "/api/revenue/by-product")
    put("humidity", "/api/humidity")
    put("issues", "/api/issues")
    put("health_errors", "/api/health/errors")
    # The same answer with failures in it (made here for the check only; nothing is written to a real backend).
    from bridge import errorlog
    sample = MemoryBackend()
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    errorlog.record(sample, "load", "SalesShipment", [{"source": "load", "step": "SalesShipment", "ref": "line %d" % i,
                    "message": "Unexpected error occurred:  <ILLEGAL VALUE>ValidateField3^SC.Data.SalesShipment.1"} for i in range(40)],
                    {"rows_in_file": 100, "inserted": 60, "skipped_existing": 0, "refused": 40}, now)
    errorlog.record(sample, "humidity", "job", [{"source": "humidity", "step": "create issue", "ref": "hum-2026120%dT230000Z" % i, "at": now,
                    "message": "HTTP 400: description too long"} for i in range(1, 4)],
                    {"readings_added": 1, "readings_unusable": 0, "issues_created": 0, "issues_failed": 3}, now)
    sample_svc = Service(sample, svc.settings, clock=svc.clock)
    st, body = sample_svc.dispatch("GET", "/api/health/errors", {})
    n += 1
    with open(os.path.join(out, "%03d__health_errors__with_causes.json" % n), "w", encoding="utf-8") as f:
        json.dump(body, f, indent=1)
    for it in svc.meta({})["items"]:
        put("lots__" + it["id"], "/api/lots", item=it["id"])
        put("lots_next__" + it["id"], "/api/lots/next", item=it["id"])
    # errors
    for name, path, q in (("missing_item", "/api/lots/next", {}), ("unknown_item", "/api/lots/next", {"item": "PART999"}),
                          ("bad_basis", "/api/suppliers/on-time", {"basis": "x"})):
        st, body = put("error__" + name, path, **q)
        assert st in (400, 404), (name, st)
    print("wrote %d answers to %s" % (n, out))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:4])
