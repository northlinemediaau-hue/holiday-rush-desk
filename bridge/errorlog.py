"""Keeps the failures of the data load and of the humidity job, so the page can show them after the fact (idea DPI-I-772).

Two kinds of row, both in Rush.ErrorEvent (IrisBackend) or in lists (MemoryBackend):
  error  one refused record or failed step: source, step, message, ref (which record), at.
  run    one line per run of a part (a load table, or the humidity job): when it ran and its counts.
A new run of the same part REPLACES the rows of the earlier run of that part: a load that is run twice reports its
refused rows once, and a failure that went away on the next humidity run goes away from the page.
At most ERROR_CAP error rows are kept: the newest. Text fields are cut to the lengths of the columns.
Recording never raises into the job that calls it (see record()).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

ERROR_CAP = 5000
SOURCES = ("load", "humidity")
LIMITS = {"step": 80, "message": 380, "ref": 80, "scope": 80}


def clip(text, n: int) -> str:
    t = " ".join(str("" if text is None else text).split())
    return t if len(t) <= n else t[:n - 3] + "..."


def prepare(events, cap: int | None = None) -> tuple:
    """(events cut to the column sizes and to cap, how many were left out)."""
    cap = ERROR_CAP if cap is None else cap
    out = []
    for e in events or []:
        out.append({"source": clip(e.get("source"), 20), "step": clip(e.get("step"), LIMITS["step"]),
                    "message": clip(e.get("message"), LIMITS["message"]), "ref": clip(e.get("ref"), LIMITS["ref"]),
                    "at": e.get("at")})
    return out[:cap], max(0, len(out) - cap)


def slug(text) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(text or ""))[:24]


def stamp(at) -> str:
    """UTC time as text YYYY-MM-DD HH:MM:SS."""
    if at is None:
        at = datetime.now(timezone.utc)
    if isinstance(at, datetime):
        if at.tzinfo is not None:
            at = at.astimezone(timezone.utc)
        return at.strftime("%Y-%m-%d %H:%M:%S")
    return str(at)[:19].replace("T", " ")


def error_key(at, source, scope, n: int) -> str:
    """E + time to the microsecond + source and scope + counter: sorts by time, and is unique inside one run."""
    when = at if isinstance(at, datetime) else datetime.now(timezone.utc)
    if when.tzinfo is not None:
        when = when.astimezone(timezone.utc)
    return "E%s-%s%s-%06d" % (when.strftime("%Y%m%d%H%M%S%f"), slug(source), slug(scope), n)


def run_key(source, scope) -> str:
    return "R-%s-%s" % (slug(source), slug(scope))


def run_detail(summary: dict) -> str:
    """The counts as short JSON text; dropped altogether if it would not fit the column."""
    text = json.dumps(summary or {}, separators=(",", ":"), default=str)
    return text if len(text) <= 400 else "{}"


def record(backend, source: str, scope: str, events, summary: dict, at=None):
    """Store one run. Returns None on success, or a short text saying why it was not stored (never raises)."""
    try:
        fn = getattr(backend, "record_run", None)
        if fn is None:
            return "this backend keeps no error log"
        kept, left_out = prepare(events)
        summary = dict(summary or {})
        if left_out:
            summary["events_not_kept"] = left_out
        fn(source, clip(scope, LIMITS["scope"]), kept, summary, at if at is not None else datetime.now(timezone.utc))
        return None
    except Exception as exc:                                  # the load or the job must go on
        return "%s: %s" % (type(exc).__name__, str(exc)[:200])


def read(backend) -> tuple:
    """(events, runs) as the backend holds them. Raises when the store cannot be read."""
    return list(backend.error_events()), list(backend.error_runs())
