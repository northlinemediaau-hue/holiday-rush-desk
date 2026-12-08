import unittest
from datetime import date, datetime, timezone, timedelta

from core.humidity import Reading, find_windows
from core.lots import Lot
from core.ranking import rank_actions, build_actions
from core.settings import load_settings

AS_OF = date(2026, 12, 11)
S = load_settings({}, {"as_of": "2026-12-11"})


class Rank(unittest.TestCase):
    def test_smallest_days_first(self):
        r = rank_actions([{"id": "a", "days_until_hurt": 5}, {"id": "b", "days_until_hurt": 1}])
        self.assertEqual([x["id"] for x in r], ["b", "a"])

    def test_negative_counts_as_zero_and_ties_by_units(self):
        r = rank_actions([{"id": "a", "days_until_hurt": 0, "units_affected": 5},
                          {"id": "b", "days_until_hurt": -4, "units_affected": 50}])
        self.assertEqual([x["id"] for x in r], ["b", "a"])

    def test_no_deadline_goes_last(self):
        r = rank_actions([{"id": "a", "days_until_hurt": None, "units_affected": 999}, {"id": "b", "days_until_hurt": 400}])
        self.assertEqual([x["id"] for x in r], ["b", "a"])

    def test_tie_on_days_and_units_goes_to_lower_id(self):
        r = rank_actions([{"id": "z", "days_until_hurt": 2, "units_affected": 3}, {"id": "m", "days_until_hurt": 2, "units_affected": 3}])
        self.assertEqual([x["id"] for x in r], ["m", "z"])

    def test_input_is_not_changed(self):
        src = [{"id": "a", "days_until_hurt": 5}, {"id": "b", "days_until_hurt": 1}]
        rank_actions(src)
        self.assertEqual([x["id"] for x in src], ["a", "b"])

    def test_empty(self):
        self.assertEqual(rank_actions([]), [])


def lot(uid, item, days, qty=10):
    return Lot(uid, item, "L", qty, datetime(2026, 12, 11, 9) + timedelta(days=days))


SUP = {"as_of": "2026-12-11", "period_days": 30, "target_pct": 90.0, "suppliers": [
    {"id": "S1", "name": "Slow Co", "orders": 10, "on_time": 5, "late": 5, "on_time_pct": 50.0, "enough_data": True,
     "prev_on_time_pct": 80.0, "not_yet_arrived": 2},
    {"id": "S2", "name": "Fine Co", "orders": 10, "on_time": 10, "late": 0, "on_time_pct": 100.0, "enough_data": True,
     "prev_on_time_pct": None, "not_yet_arrived": 0},
    {"id": "S3", "name": "Tiny Co", "orders": 2, "on_time": 0, "late": 2, "on_time_pct": None, "enough_data": False,
     "prev_on_time_pct": None, "not_yet_arrived": 0}]}


class Build(unittest.TestCase):
    def build(self, lots, readings=(), issues=(), **kw):
        readings = list(readings)
        w = find_windows(readings, S.humidity_open_pct, S.humidity_clear_pct, AS_OF)
        return build_actions(S, SUP, lots, {"P1": "Cocoa", "P2": "Nuts"}, readings, w, list(issues), **kw)

    def test_weak_supplier_with_enough_data_gets_a_call_action_others_do_not(self):
        ids = [a["id"] for a in self.build([])]
        self.assertIn("A-supplier-S1", ids)
        self.assertNotIn("A-supplier-S2", ids)
        self.assertNotIn("A-supplier-S3", ids)      # small sample: no call on thin data

    def test_expired_lots_make_an_action_and_rank_before_a_supplier_call(self):
        a = self.build([lot("l1", "P1", -3, 40), lot("l2", "P2", 60)])
        self.assertEqual(a[0]["id"], "A-expired")
        self.assertEqual(a[0]["units_affected"], 40)

    def test_demo_lots_never_make_actions(self):
        a = self.build([lot("demo-1", "P1", -3, 40)])
        self.assertNotIn("A-expired", [x["id"] for x in a])

    def test_humidity_action_only_while_the_window_is_open(self):
        t0 = datetime(2026, 12, 11, 0, tzinfo=timezone.utc)
        high = [Reading(t0 + timedelta(hours=i), v) for i, v in enumerate([60, 85, 90])]
        self.assertIn("A-humidity", [x["id"] for x in self.build([], high)])
        low = [Reading(t0 + timedelta(hours=i), v) for i, v in enumerate([60, 85, 60])]
        self.assertNotIn("A-humidity", [x["id"] for x in self.build([], low)])

    def test_every_next_lot_candidate_is_returned_closest_to_the_cutoff_first(self):
        lots = [lot("a", "P1", 23), lot("b", "P2", 30), lot("c", "P3", 90)]
        a = [x for x in self.build(lots) if x["id"].startswith("A-lot-")]
        self.assertEqual([x["id"] for x in a], ["A-lot-a", "A-lot-b", "A-lot-c"])
        self.assertEqual(a[0]["days_until_hurt"], 2)

    def test_nothing_is_cut_to_max_actions(self):
        lots = [lot("l%d" % i, "P%d" % i, 22 + i) for i in range(5)] + [lot("x", "P9", -2)]
        acts = self.build(lots, issues=[{"id": 1, "kind": "other", "title": "t", "opened_at": "2026-12-01"}])
        self.assertGreater(len(acts), S.max_actions)
        self.assertEqual(len({x["id"] for x in acts}), len(acts))

    def test_one_day_is_not_written_as_1_days(self):
        a = [x for x in self.build([lot("a", "P1", 22)]) if x["id"] == "A-lot-a"][0]
        self.assertIn("In 1 day it is", a["reason"])
        self.assertNotIn("1 days", a["reason"])

    def test_issue_action_uses_the_oldest_other_issue(self):
        iss = [{"id": 2, "kind": "other", "title": "new", "opened_at": "2026-12-09"},
               {"id": 1, "kind": "other", "title": "old", "opened_at": "2026-12-01"},
               {"id": 3, "kind": "humidity", "title": "h", "opened_at": "2026-11-01"}]
        a = [x for x in self.build([], issues=iss) if x["id"].startswith("A-issue")]
        self.assertEqual(a[0]["id"], "A-issue-1")


if __name__ == "__main__":
    unittest.main()
