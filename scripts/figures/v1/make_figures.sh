#!/bin/bash
# Figures 1 to 14 into figures/v1/, from the repository root:
#   bash scripts/figures/v1/make_figures.sh > figures/v1/figure_scripts_output.txt
# Most scripts print the numbers they draw; a header line is printed before each script.
set -e
run() { echo "== python3 scripts/figures/v1/$*"; python3 scripts/figures/v1/"$@"; }
run fig01_concept.py --out figures/v1
run fig_diagrams.py --out figures/v1
run fig06_accuracy.py --paper2 . --out figures/v1
run fig07_latency.py --paper2 . --out figures/v1
run fig08_rom_race.py --paper2 . --out figures/v1
run fig09_rom_margin.py --paper2 . --out figures/v1
run fig10_rom_static.py --paper2 . --out figures/v1
run fig11_conditions.py --paper2 . --out figures/v1
run fig12_sram.py --paper2 . --out figures/v1
run e8_6_figures.py --out figures/v1
