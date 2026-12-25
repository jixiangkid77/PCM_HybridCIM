#!/bin/bash
# Figures of E39 into figures/e39/, from the repository root:
#   bash scripts/figures/e39/make_figures_e39.sh > figures/e39/figure_scripts_output.txt
# They read reports/analysis/layer_limit.json and reports/e39/e39_summary.json.
set -e
OUT=figures/e39
for f in protection_need placements; do
  echo "== python3 scripts/figures/e39/$f.py"
  python3 scripts/figures/e39/$f.py --out "$OUT"
done
