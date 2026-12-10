"""Where the service gets its rows from. Two classes with the same methods:

  MemoryBackend  rows held in Python (tests, selfcheck on a laptop, the recorded demo). Layer 1.
  IrisBackend    rows read from the product with SQL (bridge/iris_backend.py). Layer 2.

All rows are dicts keyed by the product's column names (see core/mapping.py).
"""
from __future__ import annotations

import csv
import os
from datetime import datetime

from core import mapping
from core.dates import UTC
from core.humidity import Reading, SOURCE_PRIORITY, merge_readings, parse_open_meteo

from . import errorlog

TABLES_FOR_SERVICE = ("Location", "Supplier", "Product", "PurchaseOrder", "PurchaseOrderLine", "SupplyShipment",
                      "SupplyShipmentLine", "ProductInventory", "SalesOrder", "SalesOrderLine", "SalesShipment",
                      "SalesShipmentLine")


class MemoryBackend:
    def __init__(self, tables: dict | None = None, readings=None, windows=None, issues=None):
        self._tables = {k: list(v) for k, v in (tables or {}).items()}
        self._readings = list(readings or [])
        self._windows = {w["key"]: dict(w) for w in (windows or [])}
        self._issues = list(issues or [])
        self._fetched_at = None
        self._errors = []                                   # error events kept for the Data health panel (Rush.ErrorEvent)
        self._error_runs = {}

    # ---- product tables
    def rows(self, table: str) -> list:
        return self._tables.get(table, [])

    # ---- humidity readings (our own table Rush.Reading in the product)
    def readings(self) -> list:
        return sorted(self._readings, key=lambda r: r.at)

    def save_readings(self, readings, fetched_at: datetime | None = None) -> int:
        before = len(self._readings)
        self._readings = merge_readings(self._readings, list(readings))
        if fetched_at is not None:
            self._fetched_at = fetched_at
        return len(self._readings) - before

    def fetched_at(self):
        return self._fetched_at

    # ---- windows that already have an issue (Rush.Window)
    def known_windows(self) -> list:
        return [dict(w) for w in self._windows.values()]

    def save_window(self, rec: dict) -> None:
        self._windows[rec["key"]] = dict(rec)

    # ---- failures of the load and of the humidity job (Rush.ErrorEvent, see bridge/errorlog.py)
    def record_run(self, source, scope, events, summary, at) -> None:
        """Replace what an earlier run of the same part (source + scope) left, then keep the newest ERROR_CAP errors."""
        self._errors = [e for e in self._errors if not (e["source"] == source and e["scope"] == scope)]
        for n, e in enumerate(events):
            row = dict(e, source=source, scope=scope, at=errorlog.stamp(e.get("at") or at))
            row["key"] = errorlog.error_key(at, source, scope, n)
            self._errors.append(row)
        self._errors.sort(key=lambda r: r["key"])
        del self._errors[:max(0, len(self._errors) - errorlog.ERROR_CAP)]
        self._error_runs[(source, scope)] = {"source": source, "scope": scope, "at": errorlog.stamp(at), "summary": dict(summary or {})}

    def error_events(self) -> list:
        return [{k: r[k] for k in ("source", "step", "message", "ref", "at")} for r in self._errors]

    def error_runs(self) -> list:
        return [dict(self._error_runs[k]) for k in sorted(self._error_runs)]

    # ---- open issues as the product holds them (SC_Data.Issue)
    def issue_rows(self) -> list:
        return list(self._issues)

    def add_issue_row(self, row: dict) -> None:
        self._issues.append(dict(row))

    # ---- builders
    @classmethod
    def from_csv_dir(cls, folder: str, own_dir: str | None = None, recorded_file: str | None = None):
        """Load the organiser's files from a folder (names X.csv or dataset__X.csv), through the same
        mapping the installer uses. own_dir adds our own dataset (demo items, demo lots, generated history)."""
        tables, rejects = {}, {}
        for t in mapping.TABLES:
            text = _read_any(folder, t.csv_name)
            if text is None:
                continue
            _, rows, rej, _ = mapping.transform_rows(t, text)
            tables[t.sco_table] = rows
            if rej:
                rejects[t.csv_name] = rej
        readings = []
        if own_dir:
            tables["Product"] = tables.get("Product", []) + _own_rows(own_dir, "demo_products.csv", "Product")
            tables["ProductInventory"] = tables.get("ProductInventory", []) + _own_rows(own_dir, "demo_lots.csv", "ProductInventory")
            readings += own_history(own_dir)
        if recorded_file:
            import json
            with open(recorded_file, encoding="utf-8") as f:
                readings = merge_readings(readings, parse_open_meteo(json.load(f), "recorded"))
        be = cls(tables, readings)
        be.load_rejects = rejects
        return be


def _read_any(folder, csv_name):
    for cand in (csv_name, "dataset__" + csv_name):
        p = os.path.join(folder, cand)
        if os.path.exists(p):
            with open(p, encoding="utf-8-sig", newline="") as f:
                return f.read()
    return None


def _own_rows(own_dir, file, sco_table):
    with open(os.path.join(own_dir, file), encoding="utf-8", newline="") as f:
        text = f.read()
    _, rows, rej, _ = mapping.transform_rows(mapping.BY_SCO[sco_table], text)
    if rej:
        raise ValueError("own dataset %s has rejected rows: %r" % (file, rej[:2]))
    return rows


def own_history(own_dir) -> list:
    """The generated humidity history as Reading objects (source "generated")."""
    out = []
    with open(os.path.join(own_dir, "humidity_history.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            at = datetime.strptime(r["time_utc"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
            out.append(Reading(at, float(r["relative_humidity_pct"]), "generated"))
    return out
