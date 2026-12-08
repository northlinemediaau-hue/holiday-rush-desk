"""Task 2: the next lot that can ship.

Rule, on CALENDAR DATES (the time of day in the expiry value is not used for the rule):
    a lot ships only if  expiry_date > as_of + shelf_cutoff_days
so a lot that expires exactly 21 days from today is skipped. That edge is one named setting
(settings.cutoff_day_ships); the answer flags any lot that sits exactly on the cut-off and names the
lot that would be chosen under the other reading.
Of the lots that can ship, FEFO: earliest expiry first. Same date: the earlier time of day, then the
lower lot id, so the answer never changes between calls.
A lot is one product-inventory row; its id (a UUID in the data) is the lot id.
A lot with no expiry date is never eligible (reason "no_expiry_date"); a blank or unreadable quantity is
reported as "qty_missing", never as zero stock. Duplicate lot ids count once; the counts are in LotList.notes.
Demo lots (our own, item ids start with DEMO-) are ordinary lots here, so the item DEMO-EDGE can be asked about;
the dashboard summaries and the action list leave them out.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from datetime import date, datetime, timedelta

from .dates import parse_naive

REASON_EXPIRED = "expired"
REASON_TOO_SOON = "too_soon"
REASON_NO_STOCK = "no_stock"

NOT_FOUND_NO_LOT = "no_eligible_lot"
NOT_FOUND_UNKNOWN = "unknown_item"

EDGE_NOTE = "on the cut-off day: treated as too soon"
EDGE_NOTE_ALLOWED = "on the cut-off day: allowed to ship"


@dataclass(frozen=True)
class Lot:
    lot_id: str
    item: str
    location: str
    qty: float
    expires_at: datetime | None     # naive, as written
    qty_missing: bool = False

    @property
    def expires(self) -> date | None:
        return None if self.expires_at is None else self.expires_at.date()


class LotList(list):
    """A list of Lot with .notes (duplicate_lots, bad_quantity, bad_expiry)."""
    notes: dict


def lots_from_rows(rows) -> LotList:
    """rows: dicts keyed by SCO column names (uid, productId, siteLocationId, quantity, expirationDate)."""
    out, seen = LotList(), set()
    notes = {"duplicate_lots": 0, "bad_quantity": 0, "bad_expiry": 0}
    for r in rows:
        uid = str(r.get("uid"))
        if uid in seen:
            notes["duplicate_lots"] += 1
            continue
        seen.add(uid)
        raw = r.get("quantity")
        missing, qty = False, 0.0
        if raw is None or str(raw).strip() == "":
            missing = True
        else:
            try:
                qty = float(raw)
                if not math.isfinite(qty):
                    raise ValueError("not finite")
            except (ValueError, OverflowError):
                missing, qty = True, 0.0
                notes["bad_quantity"] += 1
        try:
            exp = parse_naive(r.get("expirationDate"))
        except (ValueError, OverflowError):
            exp = None
            notes["bad_expiry"] += 1
        out.append(Lot(uid, str(r.get("productId") or ""), str(r.get("siteLocationId") or ""), qty, exp, missing))
    out.notes = notes
    return out


def classify(lot: Lot, as_of: date, cutoff_days: int, cutoff_day_ships: bool = False):
    """Return (status, days_to_expiry, on_cutoff_day).

    status: eligible, expired, too_soon, no_stock. A lot with no stock is "no_stock" whatever its date.
    A lot with no expiry date is not eligible (no_expiry_date).
    """
    if isinstance(as_of, datetime):
        as_of = as_of.date()
    days = None if lot.expires is None else (lot.expires - as_of).days
    if lot.qty_missing:
        return "qty_missing", days, False
    if not lot.qty > 0:
        return REASON_NO_STOCK, days, False
    if days is None:
        return "no_expiry_date", None, False
    if days < 0:
        return REASON_EXPIRED, days, False
    if days < cutoff_days:
        return REASON_TOO_SOON, days, False
    if days == cutoff_days:
        return ("eligible" if cutoff_day_ships else REASON_TOO_SOON), days, True
    return "eligible", days, False


def _num(x):
    return int(x) if float(x) == int(x) else x


def _lot_json(lot: Lot, days):
    return {"lot_id": lot.lot_id, "qty": _num(lot.qty),
            "expires": None if lot.expires is None else lot.expires.isoformat(),
            "expires_at": None if lot.expires_at is None else lot.expires_at.strftime("%Y-%m-%d %H:%M:%S"),
            "days_to_expiry": days, "location": lot.location}


def _sort_key(lot: Lot):
    return (lot.expires_at or datetime.max, lot.lot_id)


def match_item(item: str, known_items) -> str | None:
    """Exact match first, then a case-insensitive match that must be unique."""
    item = (item or "").strip()
    if item in known_items:
        return item
    low = [k for k in known_items if k.lower() == item.lower()]
    return low[0] if len(low) == 1 else None


def _choose(mine, as_of, cutoff_days, edge_ships):
    eligible, skipped = [], []
    for lot in sorted(mine, key=_sort_key):
        status, days, edge = classify(lot, as_of, cutoff_days, edge_ships)
        if status == "eligible":
            eligible.append((lot, days, edge))
        else:
            skipped.append((lot, days, status, edge))
    return eligible, skipped


def select_next_lot(lots, item: str, as_of: date, cutoff_days: int, known_items=None,
                    cutoff_day_ships: bool = False) -> dict:
    """The task-2 answer for one item. Never raises for ordinary input.

    known_items: all item ids the product knows. An item that is known but has no lot rows is NOT
    "unknown": it is answered with found false, reason no_eligible_lot and lots_on_record 0.
    If known_items is None, an item with no lot rows is unknown.
    """
    base = {"item": (item or "").strip(), "as_of": as_of.isoformat(), "cutoff_days": cutoff_days,
            "cutoff_day_ships": bool(cutoff_day_ships),
            "rule": "ships only if it expires more than %d days after %s (calendar dates)" % (cutoff_days, as_of.isoformat())}
    by_item = {}
    for lot in lots:
        by_item.setdefault(lot.item, []).append(lot)
    name = match_item(base["item"], set(by_item) | set(known_items or ()))
    if name is None:
        base.update(found=False, reason=NOT_FOUND_UNKNOWN, lot=None, skipped=[], eligible_count=0, lots_on_record=0)
        return base
    base["item"] = name
    mine = by_item.get(name, [])
    base["lots_on_record"] = len(mine)
    eligible, skipped = _choose(mine, as_of, cutoff_days, cutoff_day_ships)
    base["skipped"] = []
    for lot, days, status, edge in skipped:
        e = _lot_json(lot, days)
        e["reason"] = status
        if edge:
            e["note"] = EDGE_NOTE
        base["skipped"].append(e)
    base["eligible_count"] = len(eligible)
    if not eligible:
        base.update(found=False, reason=NOT_FOUND_NO_LOT, lot=None)
        if not mine:
            base["note"] = "this item has no lots on record"
    else:
        lot, days, edge = eligible[0]
        base.update(found=True, reason=None, lot=_lot_json(lot, days))
        if edge:
            base["lot"]["note"] = EDGE_NOTE_ALLOWED
    # the other reading of the day-21 edge
    alt_e, _ = _choose(mine, as_of, cutoff_days, not cutoff_day_ships)
    alt = alt_e[0] if alt_e else None
    same = (alt is None and not eligible) or (alt is not None and eligible and alt[0].lot_id == eligible[0][0].lot_id)
    base["other_reading"] = {
        "cutoff_day_ships": not cutoff_day_ships,
        "same_answer": bool(same),
        "lot": None if alt is None else _lot_json(alt[0], alt[1]),
    }
    return base


def all_lots_view(lots, item: str, as_of: date, cutoff_days: int, known_items=None, names=None,
                  cutoff_day_ships: bool = False) -> dict:
    """GET /api/lots?item= : every lot of the item with its class. Contract fields plus status."""
    universe = {l.item for l in lots} | set(known_items or ())
    name = match_item(item, universe) or (item or "").strip()
    out = []
    for lot in sorted((l for l in lots if l.item == name), key=_sort_key):
        status, days, edge = classify(lot, as_of, cutoff_days, cutoff_day_ships)
        out.append({"lot_id": lot.lot_id, "qty": _num(lot.qty),
                    "expires": None if lot.expires is None else lot.expires.isoformat(),
                    "days_to_expiry": days, "status": status, "on_cutoff_day": edge})
    return {"item": name, "item_name": (names or {}).get(name, name), "as_of": as_of.isoformat(),
            "shelf_cutoff_days": cutoff_days, "lots": out}


def last_safe_day(lot: Lot, cutoff_days: int):
    """The last calendar day on which this lot still ships (edge skipped)."""
    return None if lot.expires is None else lot.expires - timedelta(days=cutoff_days + 1)
