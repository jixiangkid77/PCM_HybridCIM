#!/bin/bash
# Figure of E44 into figures/e44/, from the repository root:
#   bash scripts/figures/e44/make_figures_e44.sh > figures/e44/figure_scripts_output.txt
# It reads reports/e44/analysis/e44_summary.json.
set -e
echo "== python3 scripts/figures/e44/converters_on_resnet50.py"
python3 scripts/figures/e44/converters_on_resnet50.py --out figures/e44
