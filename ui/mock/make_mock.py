#!/usr/bin/env python3
# MIT License. Copyright (c) 2026 mruniverse
#
# Writes the mock files for the CrunchCo dashboard into this folder.
# ALL NAMES AND NUMBERS HERE ARE INVENTED. No real company, supplier,
# product, lot or weather reading is described. The shape (codes such as
# SUP-0001 and PART001, UUID lot ids, naive timestamps) follows the
# contract in API-CONTRACT.md, nothing more.
#
# Usage:   python make_mock.py
# It is deterministic: a fixed random seed and a fixed base date.
# The page moves every date in the mock so that "today" is the day
# you open it (see app.js, shiftDates). So the data never looks stale.
#
# Files written (all in this folder):
#   meta.json, actions.json, suppliers_on_time.json, lots.json,
#   lots_next.json, expiry_summary.json, sales_late.json,
#   revenue_by_product.json, humidity.json, issues.json   one per endpoint
#     (suppliers_on_time.json holds both bases, lots*.json one entry per item)
#   shipments.json                                        raw supply shipments
#   mock-data.js                                          all of the above in
#                                                         one script, so
#                                                         index.html works
#                                                         when opened from disk.

import json
import math
import os
import random
import uuid
from datetime import date, datetime, timedelta, timezone

BASE = date(2026, 12, 9)  # the day the mock was made; the page shifts from here
random.seed(20261209)
OUT = os.path.dirname(os.path.abspath(__file__))

RULES = {
    "shelf_cutoff_days": 21,
    "humidity_threshold_pct": 70,
    "on_time_target_pct": 90,
    "min_deliveries": 5,
    "period_days": 30,
    "max_actions": 5,
    "humidity_clear_pct": 60,
}
CUTOFF = RULES["shelf_cutoff_days"]
WAREHOUSE = "LOC-WARE-001, Harrisburg PA"


def iso(d):
    return d.isoformat()


def ts(d, hour=0, minute=0):
    """Naive timestamp, like the real data: no T, no zone."""
    return "%s %02d:%02d:00" % (d.isoformat(), hour, minute)


def n(x):
    return "{:,}".format(int(x))


def pl(x, one, many=None):
    return "%d %s" % (x, one if x == 1 else (many or one + "s"))


def pct(a, b):
    return None if b == 0 else round(a * 100.0 / b, 1)


def uid():
    return str(uuid.UUID(int=random.getrandbits(128), version=4))


# ---------------------------------------------------------------- suppliers
# id, name, deliveries previous period, this period, late share previous,
# late share this, how many days later the requested date is than the
# committed date (a range)
SUPPLIERS = [
    ("SUP-0001", "Maple Lane Candy Co.", 24, 26, 0.30, 0.58, (2, 6)),
    ("SUP-0002", "Brightwater Bakery Supply", 22, 24, 0.50, 0.40, (0, 2)),
    ("SUP-0003", "Stonebridge Cocoa Works", 20, 22, 0.30, 0.27, (2, 6)),
    ("SUP-0004", "Hillcrest Nut Growers", 19, 21, 0.35, 0.38, (2, 6)),
    ("SUP-0005", "Fieldstone Snack Foods", 21, 23, 0.48, 0.52, (0, 1)),
    ("SUP-0006", "Harborline Packaging", 4, 3, 0.25, 0.33, (3, 6)),
]


def make_shipments():
    ships = []
    k = [0]

    def add(sid, committed, requested, delivered, qty):
        k[0] += 1
        ships.append({
            "shipment_id": "SHP-%05d" % (30000 + k[0]),
            "supplier_id": sid,
            "committed_date": iso(committed),
            "requested_date": iso(requested),
            "delivered_date": iso(delivered) if delivered else None,
            "qty": qty,
        })

    for sid, _name, n_prev, n_cur, lp, lc, req in SUPPLIERS:
        for count, late_share, lo, hi in ((n_prev, lp, 30, 59), (n_cur, lc, 3, 29)):
            n_late = int(round(count * late_share))
            late_idx = set(random.sample(range(count), n_late))
            ks = random.sample(range(lo, hi + 1), count)
            for i, back in enumerate(ks):
                committed = BASE - timedelta(days=back)
                requested = committed + timedelta(days=random.randint(*req))
                delta = random.randint(1, 7) if i in late_idx else -random.randint(0, 3)
                delivered = committed + timedelta(days=delta)
                if delivered > BASE:
                    delivered = None  # still in transit
                add(sid, committed, requested, delivered, random.randrange(100, 3001, 50))
        # shipments on the road that are not due yet
        for _ in range(3 if sid != "SUP-0006" else 1):
            committed = BASE + timedelta(days=random.randint(1, 12))
            add(sid, committed, committed + timedelta(days=random.randint(*req)), None, random.randrange(100, 3001, 50))
    ships.sort(key=lambda s: s["shipment_id"])
    return ships


def promised(s, basis):
    return date.fromisoformat(s["committed_date"] if basis == "committed" else s["requested_date"])


def window_stats(ships, sid, basis, lo, hi):
    on_time = late = late_days = 0
    for s in ships:
        if s["supplier_id"] != sid or not s["delivered_date"]:
            continue
        p = promised(s, basis)
        back = (BASE - p).days
        if not (lo <= back <= hi):
            continue
        d = (date.fromisoformat(s["delivered_date"]) - p).days
        if d <= 0:
            on_time += 1
        else:
            late += 1
            late_days += d
    return on_time, late, late_days


def late_so_far(ships, sid, basis):
    return sum(1 for s in ships if s["supplier_id"] == sid and not s["delivered_date"] and promised(s, basis) < BASE)


BASIS_LABEL = {
    "committed": "the supplier's committed date",
    "requested": "the date Sam requested",
}


def make_suppliers(ships, basis):
    rows = []
    for sid, name, *_rest in SUPPLIERS:
        ot, lt, ld = window_stats(ships, sid, basis, 0, 29)
        pot, plt, _ = window_stats(ships, sid, basis, 30, 59)
        rows.append({
            "id": sid, "name": name,
            "deliveries": ot + lt, "on_time": ot, "late": lt,
            "on_time_pct": pct(ot, ot + lt), "late_days": ld,
            "late_so_far": late_so_far(ships, sid, basis),
            "prev_deliveries": pot + plt, "prev_on_time_pct": pct(pot, pot + plt),
        })
    import math
    raw, base = sum(r["on_time"] for r in rows), sum(r["deliveries"] for r in rows)
    kpi = {"name": "RushSupplierOnTime" + basis.capitalize(), "value": math.ceil(raw * 100.0 / base), "raw": raw, "base": base,
           "by_supplier": [{"name": r["name"], "value": math.ceil(r["on_time"] * 100.0 / r["deliveries"]), "raw": r["on_time"], "base": r["deliveries"]}
                           for r in rows if r["deliveries"]]}      # a fixed sample: the product rounds up to a whole number
    return {
        "as_of": iso(BASE), "basis": basis, "basis_label": BASIS_LABEL[basis],
        "period_days": RULES["period_days"], "min_deliveries": RULES["min_deliveries"],
        "target_pct": RULES["on_time_target_pct"], "has_earlier_period": True, "suppliers": rows, "window_deliveries": base,
        "all_deliveries": base, "covers_all": True, "product_kpi": kpi,
    }


# -------------------------------------------------------------------- items
# id, name, humidity sensitive
PARTS = [
    ("PART001", "Salted peanuts, bulk", False),
    ("PART002", "Roasted almonds, bulk", False),
    ("PART003", "Milk chocolate chips", True),
    ("PART004", "Dark chocolate chunks", True),
    ("PART005", "Pretzel sticks", True),
    ("PART006", "Caramel bits", True),
    ("PART007", "Popcorn kernels", False),
    ("PART008", "Cheddar seasoning", True),
    ("PART009", "Sea salt flakes", False),
    ("PART010", "Cinnamon sugar mix", False),
    ("PART011", "Dried cranberries", False),
    ("PART012", "Rice cracker sheets", True),
    ("PART013", "Wheat cracker dough", True),
    ("PART014", "Honey glaze", False),
    ("PART015", "Maple syrup drums", False),
    ("PART016", "Toffee pieces", True),
]
PRODUCTS = [
    ("PROD001", "Holiday snack basket, small"),
    ("PROD002", "Holiday snack basket, medium"),
    ("PROD003", "Holiday snack basket, large"),
    ("PROD004", "Movie night box"),
    ("PROD005", "Sweet and salty duo"),
    ("PROD006", "Chocolate lovers tin"),
    ("PROD007", "Party crunch bucket"),
    ("PROD008", "Office snack crate"),
]
EDGE_ITEMS = {"PART004", "PART007", "PART011"}  # a lot exactly on the cut-off day


def classify(lot):
    d = (date.fromisoformat(lot["expires"]) - BASE).days
    if lot["qty"] <= 0:
        return "empty"
    if d < 0:
        return "expired"
    if d <= CUTOFF:
        return "too_soon"
    return "ok"


def make_lots():
    def lot(offset, qty):
        return {"lot_id": uid(), "qty": qty, "expires": iso(BASE + timedelta(days=offset))}

    out = {}
    for idx, (iid, name, _sens) in enumerate(PARTS):
        if iid == "PART001":  # demo item: expired, expired, too soon, then the answer
            lots = [lot(-9, 620), lot(-2, 180), lot(14, 1400), lot(38, 2200), lot(95, 3100), lot(140, 900)]
        elif iid == "PART006":  # an empty lot that would otherwise be first
            lots = [lot(25, 0), lot(33, 1500), lot(120, 2700), lot(8, 800), lot(60, 400)]
        elif iid == "PART016":  # nothing left that can ship
            lots = [lot(-14, 900), lot(6, 450), lot(19, 1250), lot(-3, 300), lot(11, 700)]
        else:
            lots = []
            for _ in range(random.randint(5, 9)):
                r = random.random()
                if r < 0.08:
                    off = -random.randint(1, 40)
                elif r < 0.50:
                    off = random.randint(0, 20)
                else:
                    off = random.randint(22, 220)
                lots.append(lot(off, random.randrange(100, 4001, 10)))
            if iid in EDGE_ITEMS:
                lots = [l for l in lots if (date.fromisoformat(l["expires"]) - BASE).days != CUTOFF]
                lots.append(lot(CUTOFF, random.randrange(200, 2000, 10)))
            if not any(classify(l) == "ok" for l in lots):
                lots[0] = lot(random.randint(40, 150), random.randrange(300, 3000, 10))
        random.shuffle(lots)  # the contract does not promise any order
        out[iid] = {"item": iid, "item_name": name, "as_of": iso(BASE),
                    "shelf_cutoff_days": CUTOFF, "lots": lots}
    for iid, name in PRODUCTS:  # known items with no lot rows
        out[iid] = {"item": iid, "item_name": name, "as_of": iso(BASE),
                    "shelf_cutoff_days": CUTOFF, "lots": []}
    return out


def lot_obj(l):
    return {"lot_id": l["lot_id"], "qty": l["qty"], "expires": l["expires"],
            "days_to_expiry": (date.fromisoformat(l["expires"]) - BASE).days}


def next_answer(resp):
    base = {"item": resp["item"], "as_of": resp["as_of"]}
    if not resp["lots"]:
        return dict(base, found=False, reason="no_lot_rows", cutoff_edge=False, other_reading_lot=None, lot=None)
    stock = [l for l in resp["lots"] if l["qty"] > 0]
    ok = sorted((l for l in stock if classify(l) == "ok"), key=lambda l: (l["expires"], l["lot_id"]))
    # the other reading: a lot that expires exactly on the cut-off day may ship
    other = sorted((l for l in stock if (date.fromisoformat(l["expires"]) - BASE).days >= CUTOFF),
                   key=lambda l: (l["expires"], l["lot_id"]))
    chosen = ok[0] if ok else None
    alt = other[0] if other else None
    edge = alt is not None and alt is not chosen
    return dict(
        base, found=chosen is not None, reason=None if chosen else "no_eligible_lot",
        cutoff_edge=edge, other_reading_lot=lot_obj(alt) if edge else None,
        lot=lot_obj(chosen) if chosen else None)


def make_expiry_summary(lots_by_item):
    units = {"expired": 0, "too_soon": 0, "ok": 0}
    cnt = {"expired": 0, "too_soon": 0, "ok": 0}
    edge = 0
    edge_units = 0
    for r in lots_by_item.values():
        for l in r["lots"]:
            c = classify(l)
            if c == "empty":
                continue
            units[c] += l["qty"]
            cnt[c] += 1
            if (date.fromisoformat(l["expires"]) - BASE).days == CUTOFF:
                edge += 1
                edge_units += l["qty"]
    total = sum(units.values())
    return {
        "as_of": iso(BASE), "shelf_cutoff_days": CUTOFF,
        "basis": "Units in stock (lots with quantity above 0). Expired plus expiring within %d days, as a share of all units." % CUTOFF,
        "total_units": total, "expired_units": units["expired"], "too_soon_units": units["too_soon"],
        "shippable_units": units["ok"], "no_expiry_units": 0,
        "at_risk_pct": pct(units["expired"] + units["too_soon"], total),
        "at_risk_pct_other_reading": pct(units["expired"] + units["too_soon"] - edge_units, total),
        "lots_total": sum(cnt.values()), "lots_expired": cnt["expired"], "lots_too_soon": cnt["too_soon"],
        "lots_shippable": cnt["ok"], "lots_no_expiry": 0, "lots_on_cutoff_day": edge, "cutoff_day_units": edge_units,
    }


# -------------------------------------------------------------------- sales
CUSTOMERS = ["Corner Market 14", "Lakeview Grocers", "Pine Street Deli", "Metro Vending Co",
             "Harbor Foods Outlet", "Summit Gift Shops", "Riverside Convenience", "Oak Hill Pantry"]


def make_sales_late():
    open_orders = []
    for i in range(46):
        due = BASE + timedelta(days=random.randint(-19, 16))
        open_orders.append({
            "order_id": "SO-%05d" % (10400 + i * 7 + random.randint(0, 5)),
            "customer": random.choice(CUSTOMERS), "due_date": iso(due),
            "days_late": max(0, (BASE - due).days),
            "status": random.choice(["open", "open", "partly shipped"]),
            "units": random.randrange(50, 1500, 10),
        })
    late = sorted((o for o in open_orders if o["days_late"] > 0), key=lambda o: (-o["days_late"], o["order_id"]))
    return {
        "as_of": iso(BASE),
        "basis": "Sales orders not fully shipped whose due date is before today. Days late are counted to today.",
        "late_count": len(late), "open_count": len(open_orders), "delivered_late_count": 12,
        "late_any_time_count": len(late) + 12, "orders": late[:5],
    }


def make_revenue():
    rows = []
    for iid, name in PRODUCTS:
        units = random.randrange(300, 4200, 10)
        price = random.choice([14.5, 18.0, 24.5, 31.0, 39.0, 47.5])
        rows.append({"id": iid, "name": name, "revenue": round(units * price, 2), "units": units})
    rows.sort(key=lambda r: -r["revenue"])
    return {
        "as_of": iso(BASE), "currency": "USD", "period_days": 30,
        "basis": "Sales order line value (price times units) for orders placed in the last 30 days. Cancelled orders left out.",
        "total": round(sum(r["revenue"] for r in rows), 2), "products": rows,
    }


# ----------------------------------------------------------------- humidity
def make_humidity():
    thr = RULES["humidity_threshold_pct"]
    start = datetime(BASE.year, BASE.month, BASE.day, tzinfo=timezone.utc) - timedelta(days=13)
    readings = []
    t = start
    end = datetime(BASE.year, BASE.month, BASE.day, 6, tzinfo=timezone.utc)
    while t <= end:
        day = (t - datetime(BASE.year, BASE.month, BASE.day, tzinfo=timezone.utc)).total_seconds() / 86400.0
        v = 52 + 6 * math.sin(2 * math.pi * (t.hour - 3) / 24.0)
        v += 30 * math.exp(-(((day + 10.5) / 0.9) ** 2))   # first high period
        v += 30 * math.exp(-(((day + 0.3) / 1.0) ** 2))    # second, still open
        v += random.gauss(0, 1.3)
        readings.append({"at": t.strftime("%Y-%m-%d %H:%M:%S"), "pct": round(max(20.0, min(99.0, v)), 1)})
        t += timedelta(hours=6)
    runs, cur = [], []
    for r in readings:
        if r["pct"] > thr:
            cur.append(r)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    assert len(runs) == 2, "expected two high periods, got %d" % len(runs)
    assert readings[-1]["pct"] > thr, "current reading should be high"
    return {
        "location": WAREHOUSE,
        "source": "Mock weather feed (invented readings)",
        "fetched_at": ts(BASE, 6, 12),
        "threshold_pct": thr,
        "current": dict(readings[-1]),
        "age_hours": 0.0, "stale": False,
        "readings": readings,
    }, runs


def when(at):
    d = datetime.strptime(at, "%Y-%m-%d %H:%M:%S")
    return "%d %s %02d:%02d" % (d.day, d.strftime("%b"), d.hour, d.minute)


# ------------------------------------------------------------------- issues
def make_issues(hum_runs, worst_name):
    first_high = hum_runs[-1][0]["at"]
    return {
        "as_of": iso(BASE),
        "issues": [
            {"id": "ISS-31", "kind": "humidity",
             "title": "Humidity above the 70% limit at the warehouse",
             "opened_at": first_high, "target": "#humidity"},
            {"id": "ISS-29", "kind": "supplier",
             "title": "%s: on-time rate fell below 50%%" % worst_name,
             "opened_at": ts(BASE - timedelta(days=3), 9, 30), "target": "#suppliers"},
            {"id": "ISS-27", "kind": "stock",
             "title": "Expired lots still shown as in stock",
             "opened_at": ts(BASE - timedelta(days=5), 14, 5), "target": "#stock?item=PART001"},
            {"id": "ISS-22", "kind": "other",
             "title": "Dock door 3 scanner keeps going offline",
             "opened_at": ts(BASE - timedelta(days=9), 7, 45), "target": "#issues"},
        ],
    }


# ------------------------------------------------------------------ actions
def make_actions(sup, lots_by_item, hum, runs, issues, ships):
    acts = []
    thr = hum["threshold_pct"]
    basis_txt = BASIS_LABEL[sup["basis"]]

    # 1. humidity
    sens_ids = {i[0] for i in PARTS if i[2]}
    sens_units = sum(l["qty"] for iid in sens_ids for l in lots_by_item[iid]["lots"]
                     if classify(l) in ("ok", "too_soon"))
    run = runs[-1]
    acts.append({
        "id": "A-humidity", "kind": "humidity",
        "title": "Check the dry-goods aisles: humidity is %.0f%%" % hum["current"]["pct"],
        "reason": "It has been above the %d%% limit since %s (%s in a row). "
                  "Crackers and chips can go soft. Open issue ISS-31."
                  % (thr, when(run[0]["at"]), pl(len(run), "reading")),
        "number": hum["current"]["pct"], "unit": "%",
        "number_label": "humidity now, limit %d%%" % thr,
        "days_until_hurt": 0, "units_affected": sens_units, "target": "#humidity",
    })

    # 2. expired lots still in stock
    exp_units, exp_lots, per_item = 0, 0, {}
    for iid, r in lots_by_item.items():
        for l in r["lots"]:
            if classify(l) == "expired":
                exp_units += l["qty"]
                exp_lots += 1
                per_item[iid] = per_item.get(iid, 0) + l["qty"]
    worst = max(per_item, key=lambda k: per_item[k])
    acts.append({
        "id": "A-expired", "kind": "lot",
        "title": "Pull %s (%s units) off the racks" % (pl(exp_lots, "expired lot"), n(exp_units)),
        "reason": "Expired lots still count as stock. Biggest: %s, %s units. They must not ship."
                  % (lots_by_item[worst]["item_name"], n(per_item[worst])),
        "number": exp_units, "unit": "units", "number_label": "expired and still in stock",
        "days_until_hurt": 0, "units_affected": exp_units, "target": "#stock?item=%s" % worst,
    })

    # 3. the two suppliers furthest below target (committed date), enough deliveries to trust it
    cands = [s for s in sup["suppliers"] if s["deliveries"] >= sup["min_deliveries"] and s["on_time_pct"] is not None
             and s["on_time_pct"] < sup["target_pct"] - 15]
    cands.sort(key=lambda s: (s["on_time_pct"], s["id"]))
    for s in cands[:2]:
        road = [x for x in ships if x["supplier_id"] == s["id"] and not x["delivered_date"]]
        units = sum(x["qty"] for x in road)
        prev = s["prev_on_time_pct"]
        prev_txt = "" if prev is None or s["prev_deliveries"] < sup["min_deliveries"] else ", was %.0f%%" % prev
        days = min(max(0, (date.fromisoformat(x["committed_date"]) - BASE).days) for x in road) if road else None
        tail = (" %s still on the road (%s units)%s." % (pl(len(road), "shipment"), n(units),
                "; %d already late" % s["late_so_far"] if s["late_so_far"] else "")) if road else " Nothing on the road."
        acts.append({
            "id": "A-supplier-" + s["id"], "kind": "supplier",
            "title": "Call %s about late deliveries" % s["name"],
            "reason": "%d of %d deliveries were late in the last %d days (%.0f%% on time by %s%s).%s"
                      % (s["late"], s["deliveries"], sup["period_days"], s["on_time_pct"], basis_txt, prev_txt, tail),
            "number": s["on_time_pct"], "unit": "%",
            "number_label": "on time by committed date, last %d days" % sup["period_days"],
            "days_until_hurt": days, "units_affected": units, "target": "#suppliers",
        })

    # 4. the two lots that will stop being shippable soonest
    cl = []
    for iid, r in lots_by_item.items():
        a = next_answer(r)
        if a["found"]:
            cl.append((a["lot"]["days_to_expiry"] - CUTOFF, iid, a["lot"], r["item_name"]))
    cl.sort(key=lambda c: (c[0], c[1]))
    for left, iid, l, name in cl[:2]:
        acts.append({
            "id": "A-lot-" + iid, "kind": "lot",
            "title": "Ship the next lot of %s first (%s)" % (name, l["lot_id"][:8]),
            "reason": "It is the next safe lot, with %s left. In %s it is too close to expiry to ship."
                      % (pl(l["days_to_expiry"], "day"), pl(left, "day")),
            "number": l["days_to_expiry"], "unit": "days", "number_label": "left on the lot",
            "days_until_hurt": left, "units_affected": l["qty"], "target": "#stock?item=%s" % iid,
        })

    # 5. oldest open issue of kind other
    others = [i for i in issues["issues"] if i["kind"] == "other"]
    if others:
        o = sorted(others, key=lambda i: i["opened_at"])[0]
        age = (BASE - date.fromisoformat(o["opened_at"][:10])).days
        acts.append({
            "id": "A-issue-" + o["id"], "kind": "issue",
            "title": "Get this fixed: " + o["title"],
            "reason": "Open for %s with no change. It slows receiving on busy days." % pl(age, "day"),
            "number": age, "unit": "days", "number_label": "open",
            "days_until_hurt": None, "units_affected": 0, "target": o["target"],
        })

    random.shuffle(acts)  # the page ranks them, so the order here does not matter
    return {"as_of": iso(BASE), "actions": acts, "top": [], "more": []}   # empty top: the page ranks and cuts by itself


# --------------------------------------------------------------------- main
def dump(name, obj):
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")


def main():
    ships = make_shipments()
    sup = {b: make_suppliers(ships, b) for b in ("committed", "requested")}
    lots = make_lots()
    nxt = {k: next_answer(v) for k, v in lots.items()}
    summary = make_expiry_summary(lots)
    sales = make_sales_late()
    revenue = make_revenue()
    hum, runs = make_humidity()
    worst = min((s for s in sup["committed"]["suppliers"] if s["on_time_pct"] is not None),
                key=lambda s: s["on_time_pct"])
    issues = make_issues(runs, worst["name"])
    actions = make_actions(sup["committed"], lots, hum, runs, issues, ships)
    meta = {
        "app": "crunchco-warehouse", "contract_version": "2.3", "as_of": iso(BASE),
        "generated_at": ts(BASE, 6, 15), "mode": "mock",
        "warehouse": WAREHOUSE,
        "rules": RULES,
        "items": [{"id": i[0], "name": i[1]} for i in PARTS] + [{"id": i[0], "name": i[1]} for i in PRODUCTS],
        "sources": {
            "actions": "Built from the other panels, then ranked in the page by the rule shown above.",
            "suppliers": "Supply shipments. A delivery is on time if it arrived on or before the promised date. You choose which promised date. Last %d days against the %d before. Shipments still on the road are counted apart." % (RULES["period_days"], RULES["period_days"]),
            "lots": "Lot table. A lot can ship only if it expires more than %d days from today." % CUTOFF,
            "expiry": "Lot table, all items: units that are expired or expire within %d days, as a share of units in stock." % CUTOFF,
            "sales": "Sales orders: open orders past their due date.",
            "revenue": "Price times units on sales order lines, by product.",
            "humidity": "Weather source for the warehouse location, read by the back end.",
            "issues": "Open issues kept by the back end. Humidity issues are raised when the reading is above the limit.",
        },
    }
    dump("meta.json", meta)
    dump("actions.json", actions)
    dump("suppliers_on_time.json", sup)
    dump("lots.json", lots)
    dump("lots_next.json", nxt)
    dump("expiry_summary.json", summary)
    dump("sales_late.json", sales)
    dump("revenue_by_product.json", revenue)
    dump("humidity.json", hum)
    dump("issues.json", issues)
    dump("shipments.json", {
        "note": "Raw supply shipments. Not an endpoint. The supplier numbers are computed from these.",
        "as_of": iso(BASE), "shipments": ships})

    bundle = {"generated_on": iso(BASE), "endpoints": {
        "meta": meta, "actions": actions, "suppliers_on_time": sup, "lots": lots,
        "lots_next": nxt, "expiry_summary": summary, "sales_late": sales,
        "revenue_by_product": revenue, "humidity": hum, "issues": issues}}
    with open(os.path.join(OUT, "mock-data.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write("/* Made by make_mock.py. All names and numbers are invented. */\n")
        f.write("window.CRUNCHCO_MOCK = ")
        json.dump(bundle, f, indent=1, ensure_ascii=False)
        f.write(";\n")
    print("suppliers=%d shipments=%d items=%d humidity_readings=%d actions=%d at_risk=%s%%"
          % (len(sup["committed"]["suppliers"]), len(ships), len(lots), len(hum["readings"]),
             len(actions["actions"]), summary["at_risk_pct"]))


if __name__ == "__main__":
    main()
