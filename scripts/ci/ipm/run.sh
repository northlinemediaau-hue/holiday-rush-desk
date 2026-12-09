#!/bin/sh
# Opt-in proof of the IPM module (workflow ipm.yml). Needs the stack from `docker compose up -d` already running and the
# setup container finished. Writes plain-text logs into the folder given as $1 and never stops on a failure.
# If the image already has a working package manager, ours is NOT installed on top of it.
# Otherwise IPM is pinned: release v0.10.11 of https://github.com/intersystems/ipm, file zpm-0.10.11.xml, SHA-256 checked below.
out="${1:-ipm}"
mkdir -p "$out"
IPM_VERSION=0.10.11
IPM_URL="https://github.com/intersystems/ipm/releases/download/v${IPM_VERSION}/zpm-${IPM_VERSION}.xml"
IPM_SHA256=9dcb6a893183e70ad4d128921ef356adece9994c0773bef595de541e7e9599a4
sco() { docker compose exec -T sco "$@"; }
iris_script() { sco iris session IRIS -U SC < "$1"; }

# 00: the state before anything is installed or loaded.
{
  echo "module.xml in the image, first 40 lines:"; sco cat /home/irisowner/app/module.xml | head -40 | cat -n
  echo; echo "ls -la of the app folder:"; sco ls -la /home/irisowner/app
  echo; echo "who am I:"; sco id
  echo; echo "mount lines for /home/irisowner:"; sco sh -c 'grep " /home/irisowner" /proc/mounts || echo none'
} > "$out/00-module-xml.txt" 2>&1
iris_script scripts/ci/ipm/ipm-probe.script > "$out/00b-before-install.txt" 2>&1 || true

# 01: install our pinned IPM only when the image has none.
if grep -q "ZPM class present: 1\|IPM class present: 1" "$out/00b-before-install.txt"; then
  echo "SKIPPED: the image already has a package manager (see 00b-before-install.txt). Ours is not installed on top of it." > "$out/01-ipm-install.txt"
else
  { echo "IPM $IPM_VERSION from $IPM_URL"; echo "expected sha256 $IPM_SHA256"; } > "$out/01-ipm-install.txt"
  curl -sSL -o /tmp/zpm.xml "$IPM_URL" >> "$out/01-ipm-install.txt" 2>&1
  got=$(sha256sum /tmp/zpm.xml | cut -d' ' -f1)
  echo "actual   sha256 $got" >> "$out/01-ipm-install.txt"
  if [ "$got" != "$IPM_SHA256" ]; then
    echo "HASH MISMATCH: IPM is not installed" >> "$out/01-ipm-install.txt"
    exit 0
  fi
  docker compose cp /tmp/zpm.xml sco:/tmp/zpm.xml >> "$out/01-ipm-install.txt" 2>&1
  iris_script scripts/ci/ipm/ipm-install.script >> "$out/01-ipm-install.txt" 2>&1 || true
  iris_script scripts/ci/ipm/ipm-probe.script > "$out/01b-after-install.txt" 2>&1 || true
fi

# 02: three load attempts, each in its own file.
iris_script scripts/ci/ipm/ipm-load.script > "$out/02-ipm-load.txt" 2>&1 || true
sco sh -c 'rm -rf /tmp/hrd && cp -r /home/irisowner/app /tmp/hrd && chmod -R a+rwX /tmp/hrd && ls -la /tmp/hrd' > "$out/02b-ipm-load-copy.txt" 2>&1 || true
iris_script scripts/ci/ipm/ipm-load-copy.script >> "$out/02b-ipm-load-copy.txt" 2>&1 || true
iris_script scripts/ci/ipm/ipm-load-mapped.script > "$out/02c-ipm-load-mapped.txt" 2>&1 || true

curl -s -i -u SuperUser:SYS http://localhost:52773/rush/api/meta > "$out/03-page-after-load.txt" 2>&1 || true
iris_script scripts/ci/ipm/ipm-list.script > "$out/04-ipm-list.txt" 2>&1 || true
exit 0
