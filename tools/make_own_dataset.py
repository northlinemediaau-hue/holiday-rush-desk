#!/usr/bin/env python3
"""Writes the project's OWN dataset into data/own/. Seeded, so two runs give identical files.

GENERATED, NOT MEASURED. Nothing here is a real reading or a real lot. The files say so.

  humidity_history.csv   hourly relative humidity for the warehouse, 20 Nov to 4 Dec 2026 (UTC).
                         It fills the time before the recorded Open-Meteo file begins (5 Dec).
                         Two storm spells are planted so the history holds known high-humidity windows.
  demo_products.csv      two demo items (organiser's products.csv headers)
  demo_lots.csv          inventory lots with chosen expiry dates around the 21-day line
                         (organiser's productInventory.csv headers). Lot ids start with "demo-".

The app loads all three (setup step "own dataset"). See README, "Own dataset".
"""
import csv
import math
import os
import random
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "data", "own"))
SEED = 20261209
START = datetime(2026, 11, 20, 0)
END = datetime(2026, 12, 4, 23)      # the recorded file starts at 2026-12-05 00:00
# (centre hour counted from START, half width in hours, extra percent): two storms
STORMS = ((4 * 24 + 6, 14, 34), (11 * 24 + 2, 20, 38))


def humidity_rows():
    rnd = random.Random(SEED)
    rows = []
    t = START
    while t <= END:
        h = (t - START).total_seconds() / 3600.0
        v = 54 + 9 * math.sin(2 * math.pi * (t.hour - 4) / 24.0) + rnd.gauss(0, 2.0)
        for centre, width, extra in STORMS:
            v += extra * math.exp(-(((h - centre) / width) ** 2))
        if h > (END - START).total_seconds() / 3600.0 - 12:      # end dry, so a window cannot run into the recorded file
            v = min(v, 58.0)
        rows.append((t.strftime("%Y-%m-%d %H:%M:%S"), int(round(max(25.0, min(99.0, v))))))
        t += timedelta(hours=1)
    return rows


DEMO_PRODUCTS = [
    ["DEMO-EDGE", "Demo item: lots around the 21-day line (generated)", "Part", "", "", "", ""],
    ["DEMO-EMPTY", "Demo item: nothing can ship (generated)", "Part", "", "", "", ""],
]

# id, quantity, expiry. Relative to 11 Dec 2026: -1, 0, +20, +21, +22 (zero stock), +22, +22 (same instant), +66
DEMO_LOTS = [
    ["demo-edge-01", "LOC-WARE-001", "DEMO-EDGE", "40", "Each", "2026-12-10 10:00:00"],
    ["demo-edge-02", "LOC-WARE-001", "DEMO-EDGE", "25", "Each", "2026-12-11 17:00:00"],
    ["demo-edge-03", "LOC-WARE-001", "DEMO-EDGE", "60", "Each", "2026-12-31 09:00:00"],
    ["demo-edge-04", "LOC-WARE-001", "DEMO-EDGE", "70", "Each", "2027-01-01 11:05:00"],
    ["demo-edge-05", "LOC-WARE-001", "DEMO-EDGE", "0", "Each", "2027-01-02 07:00:00"],
    ["demo-edge-06", "LOC-WARE-001", "DEMO-EDGE", "80", "Each", "2027-01-02 15:30:00"],
    ["demo-edge-07", "LOC-WARE-001", "DEMO-EDGE", "90", "Each", "2027-01-02 15:30:00"],
    ["demo-edge-08", "LOC-WARE-001", "DEMO-EDGE", "50", "Each", "2027-02-15 12:00:00"],
    ["demo-empty-01", "LOC-WARE-001", "DEMO-EMPTY", "30", "Each", "2026-12-01 08:00:00"],
    ["demo-empty-02", "LOC-WARE-001", "DEMO-EMPTY", "20", "Each", "2026-12-15 08:00:00"],
]


def _write(name, header, rows):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def build():
    return {
        "humidity_history.csv": (["time_utc", "relative_humidity_pct", "source"], [list(r) + ["generated"] for r in humidity_rows()]),
        "demo_products.csv": (["ID", "Name", "Type", "Brand", "Category", "Family", "ImageUrl"], DEMO_PRODUCTS),
        "demo_lots.csv": (["id", "LocationId", "ProductId", "Quantity", "UoM", "ExpirationDate"], DEMO_LOTS),
    }


def main():
    for name, (header, rows) in build().items():
        _write(name, header, rows)
        print("wrote", name, len(rows), "rows")


if __name__ == "__main__":
    main()
