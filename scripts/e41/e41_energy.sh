#!/usr/bin/env bash
# =============================================================================
# e41_energy.sh   (P2R-E41: energy of a netlist of e41_synth.sh for given numbers of protected weights)
#   e41_energy.sh NAME K LM "DIST ..." [flags of e41_stim.py: --early --gaps]
# NAME as written by e41_synth.sh. Steps from scripts/e41/e41_stim.py, function and waveform with Verilator, power
# with OpenSTA at tt, 25 C, 1.80 V, 10 ns: no wires, no clock tree, no glitches, as for E38 before layout.
# Writes reports/e41/power/<name>_<dist>_power.rpt and reports/e41/logs/energy_<name>.log.
# E41_TAG: added to the name of the log. E36_LIB, VERILATOR, STA, E41_WORK as for e41_synth.sh; E41_STAT (default reports/e40/e40_stat.json); E37_WORK holds the record of E37.
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
W=$(realpath "${E41_WORK:-work_e41}"); W37=${E37_WORK:-work_e37}; VERILATOR=${VERILATOR:-verilator}; STA=${STA:-sta}; LIB=${E36_LIB:?set E36_LIB}
N=$1; K=$2; LM=$3; DIST=$4; shift 4; M=$((1 << LM)); T=$W/g_$N; OUT=reports/e41; mkdir -p $OUT/power $OUT/logs
TOP=e41_exact; F=(); if [[ $N = full* ]]; then TOP=e41_full; F=(-DE41_FULL); fi
trap 'rm -rf "${T:?}.d" "${T:?}.vcd" "${T:?}.cells.v"' EXIT
python3 scripts/e36/e36_tools.py cells --lib "$LIB" --out "$T.cells.v" "$W/${N}_net.v" > /dev/null
$VERILATOR --binary --timing -j 1 -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN -Wno-STMTDLY -CFLAGS "-fcoroutines -O1" --trace --trace-underscore \
  --timescale 1ns/1ps --top-module tb_e41_gate --Mdir "$T.d" -o sim -DE41_K="$K" -DE41_LM="$LM" "${F[@]}" rtl/e41/tb/tb_e41_gate.v "$W/${N}_net.v" "$T.cells.v" > "$T.build.log" 2>&1 \
  || { grep -m3 Error "$T.build.log"; exit 1; }
for D in $DIST; do
  python3 -B scripts/e41/e41_stim.py --k "$K" --m $M --dist "$D" --steps "${E41_STEPS:-200}" --rec "$W37/st_A_5_in.txt" --stat "${E41_STAT:-reports/e40/e40_stat.json}" --out "$T" "$@"
  (ulimit -f 2500000; "$T.d/sim" "+steps=${T}_steps.txt" "+mem=${T}_mem.hex" "+vcd=$T.vcd" | grep -E "E41|RESULT")
  E36_LIB="$LIB" E36_NET="$W/${N}_sta.v" E36_TOP=$TOP E36_SCOPE=tb_e41_gate/DUT E36_VCD="$T.vcd" E36_REP=$OUT/power/${N}_$D $STA -exit -no_splash scripts/e36/e36_power.tcl > "$T.sta.log" 2>&1
  rm "$T.vcd" "${T}_steps.txt" "${T}_mem.hex"
  echo "$N $D $(grep '^Total' "$OUT/power/${N}_${D}_power.rpt") unannotated $(awk '/^unannotated/{print $2}' "$OUT/power/${N}_${D}_annotation.rpt")"
done 2>&1 | tee "$OUT/logs/energy_$N${E41_TAG:-}.log"
