#!/usr/bin/env bash
# P2R-E9.5: energy and area with the address map of E9, on top of E10.2b.
# Run from the repository root:   bash scripts/e9/e9_5_recost.sh
#   0. the files of this step against rtl/e9/manifests/e9_5_manifest.md5
#   1. reports/e8_6/e8_6_summary.json, which E10.2b reads
#   2. scripts/e10/e10_2b_recost.py -> reports/e10/e10_2b   (25 SRAM banks, no conv1 cache)
#   3. scripts/e9/e9_5_recost.py   -> reports/e9/e9_5      (the address map of E9: D_ROM, AMU, areas, figure data)
# Nothing is simulated; a few seconds. Stops at the first step that fails.
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
E86_MD5=fa1f8e3fa9a5a1774121e070abe1aaf7
LOG=reports/e9/logs/e9_5_recost.log
mkdir -p reports/e9/logs
exec > >(tee "$LOG") 2>&1

echo "P2R-E9.5 recost, $(date '+%Y-%m-%d %H:%M:%S')"

echo "==== 0. files of this step"
if ! md5sum -c rtl/e9/manifests/e9_5_manifest.md5; then
  echo "STOP: a file of this step differs from rtl/e9/manifests/e9_5_manifest.md5"
  exit 1
fi

echo "==== 1. reports/e8_6/e8_6_summary.json"
if [ ! -f reports/e8_6/e8_6_summary.json ]; then
  echo "STOP: reports/e8_6/e8_6_summary.json is missing (scripts/e8/cost/e8_6_summary.py)"
  exit 1
fi
got=$(md5sum reports/e8_6/e8_6_summary.json | cut -d' ' -f1)
echo "e8_6_summary.json $got (expected $E86_MD5)"
if [ "$got" != "$E86_MD5" ]; then
  echo "STOP: reports/e8_6/e8_6_summary.json is not the summary of E8.6"
  exit 1
fi

echo "==== 2. E10.2b: 25 SRAM banks, no conv1 cache"
if ! python3 scripts/e10/e10_2b_recost.py --paper2 . --out reports/e10/e10_2b; then
  echo "STOP: E10.2b did not pass its checks"
  exit 1
fi

echo "==== 3. E9.5: the address map of E9"
if ! python3 scripts/e9/e9_5_recost.py --paper2 . --out reports/e9/e9_5; then
  echo "STOP: E9.5 did not pass its checks"
  exit 1
fi

echo "E9.5: all checks pass"
