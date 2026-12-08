"""THE header mapping. Layer 1 guess file: every guess about column names and date formats is here.

Contest CSV header -> SCO column name -> type. Source of the SCO names: the table fixture in the
SCO Workbench test code (IRIS 2025.2), see TECH-NOTES section 2.3. [G] for "same on 1.7.3".
The discovery workflow lists the real columns; if a name is wrong, change it HERE and nowhere else.
FIRST-RUN-UNKNOWNS.md items U1 to U4 point at this file.

Column type tags:
  str   text, kept as is
  int   whole number
  num   number with decimals allowed
  bool  YES/NO/true/false/1/0 -> 1 or 0
  date  calendar date  -> SQL_DATE_FORMAT
  ts    date and time  -> SQL_TS_FORMAT
A column mapped to None is dropped on purpose (name unknown or not needed).
"""
from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass

from .dates import parse_date, parse_naive

# ---- the two format guesses (U4). If the product wants the other form, change one line. ----
SQL_TS_FORMAT = "%Y-%m-%d %H:%M:%S"     # the contest CSV form. Alternative: "%Y-%m-%dT%H:%M:%SZ"
SQL_DATE_FORMAT = "%Y-%m-%d"

@dataclass(frozen=True)
class Table:
    csv_name: str
    sco_table: str            # SQL table is SC_Data.<sco_table>
    required: bool            # False: a failure to load is reported but does not stop setup
    columns: tuple            # ((csv_header, sco_column_or_None, type), ...)

    def header_map(self) -> dict:
        return {_key(h): (c, t) for h, c, t in self.columns}

    def sco_columns(self) -> list:
        return [c for _, c, _ in self.columns if c]


def _key(header: str) -> str:
    return header.replace("\ufeff", "").strip().lower()


# Load order follows foreign keys: places and parties first, then orders, then shipments, then stock.
TABLES = (
    Table("locations.csv", "Location", True, (
        ("ID", "uid", "str"), ("Name", "name", "str"), ("Type", "type", "str"), ("Status", "status", "str"),
        ("Street", "street", "str"), ("City", "city", "str"), ("State", "stateProvince", "str"),
        ("Country", "country", "str"), ("Zip", "postalCode", "str"), ("Coordinates", "coordinates", "str"))),
    Table("suppliers.csv", "Supplier", True, (
        ("ID", "uid", "str"), ("Name", "name", "str"), ("Type", "type", "str"), ("Status", "status", "str"),
        ("PrimaryLocation", "primaryLocationId", "str"))),
    Table("customers.csv", "Customer", False, (
        ("ID", "uid", "str"), ("Name", "name", "str"), ("Type", "type", "str"), ("Status", "status", "str"),
        ("PrimaryLocation", "primaryLocationId", "str"))),
    Table("carriers.csv", "Carrier", False, (
        ("ID", "uid", "str"), ("Name", "name", "str"), ("Type", "type", "str"), ("Status", "status", "str"))),
    Table("products.csv", "Product", True, (
        ("ID", "uid", "str"), ("Name", "name", "str"), ("Type", "type", "str"), ("Brand", "productBrand", "str"),
        ("Category", "productCategory", "str"), ("Family", "productFamily", "str"), ("ImageUrl", None, "str"))),
    Table("BOM.csv", "BOM", False, (
        ("bomid", "uid", "str"), ("ProductId", "productId", "str"), ("ItemId", "itemId", "str"),
        ("Parent Item Id", "parentItemId", "str"), ("Quantity", "quantity", "num"),
        ("Unit of Measure", "unitOfMeasure", "str"), ("Is Alternate", "isAlternate", "bool"),
        ("SubstituteFor", "substituteFor", "str"))),
    Table("inventoryThresholds.csv", "InventoryThreshold", False, (
        ("id", "uid", "str"), ("LocationId", "siteLocationId", "str"), ("ProductId", "productId", "str"),
        ("UpperThreshold", "quantityUpperThreshold", "num"), ("LowerThreshold", "quantityLowerThreshold", "num"))),
    Table("purchaseOrders.csv", "PurchaseOrder", True, (
        ("ID", "uid", "str"), ("SupplierId", "supplierId", "str"), ("Status", "orderStatus", "str"),
        ("PlacedDate", "orderPlacedDate", "date"), ("ShipTo", "shipToLocationId", "str"),
        ("OrderValue", "orderValue", "num"), ("ValueCurrency", "orderCurrency", "str"),
        ("RequestShipDate", "requestedShipDate", "date"), ("RequestedDeliveryDate", "requestedDeliveryDate", "date"))),
    Table("purchaseOrderLines.csv", "PurchaseOrderLine", True, (
        ("ID", "uid", "str"), ("OrderId", "purchaseOrderId", "str"), ("lineNumber", "lineNumber", "int"),
        ("ProductId", "productId", "str"), ("Quantity", "quantity", "num"), ("UoM", "unitOfMeasure", "str"),
        ("Status", "status", "str"), ("Value", "value", "num"), ("Currency", "valueCurrency", "str"))),
    Table("supplyShipments.csv", "SupplyShipment", True, (
        ("ID", "uid", "str"), ("SupplierId", "supplierId", "str"), ("Status", "status", "str"),
        ("CarrierID", "carrierId", "str"), ("OriginId", "originLocationId", "str"),
        ("DestinationId", "destinationLocationId", "str"), ("ShipDate", "actualShipDate", "ts"),
        ("ETA", "estimatedTimeOfArrival", "ts"), ("DeliveryDate", "actualTimeOfArrival", "ts"),
        ("RequestedDeliveryDate", "requestedTimeOfArrival", "ts"),
        ("CommittedDeliveryDate", "committedTimeOfArrival", "ts"),
        ("TransportMode", None, "str"), ("LatestCoordinate", None, "str"))),
    Table("supplyShipmentLines.csv", "SupplyShipmentLine", True, (
        ("ID", "uid", "str"), ("ShipmentId", "supplyShipmentId", "str"), ("lineNumber", "lineNumber", "int"),
        ("OrderLineId", "purchaseOrderLineId", "str"), ("OrderId", "purchaseOrderId", "str"),
        ("OrderLineNumber", "purchaseOrderLineNumber", "int"), ("ProductId", "productId", "str"),
        ("Quantity", "quantityShipped", "num"), ("UoM", "unitOfMeasure", "str"))),
    Table("salesOrders.csv", "SalesOrder", False, (
        ("ID", "uid", "str"), ("CustomerId", "customerId", "str"), ("Status", "orderStatus", "str"),
        ("Type", None, "str"), ("PlacedDate", "orderPlacedDate", "date"), ("ShipTo", "shipToLocationId", "str"),
        ("OrderValue", "orderValue", "num"), ("ValueCurrency", "orderCurrency", "str"),
        ("RequestShipDate", "requestedShipDate", "date"), ("RequestedDeliveryDate", "requestedDeliveryDate", "date"),
        ("CommittedShipDate", "committedShipDate", "date"), ("CommittedDeliveryDate", "committedDeliveryDate", "date"))),
    Table("salesOrderLines.csv", "SalesOrderLine", False, (
        ("ID", "uid", "str"), ("OrderId", "salesOrderId", "str"), ("lineNumber", "lineNumber", "int"),
        ("ProductId", "productId", "str"), ("Quantity", "quantity", "num"), ("UoM", "unitOfMeasure", "str"),
        ("Status", "status", "str"), ("Value", "value", "num"), ("Currency", "valueCurrency", "str"))),
    Table("salesShipments.csv", "SalesShipment", False, (
        ("ID", "uid", "str"), ("CustomerId", "customerId", "str"), ("Status", "status", "str"),
        ("CarrierID", "carrierId", "str"), ("OriginId", "originLocationId", "str"),
        ("DestinationId", "destinationLocationId", "str"), ("ShipDate", "actualShipDate", "ts"),
        ("ETA", "estimatedTimeOfArrival", "ts"), ("DeliveryDate", "actualTimeOfArrival", "ts"),
        ("RequestedDeliveryDate", "requestedTimeOfArrival", "ts"),
        ("CommittedDeliveryDate", "committedTimeOfArrival", "ts"),
        ("TransportMode", None, "str"), ("LatestCoordinate", None, "str"))),
    Table("salesShipmentLines.csv", "SalesShipmentLine", False, (
        ("ID", "uid", "str"), ("ShipmentId", "salesShipmentId", "str"), ("lineNumber", "lineNumber", "int"),
        ("OrderLineId", "salesOrderLineId", "str"), ("OrderId", "salesOrderId", "str"),
        ("OrderLineNumber", "salesOrderLineNumber", "int"), ("ProductId", "productId", "str"),
        ("Quantity", "quantityShipped", "num"), ("UoM", "unitOfMeasure", "str"))),
    Table("demandPlan.csv", "DemandPlan", False, (
        ("ID", "uid", "str"), ("Product", "productId", "str"), ("Location", "locationId", "str"),
        ("StartDate", "startDate", "ts"), ("PeriodLength", "timeFrameDays", "int"),
        ("Quantity", "quantity", "num"), ("QuantityUOM", "quantityUom", "str"))),
    Table("productInventory.csv", "ProductInventory", True, (
        ("id", "uid", "str"), ("LocationId", "siteLocationId", "str"), ("ProductId", "productId", "str"),
        ("Quantity", "quantity", "num"), ("UoM", "quantityUom", "str"), ("ExpirationDate", "expirationDate", "ts"))),
)

BY_CSV = {t.csv_name.lower(): t for t in TABLES}
BY_SCO = {t.sco_table: t for t in TABLES}


class RowError(ValueError):
    pass


def convert_value(text, kind: str):
    """CSV text -> value for SQL. Empty text becomes None."""
    if text is None:
        return None
    s = str(text).strip()
    if s == "":
        return None
    try:
        if kind == "str":
            return str(text)
        if kind == "int":
            f = float(s)
            if not math.isfinite(f) or f != int(f):
                raise ValueError("not a whole number")
            return int(f)
        if kind == "num":
            f = float(s)
            if not math.isfinite(f):
                raise ValueError("not a finite number")
            return int(f) if f == int(f) and "." not in s and "e" not in s.lower() else f
        if kind == "bool":
            low = s.lower()
            if low in ("yes", "y", "true", "1"):
                return 1
            if low in ("no", "n", "false", "0"):
                return 0
            raise ValueError("not yes or no")
        if kind == "date":
            return parse_date(s).strftime(SQL_DATE_FORMAT)
        if kind == "ts":
            return parse_naive(s).strftime(SQL_TS_FORMAT)      # ZONE RULE: the clock time as written; a zone suffix is dropped, never converted
    except (ValueError, AttributeError, OverflowError) as exc:
        raise RowError("bad %s value %r: %s" % (kind, s, exc)) from exc
    raise RowError("unknown type tag %r" % (kind,))


@dataclass
class HeaderReport:
    renamed: list          # [(csv_header, sco_column)]
    dropped: list          # headers mapped to None on purpose
    unknown: list          # headers the mapping does not know (skipped, reported)
    missing: list          # csv headers the mapping expects but the file lacks


def plan_headers(table: Table, headers) -> HeaderReport:
    known = table.header_map()
    seen = set()
    renamed, dropped, unknown = [], [], []
    for h in headers:
        k = _key(h)
        if k in known:
            seen.add(k)
            col = known[k][0]
            (renamed if col else dropped).append((h, col) if col else h)
        else:
            unknown.append(h)
    missing = [h for h, c, _ in table.columns if c and _key(h) not in seen]
    return HeaderReport(renamed, dropped, unknown, missing)


def transform_rows(table: Table, text: str):
    """Parse CSV text. Returns (sco_columns, rows, rejected, report).

    rows: list of dicts keyed by SCO column name, values converted.
    rejected: list of (line_number, reason). A row without a uid is rejected.
    """
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    try:
        headers = next(reader)
    except StopIteration:
        return [], [], [(0, "empty file")], HeaderReport([], [], [], [c for _, c, _ in table.columns if c])
    report = plan_headers(table, headers)
    known = table.header_map()
    plan = []   # (index, sco_column, type)
    for i, h in enumerate(headers):
        entry = known.get(_key(h))
        if entry and entry[0]:
            plan.append((i, entry[0], entry[1]))
    cols = [c for _, c, _ in plan]
    rows, rejected, seen = [], [], set()
    for line_no, raw in enumerate(reader, start=2):
        if not raw or all(not x.strip() for x in raw):
            continue
        try:
            row = {}
            for i, col, kind in plan:
                row[col] = convert_value(raw[i] if i < len(raw) else None, kind)
            if not row.get("uid"):
                raise RowError("no key value")
            if str(row["uid"]) in seen:
                raise RowError("duplicate id %s (first one kept)" % row["uid"])
            seen.add(str(row["uid"]))
            rows.append(row)
        except RowError as exc:
            rejected.append((line_no, str(exc)))
    return cols, rows, rejected, report


def renamed_csv(cols, rows) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if r.get(c) is None else r[c] for c in cols])
    return out.getvalue()
