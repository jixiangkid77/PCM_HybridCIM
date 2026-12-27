#!/bin/bash
# Figure of E42.2 into figures/e42_2/, from the repository root:
#   bash scripts/figures/e42_2/make_figures_e42_2.sh > figures/e42_2/figure_scripts_output.txt
# It reads the records of E42.2 and their analysis.
set -e
echo "== python3 scripts/figures/e42_2/new_seeds.py"
python3 scripts/figures/e42_2/new_seeds.py --out figures/e42_2
