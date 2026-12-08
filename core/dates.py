"""Date and time parsing. One place, so time zone handling is not scattered.

Rules (TECH-NOTES pitfall 18):
- A timestamp with no zone is read as UTC. That is what the product assumes.
- A timestamp with a zone is converted to UTC.
- Open-Meteo local times are converted with the response's own utc_offset_seconds.
- A lot expiry is compared as a calendar DATE. The time of day is dropped.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc


def parse_ts(value, offset_seconds: int = 0):
    """Return an aware UTC datetime, or None for empty input.

    offset_seconds: the zone offset of a naive input (seconds east of UTC).
    Ignored when the input carries its own zone.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime(value.year, value.month, value.day)
    else:
        text = str(value).strip()
        if text == "":
            return None
        try:
            dt = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError("not a date or time: %r" % (text,)) from exc
    if dt.tzinfo is None:
        return (dt - timedelta(seconds=offset_seconds)).replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def parse_naive(value):
    """Return a NAIVE datetime exactly as written (no zone shift), or None for empty input.

    The organiser's CSV times have no zone ("2026-12-10 09:00:00"). For the lot rule and the
    on-time rule we treat them as the warehouse's local wall time and never convert them.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    text = str(value).strip()
    if text == "":
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("not a date or time: %r" % (text,)) from exc
    return dt.replace(tzinfo=None)


def parse_date(value):
    """Return a date, or None for empty input. A datetime keeps only its date part
    (as written, with no zone shift: an expiry of 2027-01-01 14:42 is 2027-01-01)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if text == "":
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError as exc:
        raise ValueError("not a date: %r" % (text,)) from exc


def ts_text(dt, fmt: str = "%Y-%m-%dT%H:%M:%SZ") -> str:
    return dt.astimezone(UTC).strftime(fmt)
