"""Settings. Every number that a judge might want to change lives here.

"Today" is a setting, not the wall clock. The organiser said 11 Dec 2026 may be
treated as today. Set RUSH_AS_OF=2026-12-11 (or ?asOf= on a read endpoint).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone

from .dates import parse_date

# The 3-week rule. A lot ships only if its expiry date is LATER than as_of + this many days.
# Our reading of the organiser's words "expiring too soon to ship (i.e. within the next 3 weeks)":
# a lot that expires exactly 21 days from today is still inside "within 3 weeks", so it is skipped.
SHELF_CUTOFF_DAYS = 21

# Humidity: open a window at or above OPEN, close it at or below CLEAR.
# Why 80 and 70: packaged cookies and crackers take up moisture in damp air. 80 is a cautious alert
# level that real December air at the warehouse reaches often enough to show the feature; 70 is the
# clear level so a reading that hovers near 80 does not open several windows. Both are settings, not standards.
HUMIDITY_OPEN_PCT = 80.0
HUMIDITY_CLEAR_PCT = 70.0

# The day-21 edge in ONE named setting. False: a lot expiring exactly SHELF_CUTOFF_DAYS days out is skipped
# ("expiring within the next 3 weeks" includes the 21st day). True: that lot may ship.
CUTOFF_DAY_SHIPS = False

# Which promised date the on-time KPI uses. "committed": the supplier's own promise (CommittedDeliveryDate).
# "requested": what Sam asked for (RequestedDeliveryDate). Never mixed: the basis is part of every answer.
ON_TIME_BASIS = "committed"
ON_TIME_BASES = ("committed", "requested")

ENV_PREFIX = "RUSH_"


@dataclass(frozen=True)
class Settings:
    as_of: date
    shelf_cutoff_days: int = SHELF_CUTOFF_DAYS
    humidity_open_pct: float = HUMIDITY_OPEN_PCT
    humidity_clear_pct: float = HUMIDITY_CLEAR_PCT
    min_orders: int = 4              # fewer orders than this: "not enough data", no percentage
    period_days: int = 30
    on_time_target_pct: float = 90.0
    grace_days: int = 0              # days after the promised date that still count as on time
    cutoff_day_ships: bool = CUTOFF_DAY_SHIPS
    on_time_basis: str = ON_TIME_BASIS
    max_actions: int = 5
    include_forecast: bool = False   # False: issues come from observed hours only; forecast hours are shown as expected
    as_of_time: str = "08:00"          # warehouse local time (America/New_York) that counts as 'now' when as_of is a fixed date

    def validate(self) -> "Settings":
        if self.shelf_cutoff_days < 0:
            raise ValueError("shelf_cutoff_days must be 0 or more")
        if not self.humidity_clear_pct < self.humidity_open_pct:
            raise ValueError("humidity_clear_pct must be lower than humidity_open_pct")
        if self.min_orders < 1 or self.period_days < 1 or self.max_actions < 1:
            raise ValueError("min_orders, period_days and max_actions must be 1 or more")
        if self.grace_days < 0:
            raise ValueError("grace_days must be 0 or more")
        for name in ("humidity_open_pct", "humidity_clear_pct", "on_time_target_pct"):
            if not 0.0 <= getattr(self, name) <= 100.0:
                raise ValueError("%s must be between 0 and 100" % name)
        try:
            hh, mm = self.as_of_time.split(":")
            if not (0 <= int(hh) <= 23 and 0 <= int(mm) <= 59):
                raise ValueError
        except ValueError:
            raise ValueError("as_of_time must look like 08:00")
        if self.on_time_basis not in ON_TIME_BASES:
            raise ValueError("on_time_basis must be one of %s" % (ON_TIME_BASES,))
        return self

    def with_as_of(self, value) -> "Settings":
        d = parse_date(value)
        if d is None:
            raise ValueError("asOf is empty")
        return replace(self, as_of=d)

    def as_dict(self) -> dict:
        return {
            "as_of": self.as_of.isoformat(),
            "shelf_cutoff_days": self.shelf_cutoff_days,
            "humidity_open_pct": self.humidity_open_pct,
            "humidity_clear_pct": self.humidity_clear_pct,
            "min_orders": self.min_orders,
            "period_days": self.period_days,
            "on_time_target_pct": self.on_time_target_pct,
            "grace_days": self.grace_days,
            "cutoff_day_ships": self.cutoff_day_ships,
            "on_time_basis": self.on_time_basis,
            "max_actions": self.max_actions,
            "include_forecast": self.include_forecast,
            "as_of_time": self.as_of_time,
        }


_TYPES = {
    "shelf_cutoff_days": int, "humidity_open_pct": float, "humidity_clear_pct": float,
    "min_orders": int, "period_days": int, "on_time_target_pct": float, "grace_days": int,
    "max_actions": int, "on_time_basis": str, "as_of_time": str,
}


def _bool(text) -> bool:
    return str(text).strip().lower() in ("1", "true", "yes", "on")


def _int(text) -> int:
    """'30', '30.0' and 30 are fine; '30.5' is not."""
    f = float(str(text).strip())
    if f != int(f):
        raise ValueError("not a whole number: %r" % (text,))
    return int(f)


_CAST = {int: _int, float: lambda x: float(str(x).strip()), str: lambda x: str(x).strip()}


# ---- "now": a clock time, not a day -------------------------------------------------------------
def _nth_sunday(year, month, n):
    d = date(year, month, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _fallback_offset(d: date) -> int:
    return -4 if _nth_sunday(d.year, 3, 2) <= d < _nth_sunday(d.year, 11, 1) else -5


def ny_offset_hours(d: date) -> int:
    """UTC offset of America/New_York at noon on local date d. Uses the zoneinfo database when the Python has it
    (FIRST-RUN-UNKNOWNS.md U11 shows whether the container's Python does). Otherwise: -4 from the second Sunday of
    March to the first Sunday of November, else -5 (changeover hours are not modelled)."""
    try:
        from zoneinfo import ZoneInfo
        off = datetime(d.year, d.month, d.day, 12, tzinfo=ZoneInfo("America/New_York")).utcoffset()
        return int(off.total_seconds() // 3600)
    except Exception:
        return _fallback_offset(d)


def now_instant(settings: "Settings", clock_now: datetime) -> datetime:
    """The instant the app treats as now (aware, UTC).
    When as_of is today's real date at the warehouse (New York), now is the real clock.
    When as_of is another date (the demo default 2026-12-11), now is that date at settings.as_of_time, warehouse local time."""
    clock_now = clock_now.astimezone(timezone.utc)
    real_today = (clock_now + timedelta(hours=ny_offset_hours(clock_now.date()))).date()
    if settings.as_of == real_today:
        return clock_now
    hh, mm = (int(x) for x in settings.as_of_time.split(":"))
    local = datetime(settings.as_of.year, settings.as_of.month, settings.as_of.day, hh, mm)
    return (local - timedelta(hours=ny_offset_hours(settings.as_of))).replace(tzinfo=timezone.utc)


def load_settings(environ=None, file_values: dict | None = None, today: date | None = None) -> Settings:
    """Build settings. Order: defaults, then file_values, then environment (RUSH_*).

    Names are the field names, upper case, prefixed with RUSH_ in the environment
    (RUSH_AS_OF, RUSH_HUMIDITY_OPEN_PCT, ...). Empty values are ignored.
    """
    env = os.environ if environ is None else environ
    merged: dict = {}
    for k, v in (file_values or {}).items():
        merged[k.lower()] = v
    for key in list(_TYPES) + ["as_of", "include_forecast", "cutoff_day_ships"]:
        raw = env.get(ENV_PREFIX + key.upper())
        if raw is not None and str(raw).strip() != "":
            merged[key] = raw
    merged = {k: v for k, v in merged.items() if str(v).strip() != ""}     # blank means "not set", everywhere
    as_of = parse_date(merged.get("as_of")) or today or date.today()
    kwargs = {}
    for key, typ in _TYPES.items():
        if key in merged and str(merged[key]).strip() != "":
            kwargs[key] = _CAST[typ](merged[key])
    for flag in ("include_forecast", "cutoff_day_ships"):
        if flag in merged:
            kwargs[flag] = _bool(merged[flag])
    return Settings(as_of=as_of, **kwargs).validate()
