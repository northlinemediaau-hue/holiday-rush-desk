"""Keeping the failures of the load and of the humidity job, and reading them back (idea DPI-I-772).
Runs on the in-memory backend and on sqlite behind the fake `iris` module (tests/fake_iris.py). That shows the logic
and the SQL shapes work; it says nothing about real IRIS."""
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

from bridge import assumptions, errorlog, humidity_job, setup_load, weather
from bridge.backend import MemoryBackend, own_history
from bridge.iris_backend import IrisBackend
from bridge.service import Service
from core.settings import Settings
from tests import fake_iris

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OWN = os.path.join(ROOT, "data", "own")
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
HTTP_400 = ('HTTP 400: {"Status":"Error","Message":"Failed to import json: ERROR #9406: Unexpected format for value of field, '
            'description, using class base mapping"}')
SUPPLIERS = "ID,Name,Type,Status,PrimaryLocation\nSUP-1,A,x,y,L\n,NoKey,x,y,L\nSUP-1,Dup,x,y,L\nSUP-2,B,x,y,L\nSUP-3,C,x,y,L\n"


def recorded(_lat, _lon, cfg):
    return weather.read_recorded(cfg), "recorded"


def failing(_payload):
    raise RuntimeError(HTTP_400)


def settings():
    return Settings(as_of=date(2026, 12, 9)).validate()


def ev(n, msg="boom", step="Supplier", source="load"):
    return [{"source": source, "step": step, "message": msg, "ref": "line %d" % i} for i in range(n)]


class BackendContract:
    """The same checks for both backends."""

    def make(self):
        raise NotImplementedError

    def test_record_and_read_back(self):
        be = self.make()
        errorlog.record(be, "load", "Supplier", ev(3), {"rows_in_file": 5, "inserted": 3, "skipped_existing": 0, "refused": 2}, NOW)
        events, runs = errorlog.read(be)
        self.assertEqual([(e["source"], e["step"], e["message"], e["ref"]) for e in events],
                         [("load", "Supplier", "boom", "line %d" % i) for i in range(3)])
        self.assertEqual(events[0]["at"], "2026-12-09 12:00:00")
        self.assertEqual(runs, [{"source": "load", "scope": "Supplier", "at": "2026-12-09 12:00:00",
                                 "summary": {"rows_in_file": 5, "inserted": 3, "skipped_existing": 0, "refused": 2}}])

    def test_a_run_of_the_same_part_replaces_the_earlier_one_and_others_stay(self):
        be = self.make()
        errorlog.record(be, "load", "Supplier", ev(3), {"refused": 3}, NOW)
        errorlog.record(be, "load", "Product", ev(2, step="Product"), {"refused": 2}, NOW)
        errorlog.record(be, "load", "Supplier", ev(1), {"refused": 1}, NOW + timedelta(minutes=5))
        events, runs = errorlog.read(be)
        self.assertEqual(sorted((e["step"]) for e in events), ["Product", "Product", "Supplier"])
        self.assertEqual({r["scope"]: r["summary"]["refused"] for r in runs}, {"Supplier": 1, "Product": 2})
        errorlog.record(be, "load", "Supplier", [], {"refused": 0}, NOW + timedelta(minutes=9))      # a clean run clears it
        events, runs = errorlog.read(be)
        self.assertEqual([e["step"] for e in events], ["Product", "Product"])
        self.assertEqual([r["at"] for r in runs if r["scope"] == "Supplier"], ["2026-12-09 12:09:00"])

    def test_only_the_newest_events_are_kept(self):
        be = self.make()
        old, errorlog.ERROR_CAP = errorlog.ERROR_CAP, 10
        try:
            errorlog.record(be, "load", "A", ev(8, "from a", "A"), {}, NOW)
            errorlog.record(be, "load", "B", ev(8, "from b", "B"), {}, NOW + timedelta(minutes=1))
            events, runs = errorlog.read(be)
            self.assertEqual(len(events), 10)
            self.assertEqual([e["message"] for e in events].count("from b"), 8)
            self.assertEqual(len(runs), 2)                                    # the run lines are not cut
            big = errorlog.record(be, "load", "C", ev(25, "from c", "C"), {}, NOW + timedelta(minutes=2))
            self.assertIsNone(big)
            events, runs = errorlog.read(be)
            self.assertEqual((len(events), {e["step"] for e in events}), (10, {"C"}))
            self.assertEqual([r["summary"].get("events_not_kept") for r in runs if r["scope"] == "C"], [15])
        finally:
            errorlog.ERROR_CAP = old

    def test_long_text_is_cut_to_the_columns(self):
        be = self.make()
        errorlog.record(be, "load", "S" * 200, [{"source": "load", "step": "x" * 200, "message": "m" * 900, "ref": "r" * 300}], {}, NOW)
        e = errorlog.read(be)[0][0]
        self.assertEqual((len(e["step"]), len(e["message"]), len(e["ref"])), (80, 380, 80))
        self.assertTrue(e["message"].endswith("..."))

    def test_service_answers_from_the_stored_events(self):
        be = self.make()
        errorlog.record(be, "load", "Supplier", ev(1033, "no key value"), {"rows_in_file": 2000, "inserted": 967, "skipped_existing": 0, "refused": 1033}, NOW)
        svc = Service(be, settings(), clock=lambda: NOW)
        st, a = svc.dispatch("GET", "/api/health/errors", {})
        self.assertEqual(st, 200)
        self.assertEqual((a["total_errors"], a["cause_count"], a["top3_share_pct"]), (1033, 1, 100.0))
        self.assertEqual(a["tell_admin"], "Tell the admin: one cause, 1,033 rows.")
        self.assertEqual(a["groups"][0]["tables"], [{"name": "Supplier", "count": 1033}])
        self.assertEqual(a["last_load"]["rows_refused"], 1033)
        self.assertEqual(svc.dispatch("GET", "/api/health/errors", {"source": "humidity"})[1]["total_errors"], 0)


class OnMemory(BackendContract, unittest.TestCase):
    def make(self):
        return MemoryBackend()


class OnSqlite(BackendContract, unittest.TestCase):
    def setUp(self):
        self.con = fake_iris.install()
        self.addCleanup(fake_iris.uninstall)

    def make(self):
        return IrisBackend(assumptions.load())

    def test_rows_are_in_the_table_the_class_defines(self):
        be = self.make()
        errorlog.record(be, "humidity", "job", ev(2, step="create issue", source="humidity"), {"issues_failed": 2}, NOW)
        rows = self.con.execute("SELECT RowKind, Source, RunScope, StepName FROM Rush.ErrorEvent ORDER BY EKey").fetchall()
        self.assertEqual(sorted(r[0] for r in rows), ["error", "error", "run"])
        self.assertTrue(all(r[1:3] == ("humidity", "job") for r in rows))

    def test_the_sql_columns_are_the_class_properties_and_the_fake_table(self):
        import re
        with open(os.path.join(ROOT, "src", "Rush", "ErrorEvent.cls"), encoding="utf-8") as f:
            props = re.findall(r"^Property (\w+) As", f.read(), re.M)
        with open(os.path.join(ROOT, "bridge", "iris_backend.py"), encoding="utf-8") as f:
            used = re.search(r'cols = "(EKey[^"]*)"', f.read()).group(1).replace(" ", "").split(",")
        self.assertEqual(props, used)
        self.assertEqual([r[1] for r in self.con.execute("PRAGMA Rush.table_info('ErrorEvent')").fetchall()], used)


class LoadRecords(unittest.TestCase):
    """setup_load.run keeps what it refused."""

    def setUp(self):
        self.con = fake_iris.install()
        self.addCleanup(fake_iris.uninstall)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with open(os.path.join(self.tmp.name, "suppliers.csv"), "w", encoding="utf-8", newline="") as f:
            f.write(SUPPLIERS)
        self.cfg = json.loads(json.dumps(assumptions.load()))
        self.cfg["paths"]["data_dir"] = self.tmp.name
        self.be = IrisBackend(self.cfg)

    def test_refused_rows_are_kept_with_table_line_and_reason(self):
        rep = setup_load.run(self.cfg, raw_dir=self.tmp.name, only="Supplier")
        self.assertEqual((rep["tables"][0]["inserted"], rep["tables"][0]["rejected_count"]), (3, 2))
        events, runs = errorlog.read(self.be)
        self.assertEqual([(e["step"], e["ref"], e["message"]) for e in events],
                         [("Supplier", "line 3", "no key value"), ("Supplier", "line 4", "duplicate id SUP-1 (first one kept)")])
        self.assertEqual(runs[0]["summary"], {"rows_in_file": 5, "inserted": 3, "skipped_existing": 0, "refused": 2})
        self.assertNotIn("error_log", rep)

    def test_loading_again_does_not_count_the_same_rows_twice(self):
        setup_load.run(self.cfg, raw_dir=self.tmp.name, only="Supplier")
        setup_load.run(self.cfg, raw_dir=self.tmp.name, only="Supplier")
        events, runs = errorlog.read(self.be)
        self.assertEqual(len(events), 2)
        self.assertEqual(runs[0]["summary"]["skipped_existing"], 3)

    def test_a_row_the_product_refuses_is_kept_with_the_products_text(self):
        real = setup_load.sql

        def flaky(statement, *args):
            if statement.startswith("INSERT") and "SUP-2" in args:
                raise RuntimeError("Unexpected error occurred:  <ILLEGAL VALUE>ValidateField3^SC.Data.Supplier.1")
            return real(statement, *args)
        setup_load.sql = flaky
        self.addCleanup(setattr, setup_load, "sql", real)
        rep = setup_load.run(self.cfg, raw_dir=self.tmp.name, only="Supplier")
        self.assertEqual(rep["tables"][0]["rejected_count"], 3)
        events, _ = errorlog.read(self.be)
        self.assertEqual(len(events), 3)
        self.assertEqual((events[2]["ref"], events[2]["step"]), ("SUP-2", "Supplier"))
        self.assertIn("ValidateField3", events[2]["message"])

    def test_a_missing_file_is_a_failure_event(self):
        os.remove(os.path.join(self.tmp.name, "suppliers.csv"))
        rep = setup_load.run(self.cfg, raw_dir=self.tmp.name, only="Supplier")
        self.assertTrue(rep["failed"])
        events, _ = errorlog.read(self.be)
        self.assertEqual((len(events), events[0]["step"]), (1, "Supplier"))
        self.assertIn("not found", events[0]["message"])

    def test_the_load_goes_on_when_the_log_cannot_be_written(self):
        self.con.execute("DROP TABLE Rush.ErrorEvent")
        rep = setup_load.run(self.cfg, raw_dir=self.tmp.name, only="Supplier")
        self.assertEqual(rep["tables"][0]["inserted"], 3)
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["error_log"].startswith("not recorded"))


class HumidityRecords(unittest.TestCase):
    def test_six_failed_issue_creations_are_one_cause_and_a_good_run_clears_them(self):
        be = MemoryBackend(readings=own_history(OWN))
        r1 = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=failing, now=NOW)
        n = len(r1["errors"])
        self.assertGreaterEqual(n, 2)
        svc = Service(be, settings(), clock=lambda: NOW)
        a = svc.dispatch("GET", "/api/health/errors", {})[1]
        self.assertEqual((a["total_errors"], a["cause_count"]), (n, 1))
        self.assertEqual(a["groups"][0]["cause"], HTTP_400)
        self.assertEqual(a["groups"][0]["tables"], [{"name": "create issue", "count": n}])
        self.assertEqual(a["last_humidity_run"]["issues_failed"], n)
        self.assertEqual(a["last_humidity_run"]["at"], "2026-12-09 12:00:00")
        r2 = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=lambda p: {"status": 201},
                              now=NOW + timedelta(hours=1))
        a = svc.dispatch("GET", "/api/health/errors", {})[1]
        self.assertEqual((a["total_errors"], a["last_humidity_run"]["issues_failed"], a["last_humidity_run"]["issues_created"]),
                         (0, 0, len(r2["issues_created"])))
        self.assertIn("No problems found", a["summary"])

    def test_unusable_readings_are_kept(self):
        t0 = datetime(2026, 12, 9, 6, tzinfo=timezone.utc)
        payload = {"hourly": {"time": [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(5)],
                              "relative_humidity_2m": [50, None, 60, "wet", 140]}, "utc_offset_seconds": 0}
        be = MemoryBackend()
        res = humidity_job.run(be, settings(), 40.0, -76.0, "LOC-WARE-001", weather_get=lambda *a: (payload, "live"),
                               poster=lambda p: {}, now=NOW)
        self.assertEqual(res["readings_rejected"], 3)
        events, runs = errorlog.read(be)
        self.assertEqual([(e["step"], e["ref"]) for e in events], [("readings", "2026-12-09T07:00"), ("readings", "2026-12-09T09:00"),
                                                                    ("readings", "2026-12-09T10:00")])
        self.assertEqual(runs[0]["summary"]["readings_unusable"], 3)

    def test_the_report_is_unchanged_when_nothing_goes_wrong(self):
        be = MemoryBackend(readings=own_history(OWN))
        r = humidity_job.run(be, settings(), 40.26, -76.79, "LOC-WARE-001", weather_get=recorded, poster=lambda p: {}, now=NOW)
        self.assertNotIn("error_log", r)


class Endpoint(unittest.TestCase):
    def svc(self, be=None):
        return Service(be or MemoryBackend(), settings(), clock=lambda: NOW)

    def test_empty_answer_has_the_contract_shape(self):
        st, a = self.svc().dispatch("GET", "/api/health/errors", {})
        self.assertEqual(st, 200)
        self.assertEqual(set(a), {"as_of", "source", "total_errors", "cause_count", "top3_share_pct", "capped", "summary", "tell_admin",
                                  "last_load", "last_humidity_run", "groups"})
        self.assertEqual((a["as_of"], a["source"], a["total_errors"], a["groups"]), ("2026-12-09", None, 0, []))

    def test_group_fields(self):
        be = MemoryBackend()
        errorlog.record(be, "load", "Supplier", ev(2), {}, NOW)
        a = self.svc(be).dispatch("GET", "/api/health/errors", {})[1]
        self.assertEqual(set(a["groups"][0]), {"cause", "count", "share_pct", "sources", "tables", "example", "first_at", "last_at"})

    def test_bad_source_is_400_and_post_is_405(self):
        s = self.svc()
        st, b = s.dispatch("GET", "/api/health/errors", {"source": "weather"})
        self.assertEqual((st, b["error"]["code"]), (400, "bad_request"))
        self.assertEqual(s.dispatch("POST", "/api/health/errors", {})[0], 405)
        self.assertEqual(s.dispatch("GET", "/api/health/errors", {"source": "LOAD"})[0], 200)

    def test_an_unreadable_log_is_a_503_not_a_crash(self):
        class Broken(MemoryBackend):
            def error_events(self):
                raise RuntimeError("table missing")
        st, b = self.svc(Broken()).dispatch("GET", "/api/health/errors", {})
        self.assertEqual((st, b["error"]["code"]), (503, "unavailable"))

    def test_a_backend_without_a_log_answers_503(self):
        class Bare:
            pass
        self.assertEqual(self.svc(Bare()).dispatch("GET", "/api/health/errors", {})[0], 503)

    def test_other_endpoints_do_not_change(self):
        s = self.svc()
        self.assertEqual(s.dispatch("GET", "/api/issues", {})[1], {"as_of": "2026-12-09", "issues": []})


if __name__ == "__main__":
    unittest.main()
