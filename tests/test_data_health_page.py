"""The "Data health" section of the page, its docs, and the self check for the new endpoint (idea DPI-I-772)."""
import os
import re
import shutil
import subprocess
import unittest
from datetime import date, datetime, timezone

from bridge import errorlog
from bridge.backend import MemoryBackend
from bridge.service import Service
from core.settings import Settings

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def answer(with_errors):
    be = MemoryBackend()
    if with_errors:
        errorlog.record(be, "load", "Supplier", [{"source": "load", "step": "Supplier", "message": "no key value", "ref": "line 3"}] * 4,
                        {"rows_in_file": 9, "inserted": 5, "skipped_existing": 0, "refused": 4}, NOW)
    errorlog.record(be, "humidity", "job", [], {"readings_added": 1, "issues_created": 1}, NOW)
    return Service(be, Settings(as_of=date(2026, 12, 9)).validate(), clock=lambda: NOW).dispatch("GET", "/api/health/errors", {})[1]


class Page(unittest.TestCase):
    def test_the_page_loads_the_script_and_the_sync_script_adds_it_back(self):
        self.assertIn('<script src="data-health.js"', read("ui/index.html"))
        self.assertIn("data-health.js", read("scripts/sync_ui.sh"))
        self.assertTrue(os.path.exists(os.path.join(ROOT, "ui", "data-health.js")))

    def test_the_script_reads_the_endpoint_and_never_writes_markup_from_data(self):
        js = read("ui/data-health.js")
        self.assertIn("/api/health/errors", js)
        self.assertNotIn("innerHTML", js)
        self.assertNotRegex(js, r"(?i)demo|sample|fake")
        self.assertIn('"Data health"', js)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script_is_valid_javascript(self):
        r = subprocess.run(["node", "--check", os.path.join(ROOT, "ui", "data-health.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_server_gives_the_page_what_it_reads(self):
        for a in (answer(False), answer(True)):
            for k in ("summary", "total_errors", "groups", "tell_admin", "capped", "last_load", "last_humidity_run"):
                self.assertIn(k, a)
            for g in a["groups"]:
                for k in ("cause", "count", "share_pct", "sources", "tables", "example"):
                    self.assertIn(k, g)
        js = read("ui/data-health.js")
        for k in ("summary", "total_errors", "groups", "tell_admin", "capped", "last_load", "last_humidity_run", "rows_read", "rows_refused",
                  "share_pct", "cause", "example"):
            self.assertIn(k, js)


class Docs(unittest.TestCase):
    def test_every_field_of_the_answer_is_in_the_contract_text_and_both_copies_agree(self):
        doc = read("docs/API-CONTRACT.md")
        self.assertEqual(doc, read("ui/API-CONTRACT.md"))
        section = doc.split("## GET /api/health/errors")[1]
        a = answer(True)
        names = set(a) | set(a["last_load"]) | set(a["last_humidity_run"]) | set(a["groups"][0])
        for n in names:
            self.assertIn("`%s`" % n, section, n)

    def test_the_contract_spec_names_the_same_fields_as_the_answer(self):
        spec = read("ui/tests/contract-spec.js")
        block = spec.split("health_errors: {")[1].split("  error: {")[0]
        a = answer(True)
        for n in set(a) | set(a["last_load"]) | set(a["last_humidity_run"]) | set(a["groups"][0]):
            self.assertRegex(block, r"\b%s:" % n)
        self.assertIn("health_errors: '/api/health/errors", spec)


class SelfCheck(unittest.TestCase):
    def setUp(self):
        from scripts import selfcheck
        self.p = selfcheck.health_problems

    def test_an_answer_with_and_without_failures_passes(self):
        self.assertEqual(self.p(answer(False)), [])
        self.assertEqual(self.p(answer(True)), [])

    def test_a_wrong_answer_fails(self):
        a = answer(True)
        a["total_errors"] += 1
        self.assertTrue(self.p(a))
        a = answer(True)
        del a["groups"]
        self.assertTrue(self.p(a))
        a = answer(True)
        a["groups"][0]["tables"][0]["count"] += 1
        self.assertTrue(self.p(a))
        self.assertTrue(self.p("nope"))

    def test_the_check_is_part_of_the_run(self):
        self.assertIn("/health/errors", read("scripts/selfcheck.py"))


if __name__ == "__main__":
    unittest.main()
