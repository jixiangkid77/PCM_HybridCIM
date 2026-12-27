#!/usr/bin/env bash
# =============================================================================
# e41_run.sh   (P2R-E41: the exact path for arrays of 25, 64, 128 and 256 rows)
# Steps, in this order (all runs them one after the other):
#   rtl      the path and its all-digital counterpart against sums formed in the bench, 20,000 steps each at full
#            pace, banks with the access time of the slow corner, for every version used below  -> logs/rtl.txt
#   control  the same bench on five altered copies of the path, each of which it has to reject  -> logs/control.txt
#   banks    banks needed with the placements of E40 (E41_STAT, default reports/e40/e40_stat.json) -> e41_banks.txt, .json
#   synth    area and longest paths (scripts/e41/e41_synth.sh)                                  -> syn/
#   energy   activity and power (scripts/e41/e41_energy.sh)                                     -> power/, logs/
#   law      banks, activity and power with the placements of the drift law (reports/e42_1/e42_1_stat.json, by e41_law_stat.py)
#   summary  scripts/e41/e41_summary.py                                                         -> e41_summary.txt, .json
# Usage (from the repository root)
#   E36_LIB=<sky130_fd_sc_hd__tt_025C_1v80.lib> E37_WORK=<work folder of E37> bash scripts/e41/e41_run.sh all
# First: scripts/e37/e37_run.sh tables (the record of the activations). Tools: YOSYS, VERILATOR, STA (OpenSTA), python3 with numpy.
#   E41_WORK: work folder (default work_e41); E41_JOBS: runs side by side in synth and energy (default 2; with 8 GB of
#   memory 1, since the netlists of 256 rows take up to 4 GB each to compile).
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
export E41_WORK=${E41_WORK:-work_e41} E41_STAT=${E41_STAT:-reports/e40/e40_stat.json}; W=$E41_WORK; OUT=reports/e41; VERILATOR=${VERILATOR:-verilator}; J=${E41_JOBS:-2}
mkdir -p "$W" $OUT/logs
# rows K, log2 of the banks, selection by network (1) or comparison (0), end with the last row, store with gaps, number from the map
PATHS="25 3 0 0 0 0
25 3 1 0 0 0
25 2 1 1 0 0
64 4 0 0 1 0
64 4 1 0 1 0
64 5 1 0 0 0
64 3 1 1 0 0
128 5 0 0 1 1
128 5 1 0 1 1
128 6 1 0 0 1
128 4 1 1 0 1
256 6 1 0 1 1
256 7 1 0 0 1
256 5 1 1 0 1"
FULL="25 3
64 4
128 5
256 6"
bench() {   # bench <top> <source of the path> <defines ...>
  local top=$1 src=$2 d="$W/bench"; shift 2
  $VERILATOR --binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style -CFLAGS -fcoroutines -O3 "$@" --top-module "$top" --Mdir "$d" -o sim "rtl/e41/tb/$top.v" "$src" rtl/e41/e41_full.v > "$d.log" 2>&1 \
    || { grep -m5 Error "$d.log"; exit 1; }
  "$d/sim" | grep -E "^E41|^RESULT"; rm -r "$d"
}
one() { bench tb_e41_exact "$1" -DE41_K="$2" -DE41_LM="$3" -DE41_SEL="$4" -DE41_EARLY="$5" -DE41_GAPS="$6" -DE41_NUM="$7" -DE41_PACE="$8" < /dev/null; }
rtl() {      # with the end after the last row also as fast as the path allows
  { while read -r K LM S E G U; do one rtl/e41/e41_exact.v "$K" "$LM" "$S" "$E" "$G" "$U" 10; if [ "$E" = 1 ]; then one rtl/e41/e41_exact.v "$K" "$LM" "$S" "$E" "$G" "$U" 4; fi; done <<< "$PATHS"
    while read -r K LM; do bench tb_e41_full rtl/e41/e41_exact.v -DE41_K="$K" -DE41_LM="$LM" < /dev/null; done <<< "$FULL"; } | tee $OUT/logs/rtl.txt
  if grep -q "RESULT: FAIL" $OUT/logs/rtl.txt; then echo "a check failed" >&2; exit 1; fi
}
control() {
  local n=0 F="$W/altered.v" old new
  { while IFS='|' read -r what old new cfg; do
      python3 - "$old" "$new" "$F" <<'X'
import sys
s = open("rtl/e41/e41_exact.v").read(); a, b, f = sys.argv[1:]
assert s.count(a) == 1, (a, s.count(a)); open(f, "w").write(s.replace(a, b))
X
      # shellcheck disable=SC2086
      echo "$what: $(one "$F" $cfg | tr '\n' ' ')"
    done <<'X'
a row is read one cycle later|if (t[2*c] && c + 1 < R) rd = 1'b1;|if (t[2*c+1] && c + 1 < R) rd = 1'b1;|128 5 1 0 1 1 10
the step ends one row too early|wire        last = ld && (stop <= rows * M);|wire        last = ld && (stop <= rows * M + M);|128 4 1 1 0 1 10
the sum is not started anew|if (go) first <= 1'b1;|if (!rst_n) first <= 1'b1;|25 3 1 0 0 0 10
the network moves by the high bits first|wire here = ~m[d][k][d];|wire here = ~m[d][k][D-1-d];|64 4 1 0 1 0 10
the first bank is left out of the rotation|assign rot[l+1][8*c +: 8] = off[l] ?|assign rot[l+1][8*c +: 8] = 1'b0 ?|64 5 1 0 0 0 10
X
  } | tee $OUT/logs/control.txt
  n=$(grep -c "RESULT: FAIL" $OUT/logs/control.txt); echo "$n of 5 altered copies rejected" | tee -a $OUT/logs/control.txt; [ "$n" = 5 ]
}
banks() { python3 -B scripts/e41/e41_banks.py --stat "$E41_STAT" --out $OUT/e41_banks > /dev/null; echo "$OUT/e41_banks.txt"; }
synth() {
  bash scripts/e41/e41_synth.sh dot4; bash scripts/e41/e41_synth.sh dot8
  { while read -r l; do echo "path $l"; done <<< "$PATHS"; while read -r l; do echo "full $l"; done <<< "$FULL"; } | xargs -P "$J" -L 1 bash scripts/e41/e41_synth.sh
}
energy() {
  xargs -P "$J" -L 1 bash scripts/e41/e41_energy.sh <<'X'
path_k25_m8_cmp 25 3 "lenet la5"
path_k25_m8_net 25 3 "lenet la5 gm5 mx5 gm10 gm20 la20 all"
full_k25_m8 25 3 "full"
path_k25_m4_net_early 25 2 "la5 gm5 gm10" --early --gaps
full_k64_m16 64 4 "full"
path_k64_m16_net_gaps 64 4 "la5 gm5 mx5 gm10 gm20 la20 all" --gaps
path_k64_m16_cmp_gaps 64 4 "la5" --gaps
path_k64_m8_net_early 64 3 "la5 gm5 gm10" --early --gaps
full_k128_m32 128 5 "full"
path_k128_m32_net_gaps 128 5 "la5 gm5 mx5 gm10 gm20 la20 all" --gaps
path_k128_m16_net_early 128 4 "la5 gm5 gm10" --early --gaps
full_k256_m64 256 6 "full"
path_k256_m64_net_gaps 256 6 "la5 gm5 mx5 gm10 gm20 la20 all" --gaps
path_k256_m32_net_early 256 5 "la5 gm5 gm10" --early --gaps
X
}
law() {        # the placements of the drift law (E42.1), counted by e41_law_stat.py
  export E41_STAT=reports/e42_1/e42_1_stat.json E41_TAG=_law
  python3 -B scripts/e41/e41_banks.py --stat "$E41_STAT" --out $OUT/e41_banks_law > /dev/null
  xargs -P "$J" -L 1 bash scripts/e41/e41_energy.sh <<'X'
path_k25_m8_net 25 3 "hb5 hr5 la10 hb10 hr10 hb20 hr20"
path_k64_m16_net_gaps 64 4 "hb5 hr5 la10 hb10 hr10 hb20 hr20" --gaps
path_k128_m32_net_gaps 128 5 "hb5 hr5 la10 hb10 hr10 hb20 hr20" --gaps
path_k256_m64_net_gaps 256 6 "hb5 hr5 la10 hb10 hr10 hb20 hr20" --gaps
X
}
summary() { python3 -B scripts/e41/e41_summary.py; }
case ${1:-} in
  rtl|control|banks|synth|energy|law|summary) "$1" ;;
  all) for s in rtl control banks synth energy law summary; do "$s"; done ;;
  *) sed -n 2,20p "$0"; exit 1 ;;
esac
