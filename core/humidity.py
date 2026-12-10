"""Task 3: humidity readings, high-humidity windows, and the plan for issues.

A WINDOW opens at the first reading at or above `open_pct` and closes at the first reading at or
below `clear_pct`. Readings between the two levels keep a window open if it is open and never open
one. A short gap in the readings does not close a window; a low reading does, and so does a gap longer than the stale limit (the spell then ends at the last reading before the gap). So a value that hovers
around the alert level opens one window, not many, and one window means one issue.

All times are UTC. Open-Meteo local times are converted with the response's utc_offset_seconds.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from datetime import date, datetime, timedelta

from .dates import UTC, parse_ts, ts_text
from .fmt import half_up

# Higher number wins when two sources give the same hour.
SOURCE_PRIORITY = {"live": 3, "recorded": 2, "generated": 1}


@dataclass(frozen=True)
class Reading:
    at: datetime          # aware UTC
    pct: float
    source: str = "live"
    temp_c: float | None = None


@dataclass(frozen=True)
class Window:
    key: str                  # stable id from the start time, for example hum-20261210T230000Z
    start: datetime
    last_high: datetime       # time of the last reading that was at or above the clear level and inside the window
    cleared_at: datetime | None   # first reading at or below clear_pct; None while still open
    peak_pct: float
    peak_at: datetime
    readings: int
    forecast: bool            # the window starts after as_of

    @property
    def is_open(self) -> bool:
        return self.cleared_at is None


class ReadingList(list):
    """A list of Reading with .rejected: how many hourly values were unusable (missing, not a number, outside 0 to 100)."""
    rejected: int = 0
    rejected_detail: list = ()      # [(time text, reason)] for each unusable hour, in the order met


def valid_pct(x):
    """A humidity percentage as float, or None when it is missing, not a number, not finite, or outside 0 to 100."""
    if x is None or isinstance(x, bool):
        return None
    try:
        f = float(x)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) and 0.0 <= f <= 100.0 else None


def parse_open_meteo(payload: dict, source: str = "live") -> list:
    """Hourly readings from an Open-Meteo forecast response. Unusable values are skipped and counted in .rejected."""
    h = payload.get("hourly") or {}
    times = h.get("time") or []
    hum = h.get("relative_humidity_2m") or []
    temp = h.get("temperature_2m") or []
    try:
        offset = int(payload.get("utc_offset_seconds") or 0)
    except (TypeError, ValueError):
        offset = 0
    out = ReadingList()
    out.rejected = 0
    out.rejected_detail = []
    for i, tm in enumerate(times):
        pct = valid_pct(hum[i]) if i < len(hum) else None
        if pct is None:
            out.rejected += 1
            out.rejected_detail.append((str(tm), "humidity value missing, not a number, or outside 0 to 100"))
            continue
        try:
            at = parse_ts(tm, offset_seconds=offset)
        except (ValueError, OverflowError, TypeError):
            out.rejected += 1
            out.rejected_detail.append((str(tm), "reading time not understood"))
            continue
        tv = temp[i] if i < len(temp) else None
        try:
            tv = None if tv is None else float(tv)
            tv = tv if tv is None or math.isfinite(tv) else None
        except (TypeError, ValueError, OverflowError):
            tv = None
        out.append(Reading(at, pct, source, tv))
    return out


def _hour(dt):
    return dt.replace(minute=0, second=0, microsecond=0)


def merge_readings(*lists) -> list:
    """One reading per clock hour (minutes and seconds are dropped), sorted. On a clash the source with the
    higher priority wins; on equal priority the later list wins."""
    best = {}
    for lst in lists:
        for r in lst:
            h = _hour(r.at)
            cur = best.get(h)
            if cur is None or SOURCE_PRIORITY.get(r.source, 0) >= SOURCE_PRIORITY.get(cur.source, 0):
                best[h] = Reading(h, r.pct, r.source, r.temp_c)
    return [best[k] for k in sorted(best)]


def window_key(start: datetime) -> str:
    return "hum-" + ts_text(start, "%Y%m%dT%H%M%SZ")


def find_windows(readings, open_pct: float, clear_pct: float, as_of: date | None = None) -> list:
    if not clear_pct < open_pct:
        raise ValueError("clear_pct must be lower than open_pct")
    out = []
    cur = None   # dict while a window is open
    prev = None  # time of the reading before this one
    for r in sorted(readings, key=lambda x: x.at):
        # A gap longer than the stale limit ends the spell at the last reading before the gap: with no readings we do not
        # know the air stayed damp. The spell is closed (not open) and a later high reading opens a new one.
        if cur is not None and prev is not None and (r.at - prev) > timedelta(hours=STALE_HOURS):
            out.append(_close(cur, prev, as_of))
            cur = None
        prev = r.at
        if cur is None:
            if r.pct >= open_pct:
                cur = {"start": r.at, "last": r.at, "peak": r.pct, "peak_at": r.at, "n": 1}
        else:
            if r.pct <= clear_pct:
                out.append(_close(cur, r.at, as_of))
                cur = None
            else:
                cur["last"] = r.at
                cur["n"] += 1
                if r.pct > cur["peak"]:
                    cur["peak"], cur["peak_at"] = r.pct, r.at
    if cur is not None:
        out.append(_close(cur, None, as_of))
    return out


def _close(cur, cleared_at, as_of):
    return Window(window_key(cur["start"]), cur["start"], cur["last"], cleared_at, cur["peak"], cur["peak_at"],
                  cur["n"], as_of is not None and cur["start"].date() > as_of)


def cut_forecast(readings, as_of: date) -> list:
    """Drop readings on days after as_of (used when forecast windows are switched off)."""
    return [r for r in readings if r.at.date() <= as_of]


# Two different spells are at least 2 hours apart at the start (a low reading must sit between them), so 1 hour is safe.
START_TOLERANCE = timedelta(hours=1)


def _overlaps(a_start, a_end, b_start, b_end) -> bool:
    far = datetime.max.replace(tzinfo=UTC)
    return a_start <= (b_end or far) and b_start <= (a_end or far)


def _matches(w, k) -> bool:
    """A window is the same spell as a known entry when the keys are equal, or the starts are within
    START_TOLERANCE (a forecast moved the start a little), or the two closed ranges overlap.
    A known entry that is still open-ended matches only by key or start: otherwise it would swallow every later spell."""
    if k["key"] == w.key or abs(w.start - k["start"]) <= START_TOLERANCE:
        return True
    if k["end"] is None:
        return False
    return _overlaps(w.start, w.cleared_at, k["start"], k["end"])


def plan_issues(windows, known) -> dict:
    """Decide what to do with the windows.

    known: list of dicts {key, start, end} for windows that already have an issue (start and end as
    aware datetimes or ISO text; end None while open). Returns
      {"create": [window...], "update": [(known_key, window)...]}
    "update" lists known windows whose end has changed (they closed, or grew).
    """
    kn = []
    for k in known:
        kn.append({"key": k["key"], "start": parse_ts(k["start"]), "end": parse_ts(k.get("end"))})
    create, update, used = [], [], set()
    for w in windows:
        w_end = w.cleared_at
        match = next((k for k in kn if _matches(w, k)), None)
        if match is None:
            create.append(w)
            kn.append({"key": w.key, "start": w.start, "end": w_end})   # so two windows in one call cannot both match nothing
        elif match["key"] not in used:
            used.add(match["key"])
            if match["end"] != w_end:
                update.append((match["key"], w))
    return {"create": create, "update": update}


def severity_for(peak_pct: float, open_pct: float) -> int:
    """SCO severity: 1 most critical, 5 least. Opening level is 4; 10 points above is 3; 15 points above is 2."""
    over = peak_pct - open_pct
    if over >= 15:
        return 2
    if over >= 10:
        return 3
    return 4


def describe_window(w: Window, location_id: str, open_pct: float) -> str:
    """Issue text. Plain words; no percent sign, colon or hyphen (the product rejects some characters elsewhere).
    The product's Issue.description holds at most 128 characters (first run: a 130 character text was refused
    with error 9406), so the text is short and is cut at ISSUE_DESCRIPTION_MAX as a last guard."""
    when = ts_text(w.start, "%d %b around %H UTC")
    kind = "Forecast high humidity" if w.forecast else "High humidity"
    text = "%s at warehouse %s. Peak %d percent (alert level %d), opened %s." % (
        kind, location_id.replace("-", " "), half_up(w.peak_pct), half_up(open_pct), when)
    return text[:ISSUE_DESCRIPTION_MAX]


ISSUE_DESCRIPTION_MAX = 128


STALE_HOURS = 3.0


def observed(readings, now) -> list:
    """Sorted readings at or before the instant `now`. Hours after now are never observed."""
    return sorted((r for r in readings if r.at <= now), key=lambda r: r.at)


def as_instant(now):
    """A date means the end of that day in UTC (older callers); a datetime must be aware."""
    if isinstance(now, datetime):
        return now if now.tzinfo else now.replace(tzinfo=UTC)
    return datetime(now.year, now.month, now.day, 23, 59, 59, tzinfo=UTC)


def current_status(readings, windows, now, stale_hours: float = STALE_HOURS) -> dict:
    """What the dashboard shows as 'now': the last reading at or before the instant `now`, its age in hours,
    and whether it is stale (older than stale_hours)."""
    now = as_instant(now)
    past = observed(readings, now)
    if not past:
        return {"current": None, "open_window": None, "age_hours": None, "stale": True}
    last = past[-1]
    age = round((now - last.at).total_seconds() / 3600.0, 1)
    open_w = None
    for w in windows:
        if w.start <= last.at and (w.cleared_at is None or w.cleared_at > last.at):
            open_w = w
    return {"current": last, "open_window": open_w, "age_hours": age, "stale": age > stale_hours}
