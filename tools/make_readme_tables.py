#!/usr/bin/env python3
"""Generates the tables in README.md from the code and the real data, so the README cannot drift from the tests.

  python tools/make_readme_tables.py <data folder>            print all blocks
  python tools/make_readme_tables.py <data folder> --write    rewrite the blocks between the markers in README.md
  python tools/make_readme_tables.py <data folder> --check    exit 1 if README.md is out of date

Markers in README.md:  <!-- BEGIN GENERATED:name -->  ...  <!-- END GENERATED:name -->
"""
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)

from bridge.backend import MemoryBackend          # noqa: E402
from bridge.service import Service                # noqa: E402
from core import lots as L                        # noqa: E402
from core.settings import Settings                # noqa: E402

AS_OF = date(2026, 12, 11)


def md_table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def generic_boundary():
    cases = [("expired yesterday", -1, 50), ("expires today", 0, 50), ("20 days out", 20, 50), ("exactly 21 days out", 21, 50),
             ("22 days out", 22, 50), ("22 days out, quantity 0", 22, 0), ("far out", 90, 50)]
    rows = []
    for name, d, q in cases:
        exp = datetime.combine(AS_OF + timedelta(days=d), datetime.min.time()).replace(hour=12)
        lot = L.Lot("x", "I", "W", q, exp)
        status, days, edge = L.classify(lot, AS_OF, 21)
        shown = {"eligible": "ships", "expired": "skipped, expired", "too_soon": "skipped, too soon", "no_stock": "skipped, no stock"}[status]
        if edge:
            shown += " (the day-21 edge)"
        rows.append((name, exp.date().isoformat(), d, q, shown))
    return md_table(["Case", "Expiry date", "Days from 11 Dec", "Qty", "Result"], rows)


def real_boundary(svc):
    rows = []
    for item in ("PART004", "PART007", "PART011"):
        st, a = svc.dispatch("GET", "/api/lots/next", {"item": item, "detail": "1"})
        d = a["detail"]
        skipped = "; ".join("%s days %s (%s)" % (s["lot_id"][:8], s["days_to_expiry"], s["reason"] + (", day-21 edge" if s.get("note") else ""))
                            for s in d["skipped"])
        other = a["other_reading_lot"]
        rows.append((item, skipped, "%s, %s days, qty %s" % (a["lot"]["lot_id"][:8], a["lot"]["days_to_expiry"], a["lot"]["qty"]),
                     "none" if not other else "%s, 21 days, qty %s" % (other["lot_id"][:8], other["qty"])))
    return md_table(["Real item", "Lots skipped (lot, days to expiry, why)", "Answer", "Other reading would answer"], rows)


def supplier_table(svc):
    st, a = svc.dispatch("GET", "/api/suppliers/on-time", {"detail": "1"})
    rows = []
    for r in a["detail"]["suppliers"]:
        rows.append((r["id"], r["name"], r["all_delivered"], r["all_on_time"], r["all_late"],
                     "%.1f%%" % r["all_on_time_pct"], r["not_yet_arrived"], r["late_so_far"]))
    t = a["detail"]["all_time"]
    rows.append(("all", "", t["delivered"], t["on_time"], t["delivered"] - t["on_time"], "%.1f%%" % t["on_time_pct"],
                 t["not_yet_arrived"], t["late_so_far"]))
    return md_table(["Supplier", "Name", "Delivered", "On time", "Late", "On time %", "Still on the road", "Already late, on the road"], rows)


def example_lot(svc):
    st, a = svc.dispatch("GET", "/api/lots/next", {"item": "PART004"})
    return "```json\n" + json.dumps(a, indent=1) + "\n```"


def example_summary(svc):
    out = []
    for path in ("/api/inventory/expiry-summary", "/api/sales/late", "/api/revenue/by-product"):
        st, a = svc.dispatch("GET", path, {})
        if "orders" in a:
            a = dict(a, orders=a["orders"][:2])
        if "products" in a:
            a = dict(a, products=a["products"][:2])
        out.append("`GET " + path + "`\n```json\n" + json.dumps(a, indent=1) + "\n```")
    return "\n".join(out)


def build(data):
    be = MemoryBackend.from_csv_dir(data, os.path.join(ROOT, "data", "own"), os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json"))
    svc = Service(be, Settings(as_of=AS_OF).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
    return {"boundary_generic": generic_boundary(), "boundary_real": real_boundary(svc), "suppliers": supplier_table(svc),
            "example_lots_next": example_lot(svc), "example_summaries": example_summary(svc)}


def apply(text, blocks):
    for name, body in blocks.items():
        begin = '<!-- BEGIN GENERATED:%s -->' % name
        end = '<!-- END GENERATED:%s -->' % name
        i, j = text.find(begin), text.find(end)
        if i < 0 or j < i:
            raise SystemExit('README.md has no markers for ' + name)
        text = text[:i + len(begin)] + chr(10) + body + chr(10) + text[j:]
    return text


if __name__ == "__main__":
    data = sys.argv[1]
    blocks = build(data)
    readme = os.path.join(ROOT, "README.md")
    if "--write" in sys.argv or "--check" in sys.argv:
        with open(readme, encoding="utf-8") as f:
            old = f.read()
        new = apply(old, blocks)
        if "--check" in sys.argv:
            sys.exit(0 if new == old else 1)
        with open(readme, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        print("README.md updated")
    else:
        for k, v in blocks.items():
            print("### " + k + "\n" + v + "\n")
