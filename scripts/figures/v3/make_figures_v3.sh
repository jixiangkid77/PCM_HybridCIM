#!/bin/bash
# Figures 1, 3, 4, 5, 9 and 12 of the third figure set into figures/v3/, from the repository root:
#   bash scripts/figures/v3/make_figures_v3.sh > figures/v3/figure_scripts_output.txt
# Each script is the figures/v2 script (for figure 5, the figure 5 function of scripts/figures/v1/fig_diagrams.py) with
# the label or legend changes named in its docstring; figures 2, 10 and 11 stay in figures/v2 and figures 6 to 8 in figures/v1.
set -e
run() { echo "== python3 scripts/figures/v3/$*"; python3 scripts/figures/v3/"$@"; }
run fig01_bypass.py --out figures/v3
run fig_diagrams_v3.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/v3
run fig05_studies.py --out figures/v3
run fig09_rom.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/v3
run fig12_stuck_set.py --reports reports --out figures/v3
