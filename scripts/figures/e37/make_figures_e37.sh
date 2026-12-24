#!/bin/bash
# Figures 1, 2, 6 and 7 of the final design into figures/e37/, from the repository root:
#   bash scripts/figures/e37/make_figures_e37.sh > figures/e37/figure_scripts_output.txt
# Figures 6 and 7 read reports/e37/e37_summary.json. Every figure is drawn at its printed size
# (one column 3.5 in, page width 7.16 in); a header line is printed before each script.
set -e
OUT=figures/e37
for f in fig1_concept fig2_map_path fig6_sram fig7_cost; do
  echo "== python3 scripts/figures/e37/$f.py"
  python3 scripts/figures/e37/$f.py --out "$OUT"
done
