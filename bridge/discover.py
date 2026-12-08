"""LAYER 2. The first-run discovery: asks the running product the questions our guesses rest on and writes the
answers as plain text (workflow discover.yml and `docker compose run --rm setup discover` print it).
Each section header names the FIRST-RUN-UNKNOWNS item it answers. Has run on a GitHub runner."""
from __future__ import annotations

import json

from core import mapping

from . import assumptions
from .iris_backend import sql


def _section(out, title, fn):
    try:
        out.append("== %s\n%s\n" % (title, fn()))
    except Exception as exc:
        out.append("== %s\nERROR %s: %s\n" % (title, type(exc).__name__, str(exc)[:400]))


def run(cfg: dict | None = None) -> dict:
    cfg = cfg or assumptions.load()
    schema = cfg["sql_schema"].replace("_", "_")
    out = []

    def tables():
        rs = sql("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = ? ORDER BY TABLE_NAME", schema)
        names = [str(r[0]) for r in rs]
        lines = []
        for n in names:
            cols = [str(c[0]) + ":" + str(c[1]) for c in sql(
                "SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION", schema, n)]
            lines.append("%s (%d columns): %s" % (n, len(cols), ", ".join(cols)))
        return "\n".join(lines)

    _section(out, "U1 U2 every table in %s and its columns" % schema, tables)

    def mapping_check():
        lines = []
        have = {}
        for n, c in sql("SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = ?", schema):
            have.setdefault(str(n).lower(), set()).add(str(c).lower())
        for t in mapping.TABLES:
            cols = have.get(t.sco_table.lower())
            if cols is None:
                lines.append("MISSING TABLE %s" % t.sco_table)
                continue
            miss = [c for c in t.sco_columns() if c.lower() not in cols]
            lines.append("%s: %s" % (t.sco_table, "all %d mapped columns exist" % len(t.sco_columns()) if not miss else "MISSING " + ", ".join(miss)))
        return "\n".join(lines)

    _section(out, "U1 core/mapping.py against the real columns", mapping_check)

    def counts():
        lines = []
        for t in mapping.TABLES:
            (n,) = next(iter(sql("SELECT COUNT(*) FROM %s.%s" % (schema, t.sco_table))))
            lines.append("%s: %s rows" % (t.sco_table, n))
        return "\n".join(lines)

    _section(out, "U3 row counts after the load", counts)

    def date_format():
        r = next(iter(sql("SELECT TOP 1 actualTimeOfArrival, committedTimeOfArrival FROM %s.SupplyShipment WHERE actualTimeOfArrival IS NOT NULL" % schema)))
        return "first delivered shipment: actualTimeOfArrival=%r committedTimeOfArrival=%r (our guess: 'YYYY-MM-DD HH:MM:SS')" % (r[0], r[1])

    _section(out, "U4 timestamp text as the product returns it", date_format)

    def issues():
        c = cfg["issue"]["sql_columns"]
        rs = sql("SELECT TOP 5 %s, %s, %s, %s FROM %s.%s ORDER BY %s DESC" % (c["uid"], c["status"], c["trigger_object_id"], c["created"],
                                                                      schema, cfg["issue"]["sql_table"], c["created"]))
        return "\n".join(repr(tuple(r)) for r in rs) or "no issues yet"

    _section(out, "U9 U10 newest issues (does a posted issue show here?)", issues)

    def rush():
        return "Rush.Reading rows: %s; Rush.Window rows: %s" % (
            next(iter(sql("SELECT COUNT(*) FROM Rush.Reading")))[0], next(iter(sql("SELECT COUNT(*) FROM Rush.Window")))[0])

    _section(out, "own tables", rush)
    text = "\n".join(out)
    return {"text": text}


if __name__ == "__main__":
    print(run()["text"])
