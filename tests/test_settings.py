import unittest
from datetime import date, datetime, timezone

from core.dates import parse_date, parse_ts
from core.settings import load_settings, Settings, SHELF_CUTOFF_DAYS, HUMIDITY_OPEN_PCT, HUMIDITY_CLEAR_PCT


class Dates(unittest.TestCase):
    def test_parse_ts_forms(self):
        want = datetime(2026, 12, 10, 9, tzinfo=timezone.utc)
        for text in ("2026-12-10 09:00:00", "2026-12-10T09:00:00", "2026-12-10T09:00:00Z", "2026-12-10T04:00:00-05:00"):
            self.assertEqual(parse_ts(text), want, text)

    def test_naive_with_offset(self):
        self.assertEqual(parse_ts("2026-12-10T00:00", offset_seconds=-18000), datetime(2026, 12, 10, 5, tzinfo=timezone.utc))

    def test_empty_values(self):
        self.assertIsNone(parse_ts(""))
        self.assertIsNone(parse_ts(None))
        self.assertIsNone(parse_date(" "))

    def test_garbage_raises(self):
        with self.assertRaises(ValueError):
            parse_ts("tomorrow")
        with self.assertRaises(ValueError):
            parse_date("11/12/2026")

    def test_parse_date_keeps_the_written_day(self):
        self.assertEqual(parse_date("2027-01-01 23:59:59"), date(2027, 1, 1))
        self.assertEqual(parse_date(datetime(2027, 1, 1, 23)), date(2027, 1, 1))


class SettingsTests(unittest.TestCase):
    def test_defaults_are_the_named_constants(self):
        s = load_settings({}, None, today=date(2026, 12, 9))
        self.assertEqual((s.shelf_cutoff_days, s.humidity_open_pct, s.humidity_clear_pct), (SHELF_CUTOFF_DAYS, HUMIDITY_OPEN_PCT, HUMIDITY_CLEAR_PCT))
        self.assertEqual(SHELF_CUTOFF_DAYS, 21)
        self.assertEqual(s.as_of, date(2026, 12, 9))

    def test_as_of_from_environment(self):
        self.assertEqual(load_settings({"RUSH_AS_OF": "2026-12-11"}).as_of, date(2026, 12, 11))

    def test_environment_beats_file(self):
        s = load_settings({"RUSH_HUMIDITY_OPEN_PCT": "85"}, {"humidity_open_pct": 82})
        self.assertEqual(s.humidity_open_pct, 85.0)

    def test_file_values_work_and_empty_values_are_ignored(self):
        s = load_settings({"RUSH_AS_OF": ""}, {"as_of": "2026-12-11", "min_orders": "6"}, today=date(2020, 1, 1))
        self.assertEqual((s.as_of, s.min_orders), (date(2026, 12, 11), 6))

    def test_with_as_of(self):
        s = load_settings({}, None, today=date(2026, 12, 9)).with_as_of("2026-12-11")
        self.assertEqual(s.as_of, date(2026, 12, 11))
        with self.assertRaises(ValueError):
            s.with_as_of("")

    def test_bad_values_are_refused(self):
        for env in ({"RUSH_HUMIDITY_OPEN_PCT": "60"}, {"RUSH_SHELF_CUTOFF_DAYS": "-1"}, {"RUSH_MIN_ORDERS": "0"},
                    {"RUSH_ON_TIME_BASIS": "eta"}, {"RUSH_GRACE_DAYS": "-2"}):
            with self.assertRaises(ValueError, msg=str(env)):
                load_settings(env, None, today=date(2026, 12, 9))

    def test_edge_and_basis_settings(self):
        s = load_settings({"RUSH_CUTOFF_DAY_SHIPS": "true", "RUSH_ON_TIME_BASIS": "requested"})
        self.assertEqual((s.cutoff_day_ships, s.on_time_basis), (True, "requested"))
        d = load_settings({})
        self.assertEqual((d.cutoff_day_ships, d.on_time_basis), (False, "committed"))

    def test_forecast_switch(self):
        self.assertFalse(load_settings({"RUSH_INCLUDE_FORECAST": "no"}).include_forecast)
        self.assertTrue(load_settings({"RUSH_INCLUDE_FORECAST": "1"}).include_forecast)

    def test_as_dict_has_iso_date(self):
        self.assertEqual(load_settings({"RUSH_AS_OF": "2026-12-11"}).as_dict()["as_of"], "2026-12-11")


if __name__ == "__main__":
    unittest.main()
