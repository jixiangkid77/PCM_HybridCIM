#!/bin/bash
# Figures 1 to 7 of the compact figure set into figures/compact/, from the repository root:
#   bash scripts/figures_compact/make_figures_compact.sh > figures/compact/figure_scripts_output.txt
# Figure 1 is figure 1 of figures/v3 (scripts/figures_v3/fig01_bypass.py), saved under the name of this set;
# figure 2, the word of the address map with the address-map unit, is drawn by this folder's script;
# figures 3 to 7 are drawn by the scripts of scripts/tvlsi. Every figure is drawn at its printed size
# (one column 3.5 in, page width 7.16 in); a header line is printed before each script.
set -e
OUT=figures/compact
run() { echo "== python3 scripts/$*"; python3 scripts/"$@"; }
run figures_v3/fig01_bypass.py --out "$OUT"
mv "$OUT/fig01_bypass.pdf" "$OUT/fig1_concept.pdf"
mv "$OUT/fig01_bypass.png" "$OUT/fig1_concept.png"
echo "renamed fig01_bypass to fig1_concept"
run figures_compact/fig2_map_amu.py --out "$OUT"
run tvlsi/fig3_accuracy.py --paper2 . --out "$OUT"
run tvlsi/fig4_rom_race.py --paper2 . --out "$OUT"
run tvlsi/fig5_rom_margin.py --summary reports/e9/e9_5/e9_5_summary.json --out "$OUT"
run tvlsi/fig6_sram.py --paper2 . --out "$OUT"
run tvlsi/fig7_cost.py --summary reports/e9/e9_5/e9_5_summary.json --out "$OUT"
