import os
import unittest

from core import mapping as m

REF = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "organiser_head"))

PO_CSV = ("ID,SupplierId,Status,PlacedDate,ShipTo,OrderValue,ValueCurrency,RequestShipDate,RequestedDeliveryDate\n"
          "p1,SUP-0002,Open,2026-12-10,LOC-WARE-001,5230.0,USD,2026-12-26,2027-01-01\n")
SHIP_CSV = ("ID,SupplierId,Status,CarrierID,OriginId,DestinationId,ShipDate,ETA,DeliveryDate,RequestedDeliveryDate,"
            "CommittedDeliveryDate,TransportMode,LatestCoordinate\n"
            's1,SUP-0003,Delivered,CAR002,SUP-0003,LOC-WARE-001,2026-12-10 09:00:00,2026-12-14 09:00:00,,'
            '2026-12-18 09:00:00,2026-12-21 09:00:00,,"42.9,-74.5"\n')


class Headers(unittest.TestCase):
    def test_every_table_has_one_key_column_named_uid(self):
        for t in m.TABLES:
            self.assertEqual([c for _, c, _ in t.columns if c == "uid"], ["uid"], t.csv_name)

    def test_no_duplicate_sco_columns(self):
        for t in m.TABLES:
            cols = t.sco_columns()
            self.assertEqual(len(cols), len(set(cols)), t.csv_name)

    def test_type_tags_are_known(self):
        for t in m.TABLES:
            for h, c, k in t.columns:
                self.assertIn(k, ("str", "int", "num", "bool", "date", "ts"), (t.csv_name, h))

    def test_purchase_order_headers_are_renamed(self):
        cols, rows, rej, rep = m.transform_rows(m.BY_SCO["PurchaseOrder"], PO_CSV)
        self.assertEqual(cols, ["uid", "supplierId", "orderStatus", "orderPlacedDate", "shipToLocationId", "orderValue",
                                "orderCurrency", "requestedShipDate", "requestedDeliveryDate"])
        self.assertEqual(rej, [])
        self.assertEqual(rows[0]["requestedDeliveryDate"], "2027-01-01")
        self.assertEqual(rows[0]["orderValue"], 5230.0)

    def test_dropped_headers_are_reported_not_loaded(self):
        cols, rows, rej, rep = m.transform_rows(m.BY_SCO["SupplyShipment"], SHIP_CSV)
        self.assertEqual(sorted(rep.dropped), ["LatestCoordinate", "TransportMode"])
        self.assertNotIn("TransportMode", cols)
        self.assertEqual(rows[0]["actualTimeOfArrival"], None)
        self.assertEqual(rows[0]["requestedTimeOfArrival"], "2026-12-18 09:00:00")

    def test_unknown_header_is_skipped_and_reported(self):
        cols, rows, rej, rep = m.transform_rows(m.BY_SCO["Carrier"], "ID,Name,Type,Status,Surprise\nc1,UPS,Common,Active,x\n")
        self.assertEqual(rep.unknown, ["Surprise"])
        self.assertEqual(cols, ["uid", "name", "type", "status"])

    def test_missing_header_is_reported(self):
        _, _, _, rep = m.transform_rows(m.BY_SCO["Carrier"], "ID,Name\nc1,UPS\n")
        self.assertEqual(sorted(rep.missing), ["Status", "Type"])

    def test_header_match_ignores_case_spaces_and_byte_order_mark(self):
        _, rows, _, rep = m.transform_rows(m.BY_SCO["Carrier"], "\ufeffid, name ,TYPE,status\nc1,UPS,Common,Active\n")
        self.assertEqual(rows[0]["uid"], "c1")
        self.assertEqual(rep.unknown, [])

    def test_header_with_spaces_in_the_bom_file(self):
        t = m.BY_SCO["BOM"]
        _, rows, _, _ = m.transform_rows(t, "bomid,ProductId,ItemId,Parent Item Id,Quantity,Unit of Measure,Is Alternate,SubstituteFor\n"
                                         "B1,PROD001,PART003,,2,EACH,NO,\n")
        self.assertEqual(rows[0]["isAlternate"], 0)
        self.assertEqual(rows[0]["parentItemId"], None)
        self.assertEqual(rows[0]["quantity"], 2)

    def test_lookup_by_csv_name(self):
        self.assertIs(m.BY_CSV["productinventory.csv"], m.BY_SCO["ProductInventory"])


class Values(unittest.TestCase):
    def test_empty_is_none(self):
        for k in ("str", "int", "num", "bool", "date", "ts"):
            self.assertIsNone(m.convert_value("", k))
            self.assertIsNone(m.convert_value("  ", k))

    def test_numbers(self):
        self.assertEqual(m.convert_value("10", "num"), 10)
        self.assertEqual(m.convert_value("2750.0", "num"), 2750.0)
        self.assertEqual(m.convert_value("12", "int"), 12)
        self.assertEqual(m.convert_value("12.0", "int"), 12)
        with self.assertRaises(m.RowError):
            m.convert_value("12.5", "int")
        with self.assertRaises(m.RowError):
            m.convert_value("abc", "num")

    def test_dates_and_timestamps_in_both_input_forms(self):
        self.assertEqual(m.convert_value("2026-12-10 09:00:00", "ts"), "2026-12-10 09:00:00")
        self.assertEqual(m.convert_value("2026-12-10T09:00:00Z", "ts"), "2026-12-10 09:00:00")
        self.assertEqual(m.convert_value("2026-12-10", "ts"), "2026-12-10 00:00:00")
        self.assertEqual(m.convert_value("2026-12-10 09:00:00", "date"), "2026-12-10")
        with self.assertRaises(m.RowError):
            m.convert_value("10/12/2026", "date")

    def test_zone_rule_is_as_written_and_matches_lots(self):
        # one zone rule for mapping and lots: the clock time as written, a zone suffix is dropped
        self.assertEqual(m.convert_value("2027-01-01T23:30:00-05:00", "ts"), "2027-01-01 23:30:00")
        from core import lots as L
        lot = L.lots_from_rows([{"uid": "x", "productId": "P", "quantity": 1, "expirationDate": "2027-01-01T23:30:00-05:00"}])[0]
        self.assertEqual(lot.expires.isoformat(), "2027-01-01")

    def test_inf_nan_and_huge_values_reject_the_row_not_the_file(self):
        t = m.BY_CSV["productinventory.csv"]
        text = "id,LocationId,ProductId,Quantity,UoM,ExpirationDate\na,L,P,inf,Each,2027-01-01\nb,L,P,nan,Each,2027-01-01\nc,L,P,5,Each,2027-01-01\n"
        cols, rows, rej, _ = m.transform_rows(t, text)
        self.assertEqual([r["uid"] for r in rows], ["c"])
        self.assertEqual(len(rej), 2)

    def test_duplicate_ids_are_rejected_after_the_first(self):
        t = m.BY_CSV["productinventory.csv"]
        text = "id,LocationId,ProductId,Quantity,UoM,ExpirationDate\na,L,P,1,Each,2027-01-01\na,L,P,2,Each,2027-01-01\n"
        cols, rows, rej, _ = m.transform_rows(t, text)
        self.assertEqual((len(rows), len(rej)), (1, 1))
        self.assertIn("duplicate", rej[0][1])

    def test_timestamp_format_is_one_constant(self):
        old = m.SQL_TS_FORMAT
        try:
            m.SQL_TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
            self.assertEqual(m.convert_value("2026-12-10 09:00:00", "ts"), "2026-12-10T09:00:00Z")
        finally:
            m.SQL_TS_FORMAT = old


class Rows(unittest.TestCase):
    def test_bad_row_is_rejected_with_its_line_number_and_others_load(self):
        text = "ID,Name,Type,Status\nc1,UPS,Common,Active\n,NoKey,Common,Active\nc3,DHL,Common,Active\n"
        _, rows, rej, _ = m.transform_rows(m.BY_SCO["Carrier"], text)
        self.assertEqual([r["uid"] for r in rows], ["c1", "c3"])
        self.assertEqual(rej, [(3, "no key value")])

    def test_bad_date_rejects_only_that_row(self):
        text = PO_CSV + "p2,SUP-0001,Open,not-a-date,LOC,1.0,USD,2026-12-26,2027-01-01\n"
        _, rows, rej, _ = m.transform_rows(m.BY_SCO["PurchaseOrder"], text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rej[0][0], 3)

    def test_short_rows_and_blank_lines(self):
        text = "ID,Name,Type,Status\nc1,UPS\n\nc2,DHL,Common,Active\n"
        _, rows, rej, _ = m.transform_rows(m.BY_SCO["Carrier"], text)
        self.assertEqual([r["uid"] for r in rows], ["c1", "c2"])
        self.assertIsNone(rows[0]["type"])

    def test_empty_file(self):
        cols, rows, rej, rep = m.transform_rows(m.BY_SCO["Carrier"], "")
        self.assertEqual((cols, rows), ([], []))
        self.assertEqual(rej, [(0, "empty file")])

    def test_quoted_commas_survive(self):
        text = 'ID,Name,Type,Status\nc1,"Fast, Co",Common,Active\n'
        self.assertEqual(m.transform_rows(m.BY_SCO["Carrier"], text)[1][0]["name"], "Fast, Co")

    def test_renamed_csv_round_trip(self):
        cols, rows, _, _ = m.transform_rows(m.BY_SCO["PurchaseOrder"], PO_CSV)
        text = m.renamed_csv(cols, rows)
        self.assertTrue(text.startswith("uid,supplierId,orderStatus,"))
        self.assertIn("2027-01-01", text)


class AgainstTheOrganisersHeaders(unittest.TestCase):
    """The first lines of the organiser's real CSV files (tests/fixtures/organiser_head, MIT, credited in README). Every header must be known to the
    mapping, so a typo in the mapping file shows up here."""

    def test_every_real_header_is_in_the_mapping(self):
        checked = 0
        for t in m.TABLES:
            path = os.path.join(REF, t.csv_name[:-4] + ".head.csv")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8-sig") as f:
                first = f.readline().rstrip("\n")
            rep = m.plan_headers(t, first.split(","))
            self.assertEqual(rep.unknown, [], t.csv_name)
            self.assertEqual(rep.missing, [], t.csv_name)
            checked += 1
        self.assertEqual(checked, 17)

    def test_sample_rows_convert_without_rejects(self):
        for name in ("purchaseOrders", "supplyShipments", "productInventory", "suppliers", "locations"):
            t = m.BY_CSV[name.lower() + ".csv"]
            with open(os.path.join(REF, name + ".head.csv"), encoding="utf-8-sig") as f:
                text = f.read()
            _, rows, rej, _ = m.transform_rows(t, text)
            self.assertEqual(rej, [], name)
            self.assertGreaterEqual(len(rows), 3, name)


if __name__ == "__main__":
    unittest.main()
