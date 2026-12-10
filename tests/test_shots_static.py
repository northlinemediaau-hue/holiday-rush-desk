"""Static checks of the screenshot workflow. Nothing is run: no browser, no product."""
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class ShotsStatic(unittest.TestCase):
    def setUp(self):
        self.wf = read(".github", "workflows", "shots.yml")
        self.js = read("scripts", "ci", "shots", "capture.js")

    def test_workflow_text(self):
        self.assertRegex(self.wf, r"(?m)^name: shots$")
        self.assertIn("workflow_dispatch:", self.wf)
        self.assertIn("scripts/ci/shots/**", self.wf)
        self.assertIn(".github/workflows/shots.yml", self.wf)
        self.assertNotIn("\t", self.wf)
        self.assertRegex(self.wf, r"playwright-core@\d+\.\d+\.\d+")
        # the push step runs even after a failure
        m = re.search(r"- name: Push the result to ci-logs\n(.*?)(?=\n      - name:|\Z)", self.wf, re.S)
        self.assertIsNotNone(m)
        self.assertIn("if: always()", m.group(1))
        self.assertIn("push_logs.sh shots-out shots", m.group(1))

    def test_yaml_parses_if_available(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("yaml is not installed; text checks only")
        doc = yaml.safe_load(self.wf)
        self.assertIn("shots", doc["jobs"])

    def test_files_named_by_the_workflow_exist(self):
        for rel in re.findall(r"(?:sh|node|python3) (scripts/[\w./-]+)", self.wf):
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "docker-compose.yml")))
        self.assertTrue(os.path.exists(os.path.join(ROOT, "scripts", "ci", "shots", "README.md")))

    def test_stack_steps_match_ci(self):
        ci = read(".github", "workflows", "ci.yml")
        for line in ("chmod -R a+rwX webgateway", "docker compose up -d --build", "docker compose logs setup | tee logs/setup.txt",
                     "python3 scripts/selfcheck.py 2>&1 | tee logs/selfcheck.txt"):
            self.assertIn(line, ci)
            self.assertIn(line, self.wf)

    def test_capture_script_syntax(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        r = subprocess.run([node, "--check", os.path.join(ROOT, "scripts", "ci", "shots", "capture.js")], capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_selectors_exist_in_the_page(self):
        html = read("ui", "index.html")
        app = read("ui", "app.js") + read("ui", "data-health.js")      # both scripts build the page
        ids = set(re.findall(r"#([A-Za-z][\w-]*)", self.js))
        for i in ids:
            self.assertTrue('id="%s"' % i in html or '"%s"' % i in app, "id #%s is not in index.html or app.js" % i)
        classes = set(re.findall(r"(?<=[ ,\"'])\.([a-z][\w-]*)", " ".join(re.findall(r'"([^"\n]*[#.][^"\n]*)"', self.js))))
        for c in classes:
            if c in ("png", "json", "txt", "js", "ci", "html"):
                continue
            self.assertTrue(('class="%s' % c) in html or ('"%s' % c) in app or (" %s" % c) in app or ("%s " % c) in html, "class .%s not found" % c)
        for name in ("tile-v", "sales-head", "revlist", "hum-now", "issue-list", "answer", "state-error", "state-empty", "raw", "strip", "pair"):
            self.assertIn(name, html + app)
        self.assertIn('name="basis"', html)
        self.assertIn('value="requested"', html)
        self.assertIn('value="committed"', html)
        self.assertIn('value="late_days:desc"', html)

    def test_every_numbered_shot_is_named(self):
        for f in ("01-dashboard-full.png", "02-action-list.png", "03-why-this-order.png", "04-supplier-on-time.png", "05-next-lot-PART004.png",
                  "06-next-lot-DEMO-EDGE.png", "07-humidity.png", "08a-expiry-and-tiles.png", "09-phone-390.png", "10-product-issues.json",
                  "10-product-issues-table.png"):
            self.assertIn(f, self.js)


if __name__ == "__main__":
    unittest.main()
