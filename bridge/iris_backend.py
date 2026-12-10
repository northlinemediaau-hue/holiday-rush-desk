"""LAYER 2. The backend that reads the product with SQL. Has run on a GitHub runner.

Everything here that is a guess is a guess about (a) how Embedded Python returns SQL rows, (b) SQL column names
(core/mapping.py and config/product_assumptions.json hold those), (c) the global used for "last fetched".
See FIRST-RUN-UNKNOWNS.md U12 (rows from iris.sql.exec) and U14 (SQL on SC_Data tables).

The `iris` module exists only inside IRIS, so it is imported inside functions, never at the top.
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from decimal import Decimal

from core import mapping
from core.dates import UTC, parse_ts, ts_text
from core.humidity import Reading, SOURCE_PRIORITY

from . import assumptions, errorlog

TTL_SECONDS = 20.0


def _clean(v):
    if isinstance(v, Decimal):
        return float(v)
    return v


def sql(statement: str, *args):
    import iris                                      # only exists inside IRIS
    # First run (ci #2) showed that Python None reaches SQL as an object reference ("32@%SYS.Python"), not as NULL.
    # An empty string is what SQL reads as NULL here, so None is sent as "".
    return iris.sql.exec(statement, *["" if a is None else a for a in args])


class IrisBackend:
    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or assumptions.load()
        self._cache = {}

    def _schema(self):
        return self.cfg["sql_schema"]

    # ---- product tables
    def rows(self, table: str) -> list:
        hit = self._cache.get(table)
        if hit and time.time() - hit[0] < TTL_SECONDS:
            return hit[1]
        cols = mapping.BY_SCO[table].sco_columns()
        rs = sql("SELECT %s FROM %s.%s" % (", ".join(cols), self._schema(), table))
        out = [dict(zip(cols, (_clean(x) for x in row))) for row in rs]
        self._cache[table] = (time.time(), out)
        return out

    def drop_cache(self):
        self._cache.clear()

    # ---- readings (Rush.Reading)
    def readings(self) -> list:
        rs = sql("SELECT HourUtc, Pct, TempC, Source FROM Rush.Reading ORDER BY HourUtc")
        return [Reading(parse_ts(str(h)), float(p), str(s), None if t in (None, "") else float(t)) for h, p, t, s in rs]

    def save_readings(self, readings, fetched_at: datetime | None = None) -> int:
        have = {parse_ts(str(h)): (str(s)) for h, s in sql("SELECT HourUtc, Source FROM Rush.Reading")}
        added = 0
        for r in readings:
            hour = ts_text(r.at, "%Y-%m-%d %H:%M:%S")
            if r.at not in have:
                sql("INSERT INTO Rush.Reading (HourUtc, Pct, TempC, Source) VALUES (?,?,?,?)", hour, r.pct, r.temp_c, r.source)
                have[r.at] = r.source
                added += 1
            elif SOURCE_PRIORITY.get(r.source, 0) >= SOURCE_PRIORITY.get(have[r.at], 0):
                sql("UPDATE Rush.Reading SET Pct=?, TempC=?, Source=? WHERE HourUtc=?", r.pct, r.temp_c, r.source, hour)
                have[r.at] = r.source
        if fetched_at is not None:
            self._set_fetched(fetched_at)
        return added

    def _set_fetched(self, at: datetime):
        try:
            import iris
            iris.gref("^Rush")["fetchedAt"] = ts_text(at, "%Y-%m-%d %H:%M:%S")
        except Exception:
            pass                                       # only used for a display field

    def fetched_at(self):
        try:
            import iris
            v = iris.gref("^Rush")["fetchedAt"]
            return None if not v else parse_ts(str(v))
        except Exception:
            return None

    # ---- windows that already have an issue (Rush.Window)
    def known_windows(self) -> list:
        rs = sql("SELECT WKey, StartUtc, EndUtc, PeakPct, IssueUid FROM Rush.Window")
        return [{"key": str(k), "start": str(s), "end": (str(e) if e else None), "peak_pct": _clean(p), "issue_uid": str(u or "")}
                for k, s, e, p, u in rs]

    def save_window(self, rec: dict) -> None:
        have = {str(k) for (k,) in sql("SELECT WKey FROM Rush.Window WHERE WKey=?", rec["key"])}
        if rec["key"] in have:
            sql("UPDATE Rush.Window SET StartUtc=?, EndUtc=?, PeakPct=?, IssueUid=? WHERE WKey=?",
                rec["start"], rec.get("end"), rec.get("peak_pct"), rec.get("issue_uid"), rec["key"])
        else:
            sql("INSERT INTO Rush.Window (WKey, StartUtc, EndUtc, PeakPct, IssueUid) VALUES (?,?,?,?,?)",
                rec["key"], rec["start"], rec.get("end"), rec.get("peak_pct"), rec.get("issue_uid"))

    # ---- failures of the load and of the humidity job (Rush.ErrorEvent, see bridge/errorlog.py)
    def record_run(self, source, scope, events, summary, at) -> None:
        """Replace what an earlier run of the same part (source + scope) left, then keep the newest ERROR_CAP errors."""
        cols = "EKey, RowKind, Source, RunScope, StepName, MessageText, RecordRef, AtUtc, DetailJson"
        ins = "INSERT INTO Rush.ErrorEvent (%s) VALUES (?,?,?,?,?,?,?,?,?)" % cols
        # A DELETE that matches no row came back from the product as an SQLError without text (stack run 48441689565),
        # so the earlier rows are looked for first and deleted only when there are some.
        if list(sql("SELECT EKey FROM Rush.ErrorEvent WHERE Source=? AND RunScope=?", source, scope)):
            sql("DELETE FROM Rush.ErrorEvent WHERE Source=? AND RunScope=?", source, scope)
        for n, e in enumerate(events):
            sql(ins, errorlog.error_key(at, source, scope, n), "error", source, scope, e["step"], e["message"], e["ref"],
                errorlog.stamp(e.get("at") or at), "")
        sql(ins, errorlog.run_key(source, scope), "run", source, scope, "", "", "", errorlog.stamp(at), errorlog.run_detail(summary))
        if events:
            keys = [str(k) for (k,) in sql("SELECT EKey FROM Rush.ErrorEvent WHERE RowKind='error' ORDER BY EKey DESC")]
            if len(keys) > errorlog.ERROR_CAP:
                sql("DELETE FROM Rush.ErrorEvent WHERE RowKind='error' AND EKey < ?", keys[errorlog.ERROR_CAP - 1])

    def _error_rows(self, kind: str) -> list:
        return sql("SELECT Source, RunScope, StepName, MessageText, RecordRef, AtUtc, DetailJson FROM Rush.ErrorEvent "
                   "WHERE RowKind=? ORDER BY EKey", kind)

    def error_events(self) -> list:
        return [{"source": str(s or ""), "step": str(st or ""), "message": str(m or ""), "ref": str(r or ""), "at": str(a or "") or None}
                for s, _scope, st, m, r, a, _d in self._error_rows("error")]

    def error_runs(self) -> list:
        out = []
        for s, scope, _st, _m, _r, a, d in self._error_rows("run"):
            try:
                detail = json.loads(d) if d else {}
            except ValueError:
                detail = {}
            out.append({"source": str(s or ""), "scope": str(scope or ""), "at": str(a or "") or None, "summary": detail})
        return sorted(out, key=lambda r: (r["source"], r["scope"]))

    # ---- issues as the product holds them
    def issue_rows(self) -> list:
        c = self.cfg["issue"]["sql_columns"]
        names = [c["uid"], c["description"], c["status"], c["trigger_object_id"], c["created"]]
        rs = sql("SELECT %s FROM %s.%s" % (", ".join(names), self._schema(), self.cfg["issue"]["sql_table"]))
        return [{"uid": str(u), "description": d, "status": s, "triggerObjectId": t, "recordCreatedTime": str(cr) if cr else None}
                for u, d, s, t, cr in rs]
