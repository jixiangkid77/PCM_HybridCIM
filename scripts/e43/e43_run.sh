#!/usr/bin/env bash
# =============================================================================
# e43_run.sh   (E43: the placements of the drift law on the accelerator)
#
# The final design of E38 with the protected weights that the law chooses for LeNet-5 (reports/e43/placements.json, written
# by scripts/e43/e43_law.py harm), next to the layer-aware allocation. Same checks as in E39: the path alone at RTL, on the
# netlist and on the routed netlist, its power, and the accelerator with 100 MNIST test images per model.
# Usage (from the repository root)
#   E36_LIB=<path of sky130_fd_sc_hd__tt_025C_1v80.lib> bash scripts/e43/e43_run.sh [tables|paths|full|all]
# First and tools: as for scripts/e39/e39_run.sh. The simulators that it has built in E39_WORK are used again if they are there.
# Results: reports/e43/logs, power, alloc.txt, steps.txt
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
export E39_WORK=${E39_WORK:-work_e39} E39_OUT=reports/e43 E39_TOOL=scripts/e43/e43_tools.py E39_FITS="la5 hb5 hr5 gm5" E39_LARGE=""
export E39_FINAL=${E43_PLACES:-$E39_FITS}
R="bash scripts/e39/e39_run.sh"; MODELS=${E39_MODELS:-A B}
side() { local M a; for M in $MODELS; do for a in $E39_FINAL; do echo "$M $a"; done; done | xargs -P "${E39_JOBS:-2}" -L 1 $R "$1"; }
tables() { $R tables; }
paths() {
  if [ ! -x "$E39_WORK/v_final/sim" ] || [ ! -x "$E39_WORK/vo_routed/sim" ]; then $R build_paths; fi
  side one | tee reports/e43/logs/paths.txt
  if grep -v " 6 of 6 runs pass" reports/e43/logs/paths.txt; then echo "a run failed" >&2; exit 1; fi
}
full() {
  python3 -B scripts/e34/e34_tools.py goldens --paper2 . --work "$E39_WORK/images" --n 100 | tail -1
  if [ ! -x "$E39_WORK/f_final_A/sim" ] || [ ! -x "$E39_WORK/f_final_B/sim" ]; then $R build_full; fi
  side infer | tee reports/e43/logs/full.txt
  if grep -v ": 100 of 100 inferences" reports/e43/logs/full.txt; then echo "an inference failed" >&2; exit 1; fi
}
case ${1:-all} in
  tables|paths|full) "$1" ;;
  all) tables; paths; full ;;
  *) sed -n 2,14p "$0"; exit 1 ;;
esac
