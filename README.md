# Holiday Rush Desk

**TL;DR.** Sam runs the CrunchCo warehouse. On Monday morning this app tells Sam which suppliers are late, which lot to ship next, whether the air is too damp for the cookies, and what to do first. It runs inside the InterSystems Supply Chain Orchestrator Community container, from the organiser's own data.

**Video demo (3:32, narrated):** https://www.youtube.com/watch?v=uEwQsHDduXQ

> **Status, plainly.** This has run on a GitHub-hosted runner (ubuntu-latest) with the organiser's image 2026.1: the stack came up healthy, the 17 organiser tables loaded (30,950 rows, none refused), the page is served at `/rush/`, the cube built, both KPIs answer inside the product (994 of 1,667 on the committed basis; 1,381 of 1,667 on the requested basis), humidity issues were created through the product's issue API (twelve in the run of 9 Dec 2026) and a second run created none. Humidity is live weather, so the number of issues and the humidity figure change from day to day. The self check result of each run is in the Actions tab. Honest limits: it has only run on that runner, not on other machines; IPM was not exercised (the image has no IPM); humidity is a live Open-Meteo call, and before 11 Dec 2026 the last hours up to the pinned date are forecast. See [What is and is not verified](#what-is-and-is-not-verified).

## The four tasks

| # | Task | One command | Expected output | Code |
|---|---|---|---|---|
| 1 | On-time delivery KPI by supplier, from purchase orders and supply shipments. A real SCO KPI, plus our own endpoint. | `curl "http://localhost:52773/rush/api/suppliers/on-time?basis=committed"` and `curl -u SuperUser:SYS http://localhost:52773/api/SC/scbi/v1/kpi/values/RushSupplierOnTimeCommitted` | Per supplier: deliveries, on time, late, percent. All suppliers together: 59.6% on time (994 of 1667 delivered), 110 shipments still on the road. See the supplier table below. | [core/ontime.py](core/ontime.py), [product/kpi](product/kpi), [src/Rush/Cube](src/Rush/Cube/SupplierDelivery.cls) |
| 2 | API: the in-stock lot that expires next, skipping expired lots and lots that expire within 3 weeks. | `curl "http://localhost:52773/rush/api/lots/next?item=PART004"` | Lot `7c6c1fec-...`, 93 units, expires 2027-01-04 (24 days). Full answer below. | [core/lots.py](core/lots.py), [src/Rush/API.cls](src/Rush/API.cls) |
| 3 | Humidity from Open-Meteo (a recorded file when offline). One issue per continuous high-humidity spell, through the SCO issue API. Runs hourly, or on demand. | `sh scripts/ingest-humidity` | `source: live` (or `recorded`), the number of readings added, spells found, issues created. A second run creates none. Windows are listed by `curl "http://localhost:52773/rush/api/humidity?detail=1"`. | [core/humidity.py](core/humidity.py), [bridge/humidity_job.py](bridge/humidity_job.py), [src/Rush/Task](src/Rush/Task/IngestHumidity.cls) |
| 4 | Dashboard: a page served by the same container, and the KPI inside the product. | Open `http://localhost:52773/rush/` | Four headline numbers, the "do first today" list, suppliers, stock by expiry, humidity, open issues, late sales orders, revenue by product. | [ui/](ui), [bridge/service.py](bridge/service.py) |

"Expected output" above comes from the unit tests (same code, same data, as of 11 Dec 2026). The running product gave the same counts for the KPI (994 of 1,667).

Check all four at once: `python scripts/selfcheck.py` prints PASS or FAIL for each check with the expected and actual values. (`--local <csv folder>` runs it in process, without the container; that is what the tests do.)

## Install

No account, no API key, no `sudo`. Needs Docker with Compose, and `git`.

```
git clone https://github.com/northlinemediaau-hue/holiday-rush-desk
cd holiday-rush-desk && chmod -R a+rwX webgateway && docker compose up -d
open http://localhost:52773/rush/
```

The `chmod` line lets the gateway container write its own folder. `open` is for macOS; on other systems open the address in a browser.

The first start loads about 4.6 MB of data and builds the cube. The 17 data files are in the repository ([data/organiser](data/organiser)), so start-up does not fetch them from GitHub. Watch it with `docker compose logs -f setup`. It ends with one of three lines. `SETUP COMPLETE`: every step passed. `SETUP COMPLETE WITH FAILURES: ...`: the data loaded, but a later step (cube, KPI, humidity, self check) failed; the container then exits with code 1, and `docker compose ps -a` shows it. `SETUP INCOMPLETE ...`: the product did not answer or the data did not load. The page works before that line only partly: the numbers appear once the data is loaded.

If your computer has more than 20 CPU cores, the Community image refuses to start. Use `docker compose -f docker-compose.yml -f docker-compose.cores.yml up -d`.

"Today" is a setting. It is 11 Dec 2026 by default, the day the organiser said may be treated as today. Change it in `.env` (copy `.env.example`), or per request with `?asOf=2026-12-20`.

![The top of the dashboard on the running product](docs/img/dashboard-top.png)
*The top of the dashboard: four headline numbers.*

![The do-first-today list](docs/img/actions.png)
*The "do first today" list, ranked.*

![Supplier on-time delivery](docs/img/suppliers.png)
*Supplier on-time delivery by supplier, with the product's own KPI line.*

![The lot that expires next](docs/img/next-lot.png)
*The in-stock lot that expires next, for one item.*

![Humidity](docs/img/humidity.png)
*Humidity readings and the high spells. In the run of 9 Dec 2026 the page showed 84% now and 12 open issues; these change with the weather.*

![Issues created in the product](docs/img/product-issues.png)
*The humidity issues as the product's own issue API lists them (12 in the run of 9 Dec 2026; the number changes with the weather).*

## Data health (Community idea DPI-I-772)

Idea [DPI-I-772](https://ideas.intersystems.com/ideas/DPI-I-772) on the InterSystems Ideas Portal (status: Community Opportunity) asks for an "error stats" view: when many records fail, show the failures grouped by cause with counts, so that a thousand log lines can be seen as two or three problems.

This app does that for its own two jobs, the data load and the hourly humidity job. Every refused row, unusable reading and refused issue is kept in the table `Rush.ErrorEvent`. The cause of a failure is its message with the parts that belong to one record taken out (ids, numbers, quoted values, times). The page shows one sentence and one bar per cause, and the same answer is at:

```
curl "http://localhost:52773/rush/api/health/errors"
```

**How it helps Sam.** Before he acts on the morning's numbers he can see whether they rest on all of the data. If something was refused, he can tell the admin "one cause, 380 rows" instead of forwarding a log.

![Data health](docs/img/data-health.png)
*The section on the running product, 10 Dec 2026: 30,950 rows read, none refused, so there is no chart to draw.*

Plainly: with the contest data nothing is refused, so the running page shows the calm sentence above. The grouping is checked by unit tests on two real cases from this project's first runs: 1,033 refused shipment rows (three message texts from one root cause) and 6 issues the product refused (one cause). On the product, the record of the load and of two humidity runs was written and read back (stack run 48442609558, self-check line "5 data health"). Code: [core/errorstats.py](core/errorstats.py), [bridge/errorlog.py](bridge/errorlog.py), [ui/data-health.js](ui/data-health.js), [src/Rush/ErrorEvent.cls](src/Rush/ErrorEvent.cls). At most 5,000 failures are kept, the newest.

## Bonus table

Only bonuses that the code in this repository meets are listed, plus the survey and the video. Apart from those two rows, nothing here depends on a person's account, a post or a hosted demo.

| Bonus | Proof | Added |
|---|---|---|
| Docker Container Usage (2) | [Dockerfile](Dockerfile), [docker-compose.yml](docker-compose.yml), the three commands above. Run on a GitHub-hosted runner. | + |
| Embedded Python (3) | The service, the humidity job and the data loader are Python that runs inside IRIS: [bridge/entry.py](bridge/entry.py) is imported by [Rush.API](src/Rush/API.cls) and [Rush.Task.IngestHumidity](src/Rush/Task/IngestHumidity.cls) with `##class(%SYS.Python).Import`. Run on a GitHub-hosted runner. | + |
| Build Your Own Dataset (3) | [data/own](data/own): two demo items and ten inventory lots with chosen expiry dates around the 21-day line, and 15 days of generated hourly humidity (20 Nov to 4 Dec 2026, ending 4 Dec 23:00) that holds known high-humidity spells. Where a live Open-Meteo reading falls in the same clock hour as a generated one, the live reading wins (live beats recorded, recorded beats generated), so with the live call (which asks for the last 14 days) most of the generated hours are replaced by real readings; offline, the recorded file and the generated history are used. Generated by [tools/make_own_dataset.py](tools/make_own_dataset.py) with a fixed seed. It is labelled as generated, loaded with the organiser's data, and used by the lot API and the humidity job. Run on a GitHub-hosted runner. | + |
| Complete the Survey (1) | The contest survey was sent on 9 Dec 2026, with this project's Open Exchange link given in its last question. | + |
| Implement an InterSystems Community Idea (4) | Idea [DPI-I-772](https://ideas.intersystems.com/ideas/DPI-I-772), an "error stats" view: failures of the data load and of the humidity job grouped by cause, on the page and at `/rush/api/health/errors`. See [Data health](#data-health-community-idea-dpi-i-772). | + |
| Video (3) | Narrated demo on YouTube, 3 minutes 32 seconds: https://www.youtube.com/watch?v=uEwQsHDduXQ | + |

Not claimed: BI visualization, IPM, online demo, bug, articles.

## What is and is not verified

| Part | State | Basis |
|---|---|---|
| Lot rule, on-time rule, humidity windows, ranking, settings, column mapping | **Tested** | The Python unit tests (the count is in the Actions tab). The organiser's 17 files are bundled in [data/organiser](data/organiser) (pinned commit, SHA-256 checked), so none is skipped on a clean clone; if the files are removed, the real-data tests skip and the run ends with a loud line saying so. Every supplier and every item equals an independent answer ([tests/fixtures/expected.json](tests/fixtures/expected.json), made by a separate script) and a second oracle ([tools/oracle.py](tools/oracle.py)). |
| REST answers (field names, types) | **Tested** | Every endpoint answer for all 26 items (16 parts, 8 baskets, 2 demo items), both on-time bases and the error cases is checked with the UI's own `ui/tests/contract-spec.js` (all pass). |
| SQL and loading logic | **Tested on sqlite** | [tests/test_iris_layer_on_sqlite.py](tests/test_iris_layer_on_sqlite.py) runs the loader, the backend and the humidity job against sqlite behind a fake `iris` module. This proves the statements and row handling, **not** IRIS SQL. |
| ObjectScript classes, web application, cube, KPI registration | **Run on a runner** | Compiled and used on a GitHub-hosted runner with the organiser's image: the web application answers, the cube builds, both KPIs answer, issues are created. Not run on other machines. |
| Hourly scheduled task | **Created, firing not seen** | The task is registered at install. A run on its own schedule has not been watched; the ingest was started by the setup container. |
| Docker image, Compose, setup container | **Run on a runner** | The stack starts, the setup container loads 30,950 rows (none refused) and exits. |
| IPM package ([module.xml](module.xml)) | **Not claimed: tried, did not load** | The organiser's image has no IPM. The opt-in workflow [ipm.yml](.github/workflows/ipm.yml) installs a pinned IPM release (v0.10.11, SHA-256 checked) into the `SC` namespace and tries to load our module.xml three ways. In the run of 9 Dec 2026 (branch `ci-logs`, `ipm/run-48211197549`) every load ended with `ERROR #5770 ... 'Name' key value of 'holiday-rush-desk' was not found`, and the IPM installer logged the same error for its own module file. I did not find the cause, so module.xml is unverified and this bonus is not claimed. The normal install (`docker compose up -d`) does not use IPM and is not affected: the self check passed in the same run. |
| Workflows [ci.yml](.github/workflows/ci.yml), [discover.yml](.github/workflows/discover.yml) | **Run** | They start the stack on a runner, run the self check and write plain-text logs to the branch `ci-logs`. |
| Open-Meteo live call | Seen from the build machine and from the runner | The recorded file in [data/recorded](data/recorded) is a real answer from that call. |

Evidence level of the product facts used (image name, ports 52773 and 1972, namespace `SC`, tables `SC_Data.*`, REST paths) comes from the organiser's repositories and documentation. Column names and the issue fields were guesses first and have been seen working on the product. They stay in one place each: [core/mapping.py](core/mapping.py) and [config/product_assumptions.json](config/product_assumptions.json).

**The KPI lives in the product.** The two definitions are the JSON files in [product/kpi](product/kpi) (`RushSupplierOnTimeCommitted` and `RushSupplierOnTimeRequested`). They read the cube `RushSupplierDelivery` ([src/Rush/Cube](src/Rush/Cube/SupplierDelivery.cls)) and the setup container registers them with `POST /api/SC/scbi/v1/kpi/definitions`. Call one with `curl -u SuperUser:SYS http://localhost:52773/api/SC/scbi/v1/kpi/values/RushSupplierOnTimeCommitted`, and add `?expandDimension=supplier` for one entry per supplier. The product answers a whole number and rounds up, so it reports 60 where this page shows 59.6: it is the same result, 994 of 1,667, and the answer carries both counts. The supplier panel prints the product's own figure next to ours.

## Rules and the reasons for them

**Next lot.** A lot ships only if its expiry date is more than 21 days after today (calendar dates, time of day ignored). Lots with no stock and expired lots are skipped. Of the rest, the earliest expiry wins. If two lots tie, the earlier time of day, then the lower id. A lot that expires exactly 21 days out is **skipped**: the organiser's words are "expiring too soon to ship (i.e. within the next 3 weeks)", and the 21st day is inside 3 weeks. Other entries read it the other way, so the answer always shows the other reading too (`cutoff_edge`, `other_reading_lot`), and the reading is one setting, `RUSH_CUTOFF_DAY_SHIPS`.

<!-- BEGIN GENERATED:boundary_generic -->
| Case | Expiry date | Days from 11 Dec | Qty | Result |
|---|---|---|---|---|
| expired yesterday | 2026-12-10 | -1 | 50 | skipped, expired |
| expires today | 2026-12-11 | 0 | 50 | skipped, too soon |
| 20 days out | 2026-12-31 | 20 | 50 | skipped, too soon |
| exactly 21 days out | 2027-01-01 | 21 | 50 | skipped, too soon (the day-21 edge) |
| 22 days out | 2027-01-02 | 22 | 50 | ships |
| 22 days out, quantity 0 | 2027-01-02 | 22 | 0 | skipped, no stock |
| far out | 2027-03-11 | 90 | 50 | ships |
<!-- END GENERATED:boundary_generic -->

The three real items where the day-21 edge matters (as of 11 Dec 2026):

<!-- BEGIN GENERATED:boundary_real -->
| Real item | Lots skipped (lot, days to expiry, why) | Answer | Other reading would answer |
|---|---|---|---|
| PART004 | dfed08d5 days -11 (expired); 79a7fc07 days 4 (too_soon); aaa39af4 days 9 (too_soon); efcbef4a days 13 (too_soon); d205327a days 21 (too_soon, day-21 edge) | 7c6c1fec, 24 days, qty 93 | d205327a, 21 days, qty 70 |
| PART007 | 66e22b76 days -17 (expired); 9612fc25 days 10 (too_soon); 7f939b4c days 14 (too_soon); 9127f772 days 21 (too_soon, day-21 edge) | 0ffff886, 31 days, qty 1880 | 9127f772, 21 days, qty 2900 |
| PART011 | 04eed56e days 3 (too_soon); f513cf3c days 7 (too_soon); 9a647667 days 8 (too_soon); ac782548 days 9 (too_soon); d087019c days 21 (too_soon, day-21 edge) | d7fe2bac, 26 days, qty 190 | d087019c, 21 days, qty 410 |
<!-- END GENERATED:boundary_real -->

Example answer, `GET /rush/api/lots/next?item=PART004`:

<!-- BEGIN GENERATED:example_lots_next -->
```json
{
 "item": "PART004",
 "as_of": "2026-12-11",
 "found": true,
 "reason": null,
 "cutoff_edge": true,
 "other_reading_lot": {
  "lot_id": "d205327a-20e4-4eb7-a7a7-1fb601614e7a",
  "qty": 70,
  "expires": "2027-01-01",
  "days_to_expiry": 21
 },
 "lot": {
  "lot_id": "7c6c1fec-05e8-4c04-864c-c1be8d6d942e",
  "qty": 93,
  "expires": "2027-01-04",
  "days_to_expiry": 24
 }
}
```
<!-- END GENERATED:example_lots_next -->

**On-time delivery.** One delivery is one supply shipment. It is on time if it arrived on or before the promised **day**. The promised date is the supplier's committed date by default; `?basis=requested` uses the date Sam asked for. The two are never mixed, and every answer says which one it used. Shipments still on the road are left out of the percentage and counted separately; the ones already past their promised date are reported as `late_so_far`, because a measure that hides them looks better than the truth. A supplier with fewer than 4 deliveries in the period shows the count, not a percentage. The period is the last 30 days up to today. A delivery belongs to the period that holds its promised **day**, for the shipment unit and for the order unit alike, so the rows and the total always cover the same window. The table below shows all deliveries ever (the `all_time` number in `?detail=1`); the 30-day figures are in the answer itself. When the data holds nothing before the current period the answer says `has_earlier_period: false` and the page prints "no earlier period to compare". Duplicate shipment rows count once and are reported; a shipment whose lines belong to two suppliers' orders counts once for each supplier; shipments with no promised date are counted and reported in the detail.

<!-- BEGIN GENERATED:suppliers -->
| Supplier | Name | Delivered | On time | Late | On time % | Still on the road | Already late, on the road |
|---|---|---|---|---|---|---|---|
| SUP-0001 | North Pole Confections | 304 | 169 | 135 | 55.6% | 13 | 3 |
| SUP-0002 | Golden Oven Bakery | 292 | 165 | 127 | 56.5% | 21 | 3 |
| SUP-0003 | Cocoa Ridge Chocolatiers | 276 | 185 | 91 | 67.0% | 20 | 8 |
| SUP-0004 | Harvest Hollow Nut Co. | 259 | 160 | 99 | 61.8% | 23 | 4 |
| SUP-0005 | Prairie Crunch Snacks | 267 | 153 | 114 | 57.3% | 18 | 3 |
| SUP-0006 | Ribbon & Box Packaging | 269 | 162 | 107 | 60.2% | 15 | 1 |
| all |  | 1667 | 994 | 673 | 59.6% | 110 | 22 |
<!-- END GENERATED:suppliers -->

**Humidity.** A spell opens at or above 80% and closes at or below 70% (both shown in `/api/meta` as `humidity_threshold_pct` and `humidity_clear_pct`), so a reading that hovers near 80 does not make five issues. One issue per spell, with a stable key from the start hour, so running the job again never makes a second issue. A failed post is retried on the next run. Gaps: if there is no reading for more than 3 hours, the spell ends at the last reading before the gap, and the chart breaks the line there and counts the missing hours. The live call asks for the last 14 days, so the generated history and the live answer meet without a hole. Times are UTC (the request asks for `timezone=GMT`). The levels are settings, not standards.

"Now" is an instant, not a day. If `as_of` is today's date in New York, now is the real clock. If `as_of` is a fixed date (the demo default, 11 Dec 2026), now is that date at 08:00 New York time (setting `RUSH_AS_OF_TIME`). The current reading is the last one at or before now, and the answer gives its age in hours. After 3 hours with no newer reading it is stale and the page says "no reading for N hours" instead of a number.

**Issues come from hours already observed.** Hours after now are forecast: the page and the API show them as `expected` (in `?detail=1`) and they never raise an issue. A setting, `include_forecast`, switches that on. A spell that is still open when it is stored keeps its issue, and a later second spell gets its own.

**Dashboard numbers from the organiser's task text.** Share of stock that is expired or expiring, late sales orders, and revenue by product. Each answer carries a `basis` sentence that says what it is made of:

<!-- BEGIN GENERATED:example_summaries -->
`GET /api/inventory/expiry-summary`
```json
{
 "as_of": "2026-12-11",
 "shelf_cutoff_days": 21,
 "basis": "Units in stock (lots with quantity above 0). Expired plus expiring within 21 days, today included, as a share of all units. The 3,380 units in 3 lots that expire exactly on day 21 are counted as too soon; read the other way the share would be 54.0%. Our own demo lots are left out.",
 "total_units": 122783,
 "expired_units": 5091,
 "too_soon_units": 64569,
 "shippable_units": 53123,
 "no_expiry_units": 0,
 "at_risk_pct": 56.7,
 "at_risk_pct_other_reading": 54.0,
 "lots_total": 119,
 "lots_expired": 8,
 "lots_too_soon": 54,
 "lots_shippable": 57,
 "lots_no_expiry": 0,
 "lots_on_cutoff_day": 3,
 "cutoff_day_units": 3380
}
```
`GET /api/sales/late`
```json
{
 "as_of": "2026-12-11",
 "basis": "The promise is the order's committed delivery date. Late now: not fully delivered by today and that date is before today, days counted to today. Delivered late: the last shipment arrived after that date. Late at any time is both together.",
 "late_count": 89,
 "open_count": 670,
 "delivered_late_count": 946,
 "late_any_time_count": 1035,
 "orders": [
  {
   "order_id": "2db04920-4f01-43ab-82b1-afed4040afe0",
   "customer": "Lakeview Supermarket",
   "due_date": "2026-12-03",
   "days_late": 8,
   "status": "shipped in full, on the road",
   "units": 3
  },
  {
   "order_id": "537c45a3-b52d-47c1-bc94-d705d942a6ee",
   "customer": "Lakeview Supermarket",
   "due_date": "2026-12-03",
   "days_late": 8,
   "status": "shipped in full, on the road",
   "units": 2
  }
 ]
}
```
`GET /api/revenue/by-product`
```json
{
 "as_of": "2026-12-11",
 "currency": "USD",
 "period_days": 22,
 "basis": "Sales order line value (price times units) for orders placed from 2026-11-20 to 2026-12-11, every order status. Nothing is left out.",
 "total": 361968.39,
 "products": [
  {
   "id": "PROD007",
   "name": "Winter Wonderland Grand Basket",
   "revenue": 79641.15,
   "units": 885
  },
  {
   "id": "PROD003",
   "name": "Chocolate Deluxe Basket",
   "revenue": 53091.15,
   "units": 885
  }
 ]
}
```
<!-- END GENERATED:example_summaries -->

**Two layers.** The decisions live in `core/` (standard library Python, no product needed). The glue to the product lives in `bridge/` and `src/Rush/`. Every guess about the product is isolated: columns in `core/mapping.py`, everything else in `config/product_assumptions.json`.

**Also served.** Add `?detail=1` to any endpoint to see the richer numbers behind it (flags, both readings of the edge, humidity windows, settings). The default answers have exactly the fields of the dashboard's contract ([docs/API-CONTRACT.md](docs/API-CONTRACT.md), version 2.3; the page's own copy is [ui/API-CONTRACT.md](ui/API-CONTRACT.md)). The actions answer lists every candidate; the page shows the first five.

## Limits

- The web application at `/rush` is open (no login) and runs with full rights inside the container, so the page works without a password prompt. Fine for a local demo, not for a public host. The admin addresses (`/rush/api/admin/...`) are open in the same way.
- Every start is clean: there is no durable volume, so data loads again on each `docker compose down -v` then `up`.
- The product's KPI covers all deliveries, not a 30-day period. The endpoint offers both.
- The Community image allows 8 connections. The page makes about 10 requests on load, through the gateway's 3 to 6 connections; if you see waits, reload.
- The organiser's data is bundled in [data/organiser](data/organiser) (see Credits), so start-up needs no network for it. `python scripts/fetch_dataset.py` fetches it again from the pinned commit if you want to refresh it. Open-Meteo needs the internet; offline the recorded file is used.
- Only one warehouse (`LOC-WARE-001`) is used for humidity. Its coordinates are read from the data at run time.

## Credits and licence

- Code: MIT, Copyright (c) 2026 mruniverse. See [LICENSE](LICENSE).
- The dataset (17 CSV files, copied unchanged into [data/organiser](data/organiser), commit `90f15b90705043aab2cd79092db925acc3604a62`, SHA-256 of each file in [config/dataset.json](config/dataset.json)), the starting compose file and the Web Gateway settings are the organiser's, MIT, Copyright (c) 2026 InterSystems Corporation and InterSystems Developer Community. The dataset repository's licence has no separate terms for its data folder. Licence texts: [licenses/](licenses). Template: https://github.com/isc-chlangle/sc-developer-contest-setup and https://github.com/intersystems-community/sco-community-setup-example.
- Weather data by Open-Meteo.com, licence CC BY 4.0: https://open-meteo.com/. Free for non-commercial use, no key.
- Dashboard page: [ui/](ui), same author and licence.
- Author: mruniverse.
