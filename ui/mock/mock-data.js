/* Made by make_mock.py. All names and numbers are invented. */
window.CRUNCHCO_MOCK = {
 "generated_on": "2026-12-09",
 "endpoints": {
  "meta": {
   "app": "crunchco-warehouse",
   "contract_version": "2.3",
   "as_of": "2026-12-09",
   "generated_at": "2026-12-09 06:15:00",
   "mode": "mock",
   "warehouse": "LOC-WARE-001, Harrisburg PA",
   "rules": {
    "shelf_cutoff_days": 21,
    "humidity_threshold_pct": 70,
    "on_time_target_pct": 90,
    "min_deliveries": 5,
    "period_days": 30,
    "max_actions": 5,
    "humidity_clear_pct": 60
   },
   "items": [
    {
     "id": "PART001",
     "name": "Salted peanuts, bulk"
    },
    {
     "id": "PART002",
     "name": "Roasted almonds, bulk"
    },
    {
     "id": "PART003",
     "name": "Milk chocolate chips"
    },
    {
     "id": "PART004",
     "name": "Dark chocolate chunks"
    },
    {
     "id": "PART005",
     "name": "Pretzel sticks"
    },
    {
     "id": "PART006",
     "name": "Caramel bits"
    },
    {
     "id": "PART007",
     "name": "Popcorn kernels"
    },
    {
     "id": "PART008",
     "name": "Cheddar seasoning"
    },
    {
     "id": "PART009",
     "name": "Sea salt flakes"
    },
    {
     "id": "PART010",
     "name": "Cinnamon sugar mix"
    },
    {
     "id": "PART011",
     "name": "Dried cranberries"
    },
    {
     "id": "PART012",
     "name": "Rice cracker sheets"
    },
    {
     "id": "PART013",
     "name": "Wheat cracker dough"
    },
    {
     "id": "PART014",
     "name": "Honey glaze"
    },
    {
     "id": "PART015",
     "name": "Maple syrup drums"
    },
    {
     "id": "PART016",
     "name": "Toffee pieces"
    },
    {
     "id": "PROD001",
     "name": "Holiday snack basket, small"
    },
    {
     "id": "PROD002",
     "name": "Holiday snack basket, medium"
    },
    {
     "id": "PROD003",
     "name": "Holiday snack basket, large"
    },
    {
     "id": "PROD004",
     "name": "Movie night box"
    },
    {
     "id": "PROD005",
     "name": "Sweet and salty duo"
    },
    {
     "id": "PROD006",
     "name": "Chocolate lovers tin"
    },
    {
     "id": "PROD007",
     "name": "Party crunch bucket"
    },
    {
     "id": "PROD008",
     "name": "Office snack crate"
    }
   ],
   "sources": {
    "actions": "Built from the other panels, then ranked in the page by the rule shown above.",
    "suppliers": "Supply shipments. A delivery is on time if it arrived on or before the promised date. You choose which promised date. Last 30 days against the 30 before. Shipments still on the road are counted apart.",
    "lots": "Lot table. A lot can ship only if it expires more than 21 days from today.",
    "expiry": "Lot table, all items: units that are expired or expire within 21 days, as a share of units in stock.",
    "sales": "Sales orders: open orders past their due date.",
    "revenue": "Price times units on sales order lines, by product.",
    "humidity": "Weather source for the warehouse location, read by the back end.",
    "issues": "Open issues kept by the back end. Humidity issues are raised when the reading is above the limit."
   }
  },
  "actions": {
   "as_of": "2026-12-09",
   "actions": [
    {
     "id": "A-expired",
     "kind": "lot",
     "title": "Pull 9 expired lots (15,270 units) off the racks",
     "reason": "Expired lots still count as stock. Biggest: Sea salt flakes, 5,410 units. They must not ship.",
     "number": 15270,
     "unit": "units",
     "number_label": "expired and still in stock",
     "days_until_hurt": 0,
     "units_affected": 15270,
     "target": "#stock?item=PART009"
    },
    {
     "id": "A-lot-PART006",
     "kind": "lot",
     "title": "Ship the next lot of Caramel bits first (f5ddcf32)",
     "reason": "It is the next safe lot, with 33 days left. In 12 days it is too close to expiry to ship.",
     "number": 33,
     "unit": "days",
     "number_label": "left on the lot",
     "days_until_hurt": 12,
     "units_affected": 1500,
     "target": "#stock?item=PART006"
    },
    {
     "id": "A-issue-ISS-22",
     "kind": "issue",
     "title": "Get this fixed: Dock door 3 scanner keeps going offline",
     "reason": "Open for 9 days with no change. It slows receiving on busy days.",
     "number": 9,
     "unit": "days",
     "number_label": "open",
     "days_until_hurt": null,
     "units_affected": 0,
     "target": "#issues"
    },
    {
     "id": "A-supplier-SUP-0001",
     "kind": "supplier",
     "title": "Call Maple Lane Candy Co. about late deliveries",
     "reason": "15 of 26 deliveries were late in the last 30 days (42% on time by the supplier's committed date, was 71%). 3 shipments still on the road (4,750 units).",
     "number": 42.3,
     "unit": "%",
     "number_label": "on time by committed date, last 30 days",
     "days_until_hurt": 1,
     "units_affected": 4750,
     "target": "#suppliers"
    },
    {
     "id": "A-supplier-SUP-0005",
     "kind": "supplier",
     "title": "Call Fieldstone Snack Foods about late deliveries",
     "reason": "11 of 22 deliveries were late in the last 30 days (50% on time by the supplier's committed date, was 52%). 4 shipments still on the road (8,000 units); 1 already late.",
     "number": 50.0,
     "unit": "%",
     "number_label": "on time by committed date, last 30 days",
     "days_until_hurt": 0,
     "units_affected": 8000,
     "target": "#suppliers"
    },
    {
     "id": "A-lot-PART009",
     "kind": "lot",
     "title": "Ship the next lot of Sea salt flakes first (8cefe350)",
     "reason": "It is the next safe lot, with 35 days left. In 14 days it is too close to expiry to ship.",
     "number": 35,
     "unit": "days",
     "number_label": "left on the lot",
     "days_until_hurt": 14,
     "units_affected": 3020,
     "target": "#stock?item=PART009"
    },
    {
     "id": "A-humidity",
     "kind": "humidity",
     "title": "Check the dry-goods aisles: humidity is 76%",
     "reason": "It has been above the 70% limit since 8 Dec 06:00 (5 readings in a row). Crackers and chips can go soft. Open issue ISS-31.",
     "number": 76.5,
     "unit": "%",
     "number_label": "humidity now, limit 70%",
     "days_until_hurt": 0,
     "units_affected": 100880,
     "target": "#humidity"
    }
   ],
   "top": [],
   "more": []
  },
  "suppliers_on_time": {
   "committed": {
    "as_of": "2026-12-09",
    "basis": "committed",
    "basis_label": "the supplier's committed date",
    "period_days": 30,
    "min_deliveries": 5,
    "target_pct": 90,
    "has_earlier_period": true,
    "suppliers": [
     {
      "id": "SUP-0001",
      "name": "Maple Lane Candy Co.",
      "deliveries": 26,
      "on_time": 11,
      "late": 15,
      "on_time_pct": 42.3,
      "late_days": 67,
      "late_so_far": 0,
      "prev_deliveries": 24,
      "prev_on_time_pct": 70.8
     },
     {
      "id": "SUP-0002",
      "name": "Brightwater Bakery Supply",
      "deliveries": 22,
      "on_time": 14,
      "late": 8,
      "on_time_pct": 63.6,
      "late_days": 29,
      "late_so_far": 2,
      "prev_deliveries": 22,
      "prev_on_time_pct": 50.0
     },
     {
      "id": "SUP-0003",
      "name": "Stonebridge Cocoa Works",
      "deliveries": 22,
      "on_time": 16,
      "late": 6,
      "on_time_pct": 72.7,
      "late_days": 28,
      "late_so_far": 0,
      "prev_deliveries": 20,
      "prev_on_time_pct": 70.0
     },
     {
      "id": "SUP-0004",
      "name": "Hillcrest Nut Growers",
      "deliveries": 20,
      "on_time": 13,
      "late": 7,
      "on_time_pct": 65.0,
      "late_days": 23,
      "late_so_far": 1,
      "prev_deliveries": 19,
      "prev_on_time_pct": 63.2
     },
     {
      "id": "SUP-0005",
      "name": "Fieldstone Snack Foods",
      "deliveries": 22,
      "on_time": 11,
      "late": 11,
      "on_time_pct": 50.0,
      "late_days": 46,
      "late_so_far": 1,
      "prev_deliveries": 21,
      "prev_on_time_pct": 52.4
     },
     {
      "id": "SUP-0006",
      "name": "Harborline Packaging",
      "deliveries": 3,
      "on_time": 2,
      "late": 1,
      "on_time_pct": 66.7,
      "late_days": 1,
      "late_so_far": 0,
      "prev_deliveries": 4,
      "prev_on_time_pct": 75.0
     }
    ],
    "product_kpi": {
     "name": "RushSupplierOnTimeCommitted",
     "value": 59,
     "raw": 67,
     "base": 115,
     "by_supplier": [
      {
       "name": "Maple Lane Candy Co.",
       "value": 43,
       "raw": 11,
       "base": 26
      },
      {
       "name": "Brightwater Bakery Supply",
       "value": 64,
       "raw": 14,
       "base": 22
      },
      {
       "name": "Stonebridge Cocoa Works",
       "value": 73,
       "raw": 16,
       "base": 22
      },
      {
       "name": "Hillcrest Nut Growers",
       "value": 65,
       "raw": 13,
       "base": 20
      },
      {
       "name": "Fieldstone Snack Foods",
       "value": 50,
       "raw": 11,
       "base": 22
      },
      {
       "name": "Harborline Packaging",
       "value": 67,
       "raw": 2,
       "base": 3
      }
     ]
    }
   },
   "requested": {
    "as_of": "2026-12-09",
    "basis": "requested",
    "basis_label": "the date Sam requested",
    "period_days": 30,
    "min_deliveries": 5,
    "target_pct": 90,
    "has_earlier_period": true,
    "suppliers": [
     {
      "id": "SUP-0001",
      "name": "Maple Lane Candy Co.",
      "deliveries": 27,
      "on_time": 19,
      "late": 8,
      "on_time_pct": 70.4,
      "late_days": 19,
      "late_so_far": 0,
      "prev_deliveries": 21,
      "prev_on_time_pct": 90.5
     },
     {
      "id": "SUP-0002",
      "name": "Brightwater Bakery Supply",
      "deliveries": 23,
      "on_time": 17,
      "late": 6,
      "on_time_pct": 73.9,
      "late_days": 22,
      "late_so_far": 2,
      "prev_deliveries": 21,
      "prev_on_time_pct": 52.4
     },
     {
      "id": "SUP-0003",
      "name": "Stonebridge Cocoa Works",
      "deliveries": 23,
      "on_time": 20,
      "late": 3,
      "on_time_pct": 87.0,
      "late_days": 10,
      "late_so_far": 0,
      "prev_deliveries": 17,
      "prev_on_time_pct": 82.4
     },
     {
      "id": "SUP-0004",
      "name": "Hillcrest Nut Growers",
      "deliveries": 21,
      "on_time": 19,
      "late": 2,
      "on_time_pct": 90.5,
      "late_days": 4,
      "late_so_far": 0,
      "prev_deliveries": 17,
      "prev_on_time_pct": 94.1
     },
     {
      "id": "SUP-0005",
      "name": "Fieldstone Snack Foods",
      "deliveries": 22,
      "on_time": 12,
      "late": 10,
      "on_time_pct": 54.5,
      "late_days": 41,
      "late_so_far": 1,
      "prev_deliveries": 21,
      "prev_on_time_pct": 57.1
     },
     {
      "id": "SUP-0006",
      "name": "Harborline Packaging",
      "deliveries": 4,
      "on_time": 4,
      "late": 0,
      "on_time_pct": 100.0,
      "late_days": 0,
      "late_so_far": 0,
      "prev_deliveries": 3,
      "prev_on_time_pct": 66.7
     }
    ],
    "product_kpi": {
     "name": "RushSupplierOnTimeRequested",
     "value": 76,
     "raw": 91,
     "base": 120,
     "by_supplier": [
      {
       "name": "Maple Lane Candy Co.",
       "value": 71,
       "raw": 19,
       "base": 27
      },
      {
       "name": "Brightwater Bakery Supply",
       "value": 74,
       "raw": 17,
       "base": 23
      },
      {
       "name": "Stonebridge Cocoa Works",
       "value": 87,
       "raw": 20,
       "base": 23
      },
      {
       "name": "Hillcrest Nut Growers",
       "value": 91,
       "raw": 19,
       "base": 21
      },
      {
       "name": "Fieldstone Snack Foods",
       "value": 55,
       "raw": 12,
       "base": 22
      },
      {
       "name": "Harborline Packaging",
       "value": 100,
       "raw": 4,
       "base": 4
      }
     ]
    }
   }
  },
  "lots": {
   "PART001": {
    "item": "PART001",
    "item_name": "Salted peanuts, bulk",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "5fa97ecc-517a-4fce-ad68-cc6670b40aec",
      "qty": 2200,
      "expires": "2027-01-16"
     },
     {
      "lot_id": "7146481e-18f2-46da-bb6b-bcdc8f4895fe",
      "qty": 3100,
      "expires": "2027-03-14"
     },
     {
      "lot_id": "747d3cea-80f4-4b67-b9fa-a57589bf4d63",
      "qty": 1400,
      "expires": "2026-12-23"
     },
     {
      "lot_id": "5aa4a60d-b801-44a4-93e2-e8f6cda7bb29",
      "qty": 180,
      "expires": "2026-12-07"
     },
     {
      "lot_id": "7d477eeb-90a0-4acf-ae9f-c8c193af15da",
      "qty": 900,
      "expires": "2027-04-28"
     },
     {
      "lot_id": "55c6276f-45ad-4f7a-a6c1-d0bca9cd5f9d",
      "qty": 620,
      "expires": "2026-11-30"
     }
    ]
   },
   "PART002": {
    "item": "PART002",
    "item_name": "Roasted almonds, bulk",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "ea2f1141-660b-44c6-ae26-67fab8dc70d0",
      "qty": 2540,
      "expires": "2026-12-28"
     },
     {
      "lot_id": "0d246546-6b76-4a96-8f6d-d6757b41bb09",
      "qty": 2170,
      "expires": "2027-07-06"
     },
     {
      "lot_id": "d81521a7-a756-4ee0-985d-20aa644a8fdb",
      "qty": 3290,
      "expires": "2027-02-01"
     },
     {
      "lot_id": "ccf7f79e-045c-4cbf-ae19-835f94bbef81",
      "qty": 2800,
      "expires": "2027-04-27"
     },
     {
      "lot_id": "8b837f49-822b-4ce2-b838-da1cff63eeaf",
      "qty": 770,
      "expires": "2027-07-03"
     },
     {
      "lot_id": "f89be2aa-affa-490a-b72a-c482d436789d",
      "qty": 3710,
      "expires": "2026-12-26"
     },
     {
      "lot_id": "b4076c46-d096-47f6-afe3-d9ee3ba45b1d",
      "qty": 760,
      "expires": "2026-12-12"
     }
    ]
   },
   "PART003": {
    "item": "PART003",
    "item_name": "Milk chocolate chips",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "763bf13e-5892-4316-881e-e5138bb42255",
      "qty": 4000,
      "expires": "2026-12-14"
     },
     {
      "lot_id": "d87b15c2-71f1-4619-9eb3-f9e9da9efbfa",
      "qty": 3000,
      "expires": "2027-03-09"
     },
     {
      "lot_id": "294ef98d-fa87-4b29-a407-565b1a6cbf8a",
      "qty": 2140,
      "expires": "2027-06-17"
     },
     {
      "lot_id": "48ac1f11-5189-4b40-808b-e4f03a0c1b9f",
      "qty": 3060,
      "expires": "2027-07-09"
     },
     {
      "lot_id": "4b9812fc-b419-4707-b77a-d67268981d69",
      "qty": 1220,
      "expires": "2027-02-13"
     },
     {
      "lot_id": "241c28fc-0b5c-44b9-a934-e91dbb756fef",
      "qty": 3340,
      "expires": "2027-05-18"
     },
     {
      "lot_id": "971bc23c-8438-4352-a7ab-a8998d53e27a",
      "qty": 2150,
      "expires": "2026-12-29"
     },
     {
      "lot_id": "95613d0a-eb56-468f-928c-9969457391ef",
      "qty": 2870,
      "expires": "2026-12-17"
     }
    ]
   },
   "PART004": {
    "item": "PART004",
    "item_name": "Dark chocolate chunks",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "4ef1984a-aebf-48c1-bef2-f25a272998b7",
      "qty": 420,
      "expires": "2026-12-17"
     },
     {
      "lot_id": "c11a158b-3f04-46fa-ab74-e0ce5b4dca7e",
      "qty": 2940,
      "expires": "2026-11-16"
     },
     {
      "lot_id": "d3832680-c3f8-42dd-8f5c-58c4add95bac",
      "qty": 630,
      "expires": "2026-12-30"
     },
     {
      "lot_id": "1fb59325-98cd-4c29-b6d5-c6e7dcd055e1",
      "qty": 2810,
      "expires": "2026-12-16"
     },
     {
      "lot_id": "089d07d3-0eb9-4192-9af5-c29e9cd770db",
      "qty": 3790,
      "expires": "2026-12-27"
     },
     {
      "lot_id": "9a92fbbf-3dbb-411e-91e5-55c3d05af7c6",
      "qty": 3820,
      "expires": "2027-05-07"
     },
     {
      "lot_id": "a0f3d666-24fe-4db2-9a80-fc48c04eaae8",
      "qty": 3330,
      "expires": "2027-02-06"
     },
     {
      "lot_id": "5f4962e3-a919-4b14-8e99-cb16b492ef75",
      "qty": 230,
      "expires": "2027-05-15"
     },
     {
      "lot_id": "bdbaad2f-0263-4d8e-a12b-f048aa6ace31",
      "qty": 530,
      "expires": "2027-04-30"
     }
    ]
   },
   "PART005": {
    "item": "PART005",
    "item_name": "Pretzel sticks",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "06c89473-ed84-4683-bb2f-c658246c3ac9",
      "qty": 2060,
      "expires": "2026-12-27"
     },
     {
      "lot_id": "07fc4384-99d8-417d-b512-e12099ce9077",
      "qty": 3080,
      "expires": "2026-12-14"
     },
     {
      "lot_id": "342ed325-e997-439d-a5e6-12eae6715719",
      "qty": 2590,
      "expires": "2027-07-02"
     },
     {
      "lot_id": "622c3730-32e4-4951-acc2-6a8bd771e965",
      "qty": 1420,
      "expires": "2026-12-08"
     },
     {
      "lot_id": "7d224010-2a04-4a31-a782-c26f66064f4e",
      "qty": 210,
      "expires": "2027-04-10"
     },
     {
      "lot_id": "ce9d9a21-88cf-44d7-bdd1-03cff55dec03",
      "qty": 2230,
      "expires": "2026-12-13"
     },
     {
      "lot_id": "da595f08-f8da-404f-aca1-93ea13325d96",
      "qty": 310,
      "expires": "2026-12-26"
     }
    ]
   },
   "PART006": {
    "item": "PART006",
    "item_name": "Caramel bits",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "f5ddcf32-e7c3-4ccd-8b41-4f5c09d7cbb9",
      "qty": 1500,
      "expires": "2027-01-11"
     },
     {
      "lot_id": "6ebd8c6e-82bb-4cad-b874-4d3e07a36033",
      "qty": 2700,
      "expires": "2027-04-08"
     },
     {
      "lot_id": "747eb042-f51e-4ed7-b491-ba739ad97a40",
      "qty": 0,
      "expires": "2027-01-03"
     },
     {
      "lot_id": "154fa5ff-f83a-44db-8bdc-9a7907e58c7d",
      "qty": 400,
      "expires": "2027-02-07"
     },
     {
      "lot_id": "97b33e3b-64a6-4dd1-8f1e-3703fca755e1",
      "qty": 800,
      "expires": "2026-12-17"
     }
    ]
   },
   "PART007": {
    "item": "PART007",
    "item_name": "Popcorn kernels",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "e9b6318c-e69c-456a-8631-c0255560999a",
      "qty": 110,
      "expires": "2026-12-09"
     },
     {
      "lot_id": "4e6d25e7-7c86-49bc-a57a-a17d30ea20c3",
      "qty": 430,
      "expires": "2026-12-28"
     },
     {
      "lot_id": "8b8882a2-f4ba-453b-84ef-fe88d27819f1",
      "qty": 690,
      "expires": "2026-12-30"
     },
     {
      "lot_id": "aeeb8ed8-bfe7-485c-8adc-4fb7e3b982dc",
      "qty": 2020,
      "expires": "2026-12-21"
     },
     {
      "lot_id": "86a0d00d-03c4-4955-a651-507e845bdfb4",
      "qty": 1150,
      "expires": "2026-12-18"
     },
     {
      "lot_id": "3692b36e-3992-41d8-b31c-cfc272b046cd",
      "qty": 570,
      "expires": "2027-05-24"
     },
     {
      "lot_id": "299e33ee-58de-44c4-9d45-b66efcf5a012",
      "qty": 3900,
      "expires": "2026-12-29"
     }
    ]
   },
   "PART008": {
    "item": "PART008",
    "item_name": "Cheddar seasoning",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "4e32affb-834b-495b-8522-a9c06029d0ff",
      "qty": 800,
      "expires": "2026-12-10"
     },
     {
      "lot_id": "ed88584f-e573-460a-ad3f-1c219b292c8f",
      "qty": 3620,
      "expires": "2027-07-16"
     },
     {
      "lot_id": "b0c7d802-e436-4d34-af7d-c080f29f184a",
      "qty": 270,
      "expires": "2027-05-19"
     },
     {
      "lot_id": "ba588c7a-ef0b-4136-9585-29f135c390a6",
      "qty": 3460,
      "expires": "2027-05-26"
     },
     {
      "lot_id": "aa6693f3-43bc-450c-8dbf-1e3f50174676",
      "qty": 530,
      "expires": "2027-03-29"
     },
     {
      "lot_id": "62252c56-4189-45f6-bdaa-784080cafb3f",
      "qty": 2270,
      "expires": "2027-05-03"
     },
     {
      "lot_id": "27d4d8a7-38d0-442d-961e-d4e3a7c7cc78",
      "qty": 3730,
      "expires": "2026-12-13"
     },
     {
      "lot_id": "ce925873-ac95-4168-ab64-75bb662e8952",
      "qty": 1730,
      "expires": "2027-06-16"
     }
    ]
   },
   "PART009": {
    "item": "PART009",
    "item_name": "Sea salt flakes",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "e49f82dc-c927-49fb-8a42-52b8230d56f7",
      "qty": 2980,
      "expires": "2026-11-13"
     },
     {
      "lot_id": "6e0325b6-55fa-47ac-84d0-70b63b6ea2ed",
      "qty": 710,
      "expires": "2027-03-22"
     },
     {
      "lot_id": "02ba7bd7-c120-4edc-a0d9-3cfe47e1d654",
      "qty": 1650,
      "expires": "2027-04-13"
     },
     {
      "lot_id": "9fbeaec0-58d5-4721-a808-d71e7c9be5ea",
      "qty": 2430,
      "expires": "2026-12-02"
     },
     {
      "lot_id": "31a1cd65-d462-4be3-b258-77ffe0deb6a5",
      "qty": 2400,
      "expires": "2026-12-26"
     },
     {
      "lot_id": "94decb61-f235-4d2a-a9b4-cc3eecef22ee",
      "qty": 2520,
      "expires": "2027-02-18"
     },
     {
      "lot_id": "2883dd20-afc5-4ebd-af01-d7cd1bd5cd2e",
      "qty": 1980,
      "expires": "2026-12-21"
     },
     {
      "lot_id": "dd467d05-424c-4ac2-84c3-baa8c41ab063",
      "qty": 1120,
      "expires": "2026-12-14"
     },
     {
      "lot_id": "8cefe350-8c37-48df-8ece-4c800270eee5",
      "qty": 3020,
      "expires": "2027-01-13"
     }
    ]
   },
   "PART010": {
    "item": "PART010",
    "item_name": "Cinnamon sugar mix",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "636bc05f-6ffe-4e5d-ab30-bc6175334ef2",
      "qty": 2770,
      "expires": "2027-04-22"
     },
     {
      "lot_id": "be5663b1-d787-4b41-a5e4-8b6763798693",
      "qty": 870,
      "expires": "2026-12-13"
     },
     {
      "lot_id": "eb9e5ac7-0920-4438-8b8c-bc35b4c69798",
      "qty": 2470,
      "expires": "2027-04-03"
     },
     {
      "lot_id": "e4957ee5-6446-4d39-beaa-ba66bd05318d",
      "qty": 1420,
      "expires": "2027-07-11"
     },
     {
      "lot_id": "a89928dc-0806-4e2f-b65a-c1a331ae42b1",
      "qty": 2530,
      "expires": "2026-12-09"
     },
     {
      "lot_id": "c1af9d65-1c60-43de-a1a5-5e67733ab5cc",
      "qty": 3950,
      "expires": "2027-01-23"
     },
     {
      "lot_id": "8ad31a15-9546-4c63-938f-3e7681ef86f5",
      "qty": 2760,
      "expires": "2027-01-17"
     },
     {
      "lot_id": "72c50978-ab06-4a73-ab26-2b2a64d3c9a4",
      "qty": 2330,
      "expires": "2027-05-25"
     },
     {
      "lot_id": "1220611e-1015-49b8-b1f7-04cd46d50f54",
      "qty": 740,
      "expires": "2026-12-24"
     }
    ]
   },
   "PART011": {
    "item": "PART011",
    "item_name": "Dried cranberries",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "6cfab130-fb43-49f2-82ca-e88b041b91e3",
      "qty": 1200,
      "expires": "2026-12-30"
     },
     {
      "lot_id": "80fdde42-e5e0-48e6-a09e-da737ea6f851",
      "qty": 1620,
      "expires": "2026-12-29"
     },
     {
      "lot_id": "f24366a6-19d6-4355-b158-07bc4b996324",
      "qty": 2800,
      "expires": "2027-06-06"
     },
     {
      "lot_id": "3606cccb-0e26-4edf-b637-497e697c392a",
      "qty": 1100,
      "expires": "2027-07-01"
     },
     {
      "lot_id": "1bf2e97e-b7f9-4732-99ae-5b3736e8b024",
      "qty": 3750,
      "expires": "2027-03-12"
     },
     {
      "lot_id": "c824f87d-d22b-468f-9ce3-dec46cfc4b5b",
      "qty": 680,
      "expires": "2026-12-20"
     }
    ]
   },
   "PART012": {
    "item": "PART012",
    "item_name": "Rice cracker sheets",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "59e32686-ee6b-437e-a978-ff0318410be9",
      "qty": 2050,
      "expires": "2027-03-27"
     },
     {
      "lot_id": "c068d4d4-0045-4144-94eb-ea73a25221ab",
      "qty": 710,
      "expires": "2026-12-15"
     },
     {
      "lot_id": "35525081-3102-4769-bf13-ad2220aae190",
      "qty": 3440,
      "expires": "2027-02-23"
     },
     {
      "lot_id": "ae007c2c-7ba3-4b00-a7bd-ee878c884409",
      "qty": 1010,
      "expires": "2027-07-14"
     },
     {
      "lot_id": "ddb42bdd-5009-498a-8d48-ae9e66c448e0",
      "qty": 3500,
      "expires": "2026-12-06"
     },
     {
      "lot_id": "d24260f6-cd18-4893-a813-d77a73ed736d",
      "qty": 3340,
      "expires": "2027-03-21"
     }
    ]
   },
   "PART013": {
    "item": "PART013",
    "item_name": "Wheat cracker dough",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "b508b558-7bc3-4f29-93de-1a49002702be",
      "qty": 2900,
      "expires": "2027-06-30"
     },
     {
      "lot_id": "4f3f3ef9-55b4-4912-9e5a-cde30661403e",
      "qty": 420,
      "expires": "2027-06-06"
     },
     {
      "lot_id": "47d4b616-eccc-4475-aae0-5fce763b0deb",
      "qty": 2690,
      "expires": "2027-04-14"
     },
     {
      "lot_id": "782e31dd-144a-4ab2-9722-82d2081de8b0",
      "qty": 1930,
      "expires": "2026-12-13"
     },
     {
      "lot_id": "43e1b3a3-9666-4617-aeca-89efcb4ebc63",
      "qty": 2190,
      "expires": "2026-12-21"
     },
     {
      "lot_id": "bff4caea-fed2-45ba-b6ba-3841e5d14c87",
      "qty": 300,
      "expires": "2026-12-23"
     },
     {
      "lot_id": "3bf1a393-62ed-45cf-8442-1ac763777fe8",
      "qty": 3180,
      "expires": "2026-12-25"
     },
     {
      "lot_id": "349c688f-65a8-497f-881a-80460d200fce",
      "qty": 1140,
      "expires": "2026-12-18"
     },
     {
      "lot_id": "1f485b38-2356-4afb-a50d-5375970c0ed7",
      "qty": 3550,
      "expires": "2027-04-23"
     }
    ]
   },
   "PART014": {
    "item": "PART014",
    "item_name": "Honey glaze",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "cd9114a2-36e4-4cf5-96c0-d9782f2e498e",
      "qty": 3290,
      "expires": "2026-12-21"
     },
     {
      "lot_id": "3969db62-f845-4df4-8b47-5fce1198caf1",
      "qty": 840,
      "expires": "2026-12-23"
     },
     {
      "lot_id": "0a6d71fa-07f8-4979-b9bb-af885238223d",
      "qty": 2260,
      "expires": "2026-12-19"
     },
     {
      "lot_id": "6e8a509e-dba1-40e1-a419-490f6bc4fd02",
      "qty": 1720,
      "expires": "2027-03-29"
     },
     {
      "lot_id": "93896347-ec70-419f-868e-85cfe557b221",
      "qty": 1180,
      "expires": "2027-06-23"
     }
    ]
   },
   "PART015": {
    "item": "PART015",
    "item_name": "Maple syrup drums",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "83f89e98-1658-4beb-a89e-250370072a0c",
      "qty": 1240,
      "expires": "2027-07-01"
     },
     {
      "lot_id": "8d56fd9f-7ad2-43c8-80ea-afa2fdbda2ab",
      "qty": 3950,
      "expires": "2027-01-13"
     },
     {
      "lot_id": "79a33823-bb7b-470d-8003-379158b3af6d",
      "qty": 1300,
      "expires": "2027-04-25"
     },
     {
      "lot_id": "dfe592cc-df1d-4e21-b3ad-22dae6d96326",
      "qty": 840,
      "expires": "2027-05-25"
     },
     {
      "lot_id": "fae96f35-c78c-48cf-95f2-32361f08d627",
      "qty": 940,
      "expires": "2026-12-25"
     },
     {
      "lot_id": "2fd33404-d59a-4e46-b272-0a0640e78d5c",
      "qty": 750,
      "expires": "2026-12-29"
     }
    ]
   },
   "PART016": {
    "item": "PART016",
    "item_name": "Toffee pieces",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": [
     {
      "lot_id": "9b993e86-5cd6-40d8-948d-c6c0531f8604",
      "qty": 300,
      "expires": "2026-12-06"
     },
     {
      "lot_id": "1ef96d2a-4fb4-4c19-8ce6-b3b2c0761c3e",
      "qty": 700,
      "expires": "2026-12-20"
     },
     {
      "lot_id": "72105d92-f2cd-4f01-8146-f57cec60bb69",
      "qty": 450,
      "expires": "2026-12-15"
     },
     {
      "lot_id": "170c0061-7fd3-48ce-8b3d-0867e3e65809",
      "qty": 900,
      "expires": "2026-11-25"
     },
     {
      "lot_id": "b2ed626f-8378-48a6-bac9-e246b8501e17",
      "qty": 1250,
      "expires": "2026-12-28"
     }
    ]
   },
   "PROD001": {
    "item": "PROD001",
    "item_name": "Holiday snack basket, small",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   },
   "PROD002": {
    "item": "PROD002",
    "item_name": "Holiday snack basket, medium",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   },
   "PROD003": {
    "item": "PROD003",
    "item_name": "Holiday snack basket, large",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   },
   "PROD004": {
    "item": "PROD004",
    "item_name": "Movie night box",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   },
   "PROD005": {
    "item": "PROD005",
    "item_name": "Sweet and salty duo",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   },
   "PROD006": {
    "item": "PROD006",
    "item_name": "Chocolate lovers tin",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   },
   "PROD007": {
    "item": "PROD007",
    "item_name": "Party crunch bucket",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   },
   "PROD008": {
    "item": "PROD008",
    "item_name": "Office snack crate",
    "as_of": "2026-12-09",
    "shelf_cutoff_days": 21,
    "lots": []
   }
  },
  "lots_next": {
   "PART001": {
    "item": "PART001",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "5fa97ecc-517a-4fce-ad68-cc6670b40aec",
     "qty": 2200,
     "expires": "2027-01-16",
     "days_to_expiry": 38
    }
   },
   "PART002": {
    "item": "PART002",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "d81521a7-a756-4ee0-985d-20aa644a8fdb",
     "qty": 3290,
     "expires": "2027-02-01",
     "days_to_expiry": 54
    }
   },
   "PART003": {
    "item": "PART003",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "4b9812fc-b419-4707-b77a-d67268981d69",
     "qty": 1220,
     "expires": "2027-02-13",
     "days_to_expiry": 66
    }
   },
   "PART004": {
    "item": "PART004",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": true,
    "other_reading_lot": {
     "lot_id": "d3832680-c3f8-42dd-8f5c-58c4add95bac",
     "qty": 630,
     "expires": "2026-12-30",
     "days_to_expiry": 21
    },
    "lot": {
     "lot_id": "a0f3d666-24fe-4db2-9a80-fc48c04eaae8",
     "qty": 3330,
     "expires": "2027-02-06",
     "days_to_expiry": 59
    }
   },
   "PART005": {
    "item": "PART005",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "7d224010-2a04-4a31-a782-c26f66064f4e",
     "qty": 210,
     "expires": "2027-04-10",
     "days_to_expiry": 122
    }
   },
   "PART006": {
    "item": "PART006",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "f5ddcf32-e7c3-4ccd-8b41-4f5c09d7cbb9",
     "qty": 1500,
     "expires": "2027-01-11",
     "days_to_expiry": 33
    }
   },
   "PART007": {
    "item": "PART007",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": true,
    "other_reading_lot": {
     "lot_id": "8b8882a2-f4ba-453b-84ef-fe88d27819f1",
     "qty": 690,
     "expires": "2026-12-30",
     "days_to_expiry": 21
    },
    "lot": {
     "lot_id": "3692b36e-3992-41d8-b31c-cfc272b046cd",
     "qty": 570,
     "expires": "2027-05-24",
     "days_to_expiry": 166
    }
   },
   "PART008": {
    "item": "PART008",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "aa6693f3-43bc-450c-8dbf-1e3f50174676",
     "qty": 530,
     "expires": "2027-03-29",
     "days_to_expiry": 110
    }
   },
   "PART009": {
    "item": "PART009",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "8cefe350-8c37-48df-8ece-4c800270eee5",
     "qty": 3020,
     "expires": "2027-01-13",
     "days_to_expiry": 35
    }
   },
   "PART010": {
    "item": "PART010",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "8ad31a15-9546-4c63-938f-3e7681ef86f5",
     "qty": 2760,
     "expires": "2027-01-17",
     "days_to_expiry": 39
    }
   },
   "PART011": {
    "item": "PART011",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": true,
    "other_reading_lot": {
     "lot_id": "6cfab130-fb43-49f2-82ca-e88b041b91e3",
     "qty": 1200,
     "expires": "2026-12-30",
     "days_to_expiry": 21
    },
    "lot": {
     "lot_id": "1bf2e97e-b7f9-4732-99ae-5b3736e8b024",
     "qty": 3750,
     "expires": "2027-03-12",
     "days_to_expiry": 93
    }
   },
   "PART012": {
    "item": "PART012",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "35525081-3102-4769-bf13-ad2220aae190",
     "qty": 3440,
     "expires": "2027-02-23",
     "days_to_expiry": 76
    }
   },
   "PART013": {
    "item": "PART013",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "47d4b616-eccc-4475-aae0-5fce763b0deb",
     "qty": 2690,
     "expires": "2027-04-14",
     "days_to_expiry": 126
    }
   },
   "PART014": {
    "item": "PART014",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "6e8a509e-dba1-40e1-a419-490f6bc4fd02",
     "qty": 1720,
     "expires": "2027-03-29",
     "days_to_expiry": 110
    }
   },
   "PART015": {
    "item": "PART015",
    "as_of": "2026-12-09",
    "found": true,
    "reason": null,
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": {
     "lot_id": "8d56fd9f-7ad2-43c8-80ea-afa2fdbda2ab",
     "qty": 3950,
     "expires": "2027-01-13",
     "days_to_expiry": 35
    }
   },
   "PART016": {
    "item": "PART016",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_eligible_lot",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD001": {
    "item": "PROD001",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD002": {
    "item": "PROD002",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD003": {
    "item": "PROD003",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD004": {
    "item": "PROD004",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD005": {
    "item": "PROD005",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD006": {
    "item": "PROD006",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD007": {
    "item": "PROD007",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   },
   "PROD008": {
    "item": "PROD008",
    "as_of": "2026-12-09",
    "found": false,
    "reason": "no_lot_rows",
    "cutoff_edge": false,
    "other_reading_lot": null,
    "lot": null
   }
  },
  "expiry_summary": {
   "as_of": "2026-12-09",
   "shelf_cutoff_days": 21,
   "basis": "Units in stock (lots with quantity above 0). Expired plus expiring within 21 days, as a share of all units.",
   "total_units": 211360,
   "expired_units": 15270,
   "too_soon_units": 79460,
   "shippable_units": 116630,
   "no_expiry_units": 0,
   "at_risk_pct": 44.8,
   "at_risk_pct_other_reading": 43.6,
   "lots_total": 111,
   "lots_expired": 9,
   "lots_too_soon": 47,
   "lots_shippable": 55,
   "lots_no_expiry": 0,
   "lots_on_cutoff_day": 3,
   "cutoff_day_units": 2520
  },
  "sales_late": {
   "as_of": "2026-12-09",
   "basis": "Sales orders not fully shipped whose due date is before today. Days late are counted to today.",
   "late_count": 25,
   "open_count": 46,
   "delivered_late_count": 12,
   "late_any_time_count": 37,
   "orders": [
    {
     "order_id": "SO-10475",
     "customer": "Summit Gift Shops",
     "due_date": "2026-11-20",
     "days_late": 19,
     "status": "open",
     "units": 670
    },
    {
     "order_id": "SO-10689",
     "customer": "Pine Street Deli",
     "due_date": "2026-11-20",
     "days_late": 19,
     "status": "open",
     "units": 580
    },
    {
     "order_id": "SO-10499",
     "customer": "Summit Gift Shops",
     "due_date": "2026-11-21",
     "days_late": 18,
     "status": "open",
     "units": 240
    },
    {
     "order_id": "SO-10466",
     "customer": "Metro Vending Co",
     "due_date": "2026-11-22",
     "days_late": 17,
     "status": "partly shipped",
     "units": 430
    },
    {
     "order_id": "SO-10625",
     "customer": "Metro Vending Co",
     "due_date": "2026-11-23",
     "days_late": 16,
     "status": "open",
     "units": 530
    }
   ]
  },
  "revenue_by_product": {
   "as_of": "2026-12-09",
   "currency": "USD",
   "period_days": 30,
   "basis": "Sales order line value (price times units) for orders placed in the last 30 days. Cancelled orders left out.",
   "total": 510525.0,
   "products": [
    {
     "id": "PROD008",
     "name": "Office snack crate",
     "revenue": 197125.0,
     "units": 4150
    },
    {
     "id": "PROD005",
     "name": "Sweet and salty duo",
     "revenue": 70740.0,
     "units": 3930
    },
    {
     "id": "PROD002",
     "name": "Holiday snack basket, medium",
     "revenue": 52725.0,
     "units": 1110
    },
    {
     "id": "PROD003",
     "name": "Holiday snack basket, large",
     "revenue": 49300.0,
     "units": 3400
    },
    {
     "id": "PROD001",
     "name": "Holiday snack basket, small",
     "revenue": 44660.0,
     "units": 3080
    },
    {
     "id": "PROD006",
     "name": "Chocolate lovers tin",
     "revenue": 43355.0,
     "units": 2990
    },
    {
     "id": "PROD004",
     "name": "Movie night box",
     "revenue": 32340.0,
     "units": 1320
    },
    {
     "id": "PROD007",
     "name": "Party crunch bucket",
     "revenue": 20280.0,
     "units": 520
    }
   ]
  },
  "humidity": {
   "location": "LOC-WARE-001, Harrisburg PA",
   "source": "Mock weather feed (invented readings)",
   "fetched_at": "2026-12-09 06:12:00",
   "threshold_pct": 70,
   "current": {
    "at": "2026-12-09 06:00:00",
    "pct": 76.5
   },
   "age_hours": 0.0,
   "stale": false,
   "readings": [
    {
     "at": "2026-11-26 00:00:00",
     "pct": 48.4
    },
    {
     "at": "2026-11-26 06:00:00",
     "pct": 54.0
    },
    {
     "at": "2026-11-26 12:00:00",
     "pct": 56.3
    },
    {
     "at": "2026-11-26 18:00:00",
     "pct": 50.2
    },
    {
     "at": "2026-11-27 00:00:00",
     "pct": 49.5
    },
    {
     "at": "2026-11-27 06:00:00",
     "pct": 60.6
    },
    {
     "at": "2026-11-27 12:00:00",
     "pct": 64.2
    },
    {
     "at": "2026-11-27 18:00:00",
     "pct": 61.7
    },
    {
     "at": "2026-11-28 00:00:00",
     "pct": 69.3
    },
    {
     "at": "2026-11-28 06:00:00",
     "pct": 84.1
    },
    {
     "at": "2026-11-28 12:00:00",
     "pct": 87.2
    },
    {
     "at": "2026-11-28 18:00:00",
     "pct": 76.7
    },
    {
     "at": "2026-11-29 00:00:00",
     "pct": 70.9
    },
    {
     "at": "2026-11-29 06:00:00",
     "pct": 72.0
    },
    {
     "at": "2026-11-29 12:00:00",
     "pct": 65.6
    },
    {
     "at": "2026-11-29 18:00:00",
     "pct": 50.8
    },
    {
     "at": "2026-11-30 00:00:00",
     "pct": 51.1
    },
    {
     "at": "2026-11-30 06:00:00",
     "pct": 56.4
    },
    {
     "at": "2026-11-30 12:00:00",
     "pct": 54.0
    },
    {
     "at": "2026-11-30 18:00:00",
     "pct": 50.6
    },
    {
     "at": "2026-12-01 00:00:00",
     "pct": 46.7
    },
    {
     "at": "2026-12-01 06:00:00",
     "pct": 56.3
    },
    {
     "at": "2026-12-01 12:00:00",
     "pct": 56.5
    },
    {
     "at": "2026-12-01 18:00:00",
     "pct": 47.3
    },
    {
     "at": "2026-12-02 00:00:00",
     "pct": 47.6
    },
    {
     "at": "2026-12-02 06:00:00",
     "pct": 58.1
    },
    {
     "at": "2026-12-02 12:00:00",
     "pct": 57.1
    },
    {
     "at": "2026-12-02 18:00:00",
     "pct": 47.4
    },
    {
     "at": "2026-12-03 00:00:00",
     "pct": 49.3
    },
    {
     "at": "2026-12-03 06:00:00",
     "pct": 56.8
    },
    {
     "at": "2026-12-03 12:00:00",
     "pct": 57.0
    },
    {
     "at": "2026-12-03 18:00:00",
     "pct": 43.9
    },
    {
     "at": "2026-12-04 00:00:00",
     "pct": 48.2
    },
    {
     "at": "2026-12-04 06:00:00",
     "pct": 56.8
    },
    {
     "at": "2026-12-04 12:00:00",
     "pct": 57.8
    },
    {
     "at": "2026-12-04 18:00:00",
     "pct": 49.5
    },
    {
     "at": "2026-12-05 00:00:00",
     "pct": 50.6
    },
    {
     "at": "2026-12-05 06:00:00",
     "pct": 55.2
    },
    {
     "at": "2026-12-05 12:00:00",
     "pct": 58.6
    },
    {
     "at": "2026-12-05 18:00:00",
     "pct": 46.5
    },
    {
     "at": "2026-12-06 00:00:00",
     "pct": 47.9
    },
    {
     "at": "2026-12-06 06:00:00",
     "pct": 54.7
    },
    {
     "at": "2026-12-06 12:00:00",
     "pct": 57.2
    },
    {
     "at": "2026-12-06 18:00:00",
     "pct": 49.5
    },
    {
     "at": "2026-12-07 00:00:00",
     "pct": 49.3
    },
    {
     "at": "2026-12-07 06:00:00",
     "pct": 63.0
    },
    {
     "at": "2026-12-07 12:00:00",
     "pct": 64.9
    },
    {
     "at": "2026-12-07 18:00:00",
     "pct": 57.1
    },
    {
     "at": "2026-12-08 00:00:00",
     "pct": 67.9
    },
    {
     "at": "2026-12-08 06:00:00",
     "pct": 80.3
    },
    {
     "at": "2026-12-08 12:00:00",
     "pct": 86.3
    },
    {
     "at": "2026-12-08 18:00:00",
     "pct": 80.0
    },
    {
     "at": "2026-12-09 00:00:00",
     "pct": 76.2
    },
    {
     "at": "2026-12-09 06:00:00",
     "pct": 76.5
    }
   ]
  },
  "issues": {
   "as_of": "2026-12-09",
   "issues": [
    {
     "id": "ISS-31",
     "kind": "humidity",
     "title": "Humidity above the 70% limit at the warehouse",
     "opened_at": "2026-12-08 06:00:00",
     "target": "#humidity"
    },
    {
     "id": "ISS-29",
     "kind": "supplier",
     "title": "Maple Lane Candy Co.: on-time rate fell below 50%",
     "opened_at": "2026-12-06 09:30:00",
     "target": "#suppliers"
    },
    {
     "id": "ISS-27",
     "kind": "stock",
     "title": "Expired lots still shown as in stock",
     "opened_at": "2026-12-04 14:05:00",
     "target": "#stock?item=PART001"
    },
    {
     "id": "ISS-22",
     "kind": "other",
     "title": "Dock door 3 scanner keeps going offline",
     "opened_at": "2026-11-30 07:45:00",
     "target": "#issues"
    }
   ]
  }
 }
};
