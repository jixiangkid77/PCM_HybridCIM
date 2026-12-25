#!/bin/bash
# Core figures of the final design into figures/core/, from the repository root:
#   bash scripts/figures/core/make_figures_core.sh > figures/core/figure_scripts_output.txt
# map_word reads reports/e9/e9_5, cost reads reports/e38. A header line is printed before each script.
set -e
OUT=figures/core
for f in diagrams cost; do
  echo "== python3 scripts/figures/core/$f.py --out $OUT"
  python3 scripts/figures/core/$f.py --out "$OUT"
done
