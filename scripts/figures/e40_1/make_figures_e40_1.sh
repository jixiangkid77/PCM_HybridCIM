#!/bin/bash
# Figure of E40.1 into figures/e40_1/, from the repository root:
#   bash scripts/figures/e40_1/make_figures_e40_1.sh > figures/e40_1/figure_scripts_output.txt
# It reads reports/e40_1/analysis/e40_1_summary.json (scripts/colab/e40_1/e40_1_analyze.py).
set -e
echo "== python3 scripts/figures/e40_1/placement_reads.py"
python3 scripts/figures/e40_1/placement_reads.py --out figures/e40_1
