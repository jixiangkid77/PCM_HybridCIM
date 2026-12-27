#!/bin/bash
# Figure of E43 into figures/e43/, from the repository root:
#   bash scripts/figures/e43/make_figures_e43.sh > figures/e43/figure_scripts_output.txt
# It reads reports/e43/e43_summary.json.
set -e
echo "== python3 scripts/figures/e43/law_on_the_accelerator.py"
python3 scripts/figures/e43/law_on_the_accelerator.py --out figures/e43
