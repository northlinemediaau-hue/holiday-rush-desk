#!/bin/sh
# Push a folder of plain-text logs to the branch ci-logs of this repository, using the workflow's own token.
# usage: push_logs.sh <folder> <label>        needs env GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID
set -e
src="$1"; label="$2"
# The folder is given relative to the repository; make it absolute before we change directory below.
src="$(cd "$src" && pwd)"
work=$(mktemp -d)
url="https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"
if git clone --quiet --depth 1 --branch ci-logs "$url" "$work" 2>/dev/null; then :; else
  mkdir -p "$work" && cd "$work" && git init --quiet -b ci-logs && git remote add origin "$url"
fi
cd "$work"
git config user.name "github-actions"
git config user.email "github-actions@users.noreply.github.com"
dest="$label/run-${GITHUB_RUN_ID:-local}"
mkdir -p "$dest"
cp -r "$src"/. "$dest"/
git add -A
git commit --quiet -m "logs: $label run ${GITHUB_RUN_ID:-local}" || exit 0
# Two runs can push at the same time. Rebase on what is there and try again, up to 3 times.
n=0
until git push --quiet origin ci-logs; do
  n=$((n + 1))
  [ "$n" -ge 3 ] && { echo "push failed 3 times"; exit 1; }
  git pull --quiet --rebase origin ci-logs || true
  sleep 3
done
echo "pushed to branch ci-logs: $dest"
