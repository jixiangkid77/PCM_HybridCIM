#!/bin/bash
# Figures 1 to 7 of the short figure set into figures/short/, from the repository root:
#   bash scripts/figures/short/make_figures_short.sh > figures/short/figure_scripts_output.txt
# Every figure is drawn at its printed size (one column 3.5 in, page width 7.16 in);
# most scripts print the numbers they draw; a header line is printed before each script.
set -e
run() { echo "== python3 scripts/figures/short/$*"; python3 scripts/figures/short/"$@"; }
run fig1_concept.py --out figures/short
run fig2_amu.py --out figures/short
run fig3_accuracy.py --paper2 . --out figures/short
run fig4_rom_race.py --paper2 . --out figures/short
run fig5_rom_margin.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/short
run fig6_sram.py --paper2 . --out figures/short
run fig7_cost.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/short
