// MIT License. Copyright (c) 2026 mruniverse
// The contract in code form. API-CONTRACT.md says the same in words.
// A type is a string ('string', 'int', 'number', 'bool', 'date', 'datetime'),
// with a trailing '?' when null is allowed. Other shapes:
//   { enum: [...] }          one of these strings
//   { array: <type> }        list
//   { nullable: {fields} }   object or null
//   { field: type, ... }     object with exactly these fields

const lot = { lot_id: 'string', qty: 'int', expires: 'date' };

const endpoints = {
  meta: {
    app: 'string',
    contract_version: 'string',
    as_of: 'date',
    generated_at: 'datetime',
    mode: { enum: ['mock', 'live'] },
    warehouse: 'string',
    rules: {
      shelf_cutoff_days: 'int',
      humidity_threshold_pct: 'number',
      on_time_target_pct: 'number',
      min_deliveries: 'int',
      period_days: 'int',
      max_actions: 'int',
      humidity_clear_pct: 'number',
    },
    items: { array: { id: 'string', name: 'string' } },
    sources: { actions: 'string', suppliers: 'string', lots: 'string', expiry: 'string', sales: 'string', revenue: 'string', humidity: 'string', issues: 'string' },
  },
  actions: {
    as_of: 'date',
    top: { array: 'string' },
    more: { array: { kind: 'string', count: 'int' } },
    actions: {
      array: {
        id: 'string',
        kind: { enum: ['supplier', 'lot', 'humidity', 'issue'] },
        title: 'string',
        reason: 'string',
        number: 'number',
        unit: 'string',
        number_label: 'string',
        days_until_hurt: 'int?',
        units_affected: 'int?',
        target: 'string',
      },
    },
  },
  suppliers_on_time: {
    as_of: 'date',
    basis: { enum: ['committed', 'requested'] },
    basis_label: 'string',
    period_days: 'int',
    min_deliveries: 'int',
    target_pct: 'number',
    has_earlier_period: 'bool',
    window_deliveries: 'int',
    all_deliveries: 'int',
    covers_all: 'bool',
    product_kpi: { nullable: { name: 'string', value: 'int', raw: 'int', base: 'int', by_supplier: { array: { name: 'string', value: 'int', raw: 'int', base: 'int' } } } },
    suppliers: {
      array: {
        id: 'string',
        name: 'string',
        deliveries: 'int',
        on_time: 'int',
        late: 'int',
        on_time_pct: 'number?',
        late_days: 'int',
        late_so_far: 'int',
        prev_deliveries: 'int',
        prev_on_time_pct: 'number?',
      },
    },
  },
  lots: {
    item: 'string',
    item_name: 'string',
    as_of: 'date',
    shelf_cutoff_days: 'int',
    lots: { array: lot },
  },
  lots_next: {
    item: 'string',
    as_of: 'date',
    found: 'bool',
    reason: 'string?',
    cutoff_edge: 'bool',
    other_reading_lot: { nullable: { lot_id: 'string', qty: 'int', expires: 'date', days_to_expiry: 'int' } },
    lot: { nullable: { lot_id: 'string', qty: 'int', expires: 'date', days_to_expiry: 'int' } },
  },
  expiry_summary: {
    as_of: 'date',
    shelf_cutoff_days: 'int',
    basis: 'string',
    total_units: 'int',
    expired_units: 'int',
    too_soon_units: 'int',
    shippable_units: 'int',
    no_expiry_units: 'int',
    at_risk_pct: 'number?',
    at_risk_pct_other_reading: 'number?',
    lots_total: 'int',
    lots_expired: 'int',
    lots_too_soon: 'int',
    lots_shippable: 'int',
    lots_no_expiry: 'int',
    lots_on_cutoff_day: 'int',
    cutoff_day_units: 'int',
  },
  sales_late: {
    as_of: 'date',
    basis: 'string',
    late_count: 'int',
    open_count: 'int',
    delivered_late_count: 'int',
    late_any_time_count: 'int',
    orders: {
      array: { order_id: 'string', customer: 'string', due_date: 'date', days_late: 'int', status: 'string', units: 'int' },
    },
  },
  revenue_by_product: {
    as_of: 'date',
    currency: 'string',
    period_days: 'int',
    basis: 'string',
    total: 'number',
    products: { array: { id: 'string', name: 'string', revenue: 'number', units: 'int' } },
  },
  humidity: {
    location: 'string',
    source: 'string',
    fetched_at: 'datetime',
    threshold_pct: 'number',
    current: { at: 'datetime', pct: 'number' },
    age_hours: 'number',
    stale: 'bool',
    readings: { array: { at: 'datetime', pct: 'number' } },
  },
  issues: {
    as_of: 'date',
    issues: {
      array: {
        id: 'string',
        kind: { enum: ['humidity', 'supplier', 'stock', 'other'] },
        title: 'string',
        opened_at: 'datetime',
        target: 'string',
      },
    },
  },
  health_errors: {
    as_of: 'date',
    source: { enum: ['load', 'humidity', null] },
    total_errors: 'int',
    cause_count: 'int',
    top3_share_pct: 'number?',
    capped: 'bool',
    summary: 'string',
    tell_admin: 'string?',
    last_load: { nullable: { at: 'datetime', tables: 'int', rows_read: 'int', rows_added: 'int', rows_already_there: 'int', rows_refused: 'int' } },
    last_humidity_run: { nullable: { at: 'datetime', readings_added: 'int', readings_unusable: 'int', issues_created: 'int', issues_failed: 'int' } },
    groups: {
      array: {
        cause: 'string',
        count: 'int',
        share_pct: 'number',
        sources: { array: { name: 'string', count: 'int' } },
        tables: { array: { name: 'string', count: 'int' } },
        example: 'string',
        first_at: 'datetime?',
        last_at: 'datetime?',
      },
    },
  },
  error: { error: { code: 'string', message: 'string' } },
};

// Which URL each spec belongs to. 'item' means ?item= is required.
const paths = {
  meta: '/api/meta',
  actions: '/api/actions',
  suppliers_on_time: '/api/suppliers/on-time?basis=',
  expiry_summary: '/api/inventory/expiry-summary',
  sales_late: '/api/sales/late',
  revenue_by_product: '/api/revenue/by-product',
  lots: '/api/lots?item=',
  lots_next: '/api/lots/next?item=',
  humidity: '/api/humidity',
  issues: '/api/issues',
  health_errors: '/api/health/errors?source=',
};

function check(value, spec, path, errs) {
  if (typeof spec === 'string') {
    const nullable = spec.endsWith('?');
    const t = nullable ? spec.slice(0, -1) : spec;
    if (value === null) { if (!nullable) errs.push(path + ': null not allowed'); return; }
    const ok =
      (t === 'string' && typeof value === 'string') ||
      (t === 'int' && Number.isInteger(value)) ||
      (t === 'number' && typeof value === 'number' && Number.isFinite(value)) ||
      (t === 'bool' && typeof value === 'boolean') ||
      (t === 'date' && typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && !isNaN(Date.parse(value))) ||
      (t === 'datetime' && typeof value === 'string' && /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}Z?$/.test(value) && !isNaN(Date.parse(value)));
    if (!ok) errs.push(path + ': expected ' + spec + ', got ' + JSON.stringify(value));
    return;
  }
  if (spec.enum) {
    if (!spec.enum.includes(value)) errs.push(path + ': expected one of ' + spec.enum.join('|') + ', got ' + JSON.stringify(value));
    return;
  }
  if (spec.array) {
    if (!Array.isArray(value)) { errs.push(path + ': expected array'); return; }
    value.forEach((v, i) => check(v, spec.array, path + '[' + i + ']', errs));
    return;
  }
  if (spec.nullable) {
    if (value === null) return;
    return check(value, spec.nullable, path, errs);
  }
  if (value === null || typeof value !== 'object' || Array.isArray(value)) { errs.push(path + ': expected object'); return; }
  for (const k of Object.keys(spec)) {
    if (!(k in value)) errs.push(path + '.' + k + ': missing');
    else check(value[k], spec[k], path + '.' + k, errs);
  }
  for (const k of Object.keys(value)) if (!(k in spec)) errs.push(path + '.' + k + ': not in the contract');
}

function validate(value, specName) {
  const errs = [];
  check(value, endpoints[specName], specName, errs);
  return errs;
}

// Every field name used in a spec, for the documentation check.
function fieldNames(spec, out) {
  out = out || new Set();
  if (typeof spec === 'string' || spec.enum) return out;
  if (spec.array) return fieldNames(spec.array, out);
  if (spec.nullable) return fieldNames(spec.nullable, out);
  for (const k of Object.keys(spec)) { out.add(k); fieldNames(spec[k], out); }
  return out;
}

module.exports = { endpoints, paths, validate, fieldNames };
