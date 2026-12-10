<!-- MIT License. Copyright (c) 2026 mruniverse -->
# API contract (version 2.3)

## Added after 2.3: data health

Additive, and `contract_version` stays `"2.3"`. One new endpoint, `GET /api/health/errors` (last section of this file): the failures of the data load and of the humidity job, grouped by cause, with counts. It answers the question "do this morning's numbers rest on complete data?". No other answer changes.

## What changed in 2.3

Additive. `/api/suppliers/on-time` has a new field `product_kpi`: the product's own KPI for the chosen basis, read live from the product's KPI API, or `null` when the product does not answer. The page then shows no proof line. Shape: `{name, value, raw, base, by_supplier:[{name, value, raw, base}]}`. `value` is a whole number: the product rounds up (67.03 becomes 68). `raw` is the on-time count and `base` the delivered count (all time, not the period). In mock mode the field holds a fixed sample.

## What changed in 2.2

Additive. `/api/actions` has two new fields: `top` (the ids of the actions the page shows, in rank order: the first `max_actions`, at most two of the same `kind`) and `more` (a list of `{kind, count}`: how many actions of each kind are not in `top`). The humidity action's `units_affected` is now all stock in the building that has not expired, and its text says "stock exposed". If `top` is empty or missing the page ranks and cuts the list itself with the same rule.

## What changed in 2.1

- `/api/meta`: `contract_version` is `"2.1"`. `rules.humidity_clear_pct` is new (the level at which a high spell ends).
- `/api/actions`: send every candidate (the page shows the first `max_actions`). Supplier actions: `days_until_hurt` is the days until that supplier's next shipment on the road is due (0 if one is already overdue). A supplier with a lower on-time percentage is never ranked below a better one. `units_affected` of a supplier is the units on the road, and can be `null` (unknown).
- `/api/suppliers/on-time`: `has_earlier_period` is new. A delivery belongs to the period of its promised day, for the shipment unit and the order unit alike. Rows add up to the totals of the same window.
- `/api/lots/next`: the tie rule is stated exactly (see below). A lot with no expiry date can never be the answer.
- `/api/inventory/expiry-summary`: new `no_expiry_units`, `lots_no_expiry`, `at_risk_pct_other_reading`, `cutoff_day_units`. The basis sentence names the units on day 21.
- `/api/sales/late`: new `delivered_late_count` and `late_any_time_count`. `late_count` stays "late now".
- `/api/humidity`: new `age_hours` and `stale`. "Now" is an instant, not a day. Readings after it are never shown as observed.
- Wording: "at or above" for the alert level, to match the `>=` test.

The page reads ten GET endpoints for its panels, and one more (`/api/health/errors`) for its "Data health" section, and nothing else. Every answer is one JSON object. All field names are lower case with underscores. Lists hold flat objects.

The base path is set in `app.js` (`CONFIG.API_BASE`, default `/api`). The switch `CONFIG.USE_MOCK` picks mock files or these endpoints.

The files in `mock/` are examples of every answer below. `tests/contract-spec.js` checks them with the same rules as this page.

## Rules for every endpoint

- Method GET. No login, no cookies. Header `Accept: application/json`.
- Status 200 with a JSON body on success.
- Field types: `string`, `int` (whole number), `number`, `bool`, `date` (`YYYY-MM-DD`), `datetime`. A type with `?` can be `null`.
- A `datetime` is `YYYY-MM-DD HH:MM:SS` with no zone, as the source data has it. `YYYY-MM-DDTHH:MM:SS` and a trailing `Z` are also accepted. The page prints the time as it is and adds "UTC" only when there is a `Z`.
- Send every field named here, and no others. The page ignores extra fields, but the tests do not.
- "Today" is the back end date in `as_of`. The page does all its day counting from it.
- Lists have no promised order. The page sorts them.
- Where a number is a share or a total, a `basis` field says in one sentence what it is made of. The page prints it next to the number.

## Errors

Any status that is not 2xx, with this body:

```json
{ "error": { "code": "unknown_item", "message": "No item with code PART999." } }
```

| Field | Type | Meaning |
|---|---|---|
| `error` | object | Present only on failure. |
| `code` | string | Short machine word, for example `unknown_item`, `bad_request`, `unavailable`. |
| `message` | string | One plain sentence. The page shows it to Sam as it is. |

Use 404 `unknown_item` when `?item=` names no item at all. Use 400 `bad_request` when `item` is missing or `basis` is not one of the two words. Use 502 or 503 `unavailable` when a source is down. A failing endpoint only blanks its own panel.

## GET /api/meta

Page settings, the item list for the search box, and where each number comes from.

| Field | Type | Meaning |
|---|---|---|
| `app` | string | Name of the service. |
| `contract_version` | string | This document's version. Now `"2.3"`. |
| `as_of` | date | Today, by the back end. |
| `generated_at` | datetime | When the back end made this answer. |
| `mode` | string | `mock` or `live`. |
| `warehouse` | string | Warehouse code and place, for example `LOC-WARE-001, Harrisburg PA`. |
| `rules` | object | The rules below, so the page and the back end agree. |
| `shelf_cutoff_days` | int | A lot ships only if it expires more than this many days from today. 21. |
| `humidity_threshold_pct` | number | Humidity at or above this is high (the alert level). |
| `on_time_target_pct` | number | Supplier on-time target. |
| `min_deliveries` | int | Fewer deliveries than this is a small sample. |
| `period_days` | int | Length of the supplier period. 30. |
| `max_actions` | int | How many actions the page shows. 5. |
| `humidity_clear_pct` | number | A high spell ends when humidity is at or below this. |
| `items` | list | Every known item, parts and products: `id` and `name`. |
| `id` | string | Item code, for example `PART004` or `PROD001`. |
| `name` | string | Item name. |
| `sources` | object | One plain sentence per panel: `actions`, `suppliers`, `lots`, `expiry`, `sales`, `revenue`, `humidity`, `issues`. The page prints them in its footer. |

```json
{
  "app": "crunchco-warehouse", "contract_version": "2.3", "as_of": "2026-12-09",
  "generated_at": "2026-12-09 06:15:00", "mode": "live",
  "warehouse": "LOC-WARE-001, Harrisburg PA",
  "rules": { "shelf_cutoff_days": 21, "humidity_threshold_pct": 70, "on_time_target_pct": 90,
             "min_deliveries": 5, "period_days": 30, "max_actions": 5, "humidity_clear_pct": 70 },
  "items": [ { "id": "PART001", "name": "Salted peanuts, bulk" }, { "id": "PROD001", "name": "Holiday snack basket, small" } ],
  "sources": { "actions": "...", "suppliers": "...", "lots": "...", "expiry": "...", "sales": "...", "revenue": "...", "humidity": "...", "issues": "..." }
}
```

## GET /api/actions

Candidate actions for "Do first today". Send every candidate. The page ranks them and shows the top five (see the ranking rule in `README.md`). The back end sends them already in rank order, and the page gets the same order.

For a supplier action, `days_until_hurt` is the days until that supplier's next shipment on the road is due by its promised date (0 if one is already overdue; `null` if nothing is on the road). A worse supplier is never less urgent than a better one. If two supplier actions tie on days, the lower on-time percentage goes first.

| Field | Type | Meaning |
|---|---|---|
| `as_of` | date | Today. |
| `actions` | list | The candidates. |
| `top` | list | Ids of the actions the page shows: the first `max_actions` in rank order, at most two of one `kind`. |
| `more` | list | One entry per kind with actions not in `top`: `kind` (string) and `count` (int). |
| `id` | string | Stable id. Used to break ties. |
| `kind` | string | `supplier`, `lot`, `humidity` or `issue`. Picks the icon. |
| `title` | string | The thing to do, in plain words. |
| `reason` | string | Why, with the key facts. If it quotes an on-time rate, it names the promised date it is measured against. |
| `number` | number | The number behind it, for example 78. |
| `unit` | string | Unit of `number`: `%`, `days`, `units`. |
| `number_label` | string | What the number is, for example `humidity now, limit 70%`. |
| `days_until_hurt` | int? | Days until this starts to cost us. 0 means it already does. `null` means no deadline. |
| `units_affected` | int? | Units of stock or in-transit goods it touches. 0 if none. For a supplier, the units on the road. `null` if unknown. |
| `target` | string | Where to look: `#suppliers`, `#humidity`, `#issues`, `#stock?item=PART001`, or a full link. |

```json
{ "as_of": "2026-12-09", "top": ["A-supplier-SUP-0001"], "more": [], "actions": [ {
  "id": "A-supplier-SUP-0001", "kind": "supplier",
  "title": "Call Maple Lane Candy Co. about late deliveries",
  "reason": "15 of 26 deliveries were late in the last 30 days (42% on time by the supplier's committed date, was 71%). 3 shipments still on the road (4,750 units).",
  "number": 42.3, "unit": "%", "number_label": "on time by committed date, last 30 days",
  "days_until_hurt": 1, "units_affected": 4750, "target": "#suppliers" } ] }
```

## GET /api/suppliers/on-time?basis=

On-time delivery by supplier. The unit is one supply shipment (a "delivery").

Query: `basis` is `committed` (default, the supplier's committed date) or `requested` (the date Sam requested). The answer says which one it used.

How the back end counts:

- Only shipments that have arrived are counted in `deliveries`. A delivery belongs to the period that holds its promised day (for the chosen basis). This holds for the shipment unit and the order unit. This period is the last `period_days` days up to and including today. The previous period is the `period_days` days before it.
- A delivery is on time if its delivery date is on or before the promised date. Otherwise it is late, and its late days are the days between the two.
- Shipments still on the road (no delivery date) are not in the percentage. Those whose promised date is before today are counted in `late_so_far`, in any period.

| Field | Type | Meaning |
|---|---|---|
| `as_of` | date | Today. |
| `basis` | string | `committed` or `requested`: the promised date used. |
| `basis_label` | string | The same in words, for example `the supplier's committed date`. The page prints it with every percentage. |
| `period_days` | int | Length of each period. |
| `min_deliveries` | int | Under this many deliveries the page shows the count, not a percentage. |
| `target_pct` | number | Target for the bar tick and the status words. |
| `has_earlier_period` | bool | `false` when the data holds nothing before the current period. The page then prints "no earlier period to compare". |
| `window_deliveries` | int | Delivered shipments counted in the table (inside the period), on the chosen basis. |
| `all_deliveries` | int | All delivered shipments on that basis. |
| `covers_all` | bool | `true` only when `window_deliveries` equals `all_deliveries`. The page says "this is all of it" only then. Not the same as `has_earlier_period`. |
| `product_kpi` | object or null | New in 2.3. The product's own KPI (see above). `null` when the product does not answer. |
| `suppliers` | list | One entry per supplier. |
| `id` | string | Supplier id, for example `SUP-0001`. |
| `name` | string | Supplier name. |
| `deliveries` | int | Arrived shipments counted this period. Always `on_time + late`. |
| `on_time` | int | Deliveries on time. |
| `late` | int | Deliveries late. |
| `on_time_pct` | number? | `on_time / deliveries * 100`, one decimal. `null` when `deliveries` is 0. |
| `late_days` | int | Sum of late days this period. |
| `late_so_far` | int | Shipments still on the road and already past the promised date. |
| `prev_deliveries` | int | Counted deliveries in the previous period. |
| `prev_on_time_pct` | number? | Same percentage for the previous period. `null` when `prev_deliveries` is 0. |

```json
{ "as_of": "2026-12-09", "basis": "committed", "basis_label": "the supplier's committed date",
  "period_days": 30, "min_deliveries": 5, "target_pct": 90, "has_earlier_period": true,
  "suppliers": [ { "id": "SUP-0001", "name": "Maple Lane Candy Co.", "deliveries": 26, "on_time": 11, "late": 15,
    "on_time_pct": 42.3, "late_days": 67, "late_so_far": 0, "prev_deliveries": 24, "prev_on_time_pct": 70.8 } ] }
```

## GET /api/lots?item=

Every lot of one item that is in the lot table, expired or not. The page sorts them and marks the status.

Query: `item` (the item code). The page also accepts a name and turns it into a code using `/api/meta`.

A known item with no lot rows (a `PROD` basket) answers 200 with an empty `lots` list. An unknown item is the 404 error above.

| Field | Type | Meaning |
|---|---|---|
| `item` | string | Item code. |
| `item_name` | string | Item name. |
| `as_of` | date | Today. |
| `shelf_cutoff_days` | int | The cut-off in days. 21. |
| `lots` | list | The lots. |
| `lot_id` | string | Lot id. In the real data this is a UUID. The page shows the first 8 characters and keeps the full id in a hover title. |
| `qty` | int | Units in stock. 0 means empty. |
| `expires` | date | Last day of shelf life. |

```json
{ "item": "PART001", "item_name": "Salted peanuts, bulk", "as_of": "2026-12-09",
  "shelf_cutoff_days": 21,
  "lots": [ { "lot_id": "8f14e45f-ceea-467a-9575-3d4c6e1b2a90", "qty": 2200, "expires": "2027-01-16" },
            { "lot_id": "c9f0f895-fb98-4b91-99f5-1fd0297e236d", "qty": 620, "expires": "2026-11-30" } ] }
```

## GET /api/lots/next?item=

The one lot to ship next. This is the contest's lot API. The page shows this answer as it is.

The rule: leave out lots with `qty` 0, lots that expired (expires before today), and lots that expire within the next 21 days (0 to 21 days from today, counting today). Of the rest, return the one that expires first. A lot with no expiry date is never eligible. The earlier expiry timestamp wins. `lot_id` is only the last tie-break: it decides only when two lots have the same expiry timestamp. Example: PART006 has lots ff7cdb7c (expires 12:46, 250 units) and 4a296906 (expires 12:48, 790 units). Both expire on the same day, but ff7cdb7c is two minutes earlier, so it is the answer.

The edge: a lot that expires exactly 21 days from today is skipped by this rule ("more than 21 days"). Another reading ("21 days or more") would ship it. When that other reading would give a different answer, `cutoff_edge` is `true` and `other_reading_lot` is the lot it would pick. The page shows this as one quiet line.

| Field | Type | Meaning |
|---|---|---|
| `item` | string | Item code. |
| `as_of` | date | Today. |
| `found` | bool | `false` when no lot can ship. |
| `reason` | string? | `null` when found. `no_eligible_lot` when the item has lots but none can ship. `no_lot_rows` when the item is known but has no lot rows at all. |
| `cutoff_edge` | bool | `true` when the other reading of the cut-off gives a different answer. |
| `other_reading_lot` | object? | The lot the other reading would return, or `null`. Same fields as `lot`. |
| `lot` | object? | The lot, or `null` when not found. |
| `lot_id` | string | Lot id (full UUID). |
| `qty` | int | Units in the lot. |
| `expires` | date | Expiry date. |
| `days_to_expiry` | int | `expires` minus `as_of`, in days. Always more than 21 in `lot`. Exactly 21 in `other_reading_lot`. |

```json
{ "item": "PART004", "as_of": "2026-12-09", "found": true, "reason": null,
  "cutoff_edge": true,
  "other_reading_lot": { "lot_id": "d3832680-1b2c-4d5e-8f60-71829304a5b6", "qty": 630, "expires": "2026-12-30", "days_to_expiry": 21 },
  "lot": { "lot_id": "a0f3d666-0a1b-4c2d-9e3f-4a5b6c7d8e9f", "qty": 3330, "expires": "2027-02-06", "days_to_expiry": 59 } }
```

A basket with no lots: `{ "item": "PROD001", "as_of": "2026-12-09", "found": false, "reason": "no_lot_rows", "cutoff_edge": false, "other_reading_lot": null, "lot": null }`. Nothing can ship, but the item exists. The page says so and does not call it an error.

## GET /api/inventory/expiry-summary

The headline share of stock that is expired or about to be. Over all lots of all items.

| Field | Type | Meaning |
|---|---|---|
| `as_of` | date | Today. |
| `shelf_cutoff_days` | int | The cut-off in days. 21. |
| `basis` | string | What the share is made of, in one sentence. Counted in units, lots with `qty` above 0 only. |
| `total_units` | int | All units in stock. |
| `expired_units` | int | Units in lots that expired before today. |
| `too_soon_units` | int | Units in lots that expire within the cut-off, today included. |
| `shippable_units` | int | The rest. |
| `no_expiry_units` | int | Units in lots that have no expiry date. They are not eligible. `total_units = expired_units + too_soon_units + shippable_units + no_expiry_units`. |
| `at_risk_pct` | number? | `(expired_units + too_soon_units) / total_units * 100`, one decimal. `null` when `total_units` is 0. |
| `at_risk_pct_other_reading` | number? | The same share if a lot that expires exactly on day 21 could ship. |
| `lots_total` | int | Lots counted. |
| `lots_expired` | int | Lots that expired. |
| `lots_too_soon` | int | Lots inside the cut-off. |
| `lots_shippable` | int | Lots that can ship. |
| `lots_no_expiry` | int | Lots with no expiry date. |
| `lots_on_cutoff_day` | int | Lots that expire exactly on the cut-off day (inside `lots_too_soon`). |
| `cutoff_day_units` | int | Units in those lots. The basis sentence names this number. |

```json
{ "as_of": "2026-12-09", "shelf_cutoff_days": 21,
  "basis": "Units in stock (lots with quantity above 0). Expired plus expiring within 21 days, as a share of all units.",
  "total_units": 211360, "expired_units": 15270, "too_soon_units": 79460, "shippable_units": 116630,
  "no_expiry_units": 0, "at_risk_pct": 44.8, "at_risk_pct_other_reading": 43.0, "lots_total": 111, "lots_expired": 9,
  "lots_too_soon": 47, "lots_shippable": 55, "lots_no_expiry": 0, "lots_on_cutoff_day": 3, "cutoff_day_units": 3800 }
```

## GET /api/sales/late

Sales orders that are late. The page shows the count and the few that are most overdue.

| Field | Type | Meaning |
|---|---|---|
| `as_of` | date | Today. |
| `basis` | string | What counts as late, in one sentence, and how days late are counted. |
| `late_count` | int | Late now: not fully delivered, and the committed delivery date is before today. The committed date is the promise. |
| `delivered_late_count` | int | Orders already delivered whose last shipment arrived after the committed date. |
| `late_any_time_count` | int | Late now plus delivered late. |
| `open_count` | int | All open sales orders, late or not. |
| `orders` | list | At most 5 late orders, most days late first. |
| `order_id` | string | Sales order id. |
| `customer` | string | Customer name. |
| `due_date` | date | The date it was due. |
| `days_late` | int | Days from `due_date` to `as_of`. Above 0. |
| `status` | string | Order status in plain words, for example `open`. |
| `units` | int | Units on the order. |

```json
{ "as_of": "2026-12-09",
  "basis": "Sales orders not fully shipped whose due date is before today. Days late are counted to today.",
  "late_count": 25, "open_count": 46, "delivered_late_count": 80, "late_any_time_count": 105,
  "orders": [ { "order_id": "SO-10475", "customer": "Summit Gift Shops", "due_date": "2026-11-20",
                "days_late": 19, "status": "open", "units": 670 } ] }
```

## GET /api/revenue/by-product

Revenue by product. The page ranks it as a horizontal bar list, highest first.

| Field | Type | Meaning |
|---|---|---|
| `as_of` | date | Today. |
| `currency` | string | Currency code, for example `USD`. |
| `period_days` | int | Length of the period the revenue covers. |
| `basis` | string | What the revenue is made of, in one sentence. |
| `total` | number | Sum of all `revenue`. |
| `products` | list | One entry per product. |
| `id` | string | Product code, for example `PROD001`. |
| `name` | string | Product name. |
| `revenue` | number | Revenue in `currency`. |
| `units` | int | Units sold. |

```json
{ "as_of": "2026-12-09", "currency": "USD", "period_days": 30,
  "basis": "Sales order line value (price times units) for orders placed in the last 30 days. Cancelled orders left out.",
  "total": 510525.0,
  "products": [ { "id": "PROD008", "name": "Office snack crate", "revenue": 197125.0, "units": 4150 } ] }
```

## GET /api/humidity

Recent humidity readings for the warehouse location, from a weather source.

| Field | Type | Meaning |
|---|---|---|
| `location` | string | Place the readings are for. |
| `source` | string | Name of the weather source. |
| `fetched_at` | datetime | When the back end last read the source. |
| `threshold_pct` | number | At or above this is high. |
| `current` | object | The latest reading. |
| `age_hours` | number | Hours between `current.at` and now. "Now" is the real clock when `as_of` is today, else `as_of` at 08:00 warehouse time. |
| `stale` | bool | `true` when `age_hours` is over 3. The page then says "no reading for N hours". |
| `readings` | list | About 14 days of readings, none after now. Each has `at` and `pct`. |
| `at` | datetime | When the reading was taken. |
| `pct` | number | Relative humidity, percent. |

```json
{ "location": "LOC-WARE-001, Harrisburg PA", "source": "Weather source name",
  "fetched_at": "2026-12-09 06:12:00", "threshold_pct": 70,
  "current": { "at": "2026-12-09 06:00:00", "pct": 77.8 }, "age_hours": 0.3, "stale": false,
  "readings": [ { "at": "2026-11-26 00:00:00", "pct": 48.2 }, { "at": "2026-12-09 06:00:00", "pct": 77.8 } ] }
```

## GET /api/issues

Open issues. Closed issues are not sent. The back end raises a `humidity` issue when a reading is above the limit.

| Field | Type | Meaning |
|---|---|---|
| `as_of` | date | Today. |
| `issues` | list | The open issues. |
| `id` | string | Issue id. |
| `kind` | string | `humidity`, `supplier`, `stock` or `other`. |
| `title` | string | One line. |
| `opened_at` | datetime | When it was raised. The page shows its age from this. |
| `target` | string | Link target, same forms as in `/api/actions`. |

```json
{ "as_of": "2026-12-09", "issues": [ { "id": "ISS-31", "kind": "humidity",
  "title": "Humidity above the 70% limit at the warehouse",
  "opened_at": "2026-12-08 06:00:00", "target": "#humidity" } ] }
```

## GET /api/health/errors

Failures of the data load and of the humidity job, grouped by cause (idea DPI-I-772, "error stats"). A cause is the failure's message with the parts that belong to one record taken out: ids, numbers, line numbers, quoted values, uuids, times. So 1,033 refused rows that say the same thing are one group with a count of 1,033. Optional query: `source=load` or `source=humidity` (anything else is `400 bad_request`); it narrows the totals and the groups, not the two "last run" objects.

What it holds: the refused rows of the last load of each table (table, line, reason), and the unusable readings and failed issue creations of the last humidity run. A new run of the same part replaces the earlier one, so a load that is run twice reports its refused rows once, and a failure that is gone on the next run is gone from here. At most 5,000 failures are kept (the newest); `capped` is `true` when that limit was reached, and then the counts cover only the kept ones. Failures are recorded from the first load or run after this endpoint was added; before that it says nothing was recorded. If the log cannot be read the answer is `503 unavailable`.

| Field | Type | Meaning |
|---|---|---|
| `as_of` | date | Today, by the back end. |
| `source` | string? | `load`, `humidity`, or `null` when no filter was given. |
| `total_errors` | int | Failures in all (after the filter). |
| `cause_count` | int | Number of groups. |
| `top3_share_pct` | number? | Share of all failures that the three biggest causes cover. `null` when there are none. |
| `capped` | bool | `true` when failures were left out because of the limit of 5,000. |
| `summary` | string | One plain sentence for Sam. With no failures it says so, with the real numbers of the last runs. |
| `tell_admin` | string? | What Sam can tell the admin, for example `Tell the admin: one cause, 1,033 rows.` `null` when there are no failures. |
| `last_load` | object? | The last data load, all tables together. `null` when none is recorded. |
| `at` | datetime | When the last table was loaded. |
| `tables` | int | Number of load parts (tables) recorded. |
| `rows_read` | int | Rows read from the files. |
| `rows_added` | int | Rows added to the product. |
| `rows_already_there` | int | Rows skipped because the product already had them. |
| `rows_refused` | int | Rows refused (they are the failures with source `load`). |
| `last_humidity_run` | object? | The last humidity run. `null` when none is recorded. |
| `at` | datetime | When it ran. |
| `readings_added` | int | New hourly readings stored. |
| `readings_unusable` | int | Hourly values that could not be used. |
| `issues_created` | int | Issues created in the product. |
| `issues_failed` | int | Issues the product refused. |
| `groups` | list | One per cause, biggest first (ties by cause text). Empty when there are no failures. |
| `cause` | string | The message with the record-specific parts replaced by `<id>`, `<n>`, `<time>`, `<value>`, `<table>`. |
| `count` | int | Failures with this cause. |
| `share_pct` | number | Share of all failures, one decimal. |
| `sources` | list | `name` (`load` or `humidity`) and `count`, biggest first. |
| `tables` | list | `name` (the table or step, for example `SalesShipment` or `create issue`) and `count`, biggest first. |
| `example` | string | One real message of this cause, unchanged. |
| `first_at` | datetime? | Time of the first failure of this cause, if known. |
| `last_at` | datetime? | Time of the last one, if known. |

```json
{ "as_of": "2026-12-11", "source": null, "total_errors": 43, "cause_count": 2, "top3_share_pct": 100.0, "capped": false,
  "summary": "43 records had a problem, from only 2 causes: the biggest one covers 40 of them.",
  "tell_admin": "Tell the admin: 2 causes, 43 records. The biggest: Unexpected error occurred: <ILLEGAL VALUE>ValidateField3^SC.Data.<table>.<n> (40).",
  "last_load": { "at": "2026-12-09 10:00:00", "tables": 1, "rows_read": 100, "rows_added": 60, "rows_already_there": 0, "rows_refused": 40 },
  "last_humidity_run": { "at": "2026-12-09 10:00:00", "readings_added": 1, "readings_unusable": 0, "issues_created": 0, "issues_failed": 3 },
  "groups": [ { "cause": "Unexpected error occurred: <ILLEGAL VALUE>ValidateField3^SC.Data.<table>.<n>", "count": 40, "share_pct": 93.0,
    "sources": [ { "name": "load", "count": 40 } ], "tables": [ { "name": "SalesShipment", "count": 40 } ],
    "example": "Unexpected error occurred: <ILLEGAL VALUE>ValidateField3^SC.Data.SalesShipment.1",
    "first_at": "2026-12-09 10:00:00", "last_at": "2026-12-09 10:00:00" } ] }
```
