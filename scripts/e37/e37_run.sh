#!/usr/bin/env bash
# =============================================================================
# e37_run.sh   (P2R-E37: the exact path on eight banks, for the map and for the list)
#
# Two protection paths, each with eight single-port banks and eight multipliers that
# serve a step in up to four turns, and a controller that is clocked only while it works:
#   map    the ROM of E9.2 unchanged (rtl/e37/e37_map.v), 8-bit words in the banks
#   list   one pointer per four entries (rtl/e37/e37_ptr.v), 13-bit words with the lane
# at 5 % and at 20 % of the LeNet-5 weights, both models; and for the comparison at 5 %
#   par    the map on 25 banks of 128 words with 25 multipliers in one turn, with the same
#          controller and the same operand and sum registers (rtl/e37/e37_par.v)
# Steps
#   tables ROM images and bank contents, their decoding against the allocation, and the
#          stimulus and expected results from the traces of E36
#   rtl    the entry computation against its arithmetic; the map unit with addresses in any
#          order; every step of a full inference at RTL against the results of the accelerator
#   synth  Yosys with the flow of E9.1, E10.2 and E36, here with buffering and sizing for the
#          10-ns clock; one netlist per block, whole paths
#   gate   the same check on the netlists, then again with the bank outputs moving as after
#          layout (+power), with the waveform; power with OpenSTA
#   built  the path as built (E9.1, 25 banks) of E36 with the same bank outputs, and its power
#   sta    the longest paths at tt with the access time of the banks
#   full   the accelerator with the final path (rtl/e37/pcm_imc_unit_e37.v): one inference per model
#          against the golden outputs of every layer
#   images E37_N (100) MNIST test images per model through the accelerator, as full
#   summary  reports/e37/e37_summary.txt and .json
# The banks themselves: scripts/e37/e37_bank.sh.
# Usage (from the repository root)
#   E36_LIB=<path of sky130_fd_sc_hd__tt_025C_1v80.lib> bash scripts/e37/e37_run.sh all
# First: scripts/e36/e36_run.sh trace, tables, synth and comb with the same E36_WORK (default work_e36),
#   which records the inputs and the results of the accelerator.
# Tools: YOSYS, VERILATOR (5.x), STA (OpenSTA); iverilog, vvp and python3 from the path.
#   Work folder: E37_WORK (default work_e37); the waveform there is overwritten by each run.
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
W=${E37_WORK:-work_e37}; W36=${E36_WORK:-work_e36}; OUT=reports/e37; E=rtl/e37; S=scripts/e37
YOSYS=${YOSYS:-yosys}; VERILATOR=${VERILATOR:-verilator}; STA=${STA:-sta}; LIB=${E36_LIB:-}
MODELS=${E37_MODELS:-A B}; DESIGNS=${E37_DESIGNS:-map list par}; BUDGETS=${E37_BUDGETS:-5 20}
mkdir -p "$W" "$OUT/syn" "$OUT/logs" "$OUT/power" "$OUT/tables"
VFLAGS=(--binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN -Wno-STMTDLY)
COMMON=(rtl/e8/amu_entry.v $E/e37_entry.v $E/e37_core.v)
PATH_RTL=("${COMMON[@]}" $E/e37_word.v $E/e37_map.v $E/e37_ptr.v $E/e37_dptr.v $E/e37_count.v $E/e37_exact.v $E/e37_par.v $E/e37_add.v)
SIM=($E/tb/e37_banks_sim.v rtl/e36/tb/e36_banks_sim.v)

need_lib() { [ -f "$LIB" ] || { echo "set E36_LIB to sky130_fd_sc_hd__tt_025C_1v80.lib" >&2; exit 1; }; }
sw() { if [ "$1" = 5 ]; then echo 12; else echo 14; fi; }      # bits of a place in the SRAM
cw() { if [ "$1" = 5 ]; then echo 12; else echo 15; fi; }      # bits of the count of the map
cases() { local b D; for b in $BUDGETS; do for D in $DESIGNS; do if [ "$D" != par ] || [ "$b" = 5 ]; then echo "${D}_$b"; fi; done; done; }
args_of() {   # args_of <design> <model> <budget>
  local t=$OUT/tables
  echo "+stim=$W/st_$2_$3 +base=$t/base_$2_$3.hex"
  case $1 in
    map)  echo "+e9_rom=$t/map_$2_$3.hex +bank8=$t/bank8_$2_$3" ;;
    list) echo "+e9_rom=$t/ptr_$2_$3.hex +bank13=$t/bank13_$2_$3" ;;
    par)  echo "+e9_rom=reports/e36/tables/e36dmap_$2.hex +pool=reports/e36/tables/pool_$2" ;;
  esac
}

tables() {
  local b M
  : > $OUT/logs/tables.txt
  for b in $BUDGETS; do
    { python3 $S/e37_tools.py alloc --budget "$b"
      python3 $S/e37_tools.py tables --budget "$b" --out $OUT/tables
      python3 $S/e37_tools.py decode --budget "$b" --out $OUT/tables
      for M in $MODELS; do
        python3 $S/e37_tools.py stim --budget "$b" --model "$M" --trace "$W36/stim_${M}_in.txt" --sums "$W36/stim_${M}_sum.txt" --results "$W36/cr_$M.txt" --out "$W/st_${M}_$b"
      done; } | tee -a $OUT/logs/tables.txt
  done
}

rtl() {
  local n D M b
  iverilog -g2012 -s tb_e37_entry -o "$W/entry.vvp" $E/tb/tb_e37_entry.v $E/e37_entry.v rtl/e8/amu_entry.v
  vvp -n "$W/entry.vvp" | grep -E "^E37|^RESULT" | tee $OUT/logs/entry.txt
  iverilog -g2012 -s tb_e37_order -o "$W/order.vvp" $E/tb/tb_e37_order.v rtl/e9/e9_rom.v "${COMMON[@]}" $E/e37_word.v $E/e37_map.v
  vvp -n "$W/order.vvp" "+base=$OUT/tables/base_A_5.hex" "+e9_rom=$OUT/tables/map_A_5.hex" | grep -E "^E37|^RESULT" | tee -a $OUT/logs/entry.txt
  for n in $(cases); do
    D=${n%_*}; b=${n#*_}
    iverilog -g2012 -o "$W/$n.vvp" -DE37_SW="$(sw "$b")" -DE37_CW="$(cw "$b")" -DE37_TOP=e37_"${D}"_top \
      -DE37_NB=$(if [ "$D" = par ]; then echo 25; else echo 8; fi) -s tb_e37_path $E/tb/tb_e37_path.v "${SIM[@]}" \
      rtl/e9/e9_rom.v "${PATH_RTL[@]}" $E/e37_"${D}"_top.v
    for M in $MODELS; do
      vvp -n "$W/$n.vvp" $(args_of "$D" "$M" "$b") 2>&1 | grep -E "^E37|^RESULT|^cycle" > $OUT/logs/"${D}"_rtl_"${M}_$b".log
      echo "$D $M $b % RTL: $(tr '\n' ' ' < $OUT/logs/"${D}"_rtl_"${M}_$b".log)"
    done
  done
}

yos() {   # yos <top> <name> <chparams> <sources>: the flow of E9.1, E10.2 and E36 with buffers and sizes for the 10-ns clock
  cat > "$W/$2.ys" <<X
read_liberty -lib $LIB
read_verilog -sv rtl/e9/e9_rom_stub.v $E/e37_banks_stub.v rtl/e10/sram_bank_128x8_stub.v
read_verilog -sv -DSYNTHESIS $4
hierarchy -top $1 $3
synth -top $1
dfflegalize -cell \$_DFF_?_ 01 -cell \$_DFFE_??_ 01 -cell \$_DFF_???_ 01 -cell \$_DFFE_????_ 01 -cell \$_SDFFCE_????_ 01
opt_expr
opt_merge
opt_clean
clockgate -liberty $LIB -dont_use sky130_fd_sc_hd__sdlclkp*
dfflibmap -liberty $LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*
abc -liberty $LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe* -constr $W/abc.constr -D 10000
clean
tee -o $OUT/syn/$2.stat stat -liberty $LIB
flatten
clean
write_verilog -noattr $W/$2.v
X
  $YOSYS -q -l "$W/$2.log" "$W/$2.ys" > "$W/$2.out" 2>&1
  echo "$2: $(grep -E "Chip area for (top )?module '.$1'" $OUT/syn/"$2".stat | tail -1 | sed 's/.*: //') um2"
}

synth() {
  need_lib
  local D b n net=() SX="$E/e37_count.v $E/e37_exact.v"
  printf 'set_driving_cell sky130_fd_sc_hd__buf_2\nset_load 10.0 [all_outputs]\n' > "$W/abc.constr"      # load in fF
  yos e37_add e37_add "" "$E/e37_add.v"
  for n in $(cases); do
    D=${n%_*}; b=${n#*_}
    case $D in
      map)  yos e37_map "loc_$n" "-chparam CW $(cw "$b") -chparam SW $(sw "$b")" "${COMMON[*]} $E/e37_word.v $E/e37_map.v"
            yos e37_exact "exact_$n" "-chparam LIST 0 -chparam SW $(sw "$b")" "$SX" ;;
      list) yos e37_ptr "loc_$n" "-chparam SW $(sw "$b")" "${COMMON[*]} $E/e37_ptr.v"
            yos e37_exact "exact_$n" "-chparam LIST 1 -chparam SW $(sw "$b")" "$SX" ;;
      par)  yos e37_dptr "loc_$n" "" "${COMMON[*]} $E/e37_word.v $E/e37_dptr.v"
            yos e37_par "exact_$n" "" "$E/e37_count.v $E/e37_par.v" ;;
    esac
    { echo "read_liberty -lib $LIB"
      echo "read_verilog -lib $W/loc_$n.v $W/exact_$n.v $W/e37_add.v"
      echo "read_verilog -sv -DSYNTHESIS -DE37_NET -DE37_SW=$(sw "$b") -DE37_CW=$(cw "$b") $E/e37_${D}_top.v"
      echo "hierarchy -top e37_${D}_top"
      echo "synth -top e37_${D}_top"
      echo "abc -liberty $LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe* -constr $W/abc.constr -D 10000"
      echo "clean"
      echo "write_verilog -noattr $W/${n}_w.v"; } > "$W/${n}_w.ys"
    $YOSYS -q -l "$W/${n}_w.log" "$W/${n}_w.ys" > "$W/${n}_w.out" 2>&1
    cat "$W/${n}_w.v" "$W/loc_$n.v" "$W/exact_$n.v" "$W/e37_add.v" > "$W/${n}_all.v"
    python3 scripts/e36/e36_tools.py plain --in "$W/${n}_all.v" --out "$W/${n}_net.v" --sta "$W/${n}_sta.v"
    net+=("$W/${n}_net.v")
  done
  python3 scripts/e36/e36_tools.py cells --lib "$LIB" --out "$W/cells_sim.v" "${net[@]}"
}

gate() {
  need_lib
  local D M b n
  for n in $(cases); do
    D=${n%_*}; b=${n#*_}
    $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --trace --trace-underscore --timescale 1ns/1ps --top-module tb_e37_path \
      --Mdir "$W/vg_$n" -o sim -DE37_TOP=e37_"${D}"_top -DE37_DUMP=0 $E/tb/tb_e37_path.v "${SIM[@]}" rtl/e36/tb/e36_rom_sim.v \
      "$W/${n}_net.v" "$W/cells_sim.v" > "$W/vg_$n.build.log" 2>&1
    for M in $MODELS; do
      { "$W/vg_$n/sim" $(args_of "$D" "$M" "$b") 2>&1 | grep -E "^E37|^RESULT|^cycle"
        "$W/vg_$n/sim" $(args_of "$D" "$M" "$b") +power "+vcd=$W/wave.vcd" 2>&1 | grep -E "^E37|^RESULT|^cycle"; } > $OUT/logs/"${D}"_gate_"${M}_$b".log
      echo "$D $M $b % gate level: $(grep -c "RESULT: PASS" $OUT/logs/"${D}"_gate_"${M}_$b".log) of 2 runs pass"
      E36_LIB="$LIB" E36_NET="$W/${n}_sta.v" E36_TOP=e37_"${D}"_top E36_SCOPE=tb_e37_path/DUT E36_VCD="$W/wave.vcd" E36_REP=$OUT/power/"${D}_${M}_$b" E36_BLOCKS="U_*" \
        $STA -exit -no_splash scripts/e36/e36_power.tcl > "$W/${D}_${M}_$b.sta.log" 2>&1
      echo "   $(grep '^Total' $OUT/power/"${D}_${M}_$b"_power.rpt)"
    done
  done
}

built() {   # the path as built, with the netlist, the ROM image and the bank contents of scripts/e36/e36_run.sh
  need_lib
  local M
  $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --trace --trace-underscore --timescale 1ns/1ps --top-module tb_e36_prot \
    --Mdir "$W/vg_built" -o sim -DE36_TOP=e36_map_top -DE36_DUMP=0 rtl/e36/tb/tb_e36_prot.v rtl/e36/tb/e36_banks_sim.v rtl/e36/tb/e36_rom_sim.v \
    "$W36/map_net.v" "$W36/cells_sim.v" > "$W/vg_built.build.log" 2>&1
  for M in $MODELS; do
    "$W/vg_built/sim" "+stim=$W36/stim_$M" "+cfg=data/rtl_inputs_${M}_v3/layer_config.hex" "+list=reports/e36/tables/list_$M" "+pool=reports/e36/tables/pool_$M" "+e9_rom=reports/e9/e9_1/tables/e9rom_$M.hex" +power "+vcd=$W/wave.vcd" 2>&1 | grep -E "^E36|^RESULT|^cycle" > $OUT/logs/built_gate_"$M".log
    echo "as built, $M gate level: $(tr '\n' ' ' < $OUT/logs/built_gate_"$M".log)"
    E36_LIB="$LIB" E36_NET="$W36/map_sta.v" E36_TOP=e36_map_top E36_SCOPE=tb_e36_prot/DUT E36_VCD="$W/wave.vcd" E36_REP=$OUT/power/built_"$M" E36_BLOCKS="U_*" \
      $STA -exit -no_splash scripts/e36/e36_power.tcl > "$W/built_$M.sta.log" 2>&1
    echo "   $(grep '^Total' $OUT/power/built_"$M"_power.rpt)"
  done
}

sta() {
  need_lib
  local n
  : > $OUT/logs/timing.txt
  for n in $(cases); do
    { echo "==== ${n%_*}, ${n#*_} % of the weights"
      python3 $S/e37_banklib.py --root . --words "$(if [ "${n#*_}" = 5 ]; then echo 400; else echo 1600; fi)" --out "$W/banks.lib"
      E36_LIB="$LIB" E37_BANKS="$W/banks.lib" E36_NET="$W/${n}_sta.v" E36_TOP=e37_"${n%_*}"_top \
        E37_OPS="$(case ${n%_*} in map) echo '*g_m*q*' ;; list) echo '*g_l*on*' ;; par) echo '*BANK*__q*' ;; esac)" \
        $STA -exit -no_splash $S/e37_timing.tcl 2>&1 | grep -E "^path|Error" || true; } >> $OUT/logs/timing.txt
  done
  { echo "==== the path as built (E9.1, 25 banks), 5 % of the weights"
    python3 $S/e37_banklib.py --root . --words 400 --out "$W/banks.lib"
    E36_LIB="$LIB" E37_BANKS="$W/banks.lib" E36_NET="$W36/map_sta.v" E36_TOP=e36_map_top $STA -exit -no_splash $S/e37_timing.tcl 2>&1 | grep -E "^path|Error" || true; } >> $OUT/logs/timing.txt
  cat $OUT/logs/timing.txt
  echo "paths longer than their cycles: $(grep -c VIOLATED $OUT/logs/timing.txt || true)"
  if grep -q Error $OUT/logs/timing.txt; then return 1; fi
}

full() {
  local M D x
  for M in $MODELS; do
    D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT); if [ "$M" = B ]; then D+=(-DMODEL_B); fi
    mkdir -p "$W/golden_$M"; cp data/golden/golden_*_"${M}"_img1.hex "$W/golden_$M/"
    D+=("-DIMG_FILE_STR=\"data/rtl_inputs_$M/images/img_001.hex\"" "-DGOLDEN_DIR=\"$W/golden_$M\"")
    $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique "${D[@]}" \
      -Irtl/e9 -Irtl/e8 -Irtl/src -y rtl/src -y rtl/e8 +libext+.v --top-module tb_e34_full_inference \
      --Mdir "$W/obj_$M" -o sim rtl/e9/tb/tb_e34_full_inference.v $E/pcm_imc_unit_e37.v $E/e37_entry.v $E/e37_core.v $E/e37_word.v $E/e37_map.v $E/e37_count.v $E/e37_exact.v $E/e37_add.v \
      $E/tb/e37_banks_sim.v $E/tb/e37_crossbar_in_place.v rtl/e9/e9_rom.v > "$W/full_$M.build.log" 2>&1
    for x in 0 1 2; do
      "$W/obj_$M/sim" "+e9_rom=$OUT/tables/map_${M}_5.hex" "+bank8=$OUT/tables/bank8_${M}_5" "+pcm_place=$OUT/tables/place_${M}_5.hex" +verilator+rand+reset+$x +verilator+seed+$((x + 1)) > "$W/full_${M}_$x.log" 2>&1
      echo "model $M, registers without reset $(echo "at 0,at 1,random" | cut -d, -f$((x + 1))): $(grep -E "inference complete|^RESULT" "$W/full_${M}_$x.log" | tr '\n' ' ')"
    done
  done | tee $OUT/logs/full_inference.txt
}

images() {   # E37_N images per model (default 100), one build per model; every run in its own folder with its image and goldens
  local M D i k L N=${E37_N:-100} n=0
  python3 scripts/e34/e34_tools.py goldens --paper2 . --work "$W/images" --n "$N" | tail -1
  for M in $MODELS; do
    D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT '-DIMG_FILE_STR="run/img.hex"' '-DGOLDEN_DIR="run/golden"'); if [ "$M" = B ]; then D+=(-DMODEL_B); fi
    $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique "${D[@]}" \
      -Irtl/e9 -Irtl/e8 -Irtl/src -y rtl/src -y rtl/e8 +libext+.v --top-module tb_e34_full_inference \
      --Mdir "$W/obj100_$M" -o sim rtl/e9/tb/tb_e34_full_inference.v $E/pcm_imc_unit_e37.v $E/e37_entry.v $E/e37_core.v $E/e37_word.v $E/e37_map.v $E/e37_count.v $E/e37_exact.v $E/e37_add.v \
      $E/tb/e37_banks_sim.v $E/tb/e37_crossbar_in_place.v rtl/e9/e9_rom.v > "$W/obj100_$M.build.log" 2>&1
  done
  : > $OUT/logs/images.txt
  for M in $MODELS; do for i in $(seq 1 "$N"); do
    k=$(printf %03d "$i"); D=$W/images/run_${M}_$k; mkdir -p "$D/run"
    ln -sfn "$ROOT/data" "$D/data"; ln -sfn "$ROOT/reports" "$D/reports"; cp "data/rtl_inputs_$M/images/img_$k.hex" "$D/run/img.hex"
    ln -sfn "$(cd "$W/images/golden/$M/img_$k" && pwd)" "$D/run/golden"
    L=$(cd "$W" && pwd)
    (cd "$D" && "$L/obj100_$M/sim" "+e9_rom=reports/e37/tables/map_${M}_5.hex" "+bank8=reports/e37/tables/bank8_${M}_5" "+pcm_place=reports/e37/tables/place_${M}_5.hex" \
      +verilator+rand+reset+2 "+verilator+seed+$i" > sim.log 2>&1) || true
    echo "model $M image $k: $(grep -E "inference complete|predicted_class|^RESULT|E37. ERROR" "$D/sim.log" | sed 's/^ *//' | tr '\n' ' ')" >> $OUT/logs/images.txt
  done; done
  echo "$(grep -c "ALL TESTS PASSED" $OUT/logs/images.txt) of $(wc -l < $OUT/logs/images.txt) inferences equal the golden outputs of every layer" | tee -a $OUT/logs/images.txt
}

summary() { python3 $S/e37_summary.py --root .; }

case "${1:-all}" in
  all) tables; rtl; synth; gate; built; sta; full; images; summary ;;
  tables|rtl|synth|gate|built|sta|full|images|summary) "$1" ;;
  *) echo "steps: all tables rtl synth gate built sta full images summary" >&2; exit 1 ;;
esac
