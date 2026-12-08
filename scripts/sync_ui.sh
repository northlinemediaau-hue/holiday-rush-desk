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
