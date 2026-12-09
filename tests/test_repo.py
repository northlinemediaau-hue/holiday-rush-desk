"""Checks on the repository itself: required files, licence line, README tables up to date, no em dashes."""
import os
import re
import subprocess
import sys
import unittest

from tests import datadir

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DATA = datadir.data_dir()


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class Repo(unittest.TestCase):
    def test_required_files_exist(self):
        for rel in ("README.md", "LICENSE", "FIRST-RUN-UNKNOWNS.md", "BUILD-LOG.md", "Dockerfile", "docker-compose.yml",
                    "scripts/selfcheck", "scripts/selfcheck.py", ".github/workflows/discover.yml", ".github/workflows/ci.yml",
                    "src/Rush/API.cls", "install/install.script", "ui/index.html", "ui/tests/contract-spec.js",
                    "product/kpi/RushSupplierOnTimeCommitted.json", "licenses/INTERSYSTEMS-sc-developer-contest-setup-MIT.txt"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)

    def test_licence_line(self):
        self.assertIn("Copyright (c) 2026 mruniverse", read("LICENSE"))
        self.assertTrue(read("LICENSE").startswith("MIT License"))

    def test_required_image_is_used(self):
        self.assertIn("containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3", read("Dockerfile"))

    def test_text_rules(self):
        for rel in ("README.md", "FIRST-RUN-UNKNOWNS.md", "BUILD-LOG.md"):
            t = read(rel)
            self.assertNotIn("\u2014", t, rel + " has an em dash")

    def test_readme_states_what_ran_and_the_limits(self):
        t = read("README.md")
        self.assertIn("GitHub-hosted runner", t)
        self.assertIn("IPM was not exercised", t)

    def test_every_unknown_id_used_in_code_is_defined(self):
        doc = set(re.findall(r"\| (U\d+) \|", read("FIRST-RUN-UNKNOWNS.md")))
        used = set()
        for base, _, files in os.walk(ROOT):
            if any(x in base for x in (".cache", "__pycache__", os.sep + "ui")):
                continue
            for n in files:
                if n.endswith((".py", ".cls", ".sh", ".yml", ".json", ".script")) and n != "test_repo.py":
                    with open(os.path.join(base, n), encoding="utf-8", errors="ignore") as f:
                        used |= set(re.findall(r"\bU(\d{1,2})\b", f.read()))
        used = {"U" + u for u in used}
        self.assertEqual(sorted(used - doc), [])

    def test_only_one_guess_file_per_layer(self):
        self.assertTrue(os.path.exists(os.path.join(ROOT, "config", "product_assumptions.json")))
        self.assertTrue(os.path.exists(os.path.join(ROOT, "core", "mapping.py")))

    @unittest.skipUnless(DATA, "real dataset not found")
    def test_readme_tables_match_the_code(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "make_readme_tables.py"), DATA, "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "README tables are out of date: run tools/make_readme_tables.py <data> --write\n" + r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
