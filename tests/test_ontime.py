import unittest
from datetime import date, datetime

from core.ontime import Shipment, build_shipments, verdict, supplier_stats, order_outcomes

AS_OF = date(2026, 12, 11)


def d(m, day, h=9):
    return datetime(2026, m, day, h)


def sh(uid="s1", sup="S1", order="o1", arrival=None, committed=d(12, 5), requested=d(12, 5)):
    return Shipment(uid, sup, order, arrival, committed, requested, True)


def v(s, basis="committed", as_of=AS_OF, grace=0):
    return verdict(s, as_of, basis, grace)


class ShipmentVerdict(unittest.TestCase):
    def test_early_is_on_time(self):
        self.assertEqual(v(sh(arrival=d(12, 3))), ("on_time", 0))

    def test_same_moment_is_on_time(self):
        self.assertEqual(v(sh(arrival=d(12, 5))), ("on_time", 0))

    def test_on_the_day_but_later_in_the_day_is_on_time(self):
        self.assertEqual(v(sh(arrival=d(12, 5, 23))), ("on_time", 0))

    def test_next_day_is_one_day_late(self):
        self.assertEqual(v(sh(arrival=d(12, 6, 0))), ("late", 1))

    def test_grace_days_move_the_line(self):
        self.assertEqual(v(sh(arrival=d(12, 6)), grace=1), ("on_time", 0))
        self.assertEqual(v(sh(arrival=d(12, 8)), grace=1), ("late", 2))

    def test_basis_changes_the_verdict(self):
        s = sh(arrival=d(12, 8), committed=d(12, 6), requested=d(12, 9))
        self.assertEqual(v(s, "committed"), ("late", 2))
        self.assertEqual(v(s, "requested"), ("on_time", 0))

    def test_no_arrival_and_promise_in_the_future_is_in_transit(self):
        self.assertEqual(v(sh(committed=d(12, 20))), ("in_transit", 0))

    def test_no_arrival_and_promise_today_is_still_in_transit(self):
        self.assertEqual(v(sh(committed=d(12, 11))), ("in_transit", 0))

    def test_no_arrival_and_promise_yesterday_is_late_so_far(self):
        self.assertEqual(v(sh(committed=d(12, 10))), ("late_so_far", 1))

    def test_arrival_after_as_of_counts_as_not_arrived(self):
        s = sh(arrival=d(12, 12), committed=d(12, 5))
        self.assertEqual(v(s), ("late_so_far", 6))

    def test_as_of_override_moves_the_result(self):
        s = sh(arrival=d(12, 8), committed=d(12, 6))
        self.assertEqual(v(s, as_of=date(2026, 12, 7))[0], "late_so_far")
        self.assertEqual(v(s, as_of=date(2026, 12, 8)), ("late", 2))

    def test_no_promise_date(self):
        self.assertEqual(v(sh(arrival=d(12, 5), committed=None))[0], "no_promise")


def many(sup, n_on, n_late, arrive=d(12, 3), late_arrive=d(12, 8), order_prefix=None):
    out = []
    for i in range(n_on):
        out.append(sh("%s-on%d" % (sup, i), sup, "%s-o-on%d" % (sup, i), arrive))
    for i in range(n_late):
        out.append(sh("%s-late%d" % (sup, i), sup, "%s-o-late%d" % (sup, i), late_arrive))
    return out


NAMES = {"S1": "One", "S2": "Two"}


def stats(ships, **kw):
    kw.setdefault("period_days", 30)
    return supplier_stats(ships, NAMES, AS_OF, **kw)


def row(a, sid):
    return [r for r in a["suppliers"] if r["id"] == sid][0]


class SupplierStats(unittest.TestCase):
    def test_counts_percent_and_late_days(self):
        r = row(stats(many("S1", 6, 2)), "S1")
        self.assertEqual((r["orders"], r["on_time"], r["late"], r["on_time_pct"]), (8, 6, 2, 75.0))
        self.assertEqual((r["late_days"], r["avg_late_days"]), (6, 3.0))
        self.assertTrue(r["enough_data"])

    def test_answer_names_its_basis_and_unit(self):
        a = stats(many("S1", 4, 0))
        self.assertEqual((a["basis"], a["unit"]), ("committed", "shipment"))
        self.assertIn("committed delivery date", a["covers"])
        self.assertEqual(stats(many("S1", 4, 0), basis="requested")["basis"], "requested")

    def test_small_sample_gives_no_percentage(self):
        r = row(stats(many("S1", 2, 1)), "S1")
        self.assertEqual((r["orders"], r["on_time_pct"], r["enough_data"]), (3, None, False))
        self.assertIn("not enough data", r["note"])

    def test_exactly_min_orders_is_enough(self):
        self.assertEqual(row(stats(many("S1", 3, 1)), "S1")["on_time_pct"], 75.0)
        self.assertIsNone(row(stats(many("S1", 3, 1), min_orders=5), "S1")["on_time_pct"])

    def test_supplier_without_shipments_still_listed(self):
        r = row(stats([]), "S2")
        self.assertEqual((r["orders"], r["on_time_pct"], r["all_delivered"]), (0, None, 0))

    def test_unknown_supplier_id_appears(self):
        self.assertIn("S9", [r["id"] for r in stats(many("S9", 1, 0))["suppliers"]])

    def test_in_transit_is_reported_not_dropped_and_not_in_the_percentage(self):
        ships = many("S1", 4, 0) + [sh("t1", "S1", "ot1", None, committed=d(12, 20)),
                                    sh("t2", "S1", "ot2", None, committed=d(12, 9)),
                                    sh("t3", "S1", "ot3", None, committed=d(12, 10))]
        r = row(stats(ships), "S1")
        self.assertEqual((r["orders"], r["on_time_pct"]), (4, 100.0))
        self.assertEqual((r["not_yet_arrived"], r["late_so_far"]), (3, 2))
        self.assertEqual(stats(ships)["total"]["late_so_far"], 2)

    def test_period_window_edges_use_the_arrival_day(self):
        # 30 days up to and including 11 Dec: 12 Nov is in, 11 Nov is out
        ships = [sh("a", "S1", "oa", d(11, 11), committed=d(11, 11)), sh("b", "S1", "ob", d(11, 12), committed=d(11, 12))]
        r = row(stats(ships, min_orders=1), "S1")
        self.assertEqual((r["orders"], r["prev_orders"], r["all_delivered"]), (1, 1, 2))

    def test_trend_needs_enough_data_in_the_previous_period(self):
        ships = [sh("p%d" % i, "S1", "op%d" % i, d(10, 25), committed=d(10, 25)) for i in range(3)]
        self.assertIsNone(row(stats(ships), "S1")["prev_on_time_pct"])
        ships.append(sh("p9", "S1", "op9", d(10, 26), committed=d(10, 26)))
        self.assertEqual(row(stats(ships), "S1")["prev_on_time_pct"], 100.0)

    def test_all_time_numbers_ignore_the_period(self):
        r = row(stats(many("S1", 5, 0), period_days=1), "S1")
        self.assertEqual((r["orders"], r["all_delivered"], r["all_on_time"]), (0, 5, 5))

    def test_total(self):
        t = stats(many("S1", 4, 0) + many("S2", 0, 4))["total"]
        self.assertEqual((t["delivered"], t["on_time"], t["on_time_pct"]), (8, 4, 50.0))

    def test_bad_basis_or_unit(self):
        with self.assertRaises(ValueError):
            stats([], basis="eta")
        with self.assertRaises(ValueError):
            stats([], unit="pallet")

    def test_orders_without_shipment_are_passed_through(self):
        r = row(stats(many("S1", 4, 0), orders_without_shipment={"S1": 7}), "S1")
        self.assertEqual(r["orders_without_shipment"], 7)


class OrderLevel(unittest.TestCase):
    def two(self, a_arr, b_arr, committed=d(12, 5)):
        return [sh("a", "S1", "o", a_arr, committed=committed), sh("b", "S1", "o", b_arr, committed=committed)]

    def outcome(self, ships, **kw):
        return order_outcomes(ships, AS_OF, **kw)["o"][0]

    def test_both_on_time(self):
        self.assertEqual(self.outcome(self.two(d(12, 3), d(12, 5))), "on_time")

    def test_mixed_is_late(self):
        self.assertEqual(self.outcome(self.two(d(12, 3), d(12, 8))), "late")

    def test_both_late_sums_the_late_days(self):
        self.assertEqual(order_outcomes(self.two(d(12, 6), d(12, 8)), AS_OF)["o"][1], 4)

    def test_one_in_transit_and_the_other_on_time_is_not_yet_arrived(self):
        self.assertEqual(self.outcome(self.two(d(12, 3), None)), "not_yet_arrived")

    def test_one_in_transit_and_the_other_late_is_late(self):
        self.assertEqual(self.outcome(self.two(d(12, 8), None)), "late")

    def test_unit_order_in_supplier_stats_counts_orders_and_is_stricter(self):
        ships = []
        for i in range(4):
            ships += [sh("a%d" % i, "S1", "o%d" % i, d(12, 3)), sh("b%d" % i, "S1", "o%d" % i, d(12, 8 if i < 2 else 4))]
        shp = row(stats(ships, min_orders=1), "S1")
        odr = row(stats(ships, min_orders=1, unit="order"), "S1")
        self.assertEqual((shp["orders"], shp["on_time"]), (8, 6))
        self.assertEqual((odr["orders"], odr["on_time"], odr["late"]), (4, 2, 2))
        self.assertEqual(stats(ships, unit="order")["unit"], "order")

    def test_order_unit_leaves_out_orders_still_in_transit(self):
        ships = self.two(d(12, 3), None)
        r = row(stats(ships, min_orders=1, unit="order"), "S1")
        self.assertEqual((r["orders"], r["all_delivered"]), (0, 0))


class Join(unittest.TestCase):
    PO = [{"uid": "o1", "supplierId": "S1"}, {"uid": "o2", "supplierId": "S2"}]

    def test_shipment_to_line_to_order_to_supplier(self):
        ships = [{"uid": "s1", "supplierId": "WRONG", "actualTimeOfArrival": "2026-12-04 09:00:00",
                  "committedTimeOfArrival": "2026-12-05 09:00:00", "requestedTimeOfArrival": "2026-12-06 09:00:00"}]
        lines = [{"supplyShipmentId": "s1", "purchaseOrderId": "o2"}, {"supplyShipmentId": "s1", "purchaseOrderId": "o2"}]
        out = build_shipments(self.PO, ships, lines)
        self.assertEqual((out[0].supplier_id, out[0].order_id, out[0].linked), ("S2", "o2", True))
        self.assertEqual(out[0].arrival, datetime(2026, 12, 4, 9))

    def test_unlinked_shipment_keeps_its_own_supplier(self):
        ships = [{"uid": "s1", "supplierId": "S1", "actualTimeOfArrival": "", "committedTimeOfArrival": "2026-12-05 09:00:00"}]
        out = build_shipments(self.PO, ships, [])
        self.assertEqual((out[0].supplier_id, out[0].order_id, out[0].linked, out[0].arrival), ("S1", None, False, None))

    def test_line_pointing_at_a_missing_order_counts_as_unlinked(self):
        ships = [{"uid": "s1", "supplierId": "S1", "actualTimeOfArrival": ""}]
        out = build_shipments(self.PO, ships, [{"supplyShipmentId": "s1", "purchaseOrderId": "ghost"}])
        self.assertFalse(out[0].linked)

    def test_no_time_zone_conversion(self):
        ships = [{"uid": "s1", "supplierId": "S1", "actualTimeOfArrival": "2026-12-04 23:30:00",
                  "committedTimeOfArrival": "2026-12-04 09:00:00"}]
        s = build_shipments(self.PO, ships, [{"supplyShipmentId": "s1", "purchaseOrderId": "o1"}])[0]
        self.assertEqual(s.arrival.date(), date(2026, 12, 4))


if __name__ == "__main__":
    unittest.main()
