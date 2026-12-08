#!/bin/sh
# Wait for the product to answer through the web gateway. Prints how long it took.
# usage: wait_ready.sh [seconds]     (default 1500, that is 25 minutes)
limit="${1:-1500}"
start=$(date +%s)
while [ $(( $(date +%s) - start )) -lt "$limit" ]; do
  code=$(curl -s -o /dev/null -w "%{http_code}" -u SuperUser:SYS http://localhost:52773/api/SC/scdata/v1/backend-version || echo 000)
  echo "$(( $(date +%s) - start ))s: HTTP $code"
  [ "$code" = "200" ] && exit 0
  sleep 10
done
exit 1
