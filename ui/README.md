<!-- MIT License. Copyright (c) 2026 mruniverse -->
# CrunchCo warehouse page: what to do first

The front end for the InterSystems Programming Contest "Holiday Rush Supply Chain". One static page for Sam, the warehouse manager at CrunchCo. It opens with four numbers and a short list of what to do first and why. Below that: supplier on-time delivery (measured against either promised date), stock by expiry with the next-lot answer, warehouse humidity, open issues, late sales orders, and revenue by product.

The page is plain HTML, CSS and JavaScript. No framework, no build step, no packages, no fonts or scripts from outside. Charts are inline SVG drawn by `app.js`.

## Open it

With mock data, from disk, no server:

1. Open `index.html` in a browser (double-click it, or File, Open).
2. That is all. The mock data is read from `mock/mock-data.js`.

All names and numbers in the mock are invented. The page moves every mock date so that "today" is the day you open it, so it never looks old.

To try the failure states, add to the address:

- `?fail=humidity` makes one panel fail. Names: `actions`, `suppliers`, `lots`, `humidity`, `issues`, `meta`. Use commas for several.
- `?delay=1500` slows each answer down (milliseconds) so the loading state shows.

## Join it to the back end

Open the top of `app.js` and change the settings block:

```js
const CONFIG = {
  USE_MOCK: false,        // false: call the real endpoints
  API_BASE: "/api",       // where they are served
  ...
};
```

Serve `index.html`, `app.js` and `styles.css` from the same host as the API, so no cross-site settings are needed. The `mock/` folder is not needed when `USE_MOCK` is false.

The endpoints, fields, units, examples and the error shape are in `API-CONTRACT.md`:

| Endpoint | What it gives |
|---|---|
| `GET /api/meta` | Rules, item list, where each number comes from |
| `GET /api/actions` | Candidate actions for "Do first today" |
| `GET /api/suppliers/on-time?basis=` | On-time rate per supplier against the `committed` or `requested` date, with the count still late on the road |
| `GET /api/lots?item=` | All lots of one item |
| `GET /api/lots/next?item=` | The one lot to ship next (the contest's lot API), with the cut-off edge flag |
| `GET /api/inventory/expiry-summary` | Share of units that are expired or inside 21 days |
| `GET /api/sales/late` | Late sales orders: count and the most overdue |
| `GET /api/revenue/by-product` | Revenue by product |
| `GET /api/humidity` | Recent humidity readings and the limit |
| `GET /api/issues` | Open issues |

## The ranking rule

1. Sort actions by `days_until_hurt`, smallest first. 0 means it already costs us. No deadline goes last.
2. If tied, more `units_affected` first, then the lower `id`. Show the top five.

The page shows this rule under "Why this order?", with every candidate and its numbers.

## The next-lot rule

A lot can ship only if it has units in stock and expires more than 21 days after today. Expired lots, and lots expiring within the next 21 days, are skipped. The earliest expiry of the rest is returned. The page marks each lot as expired, too soon to ship, can ship, or empty, and highlights the one the API returns.

## Two promised dates

Shipments have two promised dates that disagree: the supplier's committed date (the default) and the date Sam requested. A two-option control in the supplier panel switches between them. The basis is named in the tile, in the panel caption, in the column header and next to every percentage. Shipments still on the road and already past the date are shown apart as "Late so far". They are not in the percentage.

## Small numbers

A supplier with fewer than `min_deliveries` deliveries in the period (5 in the mock) shows "2 of 3 on time" and a "Few deliveries" flag, not a percentage. A trend arrow is shown only when both periods have enough deliveries. In the sort order, small samples always go last.

## Lot ids and edge cases

A lot id is a UUID. The page shows the first 8 characters, the full id on hover and in the JSON. A lot that expires exactly 21 days out is skipped by the rule. When the other reading ("21 days or more") would give a different answer, the page shows one quiet line naming that lot. A known item with no lot rows (a PROD basket) gets its own message, different from an unknown item and from "nothing can ship".

## Files

| File | What it is |
|---|---|
| `index.html`, `app.js`, `styles.css` | The page |
| `API-CONTRACT.md` | The JSON the page expects |
| `mock/make_mock.py` | Makes the mock files (Python standard library, fixed seed) |
| `mock/*.json`, `mock/mock-data.js` | The mock answers, one file per endpoint, plus `shipments.json` (raw supply shipments) and the bundle the page reads |
| `tests/` | Checks, run with Node |

To make the mock files again: `python mock/make_mock.py`.

## Tests

Needs only Node (built-in test runner, no packages):

```
node --test tests/
```

They check the ranking rule, the next-lot rule (expired skipped, within 21 days skipped, earliest chosen, none left, the cut-off edge flag, items with no lot rows), percentages and small samples, sorting, number and plural wording, the date shift, that every mock file matches the contract, that the supplier numbers (both bases) and the expiry summary can be rebuilt from the raw mock data, and that the page files have no outside links.

## Not done

- The back end. This folder is the front end only. Nothing here reads a real database or weather source.
- The page has not been checked in every browser, and has not been tested with a screen reader. The tests check markup and rules, not how it looks.
- The mock has 6 suppliers, 16 PART items and 8 PROD items, with invented names. The shape follows the contract, not a copy of any real file.
- One warehouse and one location. No login, no editing, no writing back to the back end.
- Humidity is shown as a line of readings. No forecast.
- Dates in `YYYY-MM-DD` are treated as plain calendar days. Time zones are not handled beyond showing UTC times as UTC.
- English only.
