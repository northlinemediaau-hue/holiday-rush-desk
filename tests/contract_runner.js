// MIT License. Copyright (c) 2026 mruniverse
// Checks answers written by tools/dump_answers.py against the UI's contract-spec.js.
// usage: node tests/contract_runner.js <path to contract-spec.js> <folder with answers>
const fs = require('fs');
const path = require('path');
const C = require(path.resolve(process.argv[2]));
const dir = process.argv[3];
const kind = (f) => f.replace(/^\d+__/, '').replace(/__.*$/, '').replace(/\.json$/, '');
let bad = 0, n = 0;
for (const f of fs.readdirSync(dir).filter((x) => x.endsWith('.json')).sort()) {
  const body = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
  const spec = f.includes('__error') ? 'error' : kind(f);
  const errs = C.validate(body, spec);
  n++;
  if (errs.length) { bad++; console.log('FAIL ' + f + '\n  ' + errs.slice(0, 6).join('\n  ')); }
}
console.log((bad ? 'FAILED' : 'PASS') + ': ' + (n - bad) + ' of ' + n + ' answers match the contract');
process.exit(bad ? 1 : 0);
