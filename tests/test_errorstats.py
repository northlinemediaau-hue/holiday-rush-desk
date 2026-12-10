"""Error stats (idea DPI-I-772): grouping failures by cause. Pure Python, no database.
The two historic cases are the messages the product really gave in this project's first runs (ci-logs)."""
import unittest

from core import errorstats as E

FK_SUPPLY = "Table 'SC_Data.SupplyShipmentLine', Foreign Key Constraint 'supplyShipmentIdFK', Field(s) SUPPLYSHIPMENTID failed referential integrity check  "
FK_SALES = "Table 'SC_Data.SalesShipmentLine', Foreign Key Constraint 'salesShipmentIdFK', Field(s) SALESSHIPMENTID failed referential integrity check  "
ILLEGAL = "Unexpected error occurred:  <ILLEGAL VALUE>ValidateField3^SC.Data.%s.1"
HTTP_400 = ('HTTP 400: {"Status":"Error","Message":"Failed to import json: ERROR #9406: Unexpected format for value of field, '
            'description, using class base mapping"}')


def uid(n):
    return "%08x-8302-4e8e-b8ee-ae50ae4%05d" % (n * 7919, n)


def first_run_events():
    """The first load: 1,033 rows refused in four shipment tables (110 + 184 + 270 + 469), as the load report showed."""
    ev = []
    for table, msg, n in (("SupplyShipment", ILLEGAL % "SupplyShipment", 110), ("SupplyShipmentLine", FK_SUPPLY, 184),
                          ("SalesShipment", ILLEGAL % "SalesShipment", 270), ("SalesShipmentLine", FK_SALES, 469)):
        ev += [{"source": "load", "step": table, "message": msg, "ref": uid(i), "at": "2026-12-09 10:%02d:00" % (i % 60)} for i in range(n)]
    return ev


def description_events():
    """The second fault: six humidity spells whose issue could not be created, one message, six window keys."""
    return [{"source": "humidity", "step": "create issue", "message": HTTP_400, "ref": "hum-202612%02dT230000Z" % d,
             "at": "2026-12-09 12:00:00"} for d in range(1, 7)]


class Normalize(unittest.TestCase):
    def test_the_same_failure_with_another_value_is_one_cause(self):
        a = E.normalize("Field 'Rush.Reading.TempC' (value '32@%SYS.Python') failed validation", "Rush.Reading")
        b = E.normalize("Field 'Rush.Reading.TempC' (value '19.5') failed validation", "Rush.Reading")
        self.assertEqual(a, b)
        self.assertEqual(a, "Field 'Rush.Reading.TempC' (value '<value>') failed validation")

    def test_another_field_is_another_cause(self):
        self.assertNotEqual(E.normalize("Field 'Rush.Reading.TempC' (value 'x') failed validation"),
                            E.normalize("Field 'Rush.Reading.Pct' (value 'x') failed validation"))

    def test_ids_numbers_lines_uuids_and_times_are_taken_out(self):
        m = "no key value at line 57 for PART004 and SUP-0001 at 2026-12-10T09:00:00Z, row f4d42743-8302-4e8e-b8ee-ae50ae402518-10"
        self.assertEqual(E.normalize(m), "no key value at line <n> for <id> and <id> at <time>, row <id>")

    def test_error_codes_stay(self):
        self.assertEqual(E.normalize(HTTP_400), HTTP_400)
        self.assertNotEqual(E.normalize(HTTP_400), E.normalize(HTTP_400.replace("400", "500")))
        self.assertNotEqual(E.normalize("failed #9406"), E.normalize("failed #9407"))
        self.assertIn("SQLCODE -30", E.normalize("failed, SQLCODE -30 on row 12"))

    def test_own_table_name_is_taken_out_but_not_a_longer_name(self):
        self.assertEqual(E.normalize(ILLEGAL % "SupplyShipment", "SupplyShipment"), E.normalize(ILLEGAL % "SalesShipment", "SalesShipment"))
        self.assertIn("SupplyShipmentLine", E.normalize("see SupplyShipmentLine now", "SupplyShipment"))

    def test_a_plain_quoted_word_and_an_apostrophe_stay(self):
        self.assertEqual(E.normalize("Sam's request 'open' failed"), "Sam's request 'open' failed")

    def test_empty_and_none(self):
        self.assertEqual((E.normalize(""), E.normalize(None)), ("", ""))

    def test_numbers_inside_words_stay(self):
        self.assertIn("ValidateField3", E.normalize(ILLEGAL % "X"))


class Groups(unittest.TestCase):
    def test_empty_input(self):
        r = E.group_errors([])
        self.assertEqual(r, {"total_errors": 0, "cause_count": 0, "top3_share_pct": None, "groups": []})
        self.assertEqual(E.group_errors(None)["total_errors"], 0)

    def test_first_run_1033_refused_rows_in_four_tables(self):
        r = E.group_errors(first_run_events())
        self.assertEqual((r["total_errors"], r["cause_count"], r["top3_share_pct"]), (1033, 3, 100.0))
        g = r["groups"]
        self.assertEqual([x["count"] for x in g], [469, 380, 184])
        self.assertEqual([x["share_pct"] for x in g], [45.4, 36.8, 17.8])
        self.assertIn("SC_Data.<table>", g[0]["cause"])
        self.assertEqual(g[1]["tables"], [{"name": "SalesShipment", "count": 270}, {"name": "SupplyShipment", "count": 110}])
        self.assertEqual(g[1]["sources"], [{"name": "load", "count": 380}])
        self.assertEqual(g[1]["example"], ILLEGAL % "SupplyShipment")      # the first message, unchanged
        self.assertEqual((g[1]["first_at"], g[1]["last_at"]), ("2026-12-09 10:00:00", "2026-12-09 10:59:00"))

    def test_six_failed_issue_creations_are_one_cause(self):
        r = E.group_errors(description_events())
        self.assertEqual((r["total_errors"], r["cause_count"], r["top3_share_pct"]), (6, 1, 100.0))
        g = r["groups"][0]
        self.assertEqual((g["count"], g["share_pct"], g["cause"], g["example"]), (6, 100.0, HTTP_400, HTTP_400))
        self.assertEqual(g["tables"], [{"name": "create issue", "count": 6}])

    def test_mixed_causes_sources_and_order(self):
        ev = first_run_events() + description_events() + [
            {"source": "load", "step": "Product", "message": "no key value", "ref": "line 3"}]
        r = E.group_errors(ev)
        self.assertEqual(r["total_errors"], 1040)
        self.assertEqual(r["cause_count"], 5)
        self.assertEqual([x["count"] for x in r["groups"]], [469, 380, 184, 6, 1])
        self.assertEqual(r["top3_share_pct"], 99.3)         # 1033 of 1040
        last = r["groups"][-1]
        self.assertEqual((last["first_at"], last["last_at"]), (None, None))     # an event with no time

    def test_messages_that_differ_only_in_values_are_one_group_with_a_count(self):
        ev = [{"source": "load", "step": "Product", "message": "bad num value '%s': not a finite number" % v} for v in ("1x", "abc2", "9-9")]
        r = E.group_errors(ev)
        self.assertEqual((r["cause_count"], r["groups"][0]["count"]), (1, 3))
        self.assertEqual(r["groups"][0]["example"], "bad num value '1x': not a finite number")

    def test_ties_are_sorted_by_cause_text_and_output_is_repeatable(self):
        ev = [{"source": "a", "step": "t", "message": m} for m in ("zebra failed", "apple failed", "mango failed")]
        r1, r2 = E.group_errors(ev), E.group_errors(list(ev))
        self.assertEqual(r1, r2)
        self.assertEqual([g["cause"] for g in r1["groups"]], ["apple failed", "mango failed", "zebra failed"])

    def test_times_may_be_datetimes_or_text_with_t_and_z(self):
        from datetime import datetime
        ev = [{"source": "s", "step": "t", "message": "m", "at": "2026-12-09T10:00:00Z"},
              {"source": "s", "step": "t", "message": "m", "at": datetime(2026, 12, 8, 9, 0, 0)}]
        g = E.group_errors(ev)["groups"][0]
        self.assertEqual((g["first_at"], g["last_at"]), ("2026-12-08 09:00:00", "2026-12-09 10:00:00"))

    def test_table_key_is_read_when_step_is_missing(self):
        g = E.group_errors([{"source": "s", "table": "Supplier", "message": "boom"}])["groups"][0]
        self.assertEqual(g["tables"], [{"name": "Supplier", "count": 1}])

    def test_shares_add_up_to_about_100(self):
        r = E.group_errors(first_run_events())
        self.assertAlmostEqual(sum(g["share_pct"] for g in r["groups"]), 100.0, delta=0.2)


class Answer(unittest.TestCase):
    RUNS = [{"source": "load", "scope": "Supplier", "at": "2026-12-09 10:00:00", "summary": {"rows_in_file": 6, "inserted": 6, "skipped_existing": 0, "refused": 0}},
            {"source": "load", "scope": "Product", "at": "2026-12-09 10:01:00", "summary": {"rows_in_file": 24, "inserted": 20, "skipped_existing": 4, "refused": 0}},
            {"source": "humidity", "scope": "job", "at": "2026-12-09 12:00:00",
             "summary": {"readings_added": 5, "readings_unusable": 0, "issues_created": 2, "issues_failed": 0}}]

    def test_nothing_recorded(self):
        a = E.health_answer([], [])
        self.assertEqual((a["total_errors"], a["groups"], a["last_load"], a["last_humidity_run"], a["tell_admin"]), (0, [], None, None, None))
        self.assertIn("Nothing has been recorded yet", a["summary"])

    def test_no_errors_says_so_with_the_real_numbers(self):
        a = E.health_answer([], self.RUNS)
        self.assertEqual(a["last_load"], {"at": "2026-12-09 10:01:00", "tables": 2, "rows_read": 30, "rows_added": 26,
                                          "rows_already_there": 4, "rows_refused": 0})
        self.assertEqual(a["last_humidity_run"]["issues_created"], 2)
        self.assertEqual(a["summary"], "No problems found: the last data load read 30 rows and refused none, and the last humidity run "
                                       "had no problems, so this morning's numbers rest on complete data.")
        self.assertEqual((a["top3_share_pct"], a["cause_count"], a["capped"]), (None, 0, False))

    def test_one_cause_for_a_thousand_rows(self):
        ev = [{"source": "load", "step": "SalesShipment", "message": ILLEGAL % "SalesShipment"}] * 1033
        a = E.health_answer(ev, self.RUNS)
        self.assertEqual(a["summary"], "1,033 rows had a problem, all from one cause.")
        self.assertEqual(a["tell_admin"], "Tell the admin: one cause, 1,033 rows.")

    def test_several_causes(self):
        a = E.health_answer(first_run_events() + description_events(), self.RUNS)
        self.assertTrue(a["summary"].startswith("1,039 records had a problem, from only 4 causes: the biggest one covers 469 of them."))
        self.assertTrue(a["tell_admin"].startswith("Tell the admin: 4 causes, 1,039 records. The biggest: Table 'SC_Data.<table>'"))

    def test_source_filter_keeps_the_run_lines(self):
        a = E.health_answer(first_run_events() + description_events(), self.RUNS, source="humidity")
        self.assertEqual((a["source"], a["total_errors"], a["cause_count"]), ("humidity", 6, 1))
        self.assertIsNotNone(a["last_load"])
        a = E.health_answer(first_run_events(), self.RUNS, source="humidity")
        self.assertEqual(a["summary"], "No problems found: the last humidity run had no problems.")

    def test_capped_flag(self):
        self.assertTrue(E.health_answer([{"source": "load", "step": "t", "message": "m"}] * 3, [], cap=3)["capped"])
        runs = [{"source": "load", "scope": "x", "at": "2026-12-09 10:00:00", "summary": {"events_not_kept": 7}}]
        self.assertTrue(E.health_answer([], runs)["capped"])


if __name__ == "__main__":
    unittest.main()
