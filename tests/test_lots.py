import unittest
from datetime import date, datetime, timedelta

from core.lots import Lot, select_next_lot, classify, all_lots_view, lots_from_rows, last_safe_day

TODAY = date(2026, 12, 11)


def lot(uid, days, qty=10, item="PART004", hh=9, mm=0):
    when = None if days is None else datetime(TODAY.year, TODAY.month, TODAY.day, hh, mm) + timedelta(days=days)
    return Lot(uid, item, "LOC-WARE-001", qty, when)


def ask(lots, item="PART004", as_of=TODAY, cutoff=21, known=None, edge=False):
    return select_next_lot(lots, item, as_of, cutoff, known, edge)


class NextLotEdges(unittest.TestCase):
    def test_expired_yesterday_is_skipped_as_expired(self):
        r = ask([lot("a", -1), lot("b", 40)])
        self.assertEqual(r["lot"]["lot_id"], "b")
        self.assertEqual([(s["lot_id"], s["reason"]) for s in r["skipped"]], [("a", "expired")])

    def test_expires_today_is_too_soon_not_expired(self):
        r = ask([lot("a", 0), lot("b", 40)])
        self.assertEqual(r["skipped"][0]["reason"], "too_soon")
        self.assertEqual(r["skipped"][0]["days_to_expiry"], 0)

    def test_exactly_21_days_is_skipped(self):
        r = ask([lot("a", 21), lot("b", 22)])
        self.assertEqual(r["lot"]["lot_id"], "b")
        self.assertEqual(r["skipped"][0]["lot_id"], "a")
        self.assertEqual(r["skipped"][0]["reason"], "too_soon")

    def test_22_days_ships(self):
        r = ask([lot("a", 22)])
        self.assertTrue(r["found"])
        self.assertEqual(r["lot"]["days_to_expiry"], 22)
        self.assertEqual(r["lot"]["expires"], "2027-01-02")

    def test_20_days_is_skipped(self):
        self.assertFalse(ask([lot("a", 20)])["found"])

    def test_zero_stock_is_skipped_even_with_good_date(self):
        r = ask([lot("a", 30, qty=0), lot("b", 60)])
        self.assertEqual(r["lot"]["lot_id"], "b")
        self.assertEqual(r["skipped"][0]["reason"], "no_stock")

    def test_negative_stock_counts_as_no_stock(self):
        self.assertEqual(ask([lot("a", 30, qty=-5)])["skipped"][0]["reason"], "no_stock")

    def test_zero_stock_and_expired_is_reported_as_no_stock(self):
        self.assertEqual(ask([lot("a", -3, qty=0)])["skipped"][0]["reason"], "no_stock")

    def test_earliest_expiry_wins_not_list_order(self):
        r = ask([lot("late", 90), lot("early", 30), lot("mid", 60)])
        self.assertEqual(r["lot"]["lot_id"], "early")
        self.assertEqual(r["eligible_count"], 3)

    def test_same_day_goes_to_the_earlier_time_not_the_lower_id(self):
        # PART006 in the real data: two lots on one day, two minutes apart; the id order is the other way round
        lots = [lot("aaa", 30, hh=12, mm=48), lot("zzz", 30, hh=12, mm=46)]
        self.assertEqual(ask(lots)["lot"]["lot_id"], "zzz")

    def test_same_instant_goes_to_lower_lot_id_every_time(self):
        lots = [lot("zz", 30), lot("aa", 30), lot("mm", 30)]
        self.assertEqual(ask(lots)["lot"]["lot_id"], "aa")
        self.assertEqual(ask(list(reversed(lots)))["lot"]["lot_id"], "aa")

    def test_unknown_item(self):
        r = ask([lot("a", 40)], item="NOPE")
        self.assertFalse(r["found"])
        self.assertEqual(r["reason"], "unknown_item")
        self.assertEqual(r["skipped"], [])

    def test_known_item_with_no_lot_rows_is_no_eligible_lot_not_unknown(self):
        r = ask([lot("a", 40)], item="PART999", known={"PART999"})
        self.assertEqual(r["reason"], "no_eligible_lot")
        self.assertEqual(r["lots_on_record"], 0)
        self.assertIn("no lots on record", r["note"])

    def test_no_eligible_lot_lists_why_for_every_lot(self):
        r = ask([lot("a", -9), lot("b", 5), lot("c", 21), lot("d", 50, qty=0)])
        self.assertFalse(r["found"])
        self.assertEqual(r["reason"], "no_eligible_lot")
        self.assertEqual([s["reason"] for s in r["skipped"]], ["expired", "too_soon", "too_soon", "no_stock"])
        self.assertIsNone(r["lot"])

    def test_other_items_are_ignored(self):
        r = ask([lot("a", 40, item="PART005"), lot("b", 50)])
        self.assertEqual(r["lot"]["lot_id"], "b")

    def test_item_match_ignores_case_and_spaces(self):
        self.assertTrue(ask([lot("a", 40)], item="  part004 ")["found"])
        self.assertEqual(ask([lot("a", 40)], item="  part004 ")["item"], "PART004")

    def test_as_of_override_changes_the_answer(self):
        lots = [lot("a", 21), lot("b", 60)]
        self.assertEqual(ask(lots)["lot"]["lot_id"], "b")
        r = ask(lots, as_of=TODAY - timedelta(days=1))   # one day earlier, "a" is now 22 days out
        self.assertEqual(r["lot"]["lot_id"], "a")
        self.assertEqual(r["as_of"], "2026-12-10")

    def test_cutoff_is_a_single_setting(self):
        lots = [lot("a", 10), lot("b", 40)]
        self.assertEqual(ask(lots, cutoff=7)["lot"]["lot_id"], "a")
        self.assertEqual(ask(lots, cutoff=21)["lot"]["lot_id"], "b")
        self.assertEqual(ask(lots, cutoff=0)["lot"]["lot_id"], "a")

    def test_cutoff_zero_expires_today_is_still_skipped(self):
        self.assertEqual(ask([lot("a", 0), lot("b", 1)], cutoff=0)["lot"]["lot_id"], "b")

    def test_lot_without_expiry_is_never_the_answer(self):
        r = ask([lot("a", None), lot("b", 30)])
        self.assertEqual(r["lot"]["lot_id"], "b")
        r = ask([lot("a", None)])
        self.assertFalse(r["found"])
        self.assertEqual(r["reason"], "no_eligible_lot")
        self.assertEqual(r["skipped"][0]["reason"], "no_expiry_date")

    def test_expiry_time_of_day_is_dropped(self):
        rows = [{"uid": "x", "productId": "PART004", "siteLocationId": "L", "quantity": "5",
                 "expirationDate": "2027-01-01 14:42:00"}]
        r = select_next_lot(lots_from_rows(rows), "PART004", TODAY, 21)
        self.assertFalse(r["found"])          # 1 Jan is exactly 21 days after 11 Dec
        self.assertEqual(r["skipped"][0]["expires"], "2027-01-01")

    def test_quantity_is_reported_as_integer_when_whole(self):
        self.assertEqual(ask([lot("a", 40, qty=12.0)])["lot"]["qty"], 12)

    def test_classify_values(self):
        self.assertEqual(classify(lot("a", -1), TODAY, 21), ("expired", -1, False))
        self.assertEqual(classify(lot("a", 21), TODAY, 21), ("too_soon", 21, True))
        self.assertEqual(classify(lot("a", 21), TODAY, 21, True), ("eligible", 21, True))
        self.assertEqual(classify(lot("a", 22), TODAY, 21), ("eligible", 22, False))

    def test_last_safe_day(self):
        self.assertEqual(last_safe_day(lot("a", 40), 21), TODAY + timedelta(days=18))

    def test_all_lots_view_shape(self):
        v = all_lots_view([lot("b", 22), lot("a", -2)], "PART004", TODAY, 21, names={"PART004": "Cocoa"})
        self.assertEqual([l["status"] for l in v["lots"]], ["expired", "eligible"])
        self.assertEqual([l["on_cutoff_day"] for l in v["lots"]], [False, False])
        self.assertEqual(v["item_name"], "Cocoa")
        self.assertEqual(v["shelf_cutoff_days"], 21)


class DayTwentyOneEdge(unittest.TestCase):
    """The three real items at 11 Dec: PART004, PART007, PART011 each have a lot exactly 21 days out."""

    def test_edge_lot_is_flagged_and_the_other_reading_is_named(self):
        lots = [lot("edge", 21, item="P"), lot("next", 24, item="P")]
        r = ask(lots, item="P")
        self.assertEqual(r["lot"]["lot_id"], "next")
        self.assertEqual(r["skipped"][0]["lot_id"], "edge")
        self.assertEqual(r["skipped"][0]["note"], "on the cut-off day: treated as too soon")
        self.assertFalse(r["other_reading"]["same_answer"])
        self.assertEqual(r["other_reading"]["lot"]["lot_id"], "edge")
        self.assertTrue(r["other_reading"]["cutoff_day_ships"])

    def test_the_setting_flips_the_answer_and_the_other_reading(self):
        lots = [lot("edge", 21, item="P"), lot("next", 24, item="P")]
        r = ask(lots, item="P", edge=True)
        self.assertEqual(r["lot"]["lot_id"], "edge")
        self.assertEqual(r["lot"]["note"], "on the cut-off day: allowed to ship")
        self.assertEqual(r["other_reading"]["lot"]["lot_id"], "next")
        self.assertEqual(r["skipped"], [])

    def test_no_edge_lot_means_both_readings_agree(self):
        r = ask([lot("a", 22), lot("b", 30)])
        self.assertTrue(r["other_reading"]["same_answer"])

    def test_edge_lot_that_is_the_only_one(self):
        r = ask([lot("edge", 21)])
        self.assertFalse(r["found"])
        self.assertEqual(r["other_reading"]["lot"]["lot_id"], "edge")
        self.assertFalse(r["other_reading"]["same_answer"])

    def test_nothing_either_way(self):
        r = ask([lot("old", -5)])
        self.assertTrue(r["other_reading"]["same_answer"])
        self.assertIsNone(r["other_reading"]["lot"])


if __name__ == "__main__":
    unittest.main()
