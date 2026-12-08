"""Makes skipped real-data checks impossible to miss.

A plain `python -m unittest discover` prints "OK (skipped=N)" in small type. This hook counts the tests that were
skipped because the organiser's data was not found and prints one loud last line on stderr when the run ends.
"""
import atexit
import sys
import unittest

_skipped = []
_orig = unittest.TestResult.addSkip


def _count(self, test, reason):
    if "real dataset" in str(reason):
        _skipped.append(str(test))
    return _orig(self, test, reason)


unittest.TestResult.addSkip = _count


@atexit.register
def _say():
    if _skipped:
        sys.stderr.write("\n%d REAL-DATA CHECKS SKIPPED: run scripts/fetch_dataset (or set RUSH_TEST_DATA)\n" % len(_skipped))
        sys.stderr.flush()
