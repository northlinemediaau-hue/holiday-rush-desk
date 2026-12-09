import json
import os
import unittest
from datetime import date, datetime, timedelta, timezone

from core import humidity as hum
from core.humidity import Reading, find_windows, plan_issues, merge_readings, parse_open_meteo

T0 = datetime(2026, 12, 10, 0, tzinfo=timezone.utc)
HERE = os.path.dirname(os.path.abspath(__file__))
RECORDED = os.path.normpath(os.path.join(HERE, "..", "data", "recorded", "open-meteo-harrisburg.json"))


def series(values, start=T0, source="live"):
    return [Reading(start + timedelta(hours=i), float(v), source) for i, v in enumerate(values)]


def windows(values, open_pct=80, clear_pct=70, **kw):
    return find_windows(series(values), open_pct, clear_pct, **kw)


class WindowEdges(unittest.TestCase):
    def test_exactly_at_open_level_opens(self):
        self.assertEqual(len(windows([50, 80, 50])), 1)

    def test_just_below_open_level_does_not_open(self):
        self.assertEqual(windows([50, 79.9, 50]), [])

    def test_exactly_at_clear_level_closes(self):
        w = windows([85, 75, 70, 85])
        self.assertEqual(len(w), 2)
        self.assertEqual(w[0].cleared_at, T0 + timedelta(hours=2))

    def test_just_above_clear_level_keeps_window_open(self):
        w = windows([85, 70.1, 75, 70.5, 50])
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0].readings, 4)

    def test_hovering_at_the_threshold_gives_one_window_not_many(self):
        w = windows([79, 80, 79, 80, 79, 80, 78, 80, 79, 80, 69])
        self.assertEqual(len(w), 1)
        self.assertEqual(w[0].start, T0 + timedelta(hours=1))

    def test_values_in_the_band_never_open_a_window(self):
        self.assertEqual(windows([71, 75, 79.9, 72]), [])

    def test_window_still_open_at_the_end(self):
        w = windows([50, 90, 92])
        self.assertTrue(w[0].is_open)
        self.assertIsNone(w[0].cleared_at)

    def test_window_open_at_the_first_reading(self):
        w = windows([90, 85, 60])
        self.assertEqual(w[0].start, T0)

    def test_peak_is_tracked(self):
        w = windows([50, 82, 91, 85, 60])[0]
        self.assertEqual((w.peak_pct, w.peak_at), (91.0, T0 + timedelta(hours=2)))

    def test_two_separate_windows(self):
        self.assertEqual(len(windows([85, 60, 50, 90, 95, 40])), 2)

    def test_empty_and_single_readings(self):
        self.assertEqual(windows([]), [])
        self.assertEqual(len(windows([99])), 1)

    def test_unsorted_input_is_sorted(self):
        r = list(reversed(series([50, 90, 60])))
        self.assertEqual(len(find_windows(r, 80, 70)), 1)

    def test_bad_levels_are_refused(self):
        with self.assertRaises(ValueError):
            find_windows([], 70, 80)
        with self.assertRaises(ValueError):
            find_windows([], 80, 80)


class Gaps(unittest.TestCase):
    def test_a_gap_over_the_stale_limit_ends_the_spell_before_the_gap(self):
        r = series([90]) + series([88], start=T0 + timedelta(hours=9)) + series([50], start=T0 + timedelta(hours=10))
        w = find_windows(r, 80, 70)
        self.assertEqual(len(w), 2)
        self.assertEqual((w[0].readings, w[0].cleared_at), (1, T0))
        self.assertEqual(w[1].cleared_at, T0 + timedelta(hours=10))

    def test_a_short_gap_does_not_close_a_window(self):
        r = series([90]) + series([88], start=T0 + timedelta(hours=3)) + series([50], start=T0 + timedelta(hours=4))
        w = find_windows(r, 80, 70)
        self.assertEqual((len(w), w[0].readings), (1, 2))

    def test_missing_hours_never_create_a_window(self):
        self.assertEqual(find_windows(series([50]) + series([55], start=T0 + timedelta(hours=30)), 80, 70), [])

    def test_a_gap_then_a_low_reading_leaves_the_spell_ended_at_the_last_reading_before_the_gap(self):
        r = series([90]) + series([60], start=T0 + timedelta(hours=20))
        self.assertEqual(find_windows(r, 80, 70)[0].cleared_at, T0)


class Forecast(unittest.TestCase):
    def test_window_flag_after_as_of(self):
        w = find_windows(series([50, 90, 60]), 80, 70, as_of=date(2026, 12, 9))
        self.assertTrue(w[0].forecast)
        w = find_windows(series([50, 90, 60]), 80, 70, as_of=date(2026, 12, 10))
        self.assertFalse(w[0].forecast)

    def test_cut_forecast(self):
        r = series([50] * 30)
        self.assertEqual(len(hum.cut_forecast(r, date(2026, 12, 10))), 24)


class OpenMeteo(unittest.TestCase):
    PAYLOAD = {"utc_offset_seconds": -18000, "hourly": {
        "time": ["2026-12-10T00:00", "2026-12-10T01:00", "2026-12-10T02:00"],
        "relative_humidity_2m": [85, None, 70], "temperature_2m": [3.0, 3.1, 2.9]}}

    def test_local_time_is_converted_to_utc_with_the_response_offset(self):
        r = parse_open_meteo(self.PAYLOAD)
        self.assertEqual(r[0].at, datetime(2026, 12, 10, 5, tzinfo=timezone.utc))   # 00:00 at UTC-5 is 05:00 UTC
        self.assertEqual(r[1].at, datetime(2026, 12, 10, 7, tzinfo=timezone.utc))

    def test_missing_values_are_skipped(self):
        self.assertEqual(len(parse_open_meteo(self.PAYLOAD)), 2)

    def test_utc_response_is_unchanged(self):
        p = dict(self.PAYLOAD, utc_offset_seconds=0)
        self.assertEqual(parse_open_meteo(p)[0].at, datetime(2026, 12, 10, 0, tzinfo=timezone.utc))

    def test_window_key_is_the_same_whatever_the_local_zone(self):
        a = parse_open_meteo({"utc_offset_seconds": 0, "hourly": {"time": ["2026-12-10T05:00"], "relative_humidity_2m": [90]}})
        b = parse_open_meteo({"utc_offset_seconds": -18000, "hourly": {"time": ["2026-12-10T00:00"], "relative_humidity_2m": [90]}})
        self.assertEqual(find_windows(a, 80, 70)[0].key, find_windows(b, 80, 70)[0].key)
        self.assertEqual(find_windows(a, 80, 70)[0].key, "hum-20261210T050000Z")

    def test_empty_payload(self):
        self.assertEqual(parse_open_meteo({}), [])

    def test_the_recorded_file_parses_and_has_the_expected_shape(self):
        with open(RECORDED, encoding="utf-8") as f:
            data = json.load(f)
        r = parse_open_meteo(data, "recorded")
        self.assertEqual(len(r), 192)
        self.assertEqual(r[0].at, datetime(2026, 12, 5, 0, tzinfo=timezone.utc))
        self.assertTrue(all(0 <= x.pct <= 100 for x in r))
        # consecutive hours, no gaps
        self.assertTrue(all(b.at - a.at == timedelta(hours=1) for a, b in zip(r, r[1:])))

    def test_recorded_file_windows_at_80_and_70(self):
        with open(RECORDED, encoding="utf-8") as f:
            r = parse_open_meteo(json.load(f), "recorded")
        w = find_windows(r, 80, 70)
        got = [(x.start.strftime("%m-%d %H"), None if x.cleared_at is None else x.cleared_at.strftime("%m-%d %H")) for x in w]
        # checked by hand against the recorded hourly values (clear = first hour at or below 70)
        self.assertEqual(got, [("12-05 00", "12-06 04"), ("12-06 07", "12-07 15"), ("12-09 13", "12-09 17"),
                               ("12-10 02", "12-10 14"), ("12-10 23", "12-11 16")])


class Merge(unittest.TestCase):
    def test_live_beats_recorded_beats_generated_for_the_same_hour(self):
        g = series([10], source="generated")
        rec = series([20], source="recorded")
        live = series([30], source="live")
        self.assertEqual(merge_readings(g, rec, live)[0].pct, 30)
        self.assertEqual(merge_readings(live, rec, g)[0].pct, 30)

    def test_same_priority_later_list_wins(self):
        self.assertEqual(merge_readings(series([1]), series([2]))[0].pct, 2)

    def test_result_is_sorted_and_unique(self):
        m = merge_readings(series([1, 2, 3]), series([9], start=T0 + timedelta(hours=1)))
        self.assertEqual([r.pct for r in m], [1, 9, 3])


def known(w):
    return {"key": w.key, "start": w.start, "end": w.cleared_at}


class IssuePlan(unittest.TestCase):
    def test_new_windows_are_created(self):
        w = windows([50, 90, 60, 90, 60])
        p = plan_issues(w, [])
        self.assertEqual(len(p["create"]), 2)

    def test_second_run_creates_nothing(self):
        w = windows([50, 90, 60, 90, 60])
        p2 = plan_issues(w, [known(x) for x in w])
        self.assertEqual((p2["create"], p2["update"]), ([], []))

    def test_rerun_with_more_data_does_not_duplicate_and_reports_the_close(self):
        first = windows([50, 90, 92])             # still open
        second = windows([50, 90, 92, 60])        # now closed
        p = plan_issues(second, [known(first[0])])
        self.assertEqual(p["create"], [])
        self.assertEqual(len(p["update"]), 1)
        self.assertEqual(p["update"][0][0], first[0].key)

    def test_window_whose_start_moved_matches_by_overlap(self):
        a = windows([50, 90, 92, 60])[0]
        b = windows([90, 90, 92, 60])[0]          # same spell, start seen earlier on a later run
        self.assertNotEqual(a.key, b.key)
        self.assertEqual(plan_issues([b], [known(a)])["create"], [])

    def test_a_later_separate_window_is_new(self):
        a = windows([50, 90, 60])[0]
        b = windows([50, 90, 60, 50, 95, 60])
        p = plan_issues(b, [known(a)])
        self.assertEqual(len(p["create"]), 1)
        self.assertEqual(p["create"][0].start, T0 + timedelta(hours=4))

    def test_known_with_text_times(self):
        w = windows([50, 90, 60])[0]
        k = {"key": "x", "start": w.start.isoformat(), "end": w.cleared_at.isoformat()}
        self.assertEqual(plan_issues([w], [k])["create"], [])

    def test_no_windows_no_work(self):
        self.assertEqual(plan_issues([], []), {"create": [], "update": []})


class Texts(unittest.TestCase):
    def test_severity_bands(self):
        self.assertEqual([hum.severity_for(p, 80) for p in (80, 89.9, 90, 95, 99)], [4, 4, 3, 2, 2])

    def test_description_has_no_percent_sign_colon_or_hyphen(self):
        w = windows([50, 92, 60])[0]
        text = hum.describe_window(w, "LOC-WARE-001", 80)
        for ch in "%:-":
            self.assertNotIn(ch, text)
        self.assertIn("92 percent", text)

    def test_description_fits_the_products_128_character_field(self):
        w = find_windows(series([50, 100, 60]), 80, 70, as_of=date(2026, 12, 1))[0]     # forecast: the longest wording
        text = hum.describe_window(w, "LOC-WARE-001", 80)
        self.assertLessEqual(len(text), 128)
        self.assertTrue(text.endswith("UTC."), text)                                    # not cut short
        self.assertLessEqual(len(hum.describe_window(w, "LOC-" + "X" * 200, 80)), 128)  # the guard

    def test_forecast_wording(self):
        w = find_windows(series([50, 90, 60]), 80, 70, as_of=date(2026, 12, 1))[0]
        self.assertTrue(hum.describe_window(w, "LOC-WARE-001", 80).startswith("Forecast"))

    def test_current_status(self):
        r = series([50, 90, 92, 95])
        w = find_windows(r, 80, 70)
        st = hum.current_status(r, w, date(2026, 12, 10))
        self.assertEqual(st["current"].pct, 95)
        self.assertIsNotNone(st["open_window"])
        self.assertIsNone(hum.current_status(series([50, 90, 60]), find_windows(series([50, 90, 60]), 80, 70), date(2026, 12, 10))["open_window"])


if __name__ == "__main__":
    unittest.main()
