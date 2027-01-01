#!/usr/bin/env bash
# Runs several test scripts at the same time, prints each output whole, and fails when any of them failed.
set -uo pipefail
[ $# -gt 0 ] || { echo "Usage: bash side-by-side.sh TEST.sh [TEST.sh ...]" >&2; exit 2; }
logs="$(mktemp -d)"; trap 'rm -rf "$logs"' EXIT
pids=()
i=0; for script in "$@"; do
  bash "$script" > "$logs/$i" 2>&1 < /dev/null & pids[i]=$!
  i=$((i+1))
done
failed=0
i=0; for script in "$@"; do
  wait "${pids[i]}"; rc=$?
  echo "=== $script, exit $rc"; cat "$logs/$i"
  [ "$rc" -eq 0 ] || { failed=1; echo "::error::$script failed"; }
  i=$((i+1))
done
exit "$failed"
