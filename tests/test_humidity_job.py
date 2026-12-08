import json
import os
import unittest
from datetime import date, datetime, timezone

from bridge import humidity_job, weather, sco_http
from bridge.backend import MemoryBackend, own_history
from core.settings import Settings

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OWN = os.path.join(ROOT, "data", "own")
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def recorded(_lat, _lon, cfg):
    return weather.read_recorded(cfg), "recorded"


class Poster:
    def __init__(self, be=None, fail=False):
        self.calls, self.be, self.fail = [], be, fail

    def __call__(self, payload):
        if self.fail:
            raise RuntimeError("down")
        self.calls.append(payload)
        if self.be is not None:
            self.be.add_issue_row({"uid": payload["uid"], "description": payload["description"], "status": "open",
                                   "triggerObjectId": payload["triggerObjectId"], "recordCreatedTime": "2026-12-09 12:00:00"})
        return {"status": 201}


def settings(as_of=date(2026, 12, 9), **kw):
    return Settings(as_of=as_of, **kw).validate()


class Job(unittest.TestCase):
    def fresh(self):
        be = MemoryBackend(readings=own_history(OWN))
        return be

    def test_one_issue_per_window_and_none_on_rerun(self):
        be = self.fresh()
        p = Poster(be)
        r1 = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=p, now=NOW)
        self.assertEqual(r1["errors"], [])
        n = r1["windows_found"]
        self.assertGreaterEqual(n, 2)
        self.assertEqual(len(r1["issues_created"]), n)
        self.assertEqual(len(p.calls), n)
        r2 = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=p, now=NOW)
        self.assertEqual(r2["issues_created"], [])
        self.assertEqual(r2["readings_added"], 0)
        self.assertEqual(len(p.calls), n)

    def test_payload_fields(self):
        be = self.fresh()
        p = Poster(be)
        humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=p, now=NOW)
        x = p.calls[0]
        self.assertTrue(x["uid"].startswith("rush-hum-"))
        self.assertEqual((x["status"], x["impactedObjectId"], x["triggerObjectId"]), ("open", "LOC-WARE-001", "RushHumidity"))
        self.assertIn(x["severity"], (2, 3, 4))
        for ch in ":%-":
            self.assertNotIn(ch, x["description"].replace("LOC WARE 001", ""))

    def test_failed_post_is_retried_next_run(self):
        be = self.fresh()
        bad = Poster(fail=True)
        r1 = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=bad, now=NOW)
        self.assertTrue(r1["errors"])
        self.assertEqual(r1["issues_created"], [])
        good = Poster(be)
        r2 = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=good, now=NOW)
        self.assertEqual(len(r2["issues_created"]), r2["windows_found"])

    def test_rows_in_product_stop_a_second_issue_even_if_window_memory_is_lost(self):
        be = self.fresh()
        humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=Poster(be), now=NOW)
        be._windows.clear()
        p = Poster(be)
        r = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=p, now=NOW)
        self.assertEqual(p.calls, [])
        self.assertTrue(r["issues_already_existed"])

    def test_fallback_when_offline(self):
        def boom(url, timeout):
            raise OSError("no network")
        payload, source = weather.get_payload(40.26, -76.79, live=lambda a, b, c: weather.fetch_live(a, b, c, opener=boom))
        self.assertEqual(source, "recorded")
        self.assertIn("OSError", payload["_fallback_reason"])

    def test_live_answer_used_when_good(self):
        fake = {"hourly": {"time": ["2026-12-09T00:00"], "relative_humidity_2m": [50]}, "utc_offset_seconds": 0}
        payload, source = weather.get_payload(1, 2, live=lambda a, b, c: fake)
        self.assertEqual(source, "live")

    def test_request_url(self):
        u = weather.build_url(40.26407, -76.79541)
        self.assertIn("timezone=GMT", u)
        self.assertIn("latitude=40.26407", u)
        self.assertIn("relative_humidity_2m", u)

    def test_forecast_window_off(self):
        be = self.fresh()
        r = humidity_job.run(be, settings(include_forecast=False), 40.26, -76.79, "LOC-WARE-001",
                             weather_get=recorded, poster=Poster(be), now=NOW)
        self.assertTrue(all(not w["forecast"] for w in r["windows"]))


if __name__ == "__main__":
    unittest.main()
