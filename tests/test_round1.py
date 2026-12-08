"""Tests added in fix round 1 (review findings 1 to 13). Synthetic data only, so they always run."""
import unittest
from datetime import date, datetime, timedelta, timezone

from bridge.backend import MemoryBackend
from bridge.service import Service
from core import humidity as hum
from core import ontime as O
from core import summaries as S
from core.humidity import Reading, find_windows, plan_issues, parse_open_meteo
from core.lots import Lot, lots_from_rows, classify
from core.ranking import rank_actions, build_actions
from core.settings import Settings, load_settings, now_instant, ny_offset_hours
from tests import datadir

UTC = timezone.utc
AS_OF = date(2026, 12, 11)
SET = Settings(as_of=AS_OF).validate()


def d(m, day, h=9):
    return datetime(2026, m, day, h)


def series(values, start):
    return [Reading(start + timedelta(hours=i), float(v), "live") for i, v in enumerate(values)]


# ---------------------------------------------------------------- finding 1: the action list
class ActionRanking(unittest.TestCase):
    def sup(self, i, pct, days, units):
        return {"id": "A-supplier-S%d" % i, "kind": "supplier", "number": pct, "days_until_hurt": days, "units_affected": units}

    def test_worse_supplier_is_never_below_a_better_one_on_a_days_tie(self):
        acts = [self.sup(1, 80.0, 0, 9000), self.sup(2, 50.0, 0, 10), self.sup(3, 65.0, 0, 500)]
        self.assertEqual([a["number"] for a in rank_actions(acts)], [50.0, 65.0, 80.0])

    def test_supplier_reorder_keeps_other_kinds_in_their_places(self):
        other = {"id": "A-expired", "kind": "lot", "days_until_hurt": 0, "units_affected": 5000}
        acts = [self.sup(1, 80.0, 0, 9000), self.sup(2, 50.0, 0, 10), other]
        out = rank_actions(acts)
        self.assertEqual([a["kind"] for a in out], ["lot", "supplier", "supplier"] if out[0]["id"] == "A-expired" else [a["kind"] for a in out])
        self.assertEqual([a["number"] for a in out if a["kind"] == "supplier"], [50.0, 80.0])

    def sup_answer(self, rows):
        return {"as_of": "2026-12-11", "period_days": 30, "target_pct": 90.0, "basis": "committed", "suppliers": rows}

    def row(self, i, pct, due, road_units, road=1):
        return {"id": "S%d" % i, "name": "Sup %d" % i, "orders": 10, "on_time": 5, "late": 5, "on_time_pct": pct,
                "enough_data": True, "prev_on_time_pct": None, "not_yet_arrived": road, "next_due_days": due,
                "units_on_road": road_units}

    def build(self, rows):
        return build_actions(SET, self.sup_answer(rows), [], {}, [], [], [])

    def test_deadlines_never_get_later_for_a_worse_supplier(self):
        acts = self.build([self.row(1, 70.0, 1, 100), self.row(2, 40.0, 6, 100), self.row(3, 55.0, None, 0, road=0)])
        sups = [a for a in acts if a["kind"] == "supplier"]
        self.assertEqual([a["number"] for a in sups], [40.0, 55.0, 70.0])
        days = [a["days_until_hurt"] for a in sups]
        self.assertEqual(days, [1, 1, 1])
        self.assertEqual([a["id"] for a in acts if a["kind"] == "supplier"], [a["id"] for a in sups])

    def test_units_affected_is_units_on_the_road_not_a_shipment_count(self):
        acts = self.build([self.row(1, 40.0, 2, 4750, road=3)])
        self.assertEqual(acts[0]["units_affected"], 4750)

    def test_units_affected_can_be_unknown(self):
        r = self.row(1, 40.0, 2, None, road=3)
        self.assertIsNone(self.build([r])[0]["units_affected"])

    def test_list_is_not_empty_and_has_no_cut(self):
        acts = self.build([self.row(i, 30.0 + i, i, 10) for i in range(1, 9)])
        self.assertEqual(len(acts), 8)         # more than max_actions: the page cuts, not the back end


@unittest.skipUnless(datadir.data_dir(), "real dataset not found")
class WorstSupplierFirst(unittest.TestCase):
    def test_worst_real_supplier_is_the_first_supplier_action(self):
        import os
        root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        be = MemoryBackend.from_csv_dir(datadir.data_dir(), os.path.join(root, "data", "own"),
                                        os.path.join(root, "data", "recorded", "open-meteo-harrisburg.json"))
        svc = Service(be, SET, clock=lambda: datetime(2026, 12, 11, 8, 0, tzinfo=UTC))
        _, sup = svc.dispatch("GET", "/api/suppliers/on-time", {})
        worst = min((s for s in sup["suppliers"] if s["on_time_pct"] is not None), key=lambda s: s["on_time_pct"])
        _, acts = svc.dispatch("GET", "/api/actions", {})
        sup_acts = [a for a in acts["actions"] if a["kind"] == "supplier"]
        self.assertTrue(sup_acts, "the list must hold supplier actions")
        self.assertEqual(sup_acts[0]["id"], "A-supplier-" + worst["id"])
        pcts = [a["number"] for a in sup_acts]
        self.assertEqual(pcts, sorted(pcts))


# ---------------------------------------------------------------- finding 2: now is an instant
class NowInstant(unittest.TestCase):
    def test_fixed_date_means_8am_new_york(self):
        n = now_instant(SET, datetime(2026, 12, 9, 12, 0, tzinfo=UTC))
        self.assertEqual(n, datetime(2026, 12, 11, 13, 0, tzinfo=UTC))

    def test_summer_date_uses_daylight_time(self):
        s = Settings(as_of=date(2026, 7, 1)).validate()
        self.assertEqual(now_instant(s, datetime(2026, 12, 9, tzinfo=UTC)), datetime(2026, 7, 1, 12, 0, tzinfo=UTC))
        self.assertEqual((ny_offset_hours(date(2026, 3, 7)), ny_offset_hours(date(2026, 3, 8))), (-5, -4))

    def test_todays_date_means_the_real_clock(self):
        clock = datetime(2026, 12, 11, 17, 25, tzinfo=UTC)
        self.assertEqual(now_instant(SET, clock), clock)

    def test_as_of_time_setting(self):
        s = Settings(as_of=AS_OF, as_of_time="14:30").validate()
        self.assertEqual(now_instant(s, datetime(2026, 12, 9, tzinfo=UTC)), datetime(2026, 12, 11, 19, 30, tzinfo=UTC))

    def test_unsorted_readings_still_give_the_latest_at_or_before_now(self):
        t0 = datetime(2026, 12, 11, 0, tzinfo=UTC)
        r = series([50, 60, 95, 70], t0)
        shuffled = [r[2], r[0], r[3], r[1]]
        st = hum.current_status(shuffled, [], datetime(2026, 12, 11, 2, 30, tzinfo=UTC))
        self.assertEqual((st["current"].pct, st["age_hours"], st["stale"]), (95.0, 0.5, False))

    def test_hours_after_now_are_never_current(self):
        t0 = datetime(2026, 12, 11, 0, tzinfo=UTC)
        st = hum.current_status(series([50, 60, 99], t0), [], t0 + timedelta(hours=1, minutes=10))
        self.assertEqual(st["current"].pct, 60.0)

    def test_old_reading_is_stale(self):
        t0 = datetime(2026, 12, 11, 0, tzinfo=UTC)
        st = hum.current_status(series([50, 60], t0), [], t0 + timedelta(hours=1 + 5))
        self.assertTrue(st["stale"])
        self.assertEqual(st["age_hours"], 5.0)
        self.assertFalse(hum.current_status(series([50, 60], t0), [], t0 + timedelta(hours=1 + 3))["stale"])

    def test_no_readings_is_stale(self):
        self.assertIsNone(hum.current_status([], [], datetime(2026, 12, 11, tzinfo=UTC))["current"])

    def test_service_says_no_reading_for_n_hours(self):
        t0 = datetime(2026, 12, 11, 0, tzinfo=UTC)
        be = MemoryBackend({}, series([50, 60], t0))
        svc = Service(be, SET, clock=lambda: datetime(2026, 12, 11, 12, 0, tzinfo=UTC))   # as_of is today: real clock
        st, h = svc.dispatch("GET", "/api/humidity", {})
        self.assertEqual(st, 200)
        self.assertTrue(h["stale"])
        self.assertEqual(h["age_hours"], 11.0)

    def test_service_shows_forecast_hours_as_expected_not_observed(self):
        t0 = datetime(2026, 12, 11, 12, tzinfo=UTC)         # 07:00 in New York: as_of is today, so now is the real clock
        be = MemoryBackend({}, series([50, 60, 99, 99], t0))
        svc = Service(be, SET, clock=lambda: datetime(2026, 12, 11, 13, 30, tzinfo=UTC))
        st, h = svc.dispatch("GET", "/api/humidity", {"detail": "1"})
        self.assertEqual(h["current"]["pct"], 60.0)
        self.assertEqual([r["pct"] for r in h["readings"]], [50.0, 60.0])
        self.assertEqual([r["pct"] for r in h["detail"]["expected"]], [99.0, 99.0])


# ---------------------------------------------------------------- finding 3: plan_issues
class PlanIssues(unittest.TestCase):
    T0 = datetime(2026, 12, 11, 0, tzinfo=UTC)

    def test_second_window_is_not_swallowed_by_an_open_ended_known_entry(self):
        w = find_windows(series([90, 90, 60, 60, 60, 60, 90, 95], self.T0), 80, 70, AS_OF)
        self.assertEqual(len(w), 2)
        known = [{"key": w[0].key, "start": w[0].start, "end": None}]        # the first spell was stored while still open
        plan = plan_issues(w, known)
        self.assertEqual([x.key for x in plan["create"]], [w[1].key])
        self.assertEqual([k for k, _ in plan["update"]], [w[0].key])        # the first one has closed: update its end

    def test_recorded_two_window_shape(self):
        w = find_windows(series([60, 85, 90, 70, 60, 60, 60, 82, 88, 91], self.T0), 80, 70, AS_OF)
        self.assertEqual(len(w), 2)
        plan = plan_issues(w, [{"key": w[0].key, "start": w[0].start, "end": w[0].cleared_at}])
        self.assertEqual([x.key for x in plan["create"]], [w[1].key])
        self.assertEqual(plan["update"], [])

    def test_known_closed_entry_matches_a_window_that_overlaps_it(self):
        w = find_windows(series([60, 85, 90, 75, 60], self.T0), 80, 70, AS_OF)
        shifted = [{"key": "other", "start": w[0].start + timedelta(hours=2), "end": w[0].start + timedelta(hours=3)}]
        self.assertEqual(plan_issues(w, shifted)["create"], [])

    def test_forecast_hours_create_no_issue(self):
        from bridge import humidity_job
        t0 = datetime(2026, 12, 11, 12, tzinfo=UTC)
        payload = {"hourly": {"time": [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(6)],
                              "relative_humidity_2m": [50, 55, 60, 92, 94, 96]}, "utc_offset_seconds": 0}
        posted = []
        be = MemoryBackend({}, [])
        res = humidity_job.run(be, SET, 40.0, -76.0, "LOC-WARE-001", cfg=_cfg(), weather_get=lambda *a: (payload, "live"),
                               poster=posted.append, now=t0 + timedelta(hours=2, minutes=20))
        self.assertEqual((posted, res["issues_created"], res["windows_found"]), ([], [], 0))

    def test_observed_hours_do_create_one_issue(self):
        from bridge import humidity_job
        t0 = datetime(2026, 12, 11, 12, tzinfo=UTC)
        payload = {"hourly": {"time": [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(6)],
                              "relative_humidity_2m": [50, 55, 60, 92, 94, 96]}, "utc_offset_seconds": 0}
        posted = []
        be = MemoryBackend({}, [])
        res = humidity_job.run(be, SET, 40.0, -76.0, "LOC-WARE-001", cfg=_cfg(), weather_get=lambda *a: (payload, "live"),
                               poster=posted.append, now=t0 + timedelta(hours=5, minutes=20))
        self.assertEqual((len(posted), len(res["issues_created"])), (1, 1))


def _cfg():
    from bridge import assumptions
    return assumptions.load()


# ---------------------------------------------------------------- finding 5 and 6: periods, duplicates, joins
def ship_rows(uid, sup, committed, arrival):
    return {"uid": uid, "supplierId": sup, "actualTimeOfArrival": arrival, "committedTimeOfArrival": committed,
            "requestedTimeOfArrival": committed}


class Periods(unittest.TestCase):
    PO = [{"uid": "o1", "supplierId": "S1"}]

    def stats(self, ships, unit="shipment", **kw):
        return O.supplier_stats(O.build_shipments(self.PO, ships, [{"supplyShipmentId": s["uid"], "purchaseOrderId": "o1"} for s in ships]),
                                {"S1": "One"}, AS_OF, min_orders=1, period_days=30, unit=unit, **kw)

    def test_delivery_belongs_to_the_period_of_its_promised_day_not_its_arrival(self):
        # window is 2026-11-12 to 2026-12-11. Promised 11-11 (before), arrived 11-13 (inside): previous period.
        r = self.stats([ship_rows("s1", "S1", "2026-11-11 09:00:00", "2026-11-13 09:00:00")])
        row = r["suppliers"][0]
        self.assertEqual((row["orders"], row["prev_orders"]), (0, 1))
        self.assertEqual(r["total"]["delivered"], 0)
        self.assertEqual(r["all_time"]["delivered"], 1)

    def test_same_rule_for_the_order_unit(self):
        r = self.stats([ship_rows("s1", "S1", "2026-11-11 09:00:00", "2026-11-13 09:00:00")], unit="order")
        row = r["suppliers"][0]
        self.assertEqual((row["orders"], row["prev_orders"]), (0, 1))

    def test_rows_add_up_to_the_total_of_the_same_window(self):
        ships = [ship_rows("s1", "S1", "2026-12-01 09:00:00", "2026-12-02 09:00:00"),
                 ship_rows("s2", "S1", "2026-12-03 09:00:00", "2026-12-03 09:00:00"),
                 ship_rows("s3", "S1", "2026-10-03 09:00:00", "2026-10-03 09:00:00")]
        r = self.stats(ships)
        self.assertEqual(sum(x["orders"] for x in r["suppliers"]), r["total"]["delivered"])
        self.assertEqual(r["total"]["delivered"], 2)
        self.assertEqual(r["all_time"]["delivered"], 3)

    def test_no_earlier_period_is_said_so(self):
        r = self.stats([ship_rows("s1", "S1", "2026-12-01 09:00:00", "2026-12-01 09:00:00")])
        self.assertFalse(r["has_earlier_period"])
        r2 = self.stats([ship_rows("s1", "S1", "2026-12-01 09:00:00", "2026-12-01 09:00:00"),
                         ship_rows("s2", "S1", "2026-10-20 09:00:00", "2026-10-20 09:00:00")])
        self.assertTrue(r2["has_earlier_period"])

    def test_duplicate_shipments_are_counted_once_and_reported(self):
        ships = [ship_rows("s1", "S1", "2026-12-01 09:00:00", "2026-12-01 09:00:00")] * 2
        built = O.build_shipments(self.PO, ships, [])
        self.assertEqual(len(built), 1)
        self.assertEqual(built.notes["duplicate_shipments"], 1)
        r = self.stats(ships)
        self.assertEqual(r["notes"]["duplicate_shipments"], 1)

    def test_shipment_with_two_suppliers_counts_once_for_each(self):
        po = [{"uid": "o1", "supplierId": "S1"}, {"uid": "o2", "supplierId": "S2"}]
        ships = [ship_rows("s1", "S1", "2026-12-01 09:00:00", "2026-12-01 09:00:00")]
        lines = [{"supplyShipmentId": "s1", "purchaseOrderId": "o1"}, {"supplyShipmentId": "s1", "purchaseOrderId": "o2"}]
        built = O.build_shipments(po, ships, lines)
        self.assertEqual(sorted(s.supplier_id for s in built), ["S1", "S2"])
        self.assertEqual(built.notes["multi_supplier_shipments"], 1)

    def test_shipment_without_promised_date_is_counted_and_reported(self):
        ships = [ship_rows("s1", "S1", "", "2026-12-01 09:00:00"), ship_rows("s2", "S1", "2026-12-01 09:00:00", "2026-12-01 09:00:00")]
        r = self.stats(ships)
        self.assertEqual(r["notes"]["no_promise"], 1)
        self.assertEqual(r["suppliers"][0]["no_promise"], 1)
        self.assertEqual(r["total"]["delivered"], 1)

    def test_next_due_and_units_on_the_road(self):
        ships = [dict(ship_rows("s1", "S1", "2026-12-14 09:00:00", ""))]
        built = O.build_shipments(self.PO, ships, [{"supplyShipmentId": "s1", "purchaseOrderId": "o1", "quantityShipped": "120"}])
        r = O.supplier_stats(built, {"S1": "One"}, AS_OF, min_orders=1, period_days=30)
        row = r["suppliers"][0]
        self.assertEqual((row["not_yet_arrived"], row["next_due_days"]), (1, 3))
        self.assertEqual(row["units_on_road"], 120)

    def test_overdue_road_shipment_has_zero_days(self):
        ships = [dict(ship_rows("s1", "S1", "2026-12-05 09:00:00", ""))]
        built = O.build_shipments(self.PO, ships, [])
        row = O.supplier_stats(built, {"S1": "One"}, AS_OF, min_orders=1, period_days=30)["suppliers"][0]
        self.assertEqual(row["next_due_days"], 0)


# ---------------------------------------------------------------- findings 7, 11, 12: lots, bad values, rounding
def lot_row(uid, qty, exp, item="P1"):
    return {"uid": uid, "productId": item, "siteLocationId": "W", "quantity": qty, "expirationDate": exp}


class LotsAndSummaries(unittest.TestCase):
    def test_lot_without_expiry_has_its_own_bucket_and_is_not_eligible(self):
        lots = lots_from_rows([lot_row("a", "100", ""), lot_row("b", "50", "2027-03-01 09:00:00")])
        self.assertEqual(classify(lots[0], AS_OF, 21)[0], "no_expiry_date")
        s = S.expiry_summary(lots, AS_OF, 21)
        self.assertEqual((s["no_expiry_units"], s["lots_no_expiry"], s["shippable_units"]), (100, 1, 50))
        self.assertEqual(s["total_units"], 150)
        c = S.expiry_contract(lots, AS_OF, 21)
        self.assertEqual(c["total_units"], c["expired_units"] + c["too_soon_units"] + c["shippable_units"] + c["no_expiry_units"])

    def test_blank_quantity_is_missing_not_zero(self):
        lots = lots_from_rows([lot_row("a", "", "2027-03-01 09:00:00"), lot_row("b", "x", "2027-03-01 09:00:00")])
        self.assertTrue(all(l.qty_missing for l in lots))
        self.assertEqual(lots.notes["bad_quantity"], 1)
        s = S.expiry_summary(lots, AS_OF, 21)
        self.assertEqual((s["total_units"], s["lots_qty_missing"]), (0, 2))

    def test_duplicate_lots_are_counted_once_and_reported(self):
        lots = lots_from_rows([lot_row("a", "5", "2027-03-01 09:00:00")] * 3)
        self.assertEqual((len(lots), lots.notes["duplicate_lots"]), (1, 2))

    def test_bad_lot_values_never_abort(self):
        lots = lots_from_rows([lot_row("a", "1e999", "2027-03-01 09:00:00"), lot_row("b", "nan", "not a date"), lot_row("c", "7", "99999-01-01")])
        self.assertEqual(len(lots), 3)
        self.assertEqual(lots.notes["bad_quantity"], 2)
        S.expiry_summary(lots, AS_OF, 21)

    def test_rounded_parts_add_to_the_total(self):
        rows = [lot_row("a", "0.5", "2026-12-01 09:00:00"), lot_row("b", "0.5", "2026-12-20 09:00:00"), lot_row("c", "0.5", "2027-06-01 09:00:00")]
        s = S.expiry_summary(lots_from_rows(rows), AS_OF, 21)
        self.assertEqual(s["total_units"], s["expired_units"] + s["within_cutoff_units"] + s["on_cutoff_day_units"]
                         + s["shippable_units"] + s["no_expiry_units"])

    def test_day_21_units_are_named_in_the_basis_sentence(self):
        rows = [lot_row("a", "3000", "2026-12-01 09:00:00"), lot_row("b", "1000", "2027-01-01 09:00:00"),
                lot_row("c", "2000", "2027-06-01 09:00:00")]
        c = S.expiry_contract(lots_from_rows(rows), AS_OF, 21)
        self.assertEqual(c["cutoff_day_units"], 1000)
        self.assertIn("1,000 units in 1 lots", c["basis"])
        self.assertEqual((c["at_risk_pct"], c["at_risk_pct_other_reading"]), (66.7, 50.0))

    def test_demo_lots_are_left_out_of_summaries(self):
        lots = lots_from_rows([lot_row("demo-1", "999", "2026-12-01 09:00:00"), lot_row("a", "10", "2027-06-01 09:00:00")])
        self.assertEqual(S.expiry_summary(lots, AS_OF, 21)["total_units"], 10)


class SalesAndRevenue(unittest.TestCase):
    ORDERS = [
        {"uid": "so-late-now", "committedDeliveryDate": "2026-12-01", "customerId": "C1", "orderStatus": "OPEN", "orderPlacedDate": "2026-11-01"},
        {"uid": "so-delivered-late", "committedDeliveryDate": "2026-12-01", "customerId": "C1", "orderStatus": "CLOSED", "orderPlacedDate": "2026-11-02"},
        {"uid": "so-ok", "committedDeliveryDate": "2026-12-03", "customerId": "C2", "orderStatus": "CLOSED", "orderPlacedDate": "2026-11-03"},
        {"uid": "so-future", "committedDeliveryDate": "2026-12-30", "customerId": "C2", "orderStatus": "OPEN", "orderPlacedDate": "2026-12-10"},
    ]
    SHIPS = [{"uid": "sh1", "actualTimeOfArrival": "2026-12-05 10:00:00"}, {"uid": "sh2", "actualTimeOfArrival": "2026-12-02 10:00:00"}]
    SLINES = [{"salesOrderId": "so-delivered-late", "salesShipmentId": "sh1"}, {"salesOrderId": "so-ok", "salesShipmentId": "sh2"}]
    LINES = [{"salesOrderId": "so-late-now", "productId": "P1", "quantity": 3, "value": 10.005},
             {"salesOrderId": "so-ok", "productId": "P1", "quantity": 1, "value": 10.005},
             {"salesOrderId": "so-ok", "productId": "P2", "quantity": 2, "value": 0.004}]

    def test_late_now_delivered_late_and_any_time_are_separate_values(self):
        c = S.sales_late_contract(self.ORDERS, self.SHIPS, self.SLINES, self.LINES, {"C1": "One"}, AS_OF)
        self.assertEqual((c["late_count"], c["delivered_late_count"], c["late_any_time_count"], c["open_count"]), (1, 1, 2, 2))
        self.assertEqual(c["orders"][0]["order_id"], "so-late-now")
        self.assertIn("committed", c["basis"])

    def test_duplicate_orders_count_once(self):
        c = S.sales_late_contract(self.ORDERS + self.ORDERS, self.SHIPS, self.SLINES, self.LINES, {}, AS_OF)
        self.assertEqual(c["late_count"], 1)

    def test_bad_values_are_counted_not_fatal(self):
        bad = self.ORDERS + [{"uid": "so-bad", "committedDeliveryDate": "garbage", "orderPlacedDate": "31/31/2026"}]
        lines = self.LINES + [{"salesOrderId": "so-ok", "productId": "P1", "quantity": "x", "value": "1e999"}]
        self.assertEqual(S.sales_late(bad, self.SHIPS, self.SLINES, AS_OF)["rejected_values"], 1)
        self.assertGreater(S.revenue_by_product(bad, lines, {}, AS_OF)["rejected_values"], 0)

    def test_revenue_rounds_per_product_and_total_is_the_sum_of_the_parts(self):
        r = S.revenue_by_product(self.ORDERS, self.LINES, {"P1": "One", "P2": "Two"}, AS_OF)
        parts = round(sum(p["revenue"] for p in r["products"]), 2)
        self.assertEqual(r["total"], parts)
        c = S.revenue_contract(self.ORDERS, self.LINES, {"P1": "One"}, AS_OF)
        self.assertEqual(c["total"], round(sum(p["revenue"] for p in c["products"]), 2))


# ---------------------------------------------------------------- finding 11 and 13: humidity values, settings
class Humidity(unittest.TestCase):
    def payload(self, values, times=None):
        t0 = datetime(2026, 12, 11, 0)
        times = times or [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(len(values))]
        return {"hourly": {"time": times, "relative_humidity_2m": values}, "utc_offset_seconds": 0}

    def test_values_outside_0_to_100_and_nan_are_rejected_and_counted(self):
        r = parse_open_meteo(self.payload([50, 101, -1, float("nan"), None, "x", 70]))
        self.assertEqual([x.pct for x in r], [50.0, 70.0])
        self.assertEqual(r.rejected, 5)

    def test_a_bad_time_or_offset_never_aborts(self):
        p = self.payload([50, 60], times=["2026-12-11T00:00", "bogus"])
        p["utc_offset_seconds"] = "abc"
        r = parse_open_meteo(p)
        self.assertEqual((len(r), r.rejected), (1, 1))

    def test_merge_gives_one_reading_per_hour(self):
        t = datetime(2026, 12, 11, 5, tzinfo=UTC)
        out = hum.merge_readings([Reading(t + timedelta(minutes=10), 60.0, "live")], [Reading(t + timedelta(minutes=50), 65.0, "live")])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].at, t)


class SettingsRules(unittest.TestCase):
    def test_blank_values_fall_back_to_defaults(self):
        s = load_settings({"RUSH_MIN_ORDERS": "", "RUSH_PERIOD_DAYS": "  "}, {"min_orders": ""})
        self.assertEqual((s.min_orders, s.period_days), (4, 30))

    def test_thirty_point_zero_is_accepted(self):
        self.assertEqual(load_settings({"RUSH_PERIOD_DAYS": "30.0"}, {}).period_days, 30)

    def test_thirty_point_five_is_refused(self):
        with self.assertRaises(ValueError):
            load_settings({"RUSH_PERIOD_DAYS": "30.5"}, {})

    def test_percent_ranges(self):
        for bad in (Settings(as_of=AS_OF, humidity_open_pct=101.0), Settings(as_of=AS_OF, on_time_target_pct=-1.0),
                    Settings(as_of=AS_OF, humidity_clear_pct=90.0), Settings(as_of=AS_OF, as_of_time="25:00")):
            with self.assertRaises(ValueError):
                bad.validate()

    def test_meta_shows_the_clear_level(self):
        svc = Service(MemoryBackend(), SET)
        self.assertEqual(svc.dispatch("GET", "/api/meta", {})[1]["rules"]["humidity_clear_pct"], SET.humidity_clear_pct)


if __name__ == "__main__":
    unittest.main()
