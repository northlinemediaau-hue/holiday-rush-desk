"""The "do first today" list.

Rule (the same rule the dashboard page shows under "Why this order?"):
  1. Sort by days_until_hurt, smallest first. Zero or less means it already costs us.
     An action with no deadline (None) goes last.
  2. Ties: the action that touches more units goes first.
  3. Ties: the lower id goes first.
  4. Supplier actions: the deadline is the days until that supplier's next shipment on the road is due
     (0 if one is already overdue). A worse supplier is never less urgent than a better one: its deadline is
     the smallest of its own and the deadlines of every supplier with a higher on-time percentage.
     If two supplier actions still tie on days, the lower on-time percentage goes first.
  5. The humidity action touches all stock in the building that is not expired ("stock exposed"), so it wins
     ties on units among the act-now actions.
build_actions returns every candidate in this order. top_n_diverse picks the ones the page shows: the first
max_actions, but at most two of the same kind (supplier, lot, humidity, issue). The others stay in the full list.
"""
from __future__ import annotations

from datetime import date

from .fmt import pct_text
from .lots import classify, select_next_lot
from . import humidity as hum

INF = float("inf")


def _days(a):
    d = a.get("days_until_hurt")
    return INF if d is None else max(0, d)


def rank_actions(actions) -> list:
    """A new list in rank order. The input is not changed.
    After the plain sort, supplier actions that tie on days are put in on-time percentage order (lowest first)."""
    out = sorted(actions, key=lambda a: (_days(a), -(a.get("units_affected") or 0), str(a.get("id"))))
    i = 0
    while i < len(out):
        j = i
        while j < len(out) and _days(out[j]) == _days(out[i]):
            j += 1
        slots = [k for k in range(i, j) if out[k].get("kind") == "supplier"]
        if len(slots) > 1:
            group = sorted((out[k] for k in slots), key=lambda a: (_pct_key(a), str(a.get("id"))))
            for k, a in zip(slots, group):
                out[k] = a
        i = j
    return out


def _pct_key(a):
    p = a.get("number")
    return INF if p is None else float(p)


def top_n_diverse(ranked, n: int = 5, per_kind: int = 2):
    """The actions the page shows. Walk the ranked list; take an action unless two of its kind are already in.
    Returns (top, more): top is a list of actions (at most n, in rank order), more is a list of
    {"kind", "count"}: how many actions of each kind are not in top (kinds with none are left out)."""
    top, taken = [], {}
    for a in ranked:
        k = a.get("kind")
        if len(top) < n and taken.get(k, 0) < per_kind:
            top.append(a)
            taken[k] = taken.get(k, 0) + 1
    ids = {id(a) for a in top}
    more = {}
    for a in ranked:
        if id(a) not in ids:
            more[a.get("kind")] = more.get(a.get("kind"), 0) + 1
    return top, [{"kind": k, "count": c} for k, c in sorted(more.items())]


def _in_days(n) -> str:
    return "In %d day%s" % (n, "" if n == 1 else "s")


def _n_days(n) -> str:
    return "%d day%s" % (n, "" if n == 1 else "s")


def _age_days(opened, as_of):
    try:
        return max(0, (as_of - date.fromisoformat(str(opened)[:10])).days)
    except ValueError:
        return 0


def _pct_text(p):
    return str(int(p)) if float(p) == int(p) else "%.1f" % p


def build_actions(settings, supplier_answer: dict, lots, items: dict, readings, windows, open_issues,
                  exclude_lot_prefix: str = "demo-", now=None) -> list:
    """All candidate actions, ranked. Nothing is cut here (the page shows the first settings.max_actions).

    items: {item_id: name}. open_issues: list of dicts with id, kind, title, opened_at.
    now: the instant that counts as "now" (default: the end of settings.as_of). Readings after it are not used.
    Lots our own demo lots (see summaries.is_demo) never produce actions.
    """
    s = settings
    acts = []
    real_lots = [l for l in lots if not _is_demo(l, exclude_lot_prefix)]

    status = hum.current_status(readings, windows, now if now is not None else s.as_of)
    cur, w = status["current"], status["open_window"]
    exposed = 0
    for l in real_lots:
        if classify(l, s.as_of, s.shelf_cutoff_days, s.cutoff_day_ships)[0] not in ("expired", "qty_missing") and l.qty > 0:
            exposed += l.qty
    if cur is not None and w is not None:
        age = status["age_hours"]
        if status["stale"]:
            title = "Check the dry-goods aisles: humidity was %s%% %s ago" % (_pct_text(cur.pct), _hours_text(age))
        else:
            title = "Check the dry-goods aisles: humidity is %s%%" % _pct_text(cur.pct)
        acts.append({
            "id": "A-humidity", "kind": "humidity", "title": title,
            "reason": "It has been at or above %s%% since %s. It clears at %s%% or less. "
                      "Cookies and crackers can go soft. %s units of stock exposed (everything in the building that has not expired)."
                      % (_pct_text(s.humidity_open_pct), w.start.strftime("%d %b %H:%M UTC"), _pct_text(s.humidity_clear_pct),
                         format(int(round(exposed)), ",")),
            "number": cur.pct, "unit": "%", "number_label": "humidity now, alert at %s" % _pct_text(s.humidity_open_pct),
            "days_until_hurt": 0, "units_affected": int(round(exposed)), "target": "#humidity"})

    exp_units = exp_lots = 0
    per_item = {}
    for l in real_lots:
        st, _, _ = classify(l, s.as_of, s.shelf_cutoff_days, s.cutoff_day_ships)
        if st == "expired":
            exp_units += l.qty
            exp_lots += 1
            per_item[l.item] = per_item.get(l.item, 0) + l.qty
    if exp_lots:
        worst = max(sorted(per_item), key=lambda k: per_item[k])
        acts.append({
            "id": "A-expired", "kind": "lot",
            "title": "Pull %d expired lots (%d units) off the racks" % (exp_lots, exp_units),
            "reason": "Expired lots still count as stock. Biggest: %s, %d units. They must not ship."
                      % (items.get(worst, worst), per_item[worst]),
            "number": int(exp_units), "unit": "units", "number_label": "expired and still in stock",
            "days_until_hurt": 0, "units_affected": int(exp_units), "target": "#stock?item=%s" % worst})

    acts.extend(_supplier_actions(s, supplier_answer))

    cands = []
    for item in sorted({l.item for l in real_lots}):
        a = select_next_lot(real_lots, item, s.as_of, s.shelf_cutoff_days, cutoff_day_ships=s.cutoff_day_ships)
        if a["found"]:
            lot = a["lot"]
            cands.append((lot["days_to_expiry"] - s.shelf_cutoff_days, item, lot))
    cands.sort(key=lambda c: (c[0], c[1], c[2]["lot_id"]))
    for left, item, lot in cands:
        acts.append({
            "id": "A-lot-" + lot["lot_id"], "kind": "lot",
            "title": "Ship lot %s of %s first" % (lot["lot_id"][:8], items.get(item, item)),
            "reason": "It is the next safe lot, with %s left. %s it is too close to expiry to ship."
                      % (_n_days(lot["days_to_expiry"]), _in_days(left)),
            "number": lot["days_to_expiry"], "unit": "days", "number_label": "left on the lot",
            "days_until_hurt": left, "units_affected": lot["qty"], "target": "#stock?item=%s" % item})

    others = sorted([i for i in open_issues if i.get("kind") == "other"], key=lambda i: i.get("opened_at") or "")
    if others:
        o = others[0]
        acts.append({
            "id": "A-issue-" + str(o["id"]), "kind": "issue", "title": "Get this fixed: " + str(o.get("title")),
            "reason": "Open since %s." % str(o.get("opened_at"))[:10], "number": _age_days(o.get("opened_at"), s.as_of), "unit": "days",
            "number_label": "days open", "days_until_hurt": None, "units_affected": 0,
            "target": o.get("target", "#issues")})

    return rank_actions(acts)


def _hours_text(h) -> str:
    h = int(round(h or 0))
    return "%d hour%s" % (h, "" if h == 1 else "s")


def _is_demo(lot, prefix) -> bool:
    return str(lot.lot_id).startswith(prefix) or str(lot.item).upper().startswith("DEMO-")


def _supplier_actions(s, supplier_answer: dict) -> list:
    rows = []
    for sup in supplier_answer.get("suppliers", []):
        pct = sup.get("on_time_pct")
        if not sup.get("enough_data") or pct is None:
            continue
        if pct >= supplier_answer["target_pct"] - 15:
            continue
        rows.append(sup)
    rows.sort(key=lambda x: (x["on_time_pct"], str(x["id"])))        # worst first
    # A worse supplier is never less urgent than a better one: take the running smallest deadline from the best side.
    eff, running = {}, None
    for sup in reversed(rows):
        own = sup.get("next_due_days")
        if own is not None and (running is None or own < running):
            running = own
        eff[sup["id"]] = running
    out = []
    for sup in rows:
        pct = sup["on_time_pct"]
        prev = sup.get("prev_on_time_pct")
        prev_txt = "" if prev is None else ", was %s%%" % pct_text(prev)
        n_open = sup.get("not_yet_arrived", 0)
        road = sup.get("units_on_road")
        if n_open:
            tail = " %d shipment%s still in transit." % (n_open, "" if n_open == 1 else "s")
        else:
            tail = " Nothing in transit."
        out.append({
            "id": "A-supplier-" + sup["id"], "kind": "supplier",
            "title": "Call %s about late deliveries" % sup["name"],
            "reason": "%d of %d deliveries were late in the last %d days (%s%% on time by %s%s).%s"
                      % (sup["late"], sup["orders"], supplier_answer["period_days"], pct_text(pct),
                         "the supplier's committed date" if supplier_answer.get("basis", "committed") == "committed"
                         else "the date Sam requested", prev_txt, tail),
            "number": pct, "unit": "%", "number_label": "on time, last %d days" % supplier_answer["period_days"],
            "days_until_hurt": eff[sup["id"]], "units_affected": None if road is None else int(road),
            "target": "#suppliers"})
    return out
