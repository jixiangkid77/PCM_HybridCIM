#!/bin/bash
# Figures 2, 7 and 9 of the final design into figures/e38/, from the repository root:
#   bash scripts/figures/e38/make_figures_e38.sh > figures/e38/figure_scripts_output.txt
# Figures 7 and 9 read reports/e38. A header line is printed before each script.
set -e
OUT=figures/e38
for f in fig2_map_path fig7_cost fig9_layout; do
  echo "== python3 scripts/figures/e38/$f.py"
  python3 scripts/figures/e38/$f.py --out "$OUT"
done
