#!/bin/sh
# Copies the dashboard page from the sibling folder ui-prototype into ui/ and points it at this service.
# Only needed when the prototype changes. ui/ is committed, so judges never run this.
set -e
cd "$(dirname "$0")/.."
cp -r ../ui-prototype/. ui/
sed -i 's|USE_MOCK: true,|USE_MOCK: false,|; s|API_BASE: "/api", |API_BASE: "/rush/api",|' ui/app.js
grep -n "USE_MOCK\|API_BASE:" ui/app.js | head -3
# The prototype's own tests assume mock mode, so only the contract file is kept (our tests use it).
rm -f ui/tests/logic.test.js ui/tests/mock.test.js ui/tests/static.test.js
# The "Data health" section (idea DPI-I-772) lives in ui/data-health.js, which cp does not remove. The prototype's
# index.html does not load it, so add the script tag again (once).
grep -q data-health.js ui/index.html || sed -i 's|^<script src="app.js" charset="utf-8" defer></script>|&\n<script src="data-health.js" charset="utf-8" defer></script>|' ui/index.html
grep -n "data-health" ui/index.html | head -1
# The copy above also overwrote ui/API-CONTRACT.md and ui/tests/contract-spec.js. Both carry the health_errors answer
# (GET /api/health/errors). If the prototype's copies do not, put the section and the spec back (git diff ui/ shows it).
grep -q health_errors ui/tests/contract-spec.js || echo "WARNING: ui/tests/contract-spec.js has no health_errors spec; restore it from git"
