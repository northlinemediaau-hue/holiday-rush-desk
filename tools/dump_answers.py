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
