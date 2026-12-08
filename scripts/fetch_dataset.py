#!/usr/bin/env python3
"""Fetches the organiser's dataset at the pinned commit and checks every file's size and SHA-256.

usage: python scripts/fetch_dataset.py [target folder]     (default: .cache/dataset)

The same 17 files are bundled in data/organiser (MIT licence, see data/organiser/NOTICE.txt). A file is taken from
there first, so no network is needed. Only a file that is missing or does not match is fetched, with the standard
library's default HTTP client. Files already in the target that match are not touched.
The dataset is MIT licensed, Copyright (c) 2026 InterSystems Corporation (see licenses/).
"""
import os
import sys
import urllib.request

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
from core import dataset          # noqa: E402


BUNDLED = os.path.join(ROOT, "data", "organiser")


def fetch_all(target: str, cfg=None, opener=None, log=print, bundled=BUNDLED) -> list:
    """Return a list of problems (empty when every file is present and correct)."""
    cfg = cfg or dataset.load_config()
    os.makedirs(target, exist_ok=True)
    problems = []
    for name in cfg["files"]:
        path = os.path.join(target, name)
        if os.path.exists(path):
            with open(path, "rb") as f:
                if dataset.check_bytes(cfg, name, f.read()) is None:
                    log("ok (already there) " + name)
                    continue
        local = os.path.join(bundled, name) if bundled else None
        if local and os.path.exists(local) and os.path.abspath(local) != os.path.abspath(path):
            with open(local, "rb") as f:
                data = f.read()
            if dataset.check_bytes(cfg, name, data) is None:
                with open(path, "wb") as f:
                    f.write(data)
                log("copied from the bundled files " + name)
                continue
        try:
            with (opener or urllib.request.urlopen)(dataset.url_for(cfg, name), timeout=60) as r:
                data = r.read()
        except Exception as exc:
            problems.append("%s: could not fetch (%s: %s)" % (name, type(exc).__name__, exc))
            continue
        bad = dataset.check_bytes(cfg, name, data)
        if bad:
            problems.append(bad)
            continue
        with open(path, "wb") as f:
            f.write(data)
        log("fetched and verified " + name)
    return problems


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, ".cache", "dataset")
    probs = fetch_all(target)
    for p in probs:
        print("PROBLEM " + p)
    sys.exit(1 if probs else 0)
