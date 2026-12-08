#!/usr/bin/env python3
"""An independent check of the numbers, computed straight from the organiser's CSV files.

It does NOT import the core package. It reads the CSV with the ORIGINAL headers and recomputes
- on-time delivery by supplier (task 1: shipment level and order level, committed and requested basis),
- the next lot that can ship for an item (task 2),
- the high-humidity windows of a list of readings (task 3),
- the dashboard summaries (expiring stock, late sales orders, revenue by product),
with deliberately plain code. Tests and scripts/selfcheck compare its answers with the core logic and
with the running API. If the two ever disagree, one of them has a bug.

Standard library only. Dates are day numbers (date.toordinal), not the core's helpers, so a bug in the
core's date code cannot hide here. A second, separately written oracle (tests/fixtures/expected.json)
is checked against this one in the tests.

File names: both "purchaseOrders.csv" and "dataset__purchaseOrders.csv" are accepted.
"""
import csv
import os
from datetime import date


def _path(folder, name):
    for cand in (name + ".csv", "dataset__" + name + ".csv"):
        p = os.path.join(folder, cand)
        if os.path.exists(p):
            return p
    raise FileNotFoundError("no %s.csv in %s" % (name, folder))


def rows(folder, name):
    with open(_path(folder, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _day(text):
    text = (text or "").strip()
    if not text:
        return None
    return date(int(text[0:4]), int(text[5:7]), int(text[8:10])).toordinal()


def _ord(d):
    return d.toordinal() if hasattr(d, "toordinal") else d


def _promise_col(basis):
    return {"committed": "CommittedDeliveryDate", "requested": "RequestedDeliveryDate"}[basis]


def suppliers_on_time(folder, as_of, basis="committed", grace_days=0):
    """All-time numbers per supplier, shipment level.
    Returns {supplier: {shipments, delivered, on_time, late, late_days, not_yet_arrived, late_so_far}}.
    A shipment arrived if its DeliveryDate is filled and not after as_of."""
    today = _ord(as_of)
    order_sup = {r["ID"]: r["SupplierId"] for r in rows(folder, "purchaseOrders")}
    ship_order = {}
    for r in rows(folder, "supplyShipmentLines"):
        ship_order.setdefault(r["ShipmentId"], r["OrderId"])
    out = {}
    for s in rows(folder, "supplyShipments"):
        sup = order_sup.get(ship_order.get(s["ID"]), s["SupplierId"])
        o = out.setdefault(sup, dict(shipments=0, delivered=0, on_time=0, late=0, late_days=0,
                                     not_yet_arrived=0, late_so_far=0))
        o["shipments"] += 1
        promised = _day(s[_promise_col(basis)])
        arrived = _day(s["DeliveryDate"])
        if arrived is not None and arrived <= today:
            o["delivered"] += 1
            if arrived <= promised + grace_days:
                o["on_time"] += 1
            else:
                o["late"] += 1
                o["late_days"] += arrived - (promised + grace_days)
        else:
            o["not_yet_arrived"] += 1
            if today > promised + grace_days:
                o["late_so_far"] += 1
    return out


def suppliers_on_time_by_order(folder, as_of, basis="committed", grace_days=0):
    """Order level: {supplier: {orders, on_time, late, not_yet_arrived}} over orders that have a shipment."""
    today = _ord(as_of)
    order_sup = {r["ID"]: r["SupplierId"] for r in rows(folder, "purchaseOrders")}
    ship = {r["ID"]: r for r in rows(folder, "supplyShipments")}
    members = {}
    for r in rows(folder, "supplyShipmentLines"):
        members.setdefault(r["OrderId"], set()).add(r["ShipmentId"])
    out = {}
    for oid, sids in members.items():
        o = out.setdefault(order_sup[oid], dict(orders=0, on_time=0, late=0, not_yet_arrived=0))
        o["orders"] += 1
        any_late = any_open = False
        for sid in sids:
            s = ship[sid]
            promised = _day(s[_promise_col(basis)])
            arrived = _day(s["DeliveryDate"])
            if arrived is not None and arrived <= today:
                any_late = any_late or arrived > promised + grace_days
            else:
                any_open = True
        if any_late:
            o["late"] += 1
        elif any_open:
            o["not_yet_arrived"] += 1
        else:
            o["on_time"] += 1
    return out


def next_lot(folder, item, as_of, cutoff_days=21, edge_ships=False):
    """({"uid", "expires"} or None, {"expired","too_soon","edge","no_stock"} counts of skipped lots).
    Day rule on calendar dates. Order: expiry timestamp text, then id."""
    today = _ord(as_of)
    best = None
    skipped = {"expired": 0, "too_soon": 0, "edge": 0, "no_stock": 0}
    for r in rows(folder, "productInventory"):
        if r["ProductId"].strip().upper() != item.strip().upper():
            continue
        if float(r["Quantity"] or 0) <= 0:
            skipped["no_stock"] += 1
            continue
        e = _day(r["ExpirationDate"])
        d = None if e is None else e - today
        if d is not None and d < 0:
            skipped["expired"] += 1
        elif d is not None and d < cutoff_days:
            skipped["too_soon"] += 1
        elif d == cutoff_days and not edge_ships:
            skipped["edge"] += 1
        else:
            key = (r["ExpirationDate"] or "9999", r["id"])
            if best is None or key < best[0]:
                best = (key, r["id"], (r["ExpirationDate"] or "")[:10])
    return (None if best is None else {"uid": best[1], "expires": best[2]}), skipped


def items_with_lots(folder):
    return sorted({r["ProductId"] for r in rows(folder, "productInventory")})


def expiry_units(folder, as_of, cutoff_days=21):
    """Units by class: expired, within (0..cutoff-1 days), edge (exactly cutoff), ships."""
    today = _ord(as_of)
    u = dict(expired=0.0, within=0.0, edge=0.0, ships=0.0)
    for r in rows(folder, "productInventory"):
        q = float(r["Quantity"] or 0)
        if q <= 0:
            continue
        d = _day(r["ExpirationDate"]) - today
        k = "expired" if d < 0 else "within" if d < cutoff_days else "edge" if d == cutoff_days else "ships"
        u[k] += q
    return u


def late_sales_orders(folder, as_of):
    today = _ord(as_of)
    ship = {r["ID"]: _day(r["DeliveryDate"]) for r in rows(folder, "salesShipments")}
    members = {}
    for r in rows(folder, "salesShipmentLines"):
        members.setdefault(r["OrderId"], set()).add(r["ShipmentId"])
    delivered = late_delivered = late_so_far = 0
    for o in rows(folder, "salesOrders"):
        committed = _day(o["CommittedDeliveryDate"])
        sids = members.get(o["ID"], set())
        days = [ship[s] for s in sids]
        if sids and all(d is not None and d <= today for d in days):
            delivered += 1
            if max(days) > committed:
                late_delivered += 1
        elif committed < today:
            late_so_far += 1
    return dict(delivered=delivered, late_delivered=late_delivered, late_so_far=late_so_far)


def revenue_by_product(folder, as_of):
    today = _ord(as_of)
    placed = {r["ID"]: _day(r["PlacedDate"]) for r in rows(folder, "salesOrders")}
    out = {}
    for r in rows(folder, "salesOrderLines"):
        if placed[r["OrderId"]] <= today:
            out[r["ProductId"]] = out.get(r["ProductId"], 0.0) + float(r["Value"])
    return {k: round(v, 2) for k, v in out.items()}


def humidity_windows(values, open_pct, clear_pct):
    """values: list of (sortable_time_key, pct). Returns list of (start_key, end_key_or_None)."""
    out, start, high = [], None, False
    for key, pct in sorted(values):
        if not high:
            if pct >= open_pct:
                high, start = True, key
        elif pct <= clear_pct:
            out.append((start, key))
            high = False
    if high:
        out.append((start, None))
    return out
