#!/bin/bash
# Figure of E42.1 into figures/e42_1/, from the repository root:
#   bash scripts/figures/e42_1/make_figures_e42_1.sh > figures/e42_1/figure_scripts_output.txt
# It reads the records of E40 and E42.1 and scripts/colab/e42_1/e42_1_frozen.json.
set -e
echo "== python3 scripts/figures/e42_1/placements_of_the_law.py"
python3 scripts/figures/e42_1/placements_of_the_law.py --out figures/e42_1
