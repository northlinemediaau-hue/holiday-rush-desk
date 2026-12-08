"""setup/run_setup.py against a small fake product (a local web server). Layer 1: it proves the waiting, the
table-by-table load, the result lines and the exit code. It proves nothing about the real product."""
import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core import mapping

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class Fake(BaseHTTPRequestHandler):
    log = []
    meta_404_first = 2           # /rush/api/meta answers 404 this many times before it works
    bad_part = None              # a part whose load answers ok: false

    def log_message(self, *a):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Fake.log.append("GET " + self.path)
        if self.path.startswith("/api/SC/scdata"):
            return self._send(200, {"ok": True})
        if self.path == "/rush/api/meta":
            if Fake.meta_404_first > 0:
                Fake.meta_404_first -= 1
                return self._send(404, {"error": "no web application yet"})
            return self._send(200, {"app": "x"})
        self._send(404, {})

    def do_POST(self):
        Fake.log.append("POST " + self.path)
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        if self.path.startswith("/rush/api/admin/load?table="):
            part = self.path.split("=", 1)[1]
            if part == Fake.bad_part:
                return self._send(200, {"ok": False, "tables": [], "own": [], "failed": [{"table": part, "error": "boom"}]})
            row = {"table": part, "inserted": 3, "skipped_existing": 1, "rejected_count": 0}
            return self._send(200, {"ok": True, "tables": [row] if part not in ("own", "history") else [], "own": [], "failed": []})
        self._send(200, {"ok": True, "source": "recorded", "readings_added": 1, "windows_found": 1, "issues_created": [], "errors": []})


class RunSetup(unittest.TestCase):
    def setUp(self):
        Fake.log, Fake.meta_404_first, Fake.bad_part = [], 2, None
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["RUSH_BASE_URL"] = "http://127.0.0.1:%d" % self.srv.server_address[1]
        os.environ["RUSH_APP_DIR"] = ROOT
        os.environ["RUSH_DATA_DIR"] = os.path.join(self.tmp.name, "raw")
        sys.path.insert(0, ROOT)
        sys.modules.pop("setup.run_setup", None)
        spec = importlib.util.spec_from_file_location("run_setup_under_test", os.path.join(ROOT, "setup", "run_setup.py"))
        self.rs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.rs)
        self.rs.DATA = self.tmp.name
        self.rs.CFG["readiness"].update(poll_seconds=0.05, timeout_seconds=20)
        self.rs.kpis = lambda: self.rs.step("register KPIs", True)
        self.rs.selfcheck = lambda: self.rs.step("self check", True)

    def tearDown(self):
        self.srv.shutdown()
        self.tmp.cleanup()
        for k in ("RUSH_BASE_URL", "RUSH_APP_DIR", "RUSH_DATA_DIR"):
            os.environ.pop(k, None)

    def run_main(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.rs.main()
        return code, out.getvalue()

    def test_waits_for_the_web_application_not_only_the_product(self):
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        metas = [l for l in Fake.log if l == "GET /rush/api/meta"]
        self.assertEqual(len(metas), 3)                       # two 404s, then 200
        first_load = next(i for i, l in enumerate(Fake.log) if l.startswith("POST /rush/api/admin/load"))
        self.assertGreater(first_load, max(i for i, l in enumerate(Fake.log) if l == "GET /rush/api/meta"))

    def test_the_load_is_one_request_per_table(self):
        code, out = self.run_main()
        loads = [l for l in Fake.log if l.startswith("POST /rush/api/admin/load")]
        want = ["POST /rush/api/admin/load?table=" + p for p in [t.sco_table for t in mapping.TABLES] + ["own", "history"]]
        self.assertEqual(loads, want)
        with open(os.path.join(self.tmp.name, "load-report.json"), encoding="utf-8") as f:
            self.assertTrue(json.load(f)["ok"])

    def test_all_good_prints_setup_complete_and_exits_0(self):
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("SETUP COMPLETE", out.splitlines()[-2])
        self.assertNotIn("WITH FAILURES", out)

    def test_a_failed_later_step_gives_complete_with_failures_and_exit_1(self):
        self.rs.selfcheck = lambda: self.rs.step("self check", False, "see lines above")
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("SETUP COMPLETE WITH FAILURES: self check", out)

    def test_a_part_that_fails_to_load_is_reported_and_setup_does_not_say_complete(self):
        Fake.bad_part = "own"
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  load dataset into the product", out)
        self.assertNotIn("SETUP COMPLETE\n", out)


if __name__ == "__main__":
    unittest.main()
