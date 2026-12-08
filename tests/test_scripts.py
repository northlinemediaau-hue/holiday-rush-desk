import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

from core import dataset
from tests import datadir

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DATA = datadir.data_dir()


class FetchDataset(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, ROOT)
        from scripts import fetch_dataset
        self.fd = fetch_dataset

    def test_bad_bytes_are_refused_and_not_written(self):
        class R:
            def __init__(self, b): self.b = b
            def read(self): return self.b
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with tempfile.TemporaryDirectory() as d:
            probs = self.fd.fetch_all(d, opener=lambda url, timeout: R(b"nope"), log=lambda m: None, bundled=None)
            self.assertEqual(len(probs), len(dataset.load_config()["files"]))
            self.assertEqual(os.listdir(d), [])

    def test_urls_use_the_pinned_commit(self):
        cfg = dataset.load_config()
        self.assertIn(cfg["commit"], dataset.url_for(cfg, "suppliers.csv"))
        self.assertEqual(len(cfg["commit"]), 40)

    def test_bundled_files_are_complete_and_match_the_pinned_hashes(self):
        cfg = dataset.load_config()
        for name in cfg["files"]:
            with open(os.path.join(ROOT, "data", "organiser", name), "rb") as f:
                self.assertIsNone(dataset.check_bytes(cfg, name, f.read()), name)

    def test_setup_needs_no_network_when_the_bundled_files_are_there(self):
        def boom(url, timeout):
            raise AssertionError("must not fetch")
        with tempfile.TemporaryDirectory() as d:
            probs = self.fd.fetch_all(d, opener=boom, log=lambda m: None)
            self.assertEqual(probs, [])
            self.assertEqual(len(os.listdir(d)), len(dataset.load_config()["files"]))

    def test_a_damaged_bundled_file_is_not_used(self):
        class R:
            def __init__(self, b): self.b = b
            def read(self): return self.b
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with tempfile.TemporaryDirectory() as b, tempfile.TemporaryDirectory() as d:
            with open(os.path.join(b, "suppliers.csv"), "wb") as f:
                f.write(b"damaged")
            probs = self.fd.fetch_all(d, opener=lambda url, timeout: R(b"nope"), log=lambda m: None, bundled=b)
            self.assertTrue(any(p.startswith("suppliers.csv") for p in probs))
            self.assertNotIn("suppliers.csv", os.listdir(d))

    @unittest.skipUnless(DATA, "real dataset not found")
    def test_good_files_are_kept_without_fetching(self):
        def boom(url, timeout):
            raise AssertionError("must not fetch")
        probs = []
        with tempfile.TemporaryDirectory() as d:
            for name in dataset.load_config()["files"]:
                src = os.path.join(DATA, name)
                if not os.path.exists(src):
                    src = os.path.join(DATA, "dataset__" + name)
                with open(src, "rb") as a, open(os.path.join(d, name), "wb") as b:
                    b.write(a.read())
            probs = self.fd.fetch_all(d, opener=boom, log=lambda m: None, bundled=None)
        self.assertEqual(probs, [])


@unittest.skipUnless(DATA, "real dataset not found")
class SelfCheck(unittest.TestCase):
    def test_local_run_passes_and_says_what_it_skipped(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts", "selfcheck.py"), "--local", DATA],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RESULT: PASS (0 failed)", r.stdout)
        self.assertIn("SKIP", r.stdout)
        self.assertNotIn("FAIL ", r.stdout)

    def test_selfcheck_fails_when_the_answer_is_wrong(self):
        sys.path.insert(0, ROOT)
        from scripts import selfcheck
        rep = selfcheck.Report()
        rep.check("t", "x", 1, 2)
        self.assertEqual(rep.fail, 1)
        self.assertTrue(rep.lines[0].startswith("FAIL"))
        self.assertIn("expected 1", rep.lines[0])

    def test_fail_line_shows_up_to_600_characters_of_the_actual_text(self):
        sys.path.insert(0, ROOT)
        from scripts import selfcheck
        rep = selfcheck.Report()
        long_text = "x" * 590
        rep.check("t", "long", "short", long_text)
        self.assertIn(long_text, rep.lines[0])
        rep.check("t", "longer", "short", "y" * 900)
        self.assertLessEqual(rep.lines[1].split("actual ", 1)[1].count("y"), 600)
        self.assertTrue(rep.lines[1].endswith("..."))
        rep.check("t", "pass", "z" * 300, "z" * 300)     # a PASS line stays short
        self.assertLess(len(rep.lines[2]), 400)


if __name__ == "__main__":
    unittest.main()
