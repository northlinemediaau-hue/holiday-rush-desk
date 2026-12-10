#!/bin/bash
# Opt-in controlled experiment (workflow bugrepro.yml). Needs the stack from `docker compose up -d` already running and the
# setup container finished (cube RushSupplierDelivery built). Registers four copies of product/kpi/RushSupplierOnTimeCommitted.json
# in which ONLY name, label and deepseeKpiSpec.kpiMeasure differ, then reads the values of each. Non-200 answers are results, not errors.
# usage: bash scripts/ci/bugrepro/run.sh [folder]      writes <folder>/bugrepro.txt and the raw request and response files.
# Exit code: 0 normally; 1 only when the stack did not answer or the control variant A did not answer 200 twice (register and values).
out="${1:-bugrepro}"
mkdir -p "$out"
B="${RUSH_BASE:-http://localhost:52773}"
AUTH="SuperUser:SYS"
DEFS="/api/SC/scbi/v1/kpi/definitions"
VALS="/api/SC/scbi/v1/kpi/values/"
SRC="product/kpi/RushSupplierOnTimeCommitted.json"
rep="$out/bugrepro.txt"
rc=0

if ! sh scripts/ci/wait_ready.sh 300 > "$out/00-wait-ready.txt" 2>&1; then
  echo "STACK DID NOT COME UP, see 00-wait-ready.txt" | tee "$rep"
  exit 1
fi

# The real KPI must answer 200 before the experiment means anything.
real=$(curl -s -S -u "$AUTH" -o "$out/00-real-values.json" -w '%{http_code}' "$B${VALS}RushSupplierOnTimeCommitted" 2> "$out/00-real-values.err")
echo "real KPI RushSupplierOnTimeCommitted values: HTTP $real" > "$out/00-real-status.txt"

# Product version line, same method as scripts/ci/ipm/run.sh (iris session in the sco container). Skipped text if it fails.
zv=$(docker compose exec -T sco iris session IRIS -U SC < scripts/ci/bugrepro/zversion.script 2>&1 | grep -i "IRIS for\|Cache for" | head -1)
[ -n "$zv" ] || zv="not available (iris session gave no version line)"

image=$(grep -m1 '^FROM ' Dockerfile | cut -d' ' -f2)

{
  echo "bugrepro: one variable changed (deepseeKpiSpec.kpiMeasure), everything else copied from $SRC"
  echo "date (UTC):    $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "image (Dockerfile FROM): $image"
  echo "product version (\$ZVERSION): $zv"
  echo "real KPI RushSupplierOnTimeCommitted values: HTTP $real"
  echo
} > "$rep"

names=(RushReproA RushReproB RushReproC RushReproD)
measures=('%COUNT' '[MEASURES].[%COUNT]' '[Measures].[%COUNT]' 'NoSuchMeasure')
reg=(); val=()
a_ok=1

for i in 0 1 2 3; do
  n="${names[$i]}"; m="${measures[$i]}"
  # Build the request from the real definition; only these three fields change.
  python3 - "$SRC" "$n" "$m" "$out/$n-request.json" <<'PY'
import json, sys
src, name, measure, dest = sys.argv[1:5]
d = json.load(open(src, encoding="utf-8"))
d["name"] = name
d["label"] = "bugrepro " + name
d["deepseeKpiSpec"]["kpiMeasure"] = measure
with open(dest, "w", encoding="utf-8", newline="\n") as f:
    json.dump(d, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY
  r=$(curl -s -S -u "$AUTH" -X POST -H 'Content-Type: application/json' --data-binary "@$out/$n-request.json" \
        -o "$out/$n-register-response.txt" -w '%{http_code}' "$B$DEFS" 2> "$out/$n-register.err")
  v=$(curl -s -S -u "$AUTH" -o "$out/$n-values-response.txt" -w '%{http_code}' "$B$VALS$n" 2> "$out/$n-values.err")
  reg[$i]="${r:-000}"; val[$i]="${v:-000}"
  {
    echo "=== $n   kpiMeasure: $m ==="
    echo "--- request JSON (POST $DEFS) ---"; cat "$out/$n-request.json"
    echo "--- registration: HTTP ${reg[$i]} ---"; cat "$out/$n-register-response.txt"; cat "$out/$n-register.err"; echo
    echo "--- values (GET ${VALS}$n): HTTP ${val[$i]} ---"; cat "$out/$n-values-response.txt"; cat "$out/$n-values.err"; echo
    echo
  } >> "$rep"
done

{
  echo "=== curl commands used (run from the repository root, stack on $B) ==="
  echo "# build the four request files: copy $SRC and change only name, label and deepseeKpiSpec.kpiMeasure"
  for i in 0 1 2 3; do
    n="${names[$i]}"
    echo "curl -s -S -u $AUTH -X POST -H 'Content-Type: application/json' --data-binary @$n-request.json -o $n-register-response.txt -w '%{http_code}' $B$DEFS"
    echo "curl -s -S -u $AUTH -o $n-values-response.txt -w '%{http_code}' $B$VALS$n"
  done
  echo
  echo "=== summary ==="
  printf '%-12s %-24s %-14s %s\n' variant kpiMeasure registration values
  for i in 0 1 2 3; do
    printf '%-12s %-24s %-14s %s\n' "${names[$i]}" "${measures[$i]}" "${reg[$i]}" "${val[$i]}"
  done
} >> "$rep"

cat "$rep"
[ "$real" = "200" ] || { echo "real KPI did not answer 200"; rc=1; }
[ "${reg[0]}" = "200" ] && [ "${val[0]}" = "200" ] || { echo "control variant A did not answer 200"; rc=1; }
exit $rc
