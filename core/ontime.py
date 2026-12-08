"""Task 1: on-time delivery by supplier, from purchase orders and supply shipments.

THE JOIN. A supply shipment carries no purchase order id. The link is
    supply shipment -> its lines (supplyShipmentLines.purchaseOrderId) -> purchase order -> supplier.
A shipment whose lines point at orders of two suppliers counts once for each supplier.
Duplicate shipment ids count once (the count is reported in notes).

THE BASIS (one, named in every answer, never mixed):
    committed  promised = the shipment's CommittedDeliveryDate (the supplier's own promise). Default.
    requested  promised = RequestedDeliveryDate (what Sam asked for; equal to the order's own).
THE UNIT (primary: the shipment; also the order):
    shipment   one delivery. On time if the arrival DAY is on or before promised day + grace_days.
    order      on time only if EVERY shipment of the order arrived by its promise.
IN TRANSIT. A shipment with no arrival by as_of is not in the percentage. It is reported apart
    (not_yet_arrived, units_on_road, next_due_days) and, when its promise is already past, as late_so_far.
PERIOD (one rule, both units). A delivery belongs to the period that holds its PROMISED day: the last
    period_days days up to and including as_of, and the period_days before that for the trend. For the
    order unit the promised day is the latest promised day among the order's shipments.
    `total` covers the same window as the rows, so the rows add up to it. `all_time` is every delivery.
NO PROMISE. A shipment with no promised date for the chosen basis is counted in no_promise (never silent).
SMALL SAMPLES. Under min_orders deliveries in a period: no percentage (None), enough_data False.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .dates import parse_naive

BASES = ("committed", "requested")


@dataclass(frozen=True)
class Shipment:
    uid: str
    supplier_id: str
    order_id: str | None
    arrival: datetime | None
    committed: datetime | None
    requested: datetime | None
    linked: bool = True            # False when no line points at a purchase order
    units: float = 0.0             # units on the shipment's lines (for this supplier's orders)

    def promised(self, basis: str):
        return self.committed if basis == "committed" else self.requested


class ShipmentList(list):
    """A list of Shipment with .notes: counts of things that were fixed or reported on the way."""
    notes: dict


def _num(x) -> float:
    try:
        f = float(x)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return f if math.isfinite(f) else 0.0


def _dt(x, notes, key):
    try:
        return parse_naive(x)
    except (ValueError, OverflowError):
        notes[key] = notes.get(key, 0) + 1
        return None


def build_shipments(po_rows, ship_rows, ship_line_rows) -> ShipmentList:
    """Join shipment -> lines -> purchase order. Rows are dicts keyed by SCO column names."""
    po_sup = {str(p["uid"]): str(p.get("supplierId") or "") for p in po_rows}
    orders_of, units_by = {}, {}
    for ln in ship_line_rows:
        sid, oid = str(ln.get("supplyShipmentId")), ln.get("purchaseOrderId")
        if oid:
            oid = str(oid)
            lst = orders_of.setdefault(sid, [])
            if oid not in lst:
                lst.append(oid)
            units_by[(sid, oid)] = units_by.get((sid, oid), 0.0) + _num(ln.get("quantityShipped"))
    notes = {"duplicate_shipments": 0, "multi_supplier_shipments": 0, "bad_dates": 0}
    out, seen = ShipmentList(), set()
    for s in ship_rows:
        uid = str(s["uid"])
        if uid in seen:
            notes["duplicate_shipments"] += 1
            continue
        seen.add(uid)
        arr = _dt(s.get("actualTimeOfArrival"), notes, "bad_dates")
        com = _dt(s.get("committedTimeOfArrival"), notes, "bad_dates")
        req = _dt(s.get("requestedTimeOfArrival"), notes, "bad_dates")
        linked = [o for o in orders_of.get(uid, []) if o in po_sup]
        if not linked:
            out.append(Shipment(uid, str(s.get("supplierId") or ""), None, arr, com, req, False, 0.0))
            continue
        by_sup = {}
        for o in linked:
            by_sup.setdefault(po_sup[o], []).append(o)
        if len(by_sup) > 1:
            notes["multi_supplier_shipments"] += 1
        for sup, ords in by_sup.items():
            out.append(Shipment(uid, sup, ords[0], arr, com, req, True, sum(units_by.get((uid, o), 0.0) for o in ords)))
    out.notes = notes
    return out


def _arrived(s: Shipment, as_of: date):
    return s.arrival is not None and s.arrival.date() <= as_of


def verdict(s: Shipment, as_of: date, basis: str, grace_days: int = 0):
    """('on_time'|'late', late_days) for an arrived shipment; ('in_transit'|'late_so_far', days) otherwise;
    ('no_promise', 0) when the shipment has no promised date."""
    p = s.promised(basis)
    if p is None:
        return "no_promise", 0
    deadline = p.date() + timedelta(days=grace_days)
    if _arrived(s, as_of):
        late = (s.arrival.date() - deadline).days
        return ("late", late) if late > 0 else ("on_time", 0)
    over = (as_of - deadline).days
    return ("late_so_far", over) if over > 0 else ("in_transit", 0)


def _pct(a, b):
    return None if b == 0 else round(a * 100.0 / b, 1)


def _tally(shipments, as_of, basis, grace, lo=None, hi=None):
    t = {"delivered": 0, "on_time": 0, "late": 0, "late_days": 0}
    for s in shipments:
        v, d = verdict(s, as_of, basis, grace)
        if v not in ("on_time", "late"):
            continue
        day = s.promised(basis).date()      # the period rule: the promised day
        if lo is not None and not (lo <= day <= hi):
            continue
        t["delivered"] += 1
        t[v] += 1
        if v == "late":
            t["late_days"] += d
    return t


def order_outcomes(shipments, as_of: date, basis: str = "committed", grace_days: int = 0) -> dict:
    """{order_id: (outcome, late_days_total, supplier_id)} for linked shipments.
    outcome: on_time (all delivered, all on time), late (any delivered shipment late),
    not_yet_arrived (otherwise, some shipment still in transit)."""
    by = {}
    for s in shipments:
        if s.order_id:
            by.setdefault(s.order_id, []).append(s)
    out = {}
    for oid, ships in by.items():
        vs = [verdict(s, as_of, basis, grace_days) for s in ships]
        kinds = [v for v, _ in vs]
        if "late" in kinds:
            out[oid] = ("late", sum(d for v, d in vs if v == "late"), ships[0].supplier_id)
        elif all(k == "on_time" for k in kinds):
            out[oid] = ("on_time", 0, ships[0].supplier_id)
        else:
            out[oid] = ("not_yet_arrived", 0, ships[0].supplier_id)
    return out


def order_promised_days(shipments, basis: str) -> dict:
    """{order_id: latest promised day among its shipments} (orders with no promised date are left out)."""
    out = {}
    for s in shipments:
        p = s.promised(basis)
        if s.order_id and p is not None:
            d = p.date()
            if s.order_id not in out or d > out[s.order_id]:
                out[s.order_id] = d
    return out


def supplier_stats(shipments, suppliers: dict, as_of: date, basis: str = "committed", period_days: int = 30,
                   min_orders: int = 4, target_pct: float = 90.0, grace_days: int = 0, unit: str = "shipment",
                   orders_without_shipment: dict | None = None) -> dict:
    """The task-1 answer. suppliers: {id: name}. Contract fields, plus basis, unit and the in-transit numbers.

    unit "shipment": orders/on_time/late count deliveries. unit "order": they count orders (a delivered
    order is on time only if all its shipments were). Same period rule for both: the promised day.
    """
    if basis not in BASES:
        raise ValueError("basis must be one of %s" % (BASES,))
    if unit not in ("shipment", "order"):
        raise ValueError("unit must be shipment or order")
    ids = list(suppliers) + sorted({s.supplier_id for s in shipments} - set(suppliers))
    lo = as_of - timedelta(days=period_days - 1)
    plo, phi = lo - timedelta(days=period_days), lo - timedelta(days=1)
    orders = order_outcomes(shipments, as_of, basis, grace_days) if unit == "order" else {}
    prom_day = order_promised_days(shipments, basis) if unit == "order" else {}
    rows = []
    all_t = {"delivered": 0, "on_time": 0, "late": 0}
    win = {"delivered": 0, "on_time": 0, "late": 0, "late_days": 0}
    for sid in ids:
        mine = [s for s in shipments if s.supplier_id == sid]
        if unit == "shipment":
            allt = _tally(mine, as_of, basis, grace_days)
            cur = _tally(mine, as_of, basis, grace_days, lo, as_of)
            prev = _tally(mine, as_of, basis, grace_days, plo, phi)
        else:
            def tally(low, high):
                t = {"delivered": 0, "on_time": 0, "late": 0, "late_days": 0}
                for oid, (o, ld, sup) in orders.items():
                    if sup != sid or o == "not_yet_arrived":
                        continue
                    day = prom_day.get(oid)
                    if low is not None and not (day is not None and low <= day <= high):
                        continue
                    t["delivered"] += 1
                    t[o] += 1
                    t["late_days"] += ld
                return t
            allt, cur, prev = tally(None, None), tally(lo, as_of), tally(plo, phi)
        vs = [(s, verdict(s, as_of, basis, grace_days)) for s in mine]
        road = [(s, v) for s, v in vs if v[0] in ("in_transit", "late_so_far")]
        late_so_far = sum(1 for _, v in road if v[0] == "late_so_far")
        due = []
        for s, v in road:
            p = s.promised(basis)
            due.append(max(0, (p.date() + timedelta(days=grace_days) - as_of).days))
        n = cur["delivered"]
        enough = n >= min_orders
        rows.append({
            "id": sid, "name": suppliers.get(sid, sid),
            "orders": n, "on_time": cur["on_time"], "late": cur["late"],
            "on_time_pct": _pct(cur["on_time"], n) if enough else None,
            "enough_data": enough,
            "note": "" if enough else "not enough data (%d of %d needed)" % (n, min_orders),
            "late_days": cur["late_days"],
            "prev_orders": prev["delivered"],
            "prev_on_time_pct": _pct(prev["on_time"], prev["delivered"]) if prev["delivered"] >= min_orders else None,
            "all_delivered": allt["delivered"], "all_on_time": allt["on_time"], "all_late": allt["late"],
            "all_on_time_pct": _pct(allt["on_time"], allt["delivered"]) if allt["delivered"] >= min_orders else None,
            "avg_late_days": round(allt["late_days"] / allt["late"], 2) if allt["late"] else 0.0,
            "not_yet_arrived": len(road), "late_so_far": late_so_far,
            "units_on_road": int(round(sum(s.units for s, _ in road))) if road else 0,
            "next_due_days": min(due) if due else None,
            "no_promise": sum(1 for _, v in vs if v[0] == "no_promise"),
            "orders_without_shipment": (orders_without_shipment or {}).get(sid, 0),
        })
        for k in ("delivered", "on_time", "late"):
            all_t[k] += allt[k]
        for k in ("delivered", "on_time", "late", "late_days"):
            win[k] += cur[k]
    rows.sort(key=lambda r: r["id"])
    if unit == "shipment":
        earliest = [s.promised(basis).date() for s in shipments if s.promised(basis) is not None and s.arrival is not None]
    else:
        earliest = list(prom_day.values())
    basis_text = "supplier's committed delivery date" if basis == "committed" else "requested delivery date"
    notes = dict(getattr(shipments, "notes", {}) or {})
    notes["no_promise"] = sum(r["no_promise"] for r in rows)
    return {
        "as_of": as_of.isoformat(), "period_days": period_days, "min_orders": min_orders, "target_pct": target_pct,
        "basis": basis, "unit": unit,
        "window": {"from": lo.isoformat(), "to": as_of.isoformat()},
        "has_earlier_period": any(d < lo for d in earliest),
        "covers": ("%ss that arrived by %s, on time if the arrival day is on or before the %s%s. A delivery belongs to the "
                   "period of its promised day (rows and total cover %s to %s). Shipments still in transit are not in the "
                   "percentage; they are counted as not_yet_arrived, and late_so_far when their promise has passed."
                   % (unit, as_of.isoformat(), basis_text, "" if not grace_days else " plus %d day(s)" % grace_days,
                      lo.isoformat(), as_of.isoformat())),
        "total": {"delivered": win["delivered"], "on_time": win["on_time"], "late": win["late"],
                  "on_time_pct": _pct(win["on_time"], win["delivered"]),
                  "not_yet_arrived": sum(r["not_yet_arrived"] for r in rows),
                  "late_so_far": sum(r["late_so_far"] for r in rows)},
        "all_time": {"delivered": all_t["delivered"], "on_time": all_t["on_time"], "late": all_t["late"],
                     "on_time_pct": _pct(all_t["on_time"], all_t["delivered"]),
                     "not_yet_arrived": sum(r["not_yet_arrived"] for r in rows),
                     "late_so_far": sum(r["late_so_far"] for r in rows)},
        "notes": notes,
        "suppliers": rows,
    }
