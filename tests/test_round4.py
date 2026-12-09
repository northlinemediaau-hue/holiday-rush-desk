"""Round 4 slips seen on the real page: one rounding rule, one decimal, issue age, the 30 day note, the favicon."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime, timezone

from bridge.backend import MemoryBackend
from bridge.service import Service
from core.fmt import half_up, pct_of, pct_text
from core.ranking import _supplier_actions
from core.settings import Settings
from tests import datadir

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class OneRoundingRule(unittest.TestCase):
    def test_halves_go_up_and_one_decimal(self):
        self.assertEqual(pct_of(165, 292), 56.5)
        self.assertEqual(pct_of(1, 8), 12.5)
        self.assertEqual(pct_of(1, 0), None)
        self.assertEqual(pct_text(67), "67.0")
        self.assertEqual(pct_text(56.5), "56.5")
        self.assertEqual(half_up(94.5), 95)
        self.assertEqual(half_up(0.5), 1)

    def test_server_text_has_the_same_figure_as_the_number(self):
        ans = {"period_days": 30, "target_pct": 90.0, "basis": "committed",
               "suppliers": [{"id": "S1", "name": "Golden Oven Bakery", "on_time_pct": 56.5, "enough_data": True, "late": 127, "orders": 292,
                              "prev_on_time_pct": 67.0, "next_due_days": 1, "not_yet_arrived": 0, "units_on_road": 0}]}
        out = _supplier_actions(None, ans)[0]
        self.assertIn("(56.5% on time by", out["reason"])
        self.assertIn(", was 67.0%", out["reason"])
        self.assertEqual(out["number"], 56.5)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_page_shows_the_same_figure_and_one_decimal(self):
        code = ("const a=require('./ui/app.js');"
                "console.log(JSON.stringify([a.fmtNumber(56.5,'%','supplier'),a.fmtNumber(67,'%','supplier'),a.fmtPct1(67),a.fmtPct1(56.5),a.fmtNumber(94,'%','humidity')]))")
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(json.loads(r.stdout), ["56.5%", "67.0%", "67.0%", "56.5%", "94%"])

    def test_page_uses_the_one_decimal_formatter_for_the_table_and_tile(self):
        js = read("ui/app.js")
        self.assertIn("fmtPct1(r.on_time_pct)", js)
        self.assertIn("fmtPct1(sum.pct)", js)
        self.assertIn("fmtNumber(a.number, a.unit, a.kind)", js)


# The real answers of the product, run 48189859785 (committed basis).
REAL_ALL = '{"kpiName":"RushSupplierOnTimeCommitted","values":[{"label":"kpi","value":60,"details":{"rawValue":994,"baseValue":1667}}]}'
REAL_BY = ('{"kpiName":"RushSupplierOnTimeCommitted","expandDimension":"supplier","values":['
           '{"label":"Cocoa Ridge Chocolatiers","value":68,"details":{"rawValue":185,"baseValue":276}},'
           '{"label":"Golden Oven Bakery","value":57,"details":{"rawValue":165,"baseValue":292}},'
           '{"label":"Harvest Hollow Nut Co.","value":62,"details":{"rawValue":160,"baseValue":259}},'
           '{"label":"North Pole Confections","value":56,"details":{"rawValue":169,"baseValue":304}},'
           '{"label":"Prairie Crunch Snacks","value":58,"details":{"rawValue":153,"baseValue":267}},'
           '{"label":"Ribbon & Box Packaging","value":61,"details":{"rawValue":162,"baseValue":269}}]}')
WANT = {"Cocoa Ridge Chocolatiers": (185, 276), "Golden Oven Bakery": (165, 292), "Harvest Hollow Nut Co.": (160, 259),
        "North Pole Confections": (169, 304), "Prairie Crunch Snacks": (153, 267), "Ribbon & Box Packaging": (162, 269)}


class SelfCheckProductKpi(unittest.TestCase):
    def run_check(self, all_text, by_text, want=None, kst=200, est=200):
        from scripts import selfcheck
        rep = selfcheck.Report()
        by_name = {n: {"on_time": a, "delivered": b} for n, (a, b) in (want or WANT).items()}
        selfcheck.check_product_kpi(rep, "t", kst, all_text, est, by_text, by_name)
        return rep

    def test_the_real_answers_pass(self):
        rep = self.run_check(REAL_ALL, REAL_BY)
        self.assertEqual(rep.fail, 0, rep.lines)
        self.assertEqual(len(rep.lines), 2 + 6)

    def test_a_wrong_count_fails(self):
        want = dict(WANT, **{"Golden Oven Bakery": (166, 292)})
        self.assertGreaterEqual(self.run_check(REAL_ALL, REAL_BY, want).fail, 1)

    def test_a_value_two_points_off_fails(self):
        self.assertEqual(self.run_check(REAL_ALL.replace('"value":60', '"value":62'), REAL_BY).fail, 1)

    def test_an_error_answer_fails_and_shows_it(self):
        rep = self.run_check('{"errors":[{"code":5002}]}', "{}", kst=500, est=500)
        self.assertEqual(rep.fail, 2)
        self.assertIn("5002", rep.lines[0])


class _Resp:
    def __init__(self, text, status=200):
        self.text, self.status = text, status

    def read(self):
        return self.text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ProductKpiProof(unittest.TestCase):
    def opener(self, calls=None, fail=False):
        def f(req, timeout=None):
            if fail:
                raise OSError("down")
            if calls is not None:
                calls.append((req.full_url, timeout))
            return _Resp(REAL_BY if "expandDimension" in req.full_url else REAL_ALL)
        return f

    def test_reads_the_two_answers_with_a_short_timeout(self):
        from bridge import sco_http
        calls = []
        k = sco_http.product_kpi("committed", opener=self.opener(calls))
        self.assertEqual((k["name"], k["value"], k["raw"], k["base"]), ("RushSupplierOnTimeCommitted", 60, 994, 1667))
        self.assertEqual(len(k["by_supplier"]), 6)
        self.assertEqual(k["by_supplier"][1], {"name": "Golden Oven Bakery", "value": 57, "raw": 165, "base": 292})
        self.assertTrue(all(t <= 5 for _u, t in calls))

    def test_requested_basis_uses_the_other_kpi_name(self):
        from bridge import sco_http
        calls = []
        sco_http.product_kpi("requested", opener=self.opener(calls))
        self.assertTrue(all("RushSupplierOnTimeRequested" in u for u, _t in calls))

    def test_none_when_the_product_does_not_answer(self):
        from bridge import sco_http
        self.assertIsNone(sco_http.product_kpi("committed", opener=self.opener(fail=True)))

    @unittest.skipUnless(datadir.data_dir(), "real dataset not found")
    def test_service_answer_carries_product_kpi_or_null_and_version_2_3(self):
        be = MemoryBackend.from_csv_dir(datadir.data_dir(), os.path.join(ROOT, "data", "own"),
                                        os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json"))
        svc = Service(be, Settings(as_of=date(2026, 12, 11)).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
        self.assertIsNone(svc.suppliers_on_time({"asOf": "2026-12-11"})["product_kpi"])
        seen = []
        svc.kpi_source = lambda basis: seen.append(basis) or {"name": "N", "value": 1, "raw": 1, "base": 1, "by_supplier": []}
        self.assertEqual(svc.suppliers_on_time({"asOf": "2026-12-11", "basis": "requested"})["product_kpi"]["name"], "N")
        self.assertEqual(seen, ["requested"])
        svc.kpi_source = lambda basis: 1 / 0
        self.assertIsNone(svc.suppliers_on_time({"asOf": "2026-12-11"})["product_kpi"])
        self.assertEqual(svc.dispatch("GET", "/api/meta", {})[1]["contract_version"], "2.3")

    def test_page_has_the_proof_line_with_an_id_and_hides_it_without_data(self):
        js = read("ui/app.js")
        self.assertIn('id: "product-kpi-line"', js)
        self.assertIn("The product rounds up to a whole number; this page shows one decimal.", js)
        self.assertIn("if (!k || ", js)
        self.assertIn("productKpiLine(d.product_kpi, d, days)", js)
        self.assertIn("product_kpi", read("ui/API-CONTRACT.md"))
        self.assertEqual(read("ui/API-CONTRACT.md"), read("docs/API-CONTRACT.md"))


@unittest.skipUnless(datadir.data_dir(), "real dataset not found")
class WindowCoverage(unittest.TestCase):
    def answer(self, basis):
        be = MemoryBackend.from_csv_dir(datadir.data_dir(), os.path.join(ROOT, "data", "own"),
                                        os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json"))
        svc = Service(be, Settings(as_of=date(2026, 12, 11)).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
        return svc.suppliers_on_time({"asOf": "2026-12-11", "basis": basis})

    def test_committed_window_holds_every_delivery(self):
        a = self.answer("committed")
        self.assertEqual((a["window_deliveries"], a["all_deliveries"], a["covers_all"]), (1667, 1667, True))

    def test_requested_window_holds_1645_of_1667_and_must_not_say_all_of_it(self):
        a = self.answer("requested")
        self.assertEqual((a["window_deliveries"], a["all_deliveries"], a["covers_all"]), (1645, 1667, False))
        self.assertEqual(sum(r["deliveries"] for r in a["suppliers"]), 1645)

    def test_page_decides_the_sentences_from_the_counts(self):
        js = read("ui/app.js")
        self.assertNotIn("has_earlier_period === false ? \" Every", js)
        self.assertIn("d.window_deliveries === d.all_deliveries", js)
        self.assertIn("delivered shipments have their", js)
        self.assertIn("This table covers the", js)
        self.assertIn('id: "product-kpi-line"', js)
        self.assertIn("last 14 days", js)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_page_functions_on_the_two_real_answers(self):
        out = {}
        for b in ("committed", "requested"):
            a = self.answer(b)
            out[b] = {k: a[k] for k in ("window_deliveries", "all_deliveries", "covers_all", "basis")}
        code = ("const a=require('./ui/app.js');const d=" + json.dumps(out) + ";"
                "console.log(JSON.stringify([a.coverageText(d.committed,30,'committed date'),a.coverageText(d.requested,30,'requested date')]))")
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, cwd=ROOT)
        c, q = json.loads(r.stdout)
        self.assertIn("so this is all of it", c)
        self.assertNotIn("all of it", q)
        self.assertIn("1,645 of 1,667 delivered shipments have their requested date inside these 30 days", q)


class HumidityGaps(unittest.TestCase):
    def rd(self, hours_pcts):
        from datetime import timedelta
        from core.humidity import Reading
        base = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)
        return [Reading(base + timedelta(hours=h), p, "live") for h, p in hours_pcts]

    def test_a_gap_longer_than_the_stale_limit_ends_the_spell_before_the_gap(self):
        from core.humidity import find_windows
        r = self.rd([(0, 85), (1, 90), (2, 88), (30, 86), (31, 92), (32, 60)])
        w = find_windows(r, 80, 70)
        self.assertEqual(len(w), 2)
        self.assertEqual(w[0].readings, 3)
        self.assertFalse(w[0].is_open)
        self.assertEqual(w[0].cleared_at, r[2].at)
        self.assertEqual(w[1].start, r[3].at)

    def test_a_short_gap_does_not_split_a_spell(self):
        from core.humidity import find_windows
        self.assertEqual(len(find_windows(self.rd([(0, 85), (1, 90), (3, 88), (4, 60)]), 80, 70)), 1)

    def test_live_call_asks_for_enough_past_days_to_cover_the_own_history(self):
        import json as _j
        cfg = _j.loads(read("config/product_assumptions.json"))
        self.assertGreaterEqual(cfg["weather"]["params"]["past_days"], 14)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_chart_breaks_the_line_and_counts_missing_hours(self):
        code = ("const a=require('./ui/app.js');const H=3600000;"
                "const t=[0,1,2,26,27].map(h=>h*H);"
                "console.log(JSON.stringify([a.missingHours(t),a.lineRuns(t.map(x=>({t:x,v:1}))).map(r=>r.length)]))")
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(json.loads(r.stdout), [23, [3, 2]])
        js = read("ui/app.js")
        self.assertIn("have no reading, so the line is broken there", js)


class IssueAge(unittest.TestCase):
    def test_humidity_issue_is_aged_from_the_spell_not_from_the_wall_clock(self):
        be = MemoryBackend({}, [])
        be.issue_rows = lambda: [
            {"uid": "rush-hum-20261124T060000Z", "description": "High humidity", "triggerObjectId": "RushHumidity",
             "status": "open", "recordCreatedTime": "2026-12-08T23:43:27.329Z"},
            {"uid": "other-1", "description": "Broken pallet", "triggerObjectId": "x", "status": "open",
             "recordCreatedTime": "2026-12-08T23:43:27.329Z"}]
        svc = Service(be, Settings(as_of=date(2026, 12, 11)).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
        issues = {i["id"]: i for i in svc.issues({})["issues"]}
        self.assertEqual(issues["rush-hum-20261124T060000Z"]["opened_at"], "2026-11-24 06:00:00")
        self.assertEqual(issues["other-1"]["opened_at"], "2026-12-08 23:43:27")


@unittest.skipUnless(datadir.data_dir(), "real dataset not found")
class RealData(unittest.TestCase):
    def test_every_delivery_is_inside_the_30_days_so_the_page_says_so(self):
        be = MemoryBackend.from_csv_dir(datadir.data_dir(), os.path.join(ROOT, "data", "own"),
                                        os.path.join(ROOT, "data", "recorded", "open-meteo-harrisburg.json"))
        svc = Service(be, Settings(as_of=date(2026, 12, 11)).validate(), clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc))
        a = svc.suppliers_on_time({"asOf": "2026-12-11"})
        self.assertIs(a["has_earlier_period"], False)
        rows = svc.suppliers_on_time({"asOf": "2026-12-11", "detail": "1"})["detail"]["suppliers"]
        self.assertEqual(sum(r["all_delivered"] for r in rows), sum(r["orders"] for r in rows))
        self.assertIn("so this is all of it", read("ui/app.js"))


class Favicon(unittest.TestCase):
    def test_page_declares_an_icon_so_the_browser_does_not_ask_for_favicon_ico(self):
        self.assertIn('<link rel="icon"', read("ui/index.html"))


class ReadmeMatchesTheEvidence(unittest.TestCase):
    def test_readme_has_no_stale_claims_or_placeholders(self):
        readme = read("README.md")
        for bad in ("never run", "NOT RUN YET", "Not yet run", "not yet run", "Screenshot placeholder", "OWNER", "TODO", "not yet seen from the running container"):
            self.assertNotIn(bad, readme, bad)
        import re
        self.assertIsNone(re.search(r"\d{3} (Python )?unit tests", readme), "a fixed test count")

    def test_readme_shows_the_six_screenshots_that_exist(self):
        readme = read("README.md")
        for name in ("dashboard-top", "actions", "suppliers", "next-lot", "humidity", "product-issues"):
            rel = "docs/img/%s.png" % name
            self.assertIn("](%s)" % rel, readme)
            with open(os.path.join(ROOT, rel), "rb") as f:
                self.assertEqual(f.read(4)[1:], b'PNG', rel)

    def test_readme_keeps_the_honest_limits_and_the_kpi_paragraph(self):
        readme = read("README.md")
        for word in ("IPM was not exercised", "not on other machines", "forecast", "994 of 1,667", "1,381 of 1,667", "rounds up"):
            self.assertIn(word, readme, word)

    def test_source_headers_no_longer_say_not_run(self):
        import glob
        for path in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True) + glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")):
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            if not os.path.isfile(path) or rel.startswith(("tests/", "data/", "docs/img")) or rel.endswith((".png", ".md", ".pyc", ".json", ".csv")):
                continue
            if rel in ("module.xml", ".github/workflows/shots.yml"):
                continue
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
            for bad in ("NOT RUN YET", "NOT COMPILED YET", "NOT YET RUN"):
                self.assertNotIn(bad, text, "%s in %s" % (bad, rel))
        self.assertIn("TRIED, DID NOT LOAD", read("FIRST-RUN-UNKNOWNS.md"))


class Licence(unittest.TestCase):
    def test_mit_licence_names_mruniverse_and_the_organisers_notice_stays_with_the_data(self):
        lic = read("LICENSE")
        self.assertTrue(lic.startswith("MIT License"))
        self.assertIn("Copyright (c) 2026 mruniverse", lic)
        self.assertIn("Permission is hereby granted, free of charge", lic)
        notice = read("data/organiser/NOTICE.txt")
        self.assertIn("InterSystems", notice)
        self.assertTrue(os.path.isdir(os.path.join(ROOT, "licenses")))


class IpmWorkflow(unittest.TestCase):
    def test_module_xml_is_well_formed_and_says_what_it_cannot_do(self):
        import xml.etree.ElementTree as ET
        root = ET.parse(os.path.join(ROOT, "module.xml")).getroot()
        self.assertEqual(root.find("./Document/Module/Name").text, "holiday-rush-desk")
        text = read("module.xml")
        self.assertNotIn("<CSPApplication", text)          # deprecated in IPM 0.10; the WebApplication form is used
        wa = root.find("./Document/Module/WebApplication")
        self.assertEqual((wa.get("Name"), wa.get("DispatchClass")), ("/rush", "Rush.API"))
        self.assertNotIn("<!--", text)                      # the file IPM loads carries no comments
        self.assertIn("what it cannot do", read("FIRST-RUN-UNKNOWNS.md"))

    def test_workflow_is_opt_in_and_does_not_touch_ci(self):
        wf = read(".github/workflows/ipm.yml")
        self.assertIn("workflow_dispatch", wf)
        self.assertIn('"module.xml"', wf)
        self.assertIn('"scripts/ci/ipm/**"', wf)
        self.assertIn("scripts/selfcheck.py", wf)
        self.assertIn("push_logs.sh ipm ipm", wf)
        self.assertNotIn("ipm", read(".github/workflows/ci.yml").lower().replace("shipment", ""))

    def test_ipm_release_is_pinned_with_a_sha256(self):
        import re
        run = read("scripts/ci/ipm/run.sh")
        self.assertIn("IPM_VERSION=0.10.11", run)
        self.assertRegex(run, r"IPM_SHA256=[0-9a-f]{64}")
        self.assertIn('"$got" != "$IPM_SHA256"', run)
        self.assertNotIn("latest", run.replace("latest version", ""))
        self.assertIn('OBJ.Load("/tmp/zpm.xml","ck")', read("scripts/ci/ipm/ipm-install.script"))
        self.assertIn('zpm "load /home/irisowner/app -v"', read("scripts/ci/ipm/ipm-load.script"))
        self.assertIn('zpm "list"', read("scripts/ci/ipm/ipm-list.script"))
        self.assertIn("04-ipm-list.txt", run)
        self.assertIn("00-module-xml.txt", run)
        self.assertIn("head -40", run)
        self.assertIn("ipm-load-copy.script", run)
        self.assertIn("00b-before-install.txt", run)
        self.assertIn("SKIPPED", run)
        self.assertIn("/tmp/hrd", read("scripts/ci/ipm/ipm-load-copy.script"))

    def test_readme_row_says_prepared_not_run(self):
        row = [l for l in read("README.md").splitlines() if l.startswith("| IPM package")][0]
        self.assertIn("Not claimed: tried, did not load", row)


if __name__ == "__main__":
    unittest.main()
