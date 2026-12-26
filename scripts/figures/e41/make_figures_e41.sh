#!/bin/bash
# Figure of E41 into figures/e41/, from the repository root:
#   bash scripts/figures/e41/make_figures_e41.sh > figures/e41/figure_scripts_output.txt
# It reads reports/e41/e41_summary.json and reports/e41/e41_banks.json.
set -e
echo "== python3 scripts/figures/e41/wider_arrays.py"
python3 scripts/figures/e41/wider_arrays.py --out figures/e41
