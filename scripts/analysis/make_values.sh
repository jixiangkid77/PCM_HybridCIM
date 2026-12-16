#!/bin/bash
# The analyses of scripts/analysis into reports/analysis/, from the repository root:
#   bash scripts/analysis/make_values.sh
# Each script writes a JSON file; its printout goes to the text file of the same name.
set -e
run() { out=$1; shift; echo "== python3 scripts/analysis/$*" > reports/analysis/$out.txt; python3 scripts/analysis/"$@" >> reports/analysis/$out.txt; }
run map_two_level map_two_level.py --paper2 . --out reports/analysis/map_two_level.json
run channel_capacity channel_capacity.py --paper2 . --out reports/analysis/channel_capacity.json
run e22_values e22_values.py --reports reports --out reports/analysis/e22_values.json
run v84_values v84_values.py --repo . --out reports/analysis/v84_values.json
