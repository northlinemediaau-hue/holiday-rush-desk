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

from . import assumptions, errorlog
from .iris_backend import sql


def _read(folder, csv_name):
    for cand in (csv_name, "dataset__" + csv_name):
        p = os.path.join(folder, cand)
        if os.path.exists(p):
            with open(p, encoding="utf-8-sig", newline="") as f:
                return f.read()
    return None


def load_table(table: mapping.Table, text: str, schema: str, batch_report: dict, events: list | None = None) -> dict:
    """events: when a list is given, one entry is added to it for every refused row (source, step, message, ref)."""
    cols, rows, rejected, report = mapping.transform_rows(table, text)
    if events is not None:
        events += [{"source": "load", "step": table.sco_table, "message": why, "ref": "line %s" % line} for line, why in rejected]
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
            if events is not None:
                events.append({"source": "load", "step": table.sco_table, "message": str(exc), "ref": str(r["uid"])})
            if len(errors) < 5:
                errors.append({"uid": r["uid"], "error": str(exc)[:300]})
            rep["rejected_count"] += 1
    rep["insert_errors"] = errors
    return rep


def _error_store(cfg: dict):
    """The backend that keeps the failures of this load (Rush.ErrorEvent), or None when it cannot be made."""
    try:
        from .iris_backend import IrisBackend
        return IrisBackend(cfg)
    except Exception:
        return None


def _remember(store, out: dict, scope: str, events: list, rep: dict | None, step: str | None = None) -> None:
    """Keep the failures and the counts of one part of the load for the Data health panel. Never stops the load.
    rep is the part's report (None when the part failed as a whole). A part loaded again replaces its earlier record."""
    if store is None:
        return
    if step:
        for e in events:
            e["step"] = step
    summary = {"failed": 1} if rep is None else (
        {"rows_in_file": rep["rows_in_file"], "inserted": rep["inserted"], "skipped_existing": rep["skipped_existing"],
         "refused": rep["rejected_count"]} if "rows_in_file" in rep else dict(rep))
    note = errorlog.record(store, "load", scope, events, summary)
    if note:
        out["error_log"] = "not recorded: " + note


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
    store = _error_store(cfg)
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
            _remember(store, out, t.sco_table, [{"source": "load", "step": t.sco_table, "ref": "",
                                                 "message": "file %s not found in %s" % (t.csv_name, raw_dir)}], None)
            continue
        evs = []
        try:
            out["tables"].append(load_table(t, text, schema, out, evs))
            _remember(store, out, t.sco_table, evs, out["tables"][-1])
        except Exception as exc:
            out["failed"].append({"table": t.sco_table, "required": t.required, "error": str(exc)[:400]})
            evs.append({"source": "load", "step": t.sco_table, "message": str(exc)[:400], "ref": ""})
            _remember(store, out, t.sco_table, evs, None)
            if t.required and not only:
                break
    if not only or only == "own":
        for fname, tbl in (("demo_products.csv", "Product"), ("demo_lots.csv", "ProductInventory")):
            label = tbl + " (own " + fname + ")"
            evs = []
            try:
                with open(os.path.join(own_dir, fname), encoding="utf-8", newline="") as f:
                    out["own"].append(load_table(mapping.BY_SCO[tbl], f.read(), schema, out, evs))
                _remember(store, out, label, evs, out["own"][-1], step=tbl)
            except Exception as exc:
                out["failed"].append({"table": label, "error": str(exc)[:400]})
                evs.append({"source": "load", "step": tbl, "message": str(exc)[:400], "ref": ""})
                _remember(store, out, label, evs, None, step=tbl)
    if not only or only == "history":
        try:
            out["history"] = load_history(own_dir)
            _remember(store, out, "Rush.Reading (own history)", [], {"readings_added": out["history"].get("readings_added", 0)})
        except Exception as exc:
            out["failed"].append({"table": "Rush.Reading (own history)", "error": str(exc)[:400]})
            _remember(store, out, "Rush.Reading (own history)", [{"source": "load", "step": "Rush.Reading", "message": str(exc)[:400], "ref": ""}], None)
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
