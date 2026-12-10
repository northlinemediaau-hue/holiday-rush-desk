# Screenshots of the running page

Workflow `shots` (file `.github/workflows/shots.yml`) starts the stack the same way the `stack` job of `ci.yml` does, then runs `capture.js`
with a headless Chrome (the one on ubuntu-latest) driven by `playwright-core` (exact version pinned in the workflow).
Results go to the branch `ci-logs`, folder `shots/run-<run id>/`, and also as a workflow artifact `shots`.

Files: `01-dashboard-full.png`, `02-action-list.png`, `03-why-this-order.png`, `04-supplier-on-time.png`, `05-next-lot-PART004.png`,
`06-next-lot-DEMO-EDGE.png`, `07-humidity.png`, `08a/08b/08c-*.png`, `09-phone-390.png`, `10-product-issues.json`, `10-product-issues-table.png`,
`seq/sNN-*.png` (video frames, 1920 by 1080), `notes.txt` (one OK / FAILED / SKIPPED line per shot), `console-and-network.txt`
(console errors and failed requests per shot).

Not shot: an as-of date control. The page has none; the date comes from the server (`RUSH_AS_OF`).
Credentials for the product's own issue API: env `SCO_USER` / `SCO_PASSWORD`, default `SuperUser` / `SYS` (as in `scripts/selfcheck.py`).

Re-run on 9 Dec 2026 after the display fixes (one rounding rule, product KPI line).

Re-run after the supplier coverage sentence change.
Re-run after the humidity gap change.

`08d-data-health.png` is the "Data health" section (failures of the load and of the humidity job, grouped by cause).
