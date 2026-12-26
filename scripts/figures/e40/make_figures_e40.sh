#!/bin/bash
# Figure of E40 into figures/e40/, from the repository root:
#   bash scripts/figures/e40/make_figures_e40.sh > figures/e40/figure_scripts_output.txt
# It reads reports/analysis/protected_reads.json (scripts/analysis/protected_reads.py).
set -e
echo "== python3 scripts/figures/e40/placement_cost.py"
python3 scripts/figures/e40/placement_cost.py --out figures/e40
