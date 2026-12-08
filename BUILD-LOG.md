# Build log

Written on 9 Dec 2026. Honest list of what was built, what was tested, what was not, and in what order to debug the first real run.

## Built

- `core/` (Layer 1): dates, settings, column mapping, dataset pin, lot rule, on-time rule, humidity windows, ranking, dashboard summaries. Standard library only.
- `bridge/` (service and glue): REST logic with an injected backend (`service.py`), memory backend, product backend (`iris_backend.py`), weather source, humidity job, loader, discovery, entry points for ObjectScript.
- `src/Rush/` (Layer 2, ObjectScript): REST dispatch class, two tables, scheduled task, helper, BI cube, installer.
- `Dockerfile`, `docker-compose.yml`, `setup/run_setup.py`, `install/`, `product/kpi/`, `webgateway/`.
- `scripts/`: self check, dataset fetch, ingest command, CI helpers. `.github/workflows/`: `discover.yml`, `ci.yml`.
- `ui/`: the dashboard page copied from the sibling `ui-prototype` with two edits in `app.js` (`USE_MOCK: false`, `API_BASE: "/rush/api"`; `scripts/sync_ui.sh` repeats them). The prototype's own tests assume mock mode and are not copied; `ui/tests/contract-spec.js` is kept.
- `data/own/` (our own dataset, seed 20261209), `data/recorded/` (one real Open-Meteo answer).
- `tools/`: independent oracle, own-dataset generator, README table generator, answer dumper for the contract check.

## Tested (here, with the organiser's real files at the pinned commit)

- 303 Python tests, all pass (1 skips only where the Python has no time zone database). The organiser's 17 files are bundled in `data/organiser`, so no test is skipped on a clean clone. With the bundled folder removed and no `RUSH_TEST_DATA`, 45 real-data tests skip and the run ends with the line `45 REAL-DATA CHECKS SKIPPED: run scripts/fetch_dataset (or set RUSH_TEST_DATA)`.
- Every supplier and every item equals `tests/fixtures/expected.json` (made by a different script) and the second oracle `tools/oracle.py`.
- All 64 endpoint answers (26 items, both on-time bases, error cases) pass `ui/tests/contract-spec.js` (version 2.1 of the contract), run through `node tests/contract_runner.js`. Checked on 9 Dec 2026.
- The loader, backend and humidity job against sqlite behind a fake `iris` module (shape of SQL, not IRIS dialect).
- The generated own dataset equals the committed files; the README tables equal what the code prints (`tools/make_readme_tables.py --check`).

## Not tested

All ObjectScript, the Dockerfile, Compose, the web gateway settings, the setup container, both workflows, the KPI and cube, the scheduled task, Embedded Python inside IRIS, real IRIS SQL, the real SCO REST API. No Docker and no InterSystems software on the build machine. See `FIRST-RUN-UNKNOWNS.md`.

## Decisions that differ from the dashboard contract or the first reading

- Contract v2 is followed exactly by default. Richer fields (both readings of the day-21 edge in full, windows, settings, in-transit numbers, the order-level basis) are available with `?detail=1` and are not part of the contract.
- On-time unit is the shipment (or the order); a delivery belongs to the period that holds its promised day, for both units (fix round 1). The requested basis window figure moved from 1667 delivered, 1381 on time, 82.8% to 1645, 1359, 82.6%; the all-time 82.8% is a separate named value (`all_time`). The committed basis is unchanged (1667, 994, 59.6%).
- Percentages are given for any supplier with at least one delivery (the contract says null only when there are none); the page shows the count when below `min_deliveries`. Our `min_deliveries` default is 4 (the mock uses 5).
- Late sales orders (contract): not fully delivered and past the committed date, 89 at 11 Dec (`late_count`). Orders delivered late are 946 (`delivered_late_count`) and late at any time 1035 (`late_any_time_count`); the committed date is the promise. Revenue is all orders placed up to today (22 days of data), `period_days` says 22; the mock's 30 days and "cancelled left out" do not match this dataset.
- Expiry share at risk is 56.7% (expired plus too soon, the three day-21 lots included, 3,380 units); 54.0% without them. Both are in the answer.
- `ranking.py` gives the open-issue action the age in days as its number (the contract wants a number there).

## Fix rounds

Round 1 (review of the core, `CORE-REVIEW.md`): the actions list returns every candidate and the supplier order cannot put a worse supplier below a better one; "now" is an instant (real clock when as_of is today, else as_of at 08:00 New York), humidity older than 3 hours is stale; issues come from observed hours only; one period rule (promised day) for both units; duplicate shipments and lots counted once and reported; shipments of two suppliers count once for each; lots with no expiry are never eligible and have their own bucket; blank quantity is "missing", not zero; one bad value rejects its row and is counted, never aborts; parts add to the whole after rounding; settings are validated ("30.0" accepted, blanks ignored, ranges checked); contract 2.1. Changed figure on 11 Dec: humidity "now" is the 13:00 UTC reading (91%, an open spell) where it used to be a 69% reading with no open spell. The old action list had five entries; it now has 24, the page shows the first five.

Round 2 (review of the product layer, `LAYER2-REVIEW.md`, nothing run): the reserved word `Hour` became `HourUtc` (class, SQL, sqlite stand-in); the image makes `after-start.sh` executable and `/data` writable; the gateway waits 900 s and the load is one request per table; the workflows `chmod -R a+rwX webgateway` before `docker compose up` and use `shell: bash` (pipefail) where they use `tee`; setup also waits for `/rush/api/meta`; the query goes to Python through a stream; `Recurse=1`; the task sets its namespace and the install checks every result; the HTTP status has a reason phrase; the discovery run collects the extra files (16 to 18, 11b, web application properties, Python version and path, task next run); `.gitattributes`; `SETUP COMPLETE WITH FAILURES` with exit 1; the 17 organiser files are bundled (MIT) so start-up needs no fetch; `tools/set_owner.py` sets the GitHub name in the clone line. All of it is still unrun on the real product.

## Order to debug the first real run

1. `docker compose build` then `up -d`; read `/data/install.log` (U5, U6, U8). Fix class compile errors first: nothing else can work without `Rush.*`.
2. `docker compose logs setup` until `SETUP COMPLETE` (or `SETUP COMPLETE WITH FAILURES`, then the FAIL lines).
3. If readiness never passes: U5, U16.
4. If load fails: `/data/load-report.json` (U1, U2, U3, U4, U14).
5. If `/rush/` gives 401, 403 or 404: U6, U7.
6. If the API answers but is empty or errors: U12, U11 (`docker compose exec sco ... iris session`).
7. KPI value missing or wrong: U8.
8. Issues missing: U9, U10.
9. Then `python scripts/selfcheck.py`: every FAIL names expected and actual.

## Not decided

- Whether to also expose a plain SCO model object for humidity readings (so a cube can read them). Not done: readings live in our own table.
- IPM package, online demo, BI tool report: not attempted.

Round 3: the top five shows at most two actions of a kind and the open humidity spell (stock exposed) is in it; contract 2.2 adds `top` and `more`; module.xml (IPM) added, unrun (U18); the New York offset uses zoneinfo when present.

Round 4 (9 Dec 2026): cube count measure renamed to %COUNT after the KPI value answered HTTP 500; new debug step writes kpi-debug.txt in the stack and discover jobs; selfcheck FAIL lines show up to 600 characters; the Python probe no longer calls __str__ (syntax error in the session).
