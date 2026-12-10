"""Error stats: failures grouped by cause (idea DPI-I-772 on the InterSystems Ideas Portal).

When thousands of records are processed, each failure is logged on its own, but most of them share two or three
causes. This module takes a list of error events and says: these 1,033 failures are really 3 problems.

Pure Python, no database. An event is a dict:
    source   where it came from, for example "load" or "humidity"
    step     the table or step, for example "SupplyShipment" or "create issue" ("table" is also read)
    message  the text the failure was logged with
    at       optional: a datetime or text "YYYY-MM-DD HH:MM:SS" (a "T" and a trailing Z are accepted)
    ref      optional: which record (line, id). Not used for grouping.

THE CAUSE of an event is its message with the parts that belong to one record taken out, so two failures of the
same kind land in one group whatever record they hit. Taken out (in this order):
  - the event's own table name when it is a capitalised name such as SupplyShipment (becomes <table>);
  - a quoted value: 'x' or "x" that follows the word "value", or has a digit or a symbol in it (becomes <value>).
    A quoted dotted name such as 'Rush.Reading.TempC', and quoted text with spaces, stay: they say what went wrong;
  - uuids and ids such as PART004, SUP-0001, rush-hum-20261210T230000Z (become <id>);
  - dates and times (become <time>); object references such as 32@%SYS.Python (become <object>);
  - plain numbers, line numbers included (become <n>).
Kept on purpose: error codes after "HTTP", "status", "code", "SQLCODE" and "#" (HTTP 400, ERROR #9406), because a
different code is a different cause.
The same input always gives the same output (ties are sorted by the cause text).
"""
from __future__ import annotations

import re
from datetime import datetime

from .fmt import pct_of

TOP_N = 3

_OPEN, _CLOSE = "", ""          # private markers around text that must survive the clean-up
_TABLE = "TABLEPLACEHOLDER"

_QUOTED = re.compile(r"""(?<![\w])(['"])([^'"\n]{0,200}?)\1(?![\w])""")
_DOTTED = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$")
_AFTER_VALUE = re.compile(r"\bvalues?\s*[:=]?\s*\(?$", re.I)
_CODE = re.compile(r"#\d+|\b(?:http|status|sqlcode|code)\b[ :=]*-?\d+", re.I)
_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(?:-\d+)?\b")
_STAMP = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?(?![\w])|\b\d{1,2}:\d{2}:\d{2}\b")
_OBJREF = re.compile(r"\b\d+@%[\w.]+")
_WORDISH = re.compile(r"[A-Za-z0-9_]+(?:-[A-Za-z0-9_]+)*")
_NUMBER = re.compile(r"(?<!\w)[-+]?\d+(?:[.,]\d+)*(?!\w)")
_TABLE_NAME = re.compile(r"^[A-Z][A-Za-z0-9_]+$")


def normalize(message, step: str = "") -> str:
    """The cause of one failure: the message with its record-specific parts replaced (see the module text)."""
    text = " ".join(str(message if message is not None else "").split())
    kept: list = []

    def keep(s: str) -> str:
        kept.append(s)
        return _OPEN + chr(0xE100 + len(kept) - 1) + _CLOSE

    name = str(step or "").split(" ")[0]
    if _TABLE_NAME.match(name):
        text = re.sub(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(name), _TABLE, text)
    text = _CODE.sub(lambda m: keep(m.group(0)), text)

    def quoted(m):
        q, inner = m.group(1), m.group(2)
        if _AFTER_VALUE.search(text[:m.start()]):
            return "%s<value>%s" % (q, q)
        if _DOTTED.match(inner) or re.search(r"\s", inner):
            return keep(m.group(0))
        if re.search(r"[^A-Za-z_-]", inner):
            return "%s<value>%s" % (q, q)
        return keep(m.group(0))
    text = _QUOTED.sub(quoted, text)
    text = _UUID.sub("<id>", text)
    text = _STAMP.sub("<time>", text)
    text = _OBJREF.sub("<object>", text)

    def wordish(m):
        w = m.group(0)
        if w.isdigit() or not any(c.isdigit() for c in w):
            return w
        return "<id>" if (re.search(r"\d{2,}", w) or "-" in w or "_" in w) else w
    text = _WORDISH.sub(wordish, text)
    text = _NUMBER.sub("<n>", text)
    for i in range(len(kept) - 1, -1, -1):          # last first: a kept text can hold an earlier marker
        text = text.replace(_OPEN + chr(0xE100 + i) + _CLOSE, kept[i])
    return " ".join(text.replace(_TABLE, "<table>").split())


def _stamp(at):
    """Time as text YYYY-MM-DD HH:MM:SS, or None. Text sorts correctly, so first and last need no parsing."""
    if at is None or at == "":
        return None
    if isinstance(at, datetime):
        return at.strftime("%Y-%m-%d %H:%M:%S")
    t = str(at).strip().replace("T", " ").rstrip("Z")[:19]
    return t or None


def _counted(counter: dict) -> list:
    return [{"name": k, "count": v} for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))]


def group_errors(events) -> dict:
    """Group events by cause. Returns:
       total_errors, cause_count, top3_share_pct (None when there are no errors), and groups, biggest first:
       cause, count, share_pct, sources [{name, count}], tables [{name, count}], example (the first message of the
       group in input order, unchanged), first_at and last_at (None when no event of the group has a time)."""
    groups: dict = {}
    order: list = []
    total = 0
    for ev in events or []:
        msg = ev.get("message")
        step = str(ev.get("step") if ev.get("step") is not None else (ev.get("table") or ""))
        cause = normalize(msg, step)
        key = cause.casefold()
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"cause": cause, "count": 0, "sources": {}, "tables": {}, "example": str(msg if msg is not None else ""),
                               "first_at": None, "last_at": None}
            order.append(key)
        g["count"] += 1
        total += 1
        src = str(ev.get("source") or "")
        g["sources"][src] = g["sources"].get(src, 0) + 1
        g["tables"][step] = g["tables"].get(step, 0) + 1
        t = _stamp(ev.get("at"))
        if t is not None:
            g["first_at"] = t if g["first_at"] is None or t < g["first_at"] else g["first_at"]
            g["last_at"] = t if g["last_at"] is None or t > g["last_at"] else g["last_at"]
    rows = sorted((groups[k] for k in order), key=lambda g: (-g["count"], g["cause"]))
    out = [{"cause": g["cause"], "count": g["count"], "share_pct": pct_of(g["count"], total),
            "sources": _counted(g["sources"]), "tables": _counted(g["tables"]), "example": g["example"],
            "first_at": g["first_at"], "last_at": g["last_at"]} for g in rows]
    return {"total_errors": total, "cause_count": len(out),
            "top3_share_pct": pct_of(sum(g["count"] for g in out[:TOP_N]), total), "groups": out}


# ---------------------------------------------------------------- the answer of GET /api/health/errors
def _n(x) -> str:
    return "{:,}".format(int(x))


def _plural(n, one, many=None) -> str:
    return "%s %s" % (_n(n), one if n == 1 else (many or one + "s"))


def aggregate_runs(runs) -> tuple:
    """(last_load, last_humidity_run) from the run records: [{source, scope, at, summary}]. None when never recorded."""
    loads = [r for r in runs or [] if r.get("source") == "load"]
    hums = [r for r in runs or [] if r.get("source") == "humidity"]

    def total(rs, key):
        return sum(int((r.get("summary") or {}).get(key) or 0) for r in rs)
    last_load = None
    if loads:
        last_load = {"at": max(_stamp(r.get("at")) or "" for r in loads) or None, "tables": len(loads),
                     "rows_read": total(loads, "rows_in_file"), "rows_added": total(loads, "inserted"),
                     "rows_already_there": total(loads, "skipped_existing"), "rows_refused": total(loads, "refused")}
    last_hum = None
    if hums:
        h = max(hums, key=lambda r: _stamp(r.get("at")) or "")
        s = h.get("summary") or {}
        last_hum = {"at": _stamp(h.get("at")), "readings_added": int(s.get("readings_added") or 0),
                    "readings_unusable": int(s.get("readings_unusable") or 0),
                    "issues_created": int(s.get("issues_created") or 0), "issues_failed": int(s.get("issues_failed") or 0)}
    return last_load, last_hum


def health_answer(events, runs, source=None, cap: int = 5000) -> dict:
    """The body of GET /api/health/errors (without as_of, which the service adds).
    events: every stored error event; runs: every stored run record; source: None, "load" or "humidity"."""
    shown = [e for e in events or [] if source in (None, "") or e.get("source") == source]
    g = group_errors(shown)
    last_load, last_hum = aggregate_runs(runs)
    total, k, groups = g["total_errors"], g["cause_count"], g["groups"]
    only_load = bool(shown) and all(e.get("source") == "load" for e in shown)
    unit = "rows" if only_load else "records"
    if total:
        top = groups[0]
        noun = "row" if only_load else "record"
        if k == 1:
            summary = "%s had a problem, all from one cause." % _plural(total, noun)
            tell = "Tell the admin: one cause, %s %s." % (_n(total), unit)
        else:
            summary = "%s had a problem, from only %s: the biggest one covers %s of them." % (
                _plural(total, noun), _plural(k, "cause"), _n(top["count"]))
            tell = "Tell the admin: %s, %s %s. The biggest: %s (%s)." % (_plural(k, "cause"), _n(total), unit, top["cause"], _n(top["count"]))
    else:
        pieces = []
        if last_load and source in (None, "", "load"):
            pieces.append("the last data load read %s and refused none" % _plural(last_load["rows_read"], "row"))
        if last_hum and source in (None, "", "humidity"):
            pieces.append("the last humidity run had no problems")
        if not pieces:
            summary = "Nothing has been recorded yet: no data load or humidity run has reported in, so there is nothing to check."
        else:
            both = len(pieces) == 2
            summary = "No problems found: %s%s." % (", and ".join(pieces), ", so this morning's numbers rest on complete data" if both else "")
        tell = None
    return {"source": source or None, "total_errors": total, "cause_count": k, "top3_share_pct": g["top3_share_pct"],
            "capped": len(events or []) >= cap or any(int((r.get("summary") or {}).get("events_not_kept") or 0) for r in runs or []), "summary": summary, "tell_admin": tell,
            "last_load": last_load, "last_humidity_run": last_hum, "groups": groups}
