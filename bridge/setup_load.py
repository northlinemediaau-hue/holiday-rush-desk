"""LAYER 2. Loads the organiser's CSV files (already fetched and checked by setup/run_setup.py into /data/raw)
and our own dataset into the product's tables with SQL INSERT. Has run on a GitHub runner (FIRST-RUN-UNKNOWNS.md U1 to U4, U14).

Rules (the same as the Workbench loader's, per TECH-NOTES 2.4): rows are only added; a row whose uid exists is
skipped; files load in foreign-key order; a bad row is reported and skipped, never fatal; a table that fails
and is not marked required is reported and the load goes on. The report goes to /data/load-report.json.
"""
from __future__ import annotations

import json
import os

from core import mapping

from . import assumptions
from .iris_backend import sql


def _read(folder, csv_name):
    for cand in (csv_name, "dataset__" + csv_name):
        p = os.path.join(folder, cand)
        if os.path.exists(p):
            with open(p, encoding="utf-8-sig", newline="") as f:
                return f.read()
    return None


def load_table(table: mapping.Table, text: str, schema: str, batch_report: dict) -> dict:
    cols, rows, rejected, report = mapping.transform_rows(table, text)
    rep = {"table": table.sco_table, "rows_in_file": len(rows) + len(rejected), "inserted": 0, "skipped_existing": 0,
           "rejected": rejected[:20], "rejected_count": len(rejected), "renamed": report.renamed,
           "dropped_on_purpose": report.dropped, "unknown_headers": report.unknown, "missing_headers": report.missing}
    have = {str(u) for (u,) in sql("SELECT uid FROM %s.%s" % (schema, table.sco_table))}
    stmt = "INSERT INTO %s.%s (%s) VALUES (%s)" % (schema, table.sco_table, ", ".join(cols), ", ".join("?" * len(cols)))
    errors = []
    for r in rows:
        if str(r["uid"]) in have:
            rep["skipped_existing"] += 1
            continue
        try:
            sql(stmt, *[r.get(c) for c in cols])
            rep["inserted"] += 1
            have.add(str(r["uid"]))
        except Exception as exc:                       # keep going; report the first few
            if len(errors) < 5:
                errors.append({"uid": r["uid"], "error": str(exc)[:300]})
            rep["rejected_count"] += 1
    rep["insert_errors"] = errors
    return rep


def parts() -> list:
    """The names a load can be asked for one at a time: every table in foreign-key order, then "own", then "history"."""
    return [t.sco_table for t in mapping.TABLES] + ["own", "history"]


def run(cfg: dict | None = None, raw_dir: str | None = None, own_dir: str | None = None, only: str | None = None) -> dict:
    """Load everything, or only one part (a table name, "own" or "history"). One part per web request keeps every
    request short (the setup script calls this once per part). The report file is written only for a full load."""
    cfg = cfg or assumptions.load()
    schema = cfg["sql_schema"]
    raw_dir = raw_dir or os.path.join(cfg["paths"]["data_dir"], "raw")
    own_dir = own_dir or os.path.join(assumptions.ROOT, "data", "own")
    out = {"tables": [], "own": [], "failed": []}
    if only and only not in parts():
        out["failed"].append({"table": only, "error": "unknown part; use one of: " + ", ".join(parts())})
        out["ok"] = False
        return out
    for t in mapping.TABLES:
        if only and only != t.sco_table:
            continue
        text = _read(raw_dir, t.csv_name)
        if text is None:
            out["failed"].append({"table": t.sco_table, "error": "file %s not found in %s" % (t.csv_name, raw_dir)})
            continue
        try:
            out["tables"].append(load_table(t, text, schema, out))
        except Exception as exc:
            out["failed"].append({"table": t.sco_table, "required": t.required, "error": str(exc)[:400]})
            if t.required and not only:
                break
    if not only or only == "own":
        for fname, tbl in (("demo_products.csv", "Product"), ("demo_lots.csv", "ProductInventory")):
            try:
                with open(os.path.join(own_dir, fname), encoding="utf-8", newline="") as f:
                    out["own"].append(load_table(mapping.BY_SCO[tbl], f.read(), schema, out))
            except Exception as exc:
                out["failed"].append({"table": tbl + " (own " + fname + ")", "error": str(exc)[:400]})
    if not only or only == "history":
        try:
            out["history"] = load_history(own_dir)
        except Exception as exc:
            out["failed"].append({"table": "Rush.Reading (own history)", "error": str(exc)[:400]})
    out["ok"] = not [f for f in out["failed"] if f.get("required", True)]
    if not only:
        try:
            os.makedirs(cfg["paths"]["data_dir"], exist_ok=True)
            with open(os.path.join(cfg["paths"]["data_dir"], "load-report.json"), "w", encoding="utf-8") as f:
                json.dump(out, f, indent=1, default=str)
        except OSError:
            pass
    return out


def load_history(own_dir: str) -> dict:
    from .backend import own_history
    from .iris_backend import IrisBackend
    be = IrisBackend()
    added = be.save_readings(own_history(own_dir))
    return {"readings_added": added}
