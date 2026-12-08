"""Task 3: humidity in, one issue per continuous high-humidity window.

Steps (the same code runs from the scheduled task, from `docker compose exec ... ingest`, and in tests):
  1. read the weather (Open-Meteo, or the recorded file when there is no internet);
  2. store the hourly readings (one row per hour; re-running adds nothing);
  3. find the windows from hours already observed (open at or above the open level, close at or below the clear level);
     forecast hours are shown as expected and make no issue unless the setting include_forecast is on;
  4. for each window with no issue yet, post one issue; windows that already have one are only updated.
A window that overlaps a known window never makes a second issue, even when a forecast moved its start.
If posting an issue fails, the window is NOT remembered, so the next run tries again.
"""
from __future__ import annotations

from datetime import datetime, timezone

from core import humidity as hum
from core.dates import ts_text
from core.settings import now_instant

from . import assumptions, sco_http, weather


def run(backend, settings, lat, lon, location_uid, cfg=None, weather_get=None, poster=None, now=None) -> dict:
    cfg = cfg or assumptions.load()
    now = now or datetime.now(timezone.utc)
    get = weather_get or weather.get_payload
    post = poster or (lambda payload: sco_http.post_issue(payload, cfg))

    payload, source = get(lat, lon, cfg)
    new = hum.parse_open_meteo(payload, source)
    added = backend.save_readings(new, fetched_at=now)

    # Issues come from hours already observed. Hours after "now" are expected values and make no issue,
    # unless the setting include_forecast is on.
    readings = sorted(backend.readings(), key=lambda r: r.at)
    if not settings.include_forecast:
        readings = hum.observed(readings, now_instant(settings, now))
    windows = hum.find_windows(readings, settings.humidity_open_pct, settings.humidity_clear_pct, settings.as_of)

    known = backend.known_windows()
    plan = hum.plan_issues(windows, [{"key": k["key"], "start": k["start"], "end": k.get("end")} for k in known])
    existing = {str(r["uid"]) for r in backend.issue_rows()}
    prefix = cfg["issue"]["uid_prefix"]

    created, errors, skipped = [], [], []
    for w in plan["create"]:
        uid = prefix + w.key
        if uid in existing:
            skipped.append(uid)
            backend.save_window(_rec(w, uid))
            continue
        body = sco_http.issue_payload(w, location_uid, hum.describe_window(w, location_uid, settings.humidity_open_pct),
                                      hum.severity_for(w.peak_pct, settings.humidity_open_pct), cfg)
        try:
            post(body)
        except Exception as exc:
            errors.append({"window": w.key, "error": str(exc)[:300]})
            continue
        backend.save_window(_rec(w, uid))
        created.append(uid)

    updated = []
    by_key = {w.key: w for w in windows}
    for known_key, w in plan["update"]:
        rec = next((k for k in known if k["key"] == known_key), None)
        if rec is None:
            continue
        rec = dict(rec)
        rec["end"] = None if w.cleared_at is None else ts_text(w.cleared_at)
        rec["peak_pct"] = w.peak_pct
        backend.save_window(rec)
        updated.append(known_key)

    return {
        "source": source, "fallback_reason": payload.get("_fallback_reason"),
        "readings_added": added, "readings_rejected": getattr(new, "rejected", 0), "readings_total": len(backend.readings()),
        "windows_found": len(windows), "issues_created": created, "issues_already_existed": skipped,
        "windows_updated": updated, "errors": errors,
        "windows": [{"key": w.key, "start": ts_text(w.start), "end": None if w.cleared_at is None else ts_text(w.cleared_at),
                     "peak_pct": w.peak_pct, "forecast": w.forecast} for w in windows],
        "attribution": cfg["weather"]["attribution"],
    }


def _rec(w, issue_uid):
    return {"key": w.key, "start": ts_text(w.start), "end": None if w.cleared_at is None else ts_text(w.cleared_at),
            "peak_pct": w.peak_pct, "issue_uid": issue_uid}
