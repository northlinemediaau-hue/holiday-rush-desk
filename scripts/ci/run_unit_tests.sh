#!/bin/sh
# Fetch the pinned dataset, then run all Python tests. Used by ci.yml and usable by hand.
set -e
cd "$(dirname "$0")/../.."
python3 scripts/fetch_dataset.py
python3 -I -m unittest discover -s tests -t . -v
