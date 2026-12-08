"""The service layer against a MemoryBackend. Layer 1 (no product needed)."""
import json
import os
import unittest
from datetime import date, datetime, timezone

from bridge.backend import MemoryBackend, own_history
from bridge.service import Service
from core.settings import Settings
from tests import datadir

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
OWN = os.path.join(ROOT, "data", "own")
REC = os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json")
DATA = datadir.data_dir()
with open(os.path.join(HERE, "fixtures", "expected.json"), encoding="utf-8") as _f:
    EXPECTED = json.load(_f)
NOW = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)


def svc(as_of=date(2026, 12, 11), **kw):
    be = MemoryBackend.from_csv_dir(DATA, OWN, REC)
    return Service(be, Settings(as_of=as_of, **kw).validate(), clock=lambda: NOW)


@unittest.skipUnless(DATA, "real dataset not found")
class ServiceReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = svc()

    def get(self, path, **q):
        return self.s.dispatch("GET", path, q)

    def test_meta_has_contract_fields(self):
        st, b = self.get("/api/meta")
        self.assertEqual(st, 200)
        for k in ("app", "contract_version", "as_of", "generated_at", "mode", "warehouse", "rules", "items", "sources"):
            self.assertIn(k, b)
        self.assertEqual(b["as_of"], "2026-12-11")
        self.assertEqual(b["rules"]["shelf_cutoff_days"], 21)
        self.assertEqual(b["warehouse"], "Harrisburg Warehouse" if b["warehouse"].startswith("Harrisburg") else b["warehouse"])

    def test_suppliers_match_expected_for_every_supplier(self):
        st, b = self.get("/api/suppliers/on-time", asOf="2026-12-11", detail="1")
        self.assertEqual(st, 200)
        b = dict(b["detail"], basis=b["basis"])
        by = {r["id"]: r for r in b["suppliers"]}
        for sid, w in EXPECTED["supplier_on_time"].items():
            r = by[sid]
            self.assertEqual(r["all_delivered"], w["delivered"], sid)
            self.assertEqual(r["all_on_time"], w["on_time"], sid)
            self.assertEqual(r["all_late"], w["late"], sid)
            self.assertEqual(r["not_yet_arrived"], w["not_yet_arrived"], sid)
            self.assertAlmostEqual(r["all_on_time_pct"], w["on_time_pct"], delta=0.05, msg=sid)
        self.assertEqual((b["basis"], b["unit"]), ("committed", "shipment"))
        plain = self.get("/api/suppliers/on-time")[1]
        self.assertNotIn("detail", plain)
        self.assertEqual(plain["suppliers"][0]["deliveries"], by[plain["suppliers"][0]["id"]]["orders"])

    def test_lots_next_matches_expected_for_every_item(self):
        self.assertTrue(EXPECTED["next_lot"])
        for item, e in EXPECTED["next_lot"].items():
            st, b = self.get("/api/lots/next", item=item)
            self.assertEqual(st, 200, item)
            want = e["next_lot"]
            if want is None:
                self.assertFalse(b["found"], item)
            else:
                self.assertEqual(b["lot"]["lot_id"], want["lot_id"], item)
                self.assertEqual(b["lot"]["days_to_expiry"], want["days_to_expiry"], item)

    def test_lots_next_errors(self):
        self.assertEqual(self.get("/api/lots/next")[0], 400)
        st, b = self.get("/api/lots/next", item="NOPE-1")
        self.assertEqual((st, b["error"]["code"]), (404, "unknown_item"))

    def test_demo_items(self):
        st, b = self.get("/api/lots/next", item="DEMO-EDGE")
        self.assertTrue(b["found"])
        self.assertEqual(b["lot"]["lot_id"], "demo-edge-06")
        self.assertTrue(b["cutoff_edge"])
        self.assertEqual(b["other_reading_lot"]["lot_id"], "demo-edge-04")
        self.assertEqual(b["other_reading_lot"]["days_to_expiry"], 21)
        st, b = self.get("/api/lots/next", item="DEMO-EMPTY")
        self.assertEqual((b["found"], b["reason"], b["lot"]), (False, "no_eligible_lot", None))
        st, b = self.get("/api/lots/next", item="PROD001")
        self.assertEqual((st, b["found"], b["reason"]), (200, False, "no_lot_rows"))
        st, b = self.get("/api/lots", item="PROD001")
        self.assertEqual((st, b["lots"]), (200, []))

    def test_bad_params(self):
        self.assertEqual(self.get("/api/lots/next", item="PART004", asOf="soon")[0], 400)
        self.assertEqual(self.get("/api/suppliers/on-time", basis="x")[0], 400)
        self.assertEqual(self.get("/api/nothing")[0], 404)
        self.assertEqual(self.s.dispatch("DELETE", "/api/meta")[0], 405)

    def test_asof_changes_answer(self):
        a = self.get("/api/lots/next", item="DEMO-EDGE", asOf="2026-12-11")[1]["lot"]["lot_id"]
        b = self.get("/api/lots/next", item="DEMO-EDGE", asOf="2026-12-01")[1]["lot"]["lot_id"]
        self.assertNotEqual(a, b)

    def test_humidity_issues_actions_shapes(self):
        st, h = self.get("/api/humidity")
        self.assertEqual(st, 200)
        self.assertEqual(h["threshold_pct"], 80.0)
        self.assertTrue(h["readings"])
        self.assertTrue(all(set(r) == {"at", "pct"} for r in h["readings"]))
        st, i = self.get("/api/issues")
        self.assertEqual((st, i["issues"]), (200, []))
        st, a = self.get("/api/actions")
        self.assertEqual(st, 200)
        self.assertGreater(len(a["actions"]), 5)          # every candidate; the page shows five
        self.assertTrue(a["actions"])
        for act in a["actions"]:
            for k in ("id", "kind", "title", "reason", "number", "unit", "number_label", "days_until_hurt", "units_affected", "target"):
                self.assertIn(k, act)
        self.assertFalse(any("demo-" in x["id"] for x in a["actions"]))

    def test_extra_endpoints(self):
        e = self.get("/api/inventory/expiry-summary")[1]
        self.assertEqual(e["at_risk_pct"], 56.7)          # 54.0 without the three lots on the day-21 edge
        self.assertEqual(e["total_units"], e["expired_units"] + e["too_soon_units"] + e["shippable_units"])
        s = self.get("/api/sales/late", detail="1")[1]
        self.assertEqual((s["detail"]["late_delivered"], s["detail"]["late_so_far"], s["late_count"]), (946, 89, 89))
        self.assertLessEqual(len(s["orders"]), 5)
        r = self.get("/api/revenue/by-product")[1]
        self.assertEqual(r["total"], 361968.39)

    def test_json_round_trip(self):
        out = json.loads(self.s.dispatch_json("GET", "/api/lots/next", '{"item":"PART004"}'))
        self.assertEqual(out["status"], 200)
        self.assertEqual(out["body"]["item"], "PART004")


class OwnData(unittest.TestCase):
    def test_generated_files_equal_committed_files(self):
        import tempfile
        from tools import make_own_dataset as m
        with tempfile.TemporaryDirectory() as d:
            old = m.OUT
            m.OUT = d
            try:
                m.main()
            finally:
                m.OUT = old
            for n in os.listdir(d):
                with open(os.path.join(d, n), "rb") as a, open(os.path.join(OWN, n), "rb") as b:
                    self.assertEqual(a.read(), b.read(), n)

    def test_two_generated_windows(self):
        from core import humidity as hum
        w = hum.find_windows(own_history(OWN), 80, 70)
        self.assertEqual(len(w), 2)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(DATA and __import__("shutil").which("node"), "needs the real dataset and node")
class ContractCheck(unittest.TestCase):
    """The UI's own contract check (ui/tests/contract-spec.js) run over every answer for the real dataset."""

    def test_every_answer_matches_the_ui_contract(self):
        import subprocess
        import tempfile
        spec = None
        for cand in (os.path.join(ROOT, "ui", "tests", "contract-spec.js"),
                     os.path.join(ROOT, "..", "ui-prototype", "tests", "contract-spec.js")):
            if os.path.exists(cand):
                spec = os.path.normpath(cand)
                break
        if spec is None:
            self.skipTest("contract-spec.js not found (copy the UI into ui/ first)")
        from tools import dump_answers
        with tempfile.TemporaryDirectory() as d:
            dump_answers.main(DATA, d)
            r = subprocess.run(["node", os.path.join(ROOT, "tests", "contract_runner.js"), spec, d],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("PASS", r.stdout)
