#!/usr/bin/env bash
# =============================================================================
# e39_run.sh   (P2R-E39: the final protection path with other allocations)
#
# Does the final design (E38) depend on which weights are protected, or on how many? The same
# circuit is run with other allocations; only the contents of the ROM, of the banks and of the
# crossbar and the first places of the layers change (scripts/e39/e39_tools.py lists them).
#   final circuit     none, la5, un5, rnd5, chan, conv, each, eight: at most 3,200 protected weights
#   wider fields      la20, un20, la50, un50, all: the same sources with a longer count, longer
#                     places and deeper banks (step wide; every changed line in reports/e39/wide.diff)
# Steps
#   tables    contents for every allocation and both models, read back as the hardware does, and the
#             steps of an inference by the number of bank rows that they read
#   wide      the sources with wider fields
#   paths     every allocation and model: the 16,684 steps of a full inference on the path alone
#             (every start in its cycle, every result against that of the accelerator) and 60,000
#             steps with the entries in any order, at RTL; for the final circuit both also on the
#             netlist of the synthesis, with its power at tt, and on the routed netlist
#   controls  contents that do not belong together, on the path alone and in the accelerator: the
#             benches have to fail
#   full      the accelerator with every allocation, E39_N (100) MNIST test images per model, against
#             the golden outputs of every layer, and the cycles in which every layer is written
#   summary   reports/e39/e39_summary.txt and .json
# Usage (from the repository root)
#   E36_LIB=<path of sky130_fd_sc_hd__tt_025C_1v80.lib> bash scripts/e39/e39_run.sh all
# First: scripts/e36/e36_run.sh trace, tables, synth and comb (E36_WORK), scripts/e38/e38_run.sh
#   synth and scripts/e38/e38_layout.sh all (E38_WORK).
# Tools: VERILATOR, STA (OpenSTA), python3. Work folder: E39_WORK (default work_e39).
#   E39_JOBS: runs side by side (default 2). E39_TOOL, E39_FITS, E39_OUT: other allocations with the same steps (scripts/e43/e43_run.sh).
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
abs() { mkdir -p "$1"; (cd "$1" && pwd); }
W=$(abs "${E39_WORK:-work_e39}"); W36=$(abs "${E36_WORK:-work_e36}"); W38=$(abs "${E38_WORK:-work_e38}")
OUT=${E39_OUT:-reports/e39}; S=scripts/e39; E=rtl/e38; E7=rtl/e37; C=$W/contents; TOOL="python3 -B ${E39_TOOL:-$S/e39_tools.py}"
VERILATOR=${VERILATOR:-verilator}; STA=${STA:-sta}; LIB=${E36_LIB:-}
FINAL=${E39_FINAL-"none la5 un5 rnd5 chan conv each eight"}; LARGE=${E39_LARGE-"la20 un20 la50 un50 all"}; MODELS=${E39_MODELS:-A B}
mkdir -p "$C" "$W/wide" "$OUT/logs" "$OUT/power"
VFLAGS=(--binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN -Wno-STMTDLY)
RAND=(-CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique)

is_final() { case " ${E39_FITS:-none la5 un5 rnd5 chan conv each eight} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
src() { if [ "$1" = wide ]; then echo "$W/wide/$(basename "$2")"; else echo "$2"; fi; }      # src <final|wide> <file of E38>
contents() { echo "+base=$C/base_$1_$2.hex +e9_rom=$C/map_$1_$2.hex +bank8=$C/bank8_$1_$2"; }

tables() {
  local M a
  $TOOL alloc | tee $OUT/alloc.txt
  for M in $MODELS; do for a in $FINAL $LARGE; do
    $TOOL tables --out "$C" --model "$M" --alloc "$a"
    $TOOL decode --out "$C" --model "$M" --alloc "$a"
  done; done | tee $OUT/logs/tables.txt
  $TOOL steps --trace "$W36/stim_%_in.txt" > $OUT/steps.txt
}

wide() {
  local f
  $TOOL wide --out "$W/wide"
  for f in "$W"/wide/*.v; do
    diff -U0 "$(ls $E/"$(basename "$f")" $E/tb/"$(basename "$f")" 2>/dev/null)" "$f" | sed -e "s|$W/||" -e '1,2s/\t.*//' || true
  done > $OUT/wide.diff
  echo "$(grep -c '^+[^+]' $OUT/wide.diff) lines differ from the sources of the final design ($OUT/wide.diff)"
}

path_rtl() {   # path_rtl <final|wide>: the sources of the path alone and of its memories
  echo rtl/e8/amu_entry.v $E/e38_cells.v $E/e38_entry.v $E/e38_core.v $E/e38_ahead.v "$(src "$1" $E/e38_map.v)" $E7/e37_count.v $E/e38_mac.v "$(src "$1" $E/e38_exact.v)" \
    $E7/e37_add.v $E/e38_map_top.v "$(src "$1" $E/tb/e38_banks_sim.v)" "$(src "$1" $E/tb/e38_rom_sim.v)"
}
build_paths() {
  local v n
  for v in final wide; do
    n=$(if [ $v = wide ]; then echo 16; else echo 12; fi)
    $VERILATOR "${VFLAGS[@]}" "${RAND[@]}" -DE37_SW="$n" -DE37_CW="$n" -DE37_TOP=e38_map_top -DE37_NB=8 --top-module tb_e37_path --Mdir "$W/v_$v" -o sim \
      $E7/tb/tb_e37_path.v $(path_rtl $v) > "$W/v_$v.build.log" 2>&1
    $VERILATOR "${VFLAGS[@]}" "${RAND[@]}" -DE37_SW="$n" -DE37_CW="$n" -DE38_TOP=e38_map_top --top-module tb_e38_order --Mdir "$W/vo_$v" -o sim \
      "$(src $v $E/tb/tb_e38_order.v)" $(path_rtl $v) > "$W/vo_$v.build.log" 2>&1
  done
  local N=("$W38/map_5_net.v" "$W38/cells_sim.v") P=("$W38/pnr/out/block.v" "$W38/pnr/cells_sim.v" $E/tb/e38_macros_sim.v) T=($E7/tb/tb_e37_path.v $E/tb/e38_banks_sim.v $E/tb/e38_rom_sim.v)
  $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --trace --trace-underscore --timescale 1ns/1ps --top-module tb_e37_path --Mdir "$W/v_net" -o sim \
    -DE37_TOP=e38_map_top -DE37_DUMP=0 "${T[@]}" "${N[@]}" > "$W/v_net.build.log" 2>&1
  $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --timescale 1ns/1ps --top-module tb_e37_path --Mdir "$W/v_routed" -o sim \
    -DE37_TOP=e38_map_top "${T[@]}" "${P[@]}" > "$W/v_routed.build.log" 2>&1
  T[0]=$E/tb/tb_e38_order.v
  $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --timescale 1ns/1ps --top-module tb_e38_order --Mdir "$W/vo_net" -o sim \
    -DE38_TOP=e38_map_top "${T[@]}" "${N[@]}" > "$W/vo_net.build.log" 2>&1
  $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --timescale 1ns/1ps --top-module tb_e38_order --Mdir "$W/vo_routed" -o sim \
    -DE38_TOP=e38_map_top "${T[@]}" "${P[@]}" > "$W/vo_routed.build.log" 2>&1
}

one() {   # one <model> <allocation>
  local M=$1 a=$2 v=wide n L=$OUT/logs/path_$1_$2.log X=$W/st_$1_$2
  if is_final "$a"; then v=final; fi
  $TOOL stim --model "$M" --alloc "$a" --trace "$W36/stim_${M}_in.txt" --sums "$W36/stim_${M}_sum.txt" --results "$W36/cr_$M.txt" --out "$X" | sed 's/ %:/:/' > "$L"
  { echo "RTL:";      "$W/v_$v/sim" "+stim=$X" $(contents "$M" "$a") +verilator+rand+reset+2 2>&1 | grep -E "^E3[789]|^RESULT|^cycle" || true
    echo "RTL, any order:"; "$W/vo_$v/sim" $(contents "$M" "$a") "+ref_rom=$C/map_${M}_$a.hex" "+ref_bank8=$C/bank8_${M}_$a" +verilator+rand+reset+2 2>&1 | grep -E "^E3[789]|^RESULT" || true; } >> "$L"
  if is_final "$a"; then
    { echo "netlist:"; "$W/v_net/sim" "+stim=$X" $(contents "$M" "$a") +power "+vcd=$W/wave_${M}_$a.vcd" 2>&1 | grep -E "^E3[789]|^RESULT|^cycle" || true; } >> "$L"
    E36_LIB="$LIB" E36_NET="$W38/map_5_sta.v" E36_TOP=e38_map_top E36_SCOPE=tb_e37_path/DUT E36_VCD="$W/wave_${M}_$a.vcd" E36_REP=$OUT/power/"${M}_$a" E36_BLOCKS="U_*" \
      "$STA" -exit -no_splash scripts/e36/e36_power.tcl > "$W/${M}_$a.sta.log" 2>&1
    rm -f "$W/wave_${M}_$a.vcd"
    { echo "routed netlist:"; "$W/v_routed/sim" "+stim=$X" $(contents "$M" "$a") 2>&1 | grep -E "^E3[789]|^RESULT|^cycle" || true
      for n in net routed; do
        echo "$([ $n = net ] && echo netlist || echo "routed netlist"), any order:"
        "$W/vo_$n/sim" $(contents "$M" "$a") "+ref_rom=$C/map_${M}_$a.hex" "+ref_bank8=$C/bank8_${M}_$a" 2>&1 | grep -E "^E3[789]|^RESULT" || true
      done; } >> "$L"
  fi
  rm -f "${X}_in.txt" "${X}_res.txt"
  echo "model $M, $a: $(grep -c "^RESULT: PASS" "$L") of $(grep -c ":$" "$L") runs pass; $(grep -E "words read in the banks" "$L" | sed 's/^E37: //')"
}

each() {   # each <function>: over models and allocations, E39_JOBS side by side
  local M a f=$1
  for M in $MODELS; do for a in $FINAL $LARGE; do echo "$M $a"; done; done | xargs -P "${E39_JOBS:-2}" -L 1 bash $S/e39_run.sh "$f"
}

paths() {
  local M a L n bad=
  if [ ! -f "$LIB" ]; then echo "set E36_LIB to sky130_fd_sc_hd__tt_025C_1v80.lib" >&2; exit 1; fi
  build_paths
  each one
  for M in $MODELS; do for a in $FINAL $LARGE; do      # a run that ends without a result counts as failed
    L=$OUT/logs/path_${M}_$a.log; n=$(if is_final "$a"; then echo 6; else echo 2; fi)
    if [ "$(grep -c "^RESULT: PASS" "$L")" != "$n" ] || grep -qE "ERROR|RESULT: FAIL" "$L"; then echo "a run failed: $L" >&2; bad=1; fi
  done; done
  if [ -n "$bad" ]; then exit 1; fi
}

controls() {   # model A: what the benches report when the contents do not belong together
  local X=$W/st_control n x p c D=$W/run_control
  $TOOL stim --model A --alloc un5 --trace "$W36/stim_A_in.txt" --sums "$W36/stim_A_sum.txt" --results "$W36/cr_A.txt" --out "$X" > /dev/null
  python3 - "$C/map_A_un5.hex" "$W/map_one_bit.hex" <<'P'
import sys
v = open(sys.argv[1]).read().split()
i = next(k for k, x in enumerate(v) if int(x, 16) & 0x1ffffff != 0x1ffffff)      # the first entry with a protected weight, a kernel of conv1
w = int(v[i], 16)
v[i] = f"{w | (~w & -~w):010x}"                          # its lowest protected lane is no longer marked
open(sys.argv[2], "w").write("\n".join(v) + "\n")
P
  { echo "contents of un5:"; "$W/v_final/sim" "+stim=$X" $(contents A un5)
    echo "map of la5, banks of un5:"; "$W/v_final/sim" "+stim=$X" "+base=$C/base_A_un5.hex" "+e9_rom=$C/map_A_la5.hex" "+bank8=$C/bank8_A_un5"
    echo "map of un5, banks of la5:"; "$W/v_final/sim" "+stim=$X" "+base=$C/base_A_un5.hex" "+e9_rom=$C/map_A_un5.hex" "+bank8=$C/bank8_A_la5"
    echo "first places of la5:"; "$W/v_final/sim" "+stim=$X" "+base=$C/base_A_la5.hex" "+e9_rom=$C/map_A_un5.hex" "+bank8=$C/bank8_A_un5"
    echo "one assignment bit of the map changed:"; "$W/v_final/sim" "+stim=$X" "+base=$C/base_A_un5.hex" "+e9_rom=$W/map_one_bit.hex" "+bank8=$C/bank8_A_un5"; } 2>&1 \
    | grep -E ":$|results checked|^RESULT" | tee $OUT/logs/controls.txt
  goldens
  if [ ! -x "$W/f_final_A/sim" ]; then build_full; fi
  mkdir -p "$D"
  for n in "accelerator, contents of un5:un5:un5:un5" "accelerator, crossbar of la5:la5:un5:un5" "accelerator, crossbar without vacated cells:none:un5:un5" \
           "accelerator, map and banks of la5:un5:la5:un5" "accelerator, configuration of la5:un5:un5:la5"; do
    IFS=: read -r n x p c <<< "$n"            # cells of the crossbar; map, first places and banks; configuration words
    inputs A "$c" "$D"; image A 001 "$D"
    (cd "$D" && "$W/f_final_A/sim" $(contents A "$p") "+pcm_cells=$C/cells_A_$x.hex" "+pcm_place=$C/place_A_$x.hex" > sim.log 2>&1) || true
    echo "$n:"; echo "$(grep -c "^E39: ERROR" "$D/sim.log" || true) lanes of a step in which the assignment bit and the vacated cell differ"
    grep -E "^RESULT" "$D/sim.log" | head -1 || true
  done | tee $OUT/logs/controls_accelerator.txt
  rm -f "${X}_in.txt" "${X}_res.txt"
  if [ "$(grep -c "RESULT: PASS" $OUT/logs/controls.txt)" != 1 ] || [ "$(grep -c "RESULT: FAIL" $OUT/logs/controls.txt)" != 4 ] || \
     [ "$(grep -c "RESULT: ALL TESTS PASSED" $OUT/logs/controls_accelerator.txt)" != 1 ] || [ "$(grep -c "^RESULT" $OUT/logs/controls_accelerator.txt)" != 5 ]; then
    echo "a control did not behave as it has to" >&2; exit 1; fi
}

goldens() { python3 -B scripts/e34/e34_tools.py goldens --paper2 . --work "$W/images" --n "${E39_N:-100}" | tail -1; }      # golden outputs of the test images
build_full() {
  local v M D
  for v in final wide; do for M in $MODELS; do
    D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT '-DIMG_FILE_STR="run/img.hex"' '-DGOLDEN_DIR="run/golden"'); if [ "$M" = B ]; then D+=(-DMODEL_B); fi
    $VERILATOR "${VFLAGS[@]}" "${RAND[@]}" "${D[@]}" -Irtl/e9 -Irtl/e8 -Irtl/src -y rtl/src -y rtl/e8 +libext+.v --top-module tb_e34_full_inference --Mdir "$W/f_${v}_$M" -o sim \
      rtl/e9/tb/tb_e34_full_inference.v "$(src $v $E/pcm_imc_unit_e38.v)" $E/e38_cells.v $E/e38_entry.v $E/e38_core.v $E/e38_ahead.v "$(src $v $E/e38_map.v)" $E7/e37_count.v $E/e38_mac.v \
      "$(src $v $E/e38_exact.v)" $E7/e37_add.v "$(src $v $E/tb/e38_banks_sim.v)" "$(src $v $E/tb/e38_rom_sim.v)" rtl/e39/tb/e39_crossbar.v > "$W/f_${v}_$M.build.log" 2>&1
  done; done
}
inputs() {   # inputs <model> <allocation> <folder>: the inputs of the accelerator, with the configuration words of the allocation
  local f; mkdir -p "$3/run" "$3/data/rtl_inputs_$1_v3"
  ln -sfn "$ROOT/data/rtl_inputs_common" "$3/data/rtl_inputs_common"
  for f in biases_all.hex rshift_per_layer.hex; do ln -sf "$ROOT/data/rtl_inputs_$1_v3/$f" "$3/data/rtl_inputs_$1_v3/$f"; done
  cp "$C/config_$1_$2.hex" "$3/data/rtl_inputs_$1_v3/layer_config.hex"
}
image() { cp "data/rtl_inputs_$1/images/img_$2.hex" "$3/run/img.hex"; ln -sfn "$W/images/golden/$1/img_$2" "$3/run/golden"; }      # image <model> <number> <folder>
tally() {   # tally <model> <allocation>
  local L=$OUT/logs/full_$1_$2.log
  echo "model $1, $2: $(grep -c "ALL TESTS PASSED" "$L") of $(wc -l < "$L") inferences equal the golden outputs of every layer, last cycle $(grep -oE "complete at cycle [0-9]+" "$L" | grep -oE "[0-9]+" | sort -u | tr '\n' ' ')"
}
infer() {   # infer <model> <allocation>: E39_N images through the accelerator
  local M=$1 a=$2 v=wide i k D=$W/run_$1_$2 L=$OUT/logs/full_$1_$2.log
  if is_final "$a"; then v=final; fi
  inputs "$M" "$a" "$D"
  : > "$L"
  for i in $(seq 1 "${E39_N:-100}"); do
    k=$(printf %03d "$i"); image "$M" "$k" "$D"
    (cd "$D" && "$W/f_${v}_$M/sim" $(contents "$M" "$a") "+pcm_cells=$C/cells_${M}_$a.hex" "+pcm_place=$C/place_${M}_$a.hex" +verilator+rand+reset+2 "+verilator+seed+$i" > sim.log 2>&1) || true
    echo "image $k: $(sed '1,/after reset/d' "$D/sim.log" | grep -E "inference complete|predicted_class|^RESULT|ERROR" | sed 's/^ *//' | head -20 | tr '\n' ' ')layers written $(sed -nE 's/^ *(conv|pool|fc)[0-9] *: first=([0-9]+) last=([0-9]+).*/\2-\3/p' "$D/sim.log" | tr '\n' ' ')" >> "$L"
  done
  tally "$M" "$a"
}
full() {
  local M a L bad=
  goldens
  build_full
  each infer
  for M in $MODELS; do for a in $FINAL $LARGE; do tally "$M" "$a"; done; done > $OUT/logs/full.txt
  for M in $MODELS; do for a in $FINAL $LARGE; do      # every image has to report a result
    L=$OUT/logs/full_${M}_$a.log
    if [ "$(grep -c "ALL TESTS PASSED" "$L")" != "${E39_N:-100}" ] || grep -qE "ERROR|FAIL" "$L"; then echo "an inference failed: $L" >&2; bad=1; fi
  done; done
  if [ -n "$bad" ]; then exit 1; fi
}

summary() { python3 -B $S/e39_summary.py --root .; }

case "${1:-all}" in
  all) tables; wide; paths; controls; full; summary ;;
  tables|wide|paths|build_paths|controls|build_full|full|summary) "$1" ;;
  one|infer|tally) "$1" "$2" "$3" ;;
  *) echo "steps: all tables wide paths controls full summary" >&2; exit 1 ;;
esac
