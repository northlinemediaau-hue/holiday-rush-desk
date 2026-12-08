"""Dashboard numbers from the organiser's own task text: "% expiring inventory, # of late sales orders,
total revenue by product". Each answer states its basis.

Rules for every number here:
  - parts add to the whole: each part is rounded first and the total is the sum of the rounded parts;
  - one bad value (not a number, not a date) never aborts an answer: it is skipped and counted in rejected_values;
  - our own demo lots (lot id starts with demo-, or item id starts with DEMO-) are left out of every dashboard number.
"""
from __future__ import annotations

import math
from datetime import date

from .dates import parse_date, parse_naive
from .lots import classify, REASON_EXPIRED, REASON_TOO_SOON


def _pct(a, b):
    return None if not b else round(a * 100.0 / b, 1)


def _f(x, bad: list | None = None) -> float:
    """A finite float, or 0.0 for a blank/unreadable value (counted in bad when a list is given)."""
    if x is None or str(x).strip() == "":
        return 0.0
    try:
        f = float(x)
    except (TypeError, ValueError, OverflowError):
        f = float("nan")
    if not math.isfinite(f):
        if bad is not None:
            bad.append(1)
        return 0.0
    return f


def _safe_date(x, bad: list):
    try:
        return parse_date(x)
    except (ValueError, OverflowError):
        bad.append(1)
        return None


def _safe_naive(x, bad: list):
    try:
        return parse_naive(x)
    except (ValueError, OverflowError):
        bad.append(1)
        return None


def is_demo(lot, prefix: str = "demo-") -> bool:
    return lot.lot_id.startswith(prefix) or lot.item.upper().startswith("DEMO-")


def expiry_summary(lots, as_of: date, cutoff_days: int, cutoff_day_ships: bool = False,
                   exclude_prefix: str = "demo-") -> dict:
    """Units in stock by shelf-life class (lots with quantity above 0)."""
    u = {"expired": 0.0, "within": 0.0, "edge": 0.0, "ships": 0.0, "none": 0.0}
    n = {"expired": 0, "within": 0, "edge": 0, "ships": 0, "none": 0}
    qty_missing = 0
    for lot in lots:
        if is_demo(lot, exclude_prefix):
            continue
        status, days, edge = classify(lot, as_of, cutoff_days, cutoff_day_ships)
        if status == "qty_missing":
            qty_missing += 1
            continue
        if not lot.qty > 0:
            continue
        key = ("none" if status == "no_expiry_date" else "expired" if status == REASON_EXPIRED
               else "edge" if edge else "within" if status == REASON_TOO_SOON else "ships")
        u[key] += lot.qty
        n[key] += 1
    r = {k: int(round(v)) for k, v in u.items()}
    total = sum(r.values())                                   # total is the sum of the rounded parts
    unship = r["expired"] + r["within"] + (0 if cutoff_day_ships else r["edge"])
    other_unship = r["expired"] + r["within"] + (r["edge"] if cutoff_day_ships else 0)
    return {
        "as_of": as_of.isoformat(), "shelf_cutoff_days": cutoff_days, "cutoff_day_ships": bool(cutoff_day_ships),
        "basis": "units in stock (lots with quantity above 0); shelf life counted in calendar days from as_of",
        "total_units": total,
        "expired_units": r["expired"], "within_cutoff_units": r["within"],
        "on_cutoff_day_units": r["edge"], "shippable_units": r["ships"], "no_expiry_units": r["none"],
        "lots_expired": n["expired"], "lots_within_cutoff": n["within"], "lots_on_cutoff_day": n["edge"],
        "lots_shippable": n["ships"], "lots_no_expiry": n["none"], "lots_qty_missing": qty_missing,
        "expired_or_within_pct": _pct(r["expired"] + r["within"], total),
        "cannot_ship_pct": _pct(unship, total),
        "cannot_ship_pct_other_reading": _pct(other_unship, total),
    }


def sales_late(order_rows, ship_rows, ship_line_rows, as_of: date) -> dict:
    """Late sales orders. Basis: the promise is the order's CommittedDeliveryDate. An order is late when
      (a) its last delivered shipment arrived (by as_of) after that date ("delivered late"), or
      (b) it is not fully delivered and that date is already before as_of ("late now").
    Orders with no shipment and a committed date still ahead are open, not late.
    """
    bad: list = []
    arrival = {str(s["uid"]): _safe_naive(s.get("actualTimeOfArrival"), bad) for s in ship_rows}
    ships_of = {}
    for ln in ship_line_rows:
        oid = str(ln.get("salesOrderId") or "")
        sid = str(ln.get("salesShipmentId") or "")
        if oid and sid:
            ships_of.setdefault(oid, set()).add(sid)
    delivered_orders = late_delivered = late_so_far = open_orders = 0
    seen = set()
    for o in order_rows:
        if str(o["uid"]) in seen:
            continue
        seen.add(str(o["uid"]))
        committed = _safe_date(o.get("committedDeliveryDate"), bad)
        sids = ships_of.get(str(o["uid"]), set())
        arr = [arrival.get(s) for s in sids]
        done = [a for a in arr if a is not None and a.date() <= as_of]
        fully = bool(sids) and len(done) == len(sids)
        if fully:
            delivered_orders += 1
            if committed is not None and max(a.date() for a in done) > committed:
                late_delivered += 1
        elif committed is not None and committed < as_of:
            late_so_far += 1
        else:
            open_orders += 1
    total = len(seen)
    return {
        "as_of": as_of.isoformat(),
        "basis": ("the promise is the order's committed delivery date. Late now = not fully delivered by as_of with that "
                  "date already past. Delivered late = the last shipment arrived after it."),
        "orders_total": total, "orders_delivered": delivered_orders, "orders_open": open_orders,
        "late_delivered": late_delivered, "late_so_far": late_so_far, "late_total": late_delivered + late_so_far,
        "late_pct_of_delivered": _pct(late_delivered, delivered_orders),
        "rejected_values": len(bad),
    }


def revenue_by_product(order_rows, line_rows, products: dict, as_of: date) -> dict:
    """Revenue = sum of order line values for orders placed on or before as_of, every order status.
    products: {id: name}. Each product is rounded to cents first; the total is the sum of the rounded products."""
    bad: list = []
    placed = {str(o["uid"]): _safe_date(o.get("orderPlacedDate"), bad) for o in order_rows}
    rev, units = {}, {}
    for ln in line_rows:
        d = placed.get(str(ln.get("salesOrderId")))
        if d is None or d > as_of:
            continue
        p = str(ln.get("productId"))
        rev[p] = rev.get(p, 0.0) + _f(ln.get("value"), bad)
        units[p] = units.get(p, 0.0) + _f(ln.get("quantity"), bad)
    rounded = {p: round(v, 2) for p, v in rev.items()}
    total = round(sum(rounded.values()), 2)
    rows = [{"id": p, "name": products.get(p, p), "units": int(round(units[p])), "revenue": rounded[p],
             "share_pct": _pct(rounded[p], total)} for p in sorted(rounded, key=lambda k: (-rounded[k], k))]
    return {"as_of": as_of.isoformat(), "currency": "USD",
            "basis": "sum of sales order line values, orders placed on or before as_of, all order statuses",
            "total": total, "products": rows, "rejected_values": len(bad)}


# ---------------------------------------------------------------------------------------------
# Contract shapes (ui/API-CONTRACT.md version 2.1). The rich functions above stay as the detail view.

_STATUS_WORDS = {"open": "open", "fullship": "shipped in full, on the road", "partialship": "part shipped, on the road",
                 "closed": "closed"}


def _status_words(v) -> str:
    key = str(v or "").strip().lower()
    return _STATUS_WORDS.get(key, key or "open")


def sales_late_contract(order_rows, ship_rows, ship_line_rows, line_rows, customers: dict, as_of: date, limit: int = 5) -> dict:
    """/api/sales/late. late_count = late now (not fully delivered, committed date before as_of).
    delivered_late_count = delivered after the committed date. late_any_time_count = both."""
    rich = sales_late(order_rows, ship_rows, ship_line_rows, as_of)
    bad: list = []
    arrival = {str(s["uid"]): _safe_naive(s.get("actualTimeOfArrival"), bad) for s in ship_rows}
    ships_of = {}
    for ln in ship_line_rows:
        oid, sid = str(ln.get("salesOrderId") or ""), str(ln.get("salesShipmentId") or "")
        if oid and sid:
            ships_of.setdefault(oid, set()).add(sid)
    units = {}
    for ln in line_rows:
        k = str(ln.get("salesOrderId"))
        units[k] = units.get(k, 0.0) + _f(ln.get("quantity"))
    late, open_count, seen = [], 0, set()
    for o in order_rows:
        if str(o["uid"]) in seen:
            continue
        seen.add(str(o["uid"]))
        sids = ships_of.get(str(o["uid"]), set())
        done = [arrival.get(s) for s in sids]
        fully = bool(sids) and all(a is not None and a.date() <= as_of for a in done)
        if fully:
            continue
        open_count += 1
        due = _safe_date(o.get("committedDeliveryDate"), bad)
        if due is not None and due < as_of:
            late.append({"order_id": str(o["uid"]), "customer": customers.get(str(o.get("customerId")), str(o.get("customerId") or "")),
                         "due_date": due.isoformat(), "days_late": (as_of - due).days,
                         "status": _status_words(o.get("orderStatus")),
                         "units": int(round(units.get(str(o["uid"]), 0.0)))})
    late.sort(key=lambda r: (-r["days_late"], r["order_id"]))
    return {
        "as_of": as_of.isoformat(),
        "basis": ("The promise is the order's committed delivery date. Late now: not fully delivered by today and that date is "
                  "before today, days counted to today. Delivered late: the last shipment arrived after that date. "
                  "Late at any time is both together."),
        "late_count": len(late), "open_count": open_count,
        "delivered_late_count": rich["late_delivered"], "late_any_time_count": len(late) + rich["late_delivered"],
        "orders": late[:limit],
    }


def revenue_contract(order_rows, line_rows, products: dict, as_of: date) -> dict:
    rich = revenue_by_product(order_rows, line_rows, products, as_of)
    bad: list = []
    placed = [_safe_date(o.get("orderPlacedDate"), bad) for o in order_rows]
    placed = [d for d in placed if d is not None and d <= as_of]
    first = min(placed) if placed else as_of
    return {
        "as_of": as_of.isoformat(), "currency": rich["currency"], "period_days": (as_of - first).days + 1,
        "basis": ("Sales order line value (price times units) for orders placed from %s to %s, every order status. "
                  "Nothing is left out." % (first.isoformat(), as_of.isoformat())),
        "total": rich["total"],
        "products": [{"id": p["id"], "name": p["name"], "revenue": p["revenue"], "units": p["units"]} for p in rich["products"]],
    }


def expiry_contract(lots, as_of: date, cutoff_days: int, cutoff_day_ships: bool = False) -> dict:
    r = expiry_summary(lots, as_of, cutoff_days, cutoff_day_ships)
    edge_in_soon = not cutoff_day_ships
    too_soon = r["within_cutoff_units"] + (r["on_cutoff_day_units"] if edge_in_soon else 0)
    ship = r["shippable_units"] + (0 if edge_in_soon else r["on_cutoff_day_units"])
    lots_soon = r["lots_within_cutoff"] + (r["lots_on_cutoff_day"] if edge_in_soon else 0)
    lots_ship = r["lots_shippable"] + (0 if edge_in_soon else r["lots_on_cutoff_day"])
    total = r["total_units"]
    edge_units = r["on_cutoff_day_units"]
    other = r["cannot_ship_pct_other_reading"]
    basis = ("Units in stock (lots with quantity above 0). Expired plus expiring within %d days, today included, as a share "
             "of all units. " % cutoff_days)
    if edge_units:
        basis += ("The %s units in %d lots that expire exactly on day %d are counted as %s; "
                  "read the other way the share would be %s%%. "
                  % (format(edge_units, ","), r["lots_on_cutoff_day"], cutoff_days, "too soon" if edge_in_soon else "able to ship",
                     other))
    basis += "Our own demo lots are left out."
    return {
        "as_of": r["as_of"], "shelf_cutoff_days": cutoff_days, "basis": basis,
        "total_units": total, "expired_units": r["expired_units"], "too_soon_units": too_soon, "shippable_units": ship,
        "no_expiry_units": r["no_expiry_units"],
        "at_risk_pct": None if not total else _pct(r["expired_units"] + too_soon, total),
        "at_risk_pct_other_reading": other,
        "lots_total": r["lots_expired"] + lots_soon + lots_ship + r["lots_no_expiry"], "lots_expired": r["lots_expired"],
        "lots_too_soon": lots_soon, "lots_shippable": lots_ship, "lots_no_expiry": r["lots_no_expiry"],
        "lots_on_cutoff_day": r["lots_on_cutoff_day"], "cutoff_day_units": edge_units,
    }
