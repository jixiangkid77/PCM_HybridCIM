#!/bin/bash
# Figures of E42 into figures/e42/, from the repository root:
#   bash scripts/figures/e42/make_figures_e42.sh > figures/e42/figure_scripts_output.txt
# They read reports/e42, reports/e42_1/analysis/e42_1_law.json (scripts/e42/e42_networks.py) and the records of E32, E40, E40.1 and E42.1.
set -e
echo "== python3 scripts/figures/e42/law_figures.py"
python3 scripts/figures/e42/law_figures.py --out figures/e42
