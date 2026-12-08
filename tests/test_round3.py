"""Round 3: the top five is diverse, humidity is visible, zoneinfo is used when present."""
import os
import unittest
from datetime import date, datetime, timezone

from bridge.backend import MemoryBackend
from bridge.service import Service
from core.ranking import top_n_diverse
from core.settings import Settings, ny_offset_hours
from tests import datadir

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def a(i, kind):
    return {"id": i, "kind": kind}


class Diverse(unittest.TestCase):
    def test_at_most_two_of_a_kind_and_the_rest_counted(self):
        ranked = [a("s1", "supplier"), a("s2", "supplier"), a("s3", "supplier"), a("l1", "lot"), a("h", "humidity"), a("l2", "lot"), a("l3", "lot")]
        top, more = top_n_diverse(ranked, 5)
        self.assertEqual([x["id"] for x in top], ["s1", "s2", "l1", "h", "l2"])
        self.assertEqual(more, [{"kind": "lot", "count": 1}, {"kind": "supplier", "count": 1}])

    def test_fewer_than_n_when_kinds_run_out(self):
        top, more = top_n_diverse([a("s1", "supplier"), a("s2", "supplier"), a("s3", "supplier")], 5)
        self.assertEqual(len(top), 2)
        self.assertEqual(more, [{"kind": "supplier", "count": 1}])

    def test_empty(self):
        self.assertEqual(top_n_diverse([], 5), ([], []))


@unittest.skipUnless(datadir.data_dir(), "real dataset not found")
class RealTopFive(unittest.TestCase):
    def test_top_five_at_11_dec(self):
        be = MemoryBackend.from_csv_dir(datadir.data_dir(), os.path.join(ROOT, "data", "own"),
                                        os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json"))
        svc = Service(be, Settings(as_of=date(2026, 12, 11)).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
        _, ans = svc.dispatch("GET", "/api/actions", {})
        by_id = {x["id"]: x for x in ans["actions"]}
        top = [by_id[i] for i in ans["top"]]
        self.assertEqual(len(top), 5)
        ids = [x["id"] for x in top]
        self.assertIn("A-humidity", ids)
        self.assertIn("A-expired", ids)
        sups = [x for x in top if x["kind"] == "supplier"]
        self.assertLessEqual(len(sups), 2)
        worst = min((x for x in ans["actions"] if x["kind"] == "supplier"), key=lambda x: x["number"])
        self.assertIn(worst["id"], ids)
        for k in ("supplier", "lot", "humidity"):
            self.assertLessEqual(sum(1 for x in top if x["kind"] == k), 2)
        self.assertIn("stock exposed", by_id["A-humidity"]["reason"])
        self.assertGreater(by_id["A-humidity"]["units_affected"], by_id["A-expired"]["units_affected"])
        self.assertTrue(ans["more"])


class Zone(unittest.TestCase):
    def test_helper_and_zoneinfo_agree_when_zoneinfo_exists(self):
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo("America/New_York")
        except Exception:
            self.skipTest("no tzdata here: the fallback helper is used")
        for d in (date(2026, 1, 15), date(2026, 7, 1), date(2026, 12, 11)):
            off = datetime(d.year, d.month, d.day, 12, tzinfo=tz).utcoffset().total_seconds() / 3600
            self.assertEqual(ny_offset_hours(d), off)


if __name__ == "__main__":
    unittest.main()
