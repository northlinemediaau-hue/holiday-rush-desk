#!/bin/sh
# Opt-in proof of the IPM module (workflow ipm.yml). Needs the stack from `docker compose up -d` already running and the
# setup container finished. Writes plain-text logs into the folder given as $1 and never stops on a failure.
# IPM is pinned: release v0.10.11 of https://github.com/intersystems/ipm, file zpm-0.10.11.xml, SHA-256 checked below.
out="${1:-ipm}"
mkdir -p "$out"
IPM_VERSION=0.10.11
IPM_URL="https://github.com/intersystems/ipm/releases/download/v${IPM_VERSION}/zpm-${IPM_VERSION}.xml"
IPM_SHA256=9dcb6a893183e70ad4d128921ef356adece9994c0773bef595de541e7e9599a4

{ echo "IPM $IPM_VERSION from $IPM_URL"; echo "expected sha256 $IPM_SHA256"; } > "$out/01-ipm-install.txt"
curl -sSL -o /tmp/zpm.xml "$IPM_URL" >> "$out/01-ipm-install.txt" 2>&1
got=$(sha256sum /tmp/zpm.xml | cut -d' ' -f1)
echo "actual   sha256 $got" >> "$out/01-ipm-install.txt"
if [ "$got" != "$IPM_SHA256" ]; then
  echo "HASH MISMATCH: IPM is not installed" >> "$out/01-ipm-install.txt"
  exit 0
fi
# The first 40 lines of the file IPM is about to load, with line numbers (the error messages name a line and an offset).
{ echo "module.xml in the image, first 40 lines:"; docker compose exec -T sco cat /home/irisowner/app/module.xml | head -40 | cat -n; } > "$out/00-module-xml.txt" 2>&1
docker compose cp /tmp/zpm.xml sco:/tmp/zpm.xml >> "$out/01-ipm-install.txt" 2>&1
docker compose exec -T sco iris session IRIS -U SC < scripts/ci/ipm/ipm-install.script >> "$out/01-ipm-install.txt" 2>&1 || true
docker compose exec -T sco iris session IRIS -U SC < scripts/ci/ipm/ipm-load.script > "$out/02-ipm-load.txt" 2>&1 || true
docker compose exec -T sco iris session IRIS -U SC < scripts/ci/ipm/ipm-list.script > "$out/04-ipm-list.txt" 2>&1 || true
curl -s -i -u SuperUser:SYS http://localhost:52773/rush/api/meta > "$out/03-page-after-load.txt" 2>&1 || true
exit 0
