"""Layer 2 Python (IrisBackend, setup_load, humidity_job, service) run against sqlite behind a fake `iris` module.
Shows the logic and the SQL shapes work; says nothing about real IRIS (see tests/fake_iris.py)."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone

from bridge import assumptions, humidity_job, setup_load, weather
from bridge.iris_backend import IrisBackend
from bridge.service import Service
from core import mapping
from core.settings import Settings
from tests import datadir, fake_iris

DATA = datadir.data_dir()
NOW = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)


@unittest.skipUnless(DATA, "real dataset not found")
class OnSqlite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = fake_iris.install()
        cls.tmp = tempfile.TemporaryDirectory()
        cfg = json.loads(json.dumps(assumptions.load()))
        cfg["paths"]["data_dir"] = cls.tmp.name
        cls.cfg = cfg
        cls.report = setup_load.run(cfg, raw_dir=DATA)
        cls.be = IrisBackend(cfg)

    @classmethod
    def tearDownClass(cls):
        fake_iris.uninstall()
        cls.tmp.cleanup()

    def test_load_counts_match_the_files(self):
        self.assertTrue(self.report["ok"], self.report["failed"])
        for r in self.report["tables"]:
            self.assertEqual(r["rejected_count"], 0, r["table"])
            self.assertEqual(r["inserted"], r["rows_in_file"], r["table"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "load-report.json")))
        n = self.con.execute("SELECT COUNT(*) FROM SC_Data.SupplyShipment").fetchone()[0]
        self.assertEqual(n, 1777)

    def test_own_dataset_loaded(self):
        n = self.con.execute("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid LIKE 'demo-%'").fetchone()[0]
        self.assertEqual(n, 10)
        self.assertGreater(self.con.execute("SELECT COUNT(*) FROM Rush.Reading").fetchone()[0], 300)

    def test_second_load_adds_nothing(self):
        again = setup_load.run(self.cfg, raw_dir=DATA)
        self.assertEqual(sum(r["inserted"] for r in again["tables"] + again["own"]), 0)

    def test_load_one_part_at_a_time(self):
        self.assertEqual(setup_load.parts()[-2:], ["own", "history"])
        self.assertEqual(setup_load.parts()[:len(mapping.TABLES)], [t.sco_table for t in mapping.TABLES])
        one = setup_load.run(self.cfg, raw_dir=DATA, only="Supplier")
        self.assertEqual([r["table"] for r in one["tables"]], ["Supplier"])
        self.assertEqual((one["own"], one["ok"]), ([], True))
        bad = setup_load.run(self.cfg, raw_dir=DATA, only="Nonsense")
        self.assertFalse(bad["ok"])

    def test_the_hour_column_is_not_the_reserved_word(self):
        rows = self.con.execute("SELECT HourUtc, Pct FROM Rush.Reading ORDER BY HourUtc LIMIT 2").fetchall()
        self.assertEqual(len(rows), 2)

    def test_service_on_iris_backend_equals_memory_backend(self):
        from bridge.backend import MemoryBackend
        mem = MemoryBackend.from_csv_dir(DATA, os.path.join(assumptions.ROOT, "data", "own"))
        s = Settings(as_of=date(2026, 12, 11)).validate()
        a = Service(self.be, s, clock=lambda: NOW)
        b = Service(mem, s, clock=lambda: NOW)
        for path, q in (("/api/lots/next", {"item": "PART004"}), ("/api/lots/next", {"item": "DEMO-EDGE"}),
                        ("/api/suppliers/on-time", {}), ("/api/inventory/expiry-summary", {}),
                        ("/api/sales/late", {}), ("/api/revenue/by-product", {})):
            self.assertEqual(a.dispatch("GET", path, q), b.dispatch("GET", path, q), path)

    def test_humidity_job_posts_once_per_window_and_issue_shows_in_table(self):
        s = Settings(as_of=date(2026, 12, 9)).validate()
        posted = []

        def poster(payload):
            posted.append(payload)
            self.con.execute("INSERT INTO SC_Data.Issue (uid, description, severity, status, triggerType, triggerObjectId, "
                             "impactedObjectType, impactedObjectId, recordCreatedTime) VALUES (?,?,?,?,?,?,?,?,?)",
                             (payload["uid"], payload["description"], payload["severity"], payload["status"], payload["triggerType"],
                              payload["triggerObjectId"], payload["impactedObjectType"], payload["impactedObjectId"], "2026-12-09 12:00:00"))

        get = lambda lat, lon, cfg: (weather.read_recorded(cfg), "recorded")
        r1 = humidity_job.run(self.be, s, 40.26, -76.79, "LOC-WARE-001", self.cfg, weather_get=get, poster=poster, now=NOW)
        self.assertEqual(r1["errors"], [])
        self.assertEqual(len(posted), r1["windows_found"])
        r2 = humidity_job.run(self.be, s, 40.26, -76.79, "LOC-WARE-001", self.cfg, weather_get=get, poster=poster, now=NOW)
        self.assertEqual(len(posted), r1["windows_found"])
        self.assertEqual(r2["issues_created"], [])
        svc = Service(self.be, s, clock=lambda: NOW)
        st, body = svc.dispatch("GET", "/api/issues")
        self.assertEqual(st, 200)
        self.assertEqual(len(body["issues"]), len(posted))
        self.assertTrue(all(i["kind"] == "humidity" for i in body["issues"]))
        self.assertEqual(svc.dispatch("GET", "/api/humidity")[0], 200)


if __name__ == "__main__":
    unittest.main()
