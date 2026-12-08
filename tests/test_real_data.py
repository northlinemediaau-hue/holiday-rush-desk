"""The core logic against the organiser's real files, checked two ways:
 - tools/oracle.py (written separately from core, same author), and
 - tests/fixtures/expected.json (made by a different script by a different worker).
Skipped, with a message, when the files are not present (see tests/datadir.py). The workflows fetch them.
"""
import hashlib
import json
import os
import unittest
from datetime import date

from core import dataset, mapping
from core import lots as L
from core import ontime as O
from core import summaries as S
from tests import datadir
from tools import oracle

DATA = datadir.data_dir()
HERE = os.path.dirname(os.path.abspath(__file__))
AS_OF = date(2026, 12, 11)
CFG = dataset.load_config()
with open(os.path.join(HERE, "fixtures", "expected.json"), encoding="utf-8") as _f:
    EXPECTED = json.load(_f)


def table(name):
    """(rows keyed by SCO column names, rejected) for one real file."""
    t = mapping.BY_CSV[name.lower() + ".csv"]
    _, rows, rej, _ = mapping.transform_rows(t, datadir.read_text(DATA, name))
    return rows, rej


@unittest.skipUnless(DATA, "real dataset not found: set RUSH_TEST_DATA or run scripts/fetch_dataset")
class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = {n: table(n)[0] for n in ("suppliers", "purchaseOrders", "supplyShipments", "supplyShipmentLines",
                                          "productInventory", "products", "salesOrders", "salesOrderLines",
                                          "salesShipments", "salesShipmentLines")}
        cls.ships = O.build_shipments(cls.t["purchaseOrders"], cls.t["supplyShipments"], cls.t["supplyShipmentLines"])
        cls.names = {r["uid"]: r["name"] for r in cls.t["suppliers"]}
        cls.lots = L.lots_from_rows(cls.t["productInventory"])
        cls.known = {r["uid"] for r in cls.t["products"]}

    # ---- the files themselves
    def test_files_are_the_pinned_ones(self):
        for name, want in CFG["files"].items():
            stem = name[:-4]
            for cand in (name, "dataset__" + name):
                p = os.path.join(DATA, cand)
                if os.path.exists(p):
                    with open(p, "rb") as f:
                        self.assertIsNone(dataset.check_bytes(CFG, name, f.read()), name)
                    break
            else:
                self.fail("missing " + name)

    def test_every_file_loads_through_the_mapping_with_no_rejects_and_the_right_row_count(self):
        for t in mapping.TABLES:
            rows, rej = table(t.csv_name[:-4])
            self.assertEqual(rej, [], t.csv_name)
            self.assertEqual(len(rows), CFG["files"][t.csv_name]["rows"], t.csv_name)

    def test_mixed_number_styles_and_leading_zero_zip_survive(self):
        locs = {r["uid"]: r for r in table("locations")[0]}
        self.assertEqual(locs["SUP-0003"]["postalCode"], "05401")
        self.assertEqual(locs["LOC-WARE-001"]["coordinates"], "40.264070, -76.795410")
        q = {r["uid"][:8]: r["quantity"] for r in self.t["productInventory"]}
        self.assertEqual((q["b271d9a8"], q["aa0ef143"]), (2239, 480))

    # ---- task 1 against expected.json
    def test_every_supplier_matches_expected_json(self):
        a = O.supplier_stats(self.ships, self.names, AS_OF, "committed", period_days=30)
        got = {r["id"]: r for r in a["suppliers"]}
        want = EXPECTED["supplier_on_time"]
        self.assertEqual(sorted(got), sorted(want))
        for sid, w in want.items():
            g = got[sid]
            self.assertEqual(g["all_delivered"], w["delivered"], sid)
            self.assertEqual(g["all_on_time"], w["on_time"], sid)
            self.assertEqual(g["all_late"], w["late"], sid)
            self.assertEqual(g["not_yet_arrived"], w["not_yet_arrived"], sid)
            self.assertAlmostEqual(g["avg_late_days"], w["avg_late_days"], places=1, msg=sid)
            self.assertAlmostEqual(g["all_on_time_pct"], w["on_time_pct"], places=1, msg=sid)
            self.assertEqual(g["name"], w["name"])
            self.assertEqual(g["orders"] + 0, g["all_delivered"], sid)   # all deliveries fall inside the 30 days at 11 Dec

    def test_the_headline_numbers_from_the_profile(self):
        a = O.supplier_stats(self.ships, self.names, AS_OF)
        for t in (a["all_time"], a["total"]):      # at 11 Dec every committed day is inside the 30 day window
            self.assertEqual((t["delivered"], t["on_time"], t["on_time_pct"], t["not_yet_arrived"], t["late_so_far"]),
                             (1667, 994, 59.6, 110, 22))

    def test_requested_basis_headline(self):
        a = O.supplier_stats(self.ships, self.names, AS_OF, "requested")
        t = a["all_time"]
        self.assertEqual((t["delivered"], t["on_time"], t["on_time_pct"]), (1667, 1381, 82.8))
        # window total: 22 deliveries arrived early for a requested day after 11 Dec, so they are in no period yet
        w = a["total"]
        self.assertEqual((w["delivered"], w["on_time"], w["on_time_pct"]), (1645, 1359, 82.6))

    def test_rows_add_up_to_total_for_every_window_and_unit(self):
        for unit in ("shipment", "order"):
            for period in (7, 30):
                a = O.supplier_stats(self.ships, self.names, AS_OF, period_days=period, unit=unit)
                self.assertEqual(sum(r["orders"] for r in a["suppliers"]), a["total"]["delivered"], (unit, period))
                self.assertEqual(sum(r["on_time"] for r in a["suppliers"]), a["total"]["on_time"], (unit, period))

    def test_no_earlier_period_in_this_data(self):
        a = O.supplier_stats(self.ships, self.names, AS_OF)
        self.assertFalse(a["has_earlier_period"])
        self.assertTrue(all(r["prev_orders"] == 0 for r in a["suppliers"]))
        self.assertTrue(O.supplier_stats(self.ships, self.names, AS_OF, period_days=7)["has_earlier_period"])

    def test_supplier_road_numbers(self):
        a = {r["id"]: r for r in O.supplier_stats(self.ships, self.names, AS_OF)["suppliers"]}
        self.assertEqual(sum(r["not_yet_arrived"] for r in a.values()), 110)
        for r in a.values():
            self.assertGreater(r["units_on_road"], 0)
            self.assertIsNotNone(r["next_due_days"])

    def test_core_equals_oracle_for_both_bases_and_two_dates(self):
        for basis in ("committed", "requested"):
            for as_of in (date(2026, 12, 11), date(2026, 12, 9), date(2026, 12, 1)):
                a = {r["id"]: r for r in O.supplier_stats(self.ships, self.names, as_of, basis)["suppliers"]}
                want = oracle.suppliers_on_time(DATA, as_of, basis)
                for sid, w in want.items():
                    for core_key, o_key in (("all_delivered", "delivered"), ("all_on_time", "on_time"), ("all_late", "late"),
                                            ("not_yet_arrived", "not_yet_arrived"), ("late_so_far", "late_so_far")):
                        self.assertEqual(a[sid][core_key], w[o_key], (basis, as_of, sid, core_key))

    def test_order_level_matches_the_profile_table_and_the_oracle(self):
        a = {r["id"]: r for r in O.supplier_stats(self.ships, self.names, AS_OF, unit="order")["suppliers"]}
        # from the data profile, section 3.4: SUP-0001 236 fully delivered, 120 on time, 116 late, 13 not yet fully arrived
        s1 = a["SUP-0001"]
        self.assertEqual((s1["all_delivered"], s1["all_on_time"], s1["all_late"]), (236, 120, 116))
        want = oracle.suppliers_on_time_by_order(DATA, AS_OF)
        outs = O.order_outcomes(self.ships, AS_OF)
        for sid, w in want.items():
            mine = [o for o, _, sup in outs.values() if sup == sid]
            self.assertEqual(mine.count("on_time"), w["on_time"], sid)
            self.assertEqual(mine.count("late"), w["late"], sid)
            self.assertEqual(mine.count("not_yet_arrived"), w["not_yet_arrived"], sid)
            self.assertEqual(len(mine), w["orders"], sid)

    def test_417_orders_have_two_shipments_and_150_have_none(self):
        per = {}
        for s in self.ships:
            per[s.order_id] = per.get(s.order_id, 0) + 1
        self.assertEqual(sum(1 for n in per.values() if n == 2), 417)
        self.assertEqual(len(self.t["purchaseOrders"]) - len(per), 150)
        self.assertTrue(all(s.linked for s in self.ships))

    # ---- task 2 against expected.json
    def test_every_item_matches_expected_json(self):
        want = EXPECTED["next_lot"]
        self.assertEqual(len(want), 16)
        reason_map = {"expired": "expired", "within_21_days": "too_soon", "day_21_edge": "too_soon",
                      "zero_or_negative_stock": "no_stock"}
        for item, w in want.items():
            a = L.select_next_lot(self.lots, item, AS_OF, 21, self.known)
            self.assertTrue(a["found"], item)
            self.assertEqual(a["lot"]["lot_id"], w["next_lot"]["lot_id"], item)
            self.assertEqual(a["lot"]["expires_at"], w["next_lot"]["expiration"], item)
            got = {(s["lot_id"], s["reason"]) for s in a["skipped"]}
            exp = {(s["lot_id"], reason_map[s["reason"]]) for s in w["skipped"]}
            self.assertEqual(got, exp, item)
            for s in w["skipped"]:
                if s["reason"] == "day_21_edge":
                    flagged = [x for x in a["skipped"] if x["lot_id"] == s["lot_id"]][0]
                    self.assertEqual(flagged["note"], "on the cut-off day: treated as too soon")
            self.assertEqual(a["lots_on_record"], len(w["skipped"]) + a["eligible_count"], item)

    def test_core_equals_oracle_for_every_item_edge_reading_and_date(self):
        for as_of in (date(2026, 12, 11), date(2026, 12, 9), date(2026, 12, 1), date(2027, 1, 10)):
            for edge in (False, True):
                for item in oracle.items_with_lots(DATA):
                    a = L.select_next_lot(self.lots, item, as_of, 21, self.known, edge)
                    o, skipped = oracle.next_lot(DATA, item, as_of, 21, edge)
                    if o is None:
                        self.assertFalse(a["found"], (as_of, edge, item))
                    else:
                        self.assertEqual(a["lot"]["lot_id"], o["uid"], (as_of, edge, item))
                        self.assertEqual(a["lot"]["expires"], o["expires"])
                    reasons = [s["reason"] for s in a["skipped"]]
                    self.assertEqual(reasons.count("expired"), skipped["expired"])
                    self.assertEqual(reasons.count("no_stock"), skipped["no_stock"])
                    self.assertEqual(reasons.count("too_soon"), skipped["too_soon"] + skipped["edge"])

    def test_the_three_real_day_21_items_at_11_dec(self):
        for item, chosen, other in (("PART004", "7c6c1fec", "d205327a"), ("PART007", "0ffff886", "9127f772"),
                                    ("PART011", "d7fe2bac", "d087019c")):
            a = L.select_next_lot(self.lots, item, AS_OF, 21, self.known)
            self.assertEqual(a["lot"]["lot_id"][:8], chosen, item)
            self.assertFalse(a["other_reading"]["same_answer"], item)
            self.assertEqual(a["other_reading"]["lot"]["lot_id"][:8], other, item)
            edge = [s for s in a["skipped"] if s["days_to_expiry"] == 21]
            self.assertEqual(len(edge), 1)
            self.assertEqual(edge[0]["lot_id"][:8], other)
        a = L.select_next_lot(self.lots, "PART002", AS_OF, 21, self.known)
        self.assertTrue(a["other_reading"]["same_answer"])

    def test_part006_picks_the_earlier_time_on_a_shared_day(self):
        a = L.select_next_lot(self.lots, "PART006", AS_OF, 21, self.known)
        self.assertEqual(a["lot"]["lot_id"][:8], "ff7cdb7c")
        self.assertEqual(a["lot"]["qty"], 250)

    def test_candy_canes_PART001(self):
        a = L.select_next_lot(self.lots, "PART001", AS_OF, 21, self.known)
        self.assertEqual((a["lot"]["lot_id"][:8], a["lot"]["qty"], a["lot"]["expires"]), ("179458b8", 10, "2028-01-14"))
        self.assertEqual([s["reason"] for s in a["skipped"]], ["no_stock"])

    def test_basket_item_is_known_but_has_no_lots_and_a_made_up_item_is_unknown(self):
        a = L.select_next_lot(self.lots, "PROD001", AS_OF, 21, self.known)
        self.assertEqual((a["found"], a["reason"], a["lots_on_record"]), (False, "no_eligible_lot", 0))
        u = L.select_next_lot(self.lots, "PROD999", AS_OF, 21, self.known)
        self.assertEqual(u["reason"], "unknown_item")

    # ---- dashboard numbers
    def test_expiry_summary(self):
        e = S.expiry_summary(L.lots_from_rows(self.t["productInventory"]), AS_OF, 21)
        self.assertEqual(e["total_units"], 122783)
        self.assertEqual(e["expired_or_within_pct"], 54.0)       # the profile's figure
        self.assertEqual(e["lots_expired"], 8)
        self.assertEqual(e["lots_on_cutoff_day"], 3)
        self.assertEqual(e["lots_expired"] + e["lots_within_cutoff"] + e["lots_on_cutoff_day"] + e["lots_shippable"], 119)  # 120 rows, 1 with zero stock
        u = oracle.expiry_units(DATA, AS_OF)
        self.assertEqual(e["expired_units"], int(u["expired"]))
        self.assertEqual(e["within_cutoff_units"], int(u["within"]))
        self.assertEqual(e["on_cutoff_day_units"], int(u["edge"]))
        self.assertEqual(e["shippable_units"], int(u["ships"]))
        e2 = S.expiry_summary(L.lots_from_rows(self.t["productInventory"]), AS_OF, 21, True)
        self.assertLess(e2["cannot_ship_pct"], e["cannot_ship_pct"])

    def test_late_sales_orders_match_the_oracle(self):
        r = S.sales_late(self.t["salesOrders"], self.t["salesShipments"], self.t["salesShipmentLines"], AS_OF)
        o = oracle.late_sales_orders(DATA, AS_OF)
        self.assertEqual((r["orders_delivered"], r["late_delivered"], r["late_so_far"]),
                         (o["delivered"], o["late_delivered"], o["late_so_far"]))
        self.assertEqual(r["late_so_far"], 89)          # profile: 89 orders not Closed with a committed date before 11 Dec
        self.assertEqual(r["late_delivered"], 946)
        self.assertEqual(r["orders_total"], 3620)

    def test_revenue_by_product_matches_the_oracle_and_the_order_total(self):
        r = S.revenue_by_product(self.t["salesOrders"], self.t["salesOrderLines"], {p["uid"]: p["name"] for p in self.t["products"]}, AS_OF)
        o = oracle.revenue_by_product(DATA, AS_OF)
        self.assertEqual({p["id"]: p["revenue"] for p in r["products"]}, o)
        self.assertEqual(r["total"], 361968.39)
        self.assertEqual(r["products"][0]["id"], "PROD007")
        self.assertAlmostEqual(sum(p["share_pct"] for p in r["products"]), 100.0, delta=0.2)


class OracleAgainstExpected(unittest.TestCase):
    """The two separately written oracles agree with each other."""

    @unittest.skipUnless(DATA, "real dataset not found")
    def test_oracle_equals_expected_json(self):
        s = oracle.suppliers_on_time(DATA, AS_OF, "committed")
        for sid, w in EXPECTED["supplier_on_time"].items():
            self.assertEqual((s[sid]["delivered"], s[sid]["on_time"], s[sid]["late"], s[sid]["not_yet_arrived"]),
                             (w["delivered"], w["on_time"], w["late"], w["not_yet_arrived"]), sid)
        for item, w in EXPECTED["next_lot"].items():
            o, _ = oracle.next_lot(DATA, item, AS_OF, 21)
            self.assertEqual(o["uid"], w["next_lot"]["lot_id"], item)

    def test_expected_json_says_what_it_measured(self):
        self.assertEqual(EXPECTED["as_of"], "2026-12-11")
        self.assertIn("CommittedDeliveryDate", EXPECTED["readings"]["supplier_on_time"])


if __name__ == "__main__":
    unittest.main()
