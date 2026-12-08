"""Where the organiser's real CSV files are, for tests that need them.

Order: environment variable RUSH_TEST_DATA, then ./.cache/dataset (scripts/fetch_dataset puts it there), then
data/organiser (the 17 files bundled in the repository, MIT licence). With the bundled files the real-data tests
never skip. If all three are gone, they are skipped and a loud last line says how many (tests/__init__.py).
Files may be named X.csv or dataset__X.csv.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def data_dir():
    for cand in (os.environ.get("RUSH_TEST_DATA"), os.path.join(HERE, "..", ".cache", "dataset"),
                 os.path.join(HERE, "..", "data", "organiser")):
        if cand and os.path.isdir(cand) and any(n.endswith("purchaseOrders.csv") for n in os.listdir(cand)):
            return os.path.normpath(cand)
    return None


def read_text(folder, name):
    for cand in (name + ".csv", "dataset__" + name + ".csv"):
        p = os.path.join(folder, cand)
        if os.path.exists(p):
            with open(p, encoding="utf-8-sig", newline="") as f:
                return f.read()
    raise FileNotFoundError(name)
