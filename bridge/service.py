"""The REST service logic. Pure Python: it takes a backend and returns (status, JSON-ready body).

The ObjectScript class Rush.API only forwards the path and query to dispatch() and writes what comes back.
Field names follow ui-prototype/API-CONTRACT.md. We add a few fields (basis, unit, flags, other_reading);
the page ignores fields it does not know. Divergences from the contract are listed in BUILD-LOG.md.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from core import errorstats
from core import humidity as hum
from core import lots as L
from core import ontime as O
from core import ranking, summaries
from core.dates import UTC, parse_date, ts_text
from core.fmt import pct_of
from core.geo import parse_coordinates
from core.settings import Settings, now_instant

from . import errorlog

APP_NAME = "holiday-rush-desk"
CONTRACT_VERSION = "2.3"
SOURCE_NAMES = {"live": "Open-Meteo", "recorded": "Open-Meteo (recorded copy)", "generated": "generated history (our own data)"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message

    def body(self):
        return {"error": {"code": self.code, "message": self.message}}


class Service:
    def __init__(self, backend, settings: Settings, hooks: dict | None = None, clock=None, warehouse_uid="LOC-WARE-001",
                 mode="live"):
        self.be = backend
        self.settings = settings
        self.hooks = hooks or {}
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.warehouse_uid = warehouse_uid
        self.mode = mode

    # ---------------------------------------------------------------- routing
    def dispatch(self, method: str, path: str, query: dict | None = None):
        """Return (status, body). Never raises."""
        q = {k: (v[0] if isinstance(v, (list, tuple)) else v) for k, v in (query or {}).items()}
        route = "/" + (path or "").strip("/")
        if route.startswith("/api/"):
            route = route[4:]
        try:
            fn = self._routes().get((method.upper(), route)) or self._routes().get(("GET", route) if method.upper() == "HEAD" else (None, None))
            if fn is None:
                if any(r == route for (_, r) in self._routes()):
                    raise ApiError(405, "method_not_allowed", "That address does not accept %s." % method.upper())
                raise ApiError(404, "not_found", "No such address: %s" % route)
            return 200, fn(q)
        except ApiError as e:
            return e.status, e.body()
        except Exception as e:      # last resort: still the contract's error shape
            return 500, {"error": {"code": "internal_error", "message": "%s: %s" % (type(e).__name__, e)}}

    def dispatch_json(self, method: str, path: str, query_json: str = "{}"):
        status, body = self.dispatch(method, path, json.loads(query_json or "{}"))
        return json.dumps({"status": status, "body": body}, separators=(",", ":"), default=str)

    def _routes(self):
        return {
            ("GET", "/meta"): self.meta,
            ("GET", "/actions"): self.actions,
            ("GET", "/suppliers/on-time"): self.suppliers_on_time,
            ("GET", "/lots"): self.lots,
            ("GET", "/lots/next"): self.lots_next,
            ("GET", "/humidity"): self.humidity,
            ("GET", "/issues"): self.issues,
            ("GET", "/inventory/expiry-summary"): self.expiry_summary,
            ("GET", "/sales/late"): self.sales_late,
            ("GET", "/revenue/by-product"): self.revenue_by_product,
            ("GET", "/health/errors"): self.health_errors,
            ("POST", "/admin/ingest"): lambda q: self._hook("ingest", q),
            ("GET", "/admin/ingest"): lambda q: self._hook("ingest", q),
            ("POST", "/admin/load"): lambda q: self._hook("load", q),
            ("GET", "/admin/discover"): lambda q: self._hook("discover", q),
            ("POST", "/admin/cube"): lambda q: self._hook("cube", q),
        }

    def _hook(self, name, q):
        fn = self.hooks.get(name)
        if fn is None:
            raise ApiError(501, "not_available", "%s is not available in this build." % name)
        return fn(q)

    # ---------------------------------------------------------------- shared helpers
    def _s(self, q) -> Settings:
        s = self.settings
        if q.get("asOf"):
            try:
                s = s.with_as_of(q["asOf"])
            except ValueError:
                raise ApiError(400, "bad_request", "asOf must look like 2026-12-11.")
        return s

    def _names(self, table, key="name"):
        return {str(r["uid"]): str(r.get(key) or r["uid"]) for r in self.be.rows(table)}

    def _lots(self):
        return L.lots_from_rows(self.be.rows("ProductInventory"))

    def _item_param(self, q):
        item = (q.get("item") or "").strip()
        if not item:
            raise ApiError(400, "bad_request", "Give an item, for example ?item=PART004.")
        return item

    def _supplier_answer(self, s: Settings, basis=None, unit=None):
        basis = basis or s.on_time_basis
        unit = unit or "shipment"
        if basis not in O.BASES:
            raise ApiError(400, "bad_request", "basis must be committed or requested.")
        if unit not in ("shipment", "order"):
            raise ApiError(400, "bad_request", "unit must be shipment or order.")
        ships = O.build_shipments(self.be.rows("PurchaseOrder"), self.be.rows("SupplyShipment"), self.be.rows("SupplyShipmentLine"))
        with_ship = {sh.order_id for sh in ships if sh.order_id}
        no_ship = {}
        for po in self.be.rows("PurchaseOrder"):
            if str(po["uid"]) not in with_ship:
                sid = str(po.get("supplierId") or "")
                no_ship[sid] = no_ship.get(sid, 0) + 1
        return O.supplier_stats(ships, self._names("Supplier"), s.as_of, basis=basis, period_days=s.period_days,
                                min_orders=s.min_orders, target_pct=s.on_time_target_pct, grace_days=s.grace_days,
                                unit=unit, orders_without_shipment=no_ship)

    def _now(self, s: Settings):
        """The instant that counts as now (see core.settings.now_instant)."""
        return now_instant(s, self.clock())

    def _readings(self, s: Settings):
        """Readings the answers use: sorted, and (unless forecast windows are on) only those at or before now."""
        r = sorted(self.be.readings(), key=lambda x: x.at)
        return r if s.include_forecast else hum.observed(r, self._now(s))

    def _windows(self, s: Settings, readings):
        return hum.find_windows(readings, s.humidity_open_pct, s.humidity_clear_pct, s.as_of)

    def _open_issues(self, as_of=None):
        out = []
        closed = {"closed", "resolved", "done", "cancelled"}
        for r in self.be.issue_rows():
            if str(r.get("status") or "").strip().lower() in closed:
                continue
            kind = "humidity" if str(r.get("triggerObjectId") or "") == "RushHumidity" else "other"
            desc = str(r.get("description") or r.get("uid"))
            out.append({"id": str(r["uid"]), "kind": kind, "title": desc.split(". ")[0][:140],
                        "opened_at": _spell_opened(r) or _naive_text(r.get("recordCreatedTime")) or ((as_of or self.settings.as_of).isoformat() + " 00:00:00"),
                        "target": "#humidity" if kind == "humidity" else "#issues"})
        return sorted(out, key=lambda i: (i["opened_at"], i["id"]))

    # ---------------------------------------------------------------- endpoints
    # Default answers have exactly the fields of ui-prototype/API-CONTRACT.md (version 2). Add ?detail=1 to get
    # the same answer plus a "detail" object with the richer numbers (flags, other_reading, windows, settings).

    def _out(self, q, contract: dict, rich: dict | None = None) -> dict:
        if q.get("detail") in ("1", "true", "yes") and rich is not None:
            contract = dict(contract)
            contract["detail"] = rich
        return contract

    def meta(self, q):
        s = self._s(q)
        wh = self._warehouse()
        body = {
            "app": APP_NAME, "contract_version": CONTRACT_VERSION, "as_of": s.as_of.isoformat(),
            "generated_at": _naive(self.clock()), "mode": self.mode,
            "warehouse": wh["label"],
            "rules": {"shelf_cutoff_days": s.shelf_cutoff_days, "humidity_threshold_pct": s.humidity_open_pct,
                      "on_time_target_pct": s.on_time_target_pct, "min_deliveries": s.min_orders,
                      "period_days": s.period_days, "max_actions": s.max_actions,
                      "humidity_clear_pct": s.humidity_clear_pct},
            "items": [{"id": i, "name": n} for i, n in sorted(self._names("Product").items())],
            "sources": {
                "actions": "Built from the panels below. Order: days until it hurts, then units touched, then id. The page shows the first %d, at most two of a kind." % s.max_actions,
                "suppliers": "Purchase orders and supply shipments in the product. One delivery is one supply shipment. Promised date: %s." % _basis_label(s.on_time_basis),
                "lots": "Product inventory rows in the product. A lot ships only if it expires more than %d days from today." % s.shelf_cutoff_days,
                "expiry": "Units in product inventory rows, grouped by shelf life against the %d day cut-off." % s.shelf_cutoff_days,
                "sales": "Sales orders, sales shipments and their lines in the product. Late means past the committed delivery date.",
                "revenue": "Sales order lines in the product: line value summed per product.",
                "humidity": "Open-Meteo hourly humidity at the warehouse coordinates. Weather data by Open-Meteo.com (CC BY 4.0).",
                "issues": "Issues in the product (SC_Data.Issue). One is raised for each spell of high humidity."},
        }
        return self._out(q, body, {"settings": s.as_dict()})

    def _warehouse(self):
        for r in self.be.rows("Location"):
            if str(r["uid"]) == self.warehouse_uid:
                place = " ".join(x for x in (str(r.get("city") or ""), str(r.get("stateProvince") or "")) if x)
                return {"uid": self.warehouse_uid, "name": str(r.get("name") or self.warehouse_uid),
                        "coordinates": r.get("coordinates"), "label": "%s, %s" % (self.warehouse_uid, place or r.get("name"))}
        return {"uid": self.warehouse_uid, "name": self.warehouse_uid, "coordinates": None, "label": self.warehouse_uid}

    def actions(self, q):
        s = self._s(q)
        sup = self._supplier_answer(s)
        readings = self._readings(s)
        acts = ranking.build_actions(s, sup, self._lots(), self._names("Product"), readings, self._windows(s, readings),
                                     self._open_issues(s.as_of), now=self._now(s))
        top, more = ranking.top_n_diverse(acts, s.max_actions)
        return {"as_of": s.as_of.isoformat(), "actions": acts, "top": [a["id"] for a in top], "more": more}

    def suppliers_on_time(self, q):
        s = self._s(q)
        r = self._supplier_answer(s, q.get("basis"), q.get("unit"))
        rows = []
        for x in r["suppliers"]:
            n = x["orders"]
            rows.append({"id": x["id"], "name": x["name"], "deliveries": n, "on_time": x["on_time"], "late": x["late"],
                         "on_time_pct": pct_of(x["on_time"], n),
                         "late_days": int(x["late_days"]), "late_so_far": x["late_so_far"],
                         "prev_deliveries": x["prev_orders"],
                         "prev_on_time_pct": None})
        # prev percentage is gated by min_orders in the rich answer; the contract wants it whenever there are deliveries
        prev = self._supplier_prev_pct(s, r["basis"], r["unit"])
        for row in rows:
            row["prev_on_time_pct"] = prev.get(row["id"]) if row["prev_deliveries"] else None
        body = {"as_of": r["as_of"], "basis": r["basis"], "basis_label": _basis_label(r["basis"]),
                "period_days": r["period_days"], "min_deliveries": r["min_orders"], "target_pct": r["target_pct"],
                "has_earlier_period": r["has_earlier_period"], "suppliers": rows,
                "window_deliveries": sum(x["orders"] for x in r["suppliers"]),
                "all_deliveries": sum(x["all_delivered"] for x in r["suppliers"]),
                "product_kpi": self._product_kpi(r["basis"])}
        body["covers_all"] = body["window_deliveries"] == body["all_deliveries"]
        return self._out(q, body, r)

    def _product_kpi(self, basis):
        """The product's own KPI for this basis (contract 2.3), or None. kpi_source is set only when the product runs."""
        src = getattr(self, "kpi_source", None)
        if src is None:
            return None
        try:
            return src(basis)
        except Exception:  # noqa: BLE001
            return None

    def _supplier_prev_pct(self, s, basis, unit):
        from dataclasses import replace
        r = self._supplier_answer(replace(s, min_orders=1), basis, unit)
        return {x["id"]: x["prev_on_time_pct"] for x in r["suppliers"]}

    def _known_item(self, item):
        names = self._names("Product")
        return L.match_item(item, set(names) | {l.item for l in self._lots()}), names

    def lots(self, q):
        s = self._s(q)
        item = self._item_param(q)
        name, names = self._known_item(item)
        if name is None:
            raise ApiError(404, "unknown_item", "No item with code %s." % item)
        rich = L.all_lots_view(self._lots(), name, s.as_of, s.shelf_cutoff_days, set(names), names, s.cutoff_day_ships)
        body = {"item": rich["item"], "item_name": rich["item_name"], "as_of": rich["as_of"],
                "shelf_cutoff_days": rich["shelf_cutoff_days"],
                "lots": [{"lot_id": x["lot_id"], "qty": x["qty"], "expires": x["expires"]} for x in rich["lots"] if x["expires"]]}
        return self._out(q, body, rich)

    def lots_next(self, q):
        s = self._s(q)
        item = self._item_param(q)
        r = L.select_next_lot(self._lots(), item, s.as_of, s.shelf_cutoff_days, set(self._names("Product")), s.cutoff_day_ships)
        if r["reason"] == L.NOT_FOUND_UNKNOWN:
            raise ApiError(404, "unknown_item", "No item with code %s." % item)
        reason = r["reason"]
        if not r["found"] and r.get("lots_on_record", 0) == 0:
            reason = "no_lot_rows"
        other = r["other_reading"]
        edge = not other["same_answer"]

        def slim(x):
            return None if x is None else {"lot_id": x["lot_id"], "qty": x["qty"], "expires": x["expires"],
                                           "days_to_expiry": x["days_to_expiry"]}
        body = {"item": r["item"], "as_of": r["as_of"], "found": r["found"], "reason": reason, "cutoff_edge": edge,
                "other_reading_lot": slim(other["lot"]) if edge else None, "lot": slim(r["lot"])}
        return self._out(q, body, r)

    def humidity(self, q):
        s = self._s(q)
        now = self._now(s)
        every = sorted(self.be.readings(), key=lambda x: x.at)
        readings = every if s.include_forecast else hum.observed(every, now)
        windows = self._windows(s, readings)
        st = hum.current_status(every if s.include_forecast else readings, windows, now)
        if st["current"] is None:
            raise ApiError(503, "unavailable", "No humidity readings yet. Run the ingest command once.")
        lo = now - timedelta(days=14)
        shown = [r for r in hum.observed(every, now) if r.at >= lo]
        expected = [r for r in every if r.at > now]
        src = st["current"].source
        fetched = self.be.fetched_at() or self.clock()
        body = {
            "location": self._warehouse()["label"], "source": SOURCE_NAMES.get(src, src), "fetched_at": _naive(fetched),
            "threshold_pct": s.humidity_open_pct,
            "current": {"at": _naive(st["current"].at), "pct": st["current"].pct},
            "age_hours": st["age_hours"], "stale": st["stale"],
            "readings": [{"at": _naive(r.at), "pct": r.pct} for r in shown],
        }
        rich = {
            "clear_pct": s.humidity_clear_pct, "times_are": "UTC", "now": _naive(now), "stale_after_hours": hum.STALE_HOURS,
            "expected": [{"at": _naive(r.at), "pct": r.pct} for r in expected],
            "windows": [{"key": w.key, "start": _naive(w.start), "end": None if w.cleared_at is None else _naive(w.cleared_at),
                         "peak_pct": w.peak_pct, "open": w.is_open, "forecast": w.forecast} for w in windows],
            "attribution": "Weather data by Open-Meteo.com (CC BY 4.0), https://open-meteo.com/",
        }
        return self._out(q, body, rich)

    def issues(self, q):
        s = self._s(q)
        return {"as_of": s.as_of.isoformat(), "issues": self._open_issues(s.as_of)}

    def expiry_summary(self, q):
        s = self._s(q)
        body = summaries.expiry_contract(self._lots(), s.as_of, s.shelf_cutoff_days, s.cutoff_day_ships)
        return self._out(q, body, summaries.expiry_summary(self._lots(), s.as_of, s.shelf_cutoff_days, s.cutoff_day_ships))

    def sales_late(self, q):
        s = self._s(q)
        body = summaries.sales_late_contract(self.be.rows("SalesOrder"), self.be.rows("SalesShipment"),
                                             self.be.rows("SalesShipmentLine"), self.be.rows("SalesOrderLine"),
                                             self._names("Customer"), s.as_of)
        rich = summaries.sales_late(self.be.rows("SalesOrder"), self.be.rows("SalesShipment"),
                                    self.be.rows("SalesShipmentLine"), s.as_of)
        return self._out(q, body, rich)

    def revenue_by_product(self, q):
        s = self._s(q)
        body = summaries.revenue_contract(self.be.rows("SalesOrder"), self.be.rows("SalesOrderLine"),
                                          self._names("Product"), s.as_of)
        return self._out(q, body, summaries.revenue_by_product(self.be.rows("SalesOrder"), self.be.rows("SalesOrderLine"),
                                                               self._names("Product"), s.as_of))

    def health_errors(self, q):
        """Failures of the data load and of the humidity job, grouped by cause (idea DPI-I-772). ?source=load or humidity."""
        s = self._s(q)
        source = (q.get("source") or "").strip().lower() or None
        if source is not None and source not in errorlog.SOURCES:
            raise ApiError(400, "bad_request", "source must be load or humidity.")
        try:
            events, runs = errorlog.read(self.be)
        except Exception as e:
            raise ApiError(503, "unavailable", "The error log could not be read (%s)." % type(e).__name__)
        body = {"as_of": s.as_of.isoformat()}
        body.update(errorstats.health_answer(events, runs, source, errorlog.ERROR_CAP))
        return body

    # ---------------------------------------------------------------- helpers for the humidity job
    def warehouse_point(self):
        """(latitude, longitude, location uid) from the data, never typed in."""
        wh = self._warehouse()
        lat, lon = parse_coordinates(wh["coordinates"])
        return lat, lon, wh["uid"]


NAIVE = "%Y-%m-%d %H:%M:%S"


def _naive(dt) -> str:
    """Contract v2 datetime: no zone, as the source data writes it. Our readings and clocks are UTC."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC)
    return dt.strftime(NAIVE)


_SPELL_UID = re.compile(r"hum-(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$")


def _spell_opened(row):
    """When a humidity spell opened, read from the issue id (rush-hum-<start time>, the key of our Rush.Window record).
    The product's recordCreatedTime is the wall clock of the run that wrote the issue. It must never be compared
    with the pinned as-of date, so a humidity issue is aged from the spell's own opening time."""
    if str(row.get("triggerObjectId") or "") != "RushHumidity":
        return None
    m = _SPELL_UID.search(str(row.get("uid") or ""))
    return None if not m else "%s-%s-%s %s:%s:%s" % m.groups()


def _naive_text(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return _naive(v)
    return str(v).strip().replace("T", " ").rstrip("Z")[:19]


def _basis_label(basis: str) -> str:
    return "the supplier's committed date" if basis == "committed" else "the date Sam requested"
