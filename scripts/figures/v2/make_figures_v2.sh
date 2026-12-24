#!/bin/bash
# Figures 1 to 4 and 9 to 12 of the second figure set into figures/v2/, from the repository root:
#   bash scripts/figures/v2/make_figures_v2.sh > figures/v2/figure_scripts_output.txt
# Figures 5 to 8 of this set are figures/v1/fig05_studies, fig06_accuracy, fig07_latency and fig08_rom_race
# (scripts/figures/v1/make_figures.sh). Most scripts print the numbers they draw; a header line is printed before each.
set -e
run() { echo "== python3 scripts/figures/v2/$*"; python3 scripts/figures/v2/"$@"; }
run fig01_bypass.py --out figures/v2
run fig_diagrams_v2.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/v2
run fig09_rom.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/v2
run fig10_sram.py --paper2 . --out figures/v2
run fig11_cost.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/v2
run fig12_stuck_set.py --reports reports --out figures/v2
