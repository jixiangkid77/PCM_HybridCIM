#!/usr/bin/env bash
# =============================================================================
# e36_run.sh   (P2R-E36: the address map against a list of the protected weights)
#
# Three protection paths for the two LeNet-5 allocations with 5 % of the weights
# protected, each with 25 single-port banks and 25 exact multipliers:
#   map    the path of the accelerator (E9.1 address map, E10.2 pool, sram_mac)
#   dmap   the same ROM words with the bank address of the first protected weight
#          of an entry in place of its count (rtl/e36/e36_dptr.v, e36_dpool.v)
#   list   each protected weight with its lane number, found through one pointer
#          per four entries (rtl/e36/e36_ptr.v, e36_core.v, e36_pool.v)
# Steps
#   trace  the inputs and the exact sums of the path in one full inference
#   tables ROM images and bank contents, and their decoding against the allocation
#   rtl    every step of both models at RTL against the recorded sums
#   synth  Yosys with the flow of E9.1 and E10.2, one netlist per block; whole paths
#   gate   the same check on the netlists, with the waveform; power with OpenSTA;
#          for the map also the power of each block alone (the values of E9.4, E10.2)
#   comb   the combiner of the accelerator and the one with a hold register
#   summary  reports/e36/e36_summary.txt and .json
# Usage (from the repository root)
#   E36_LIB=<path of sky130_fd_sc_hd__tt_025C_1v80.lib> bash scripts/e36/e36_run.sh all
#   E36_LIB=<path>                                      bash scripts/e36/e36_run.sh <step>
# Tools, each name set by its variable: YOSYS, VERILATOR (5.x), STA (OpenSTA);
#   iverilog, vvp and python3 from the path. Work folder: E36_WORK (default work_e36);
#   the waveform there takes up to 1.6 GB and is overwritten by each run.
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
W=${E36_WORK:-work_e36}; OUT=reports/e36; E=rtl/e36; S=scripts/e36
YOSYS=${YOSYS:-yosys}; VERILATOR=${VERILATOR:-verilator}; STA=${STA:-sta}; LIB=${E36_LIB:-}
MODELS=${E36_MODELS:-A B}; DESIGNS=${E36_DESIGNS:-map dmap list}
mkdir -p "$W" "$OUT/syn" "$OUT/logs" "$OUT/power" "$OUT/tables"
VFLAGS=(--binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN -Wno-STMTDLY)
FULL_TB=rtl/e9/tb/tb_e34_full_inference.v
FULL_RTL=(rtl/e9/pcm_imc_unit_e9.v rtl/e9/amu9_top.v rtl/e9/amu9_core.v rtl/e9/amu9_decode.v rtl/e9/e9_rom.v
          rtl/e10/sram_pool_25bank_2c_cg.v rtl/e10/sram_bank_128x8.v)

need_lib() { [ -f "$LIB" ] || { echo "set E36_LIB to sky130_fd_sc_hd__tt_025C_1v80.lib" >&2; exit 1; }; }
rom_of() {
  case $1 in
    map)  echo "reports/e9/e9_1/tables/e9rom_$2.hex" ;;
    dmap) echo "$OUT/tables/e36dmap_$2.hex" ;;
    list) echo "$OUT/tables/e36rom_$2.hex" ;;
  esac
}
args_of() {
  echo "+stim=$W/stim_$2 +cfg=data/rtl_inputs_$2_v3/layer_config.hex +list=$OUT/tables/list_$2 +pool=$OUT/tables/pool_$2 +e9_rom=$(rom_of "$1" "$2")"
}
blocks() {
  case $1 in
    map)  echo "amu9_top sram_pool_25bank_2c sram_mac" ;;
    dmap) echo "e36_dptr e36_dpool sram_mac" ;;
    list) echo "e36_ptr e36_pool sram_mac" ;;
  esac
}
src_of() {
  case $1 in
    amu9_top)            echo rtl/e8/amu_entry.v rtl/e8/amu_lanes.v rtl/e9/amu9_core.v rtl/e9/amu9_decode.v rtl/e9/amu9_top.v ;;
    sram_pool_25bank_2c) echo rtl/e10/sram_pool_25bank_2c_cg.v ;;
    sram_mac)            echo rtl/synth/sram_mac.v ;;
    e36_dptr)            echo rtl/e8/amu_entry.v rtl/e9/amu9_core.v $E/e36_dptr.v ;;
    e36_dpool)           echo $E/e36_dpool.v ;;
    e36_ptr)             echo rtl/e8/amu_entry.v $E/e36_core.v $E/e36_ptr.v ;;
    e36_pool)            echo $E/e36_pool.v ;;
    combiner)            echo rtl/synth/combiner.v ;;
    combiner_hold)       echo $E/combiner_hold.v ;;
  esac
}

full() {   # full <model> <observer> <plusarg> <name>: one inference of the accelerator with an observer bound in
  local M=$1 D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT -DE85C_READ_ONCE)
  if [ "$M" = B ]; then D+=(-DMODEL_B); fi
  mkdir -p "$W/golden_$M"; cp data/golden/golden_*_"${M}"_img1.hex "$W/golden_$M/"
  D+=("-DIMG_FILE_STR=\"data/rtl_inputs_$M/images/img_001.hex\"" "-DGOLDEN_DIR=\"$W/golden_$M\"")
  $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique "${D[@]}" \
    -Irtl/e9 -Irtl/e10 -Irtl/e8 -Irtl/src -y rtl/src -y rtl/e8 +libext+.v --top-module tb_e34_full_inference \
    --Mdir "$W/obj_$4_$M" -o sim $FULL_TB "$2" "${FULL_RTL[@]}" > "$W/$4_$M.build.log" 2>&1
  "$W/obj_$4_$M/sim" "+e9_rom=reports/e9/e9_1/tables/e9rom_$M.hex" "+$3" > "$W/$4_$M.log" 2>&1
  grep -E "inference complete|^RESULT" "$W/$4_$M.log"
}

trace() {
  for M in $MODELS; do
    full "$M" $E/tb/e36_trace.v "e36_trace=$W/trace_$M.txt" trace
    python3 $S/e36_tools.py stim --in "$W/trace_$M.txt" --out "$W/stim_$M"
  done
}

tables() {
  python3 $S/e36_tools.py tables --paper2 . --out $OUT/tables
  python3 $S/e36_tools.py decode --paper2 . --out $OUT/tables | tee $OUT/logs/decode.txt
}

rtl() {
  local D M b f i
  # the pool of the accelerator loads all banks itself; here every bank loads its own words
  sed 's/U_BANK.mem\[r\] = sram_pool_mem\[r \* NB + b\]/dr = dr/' rtl/e10/sram_pool_25bank_2c_cg.v > "$W/pool_noload.v"
  for D in $DESIGNS; do
    local SRC=()
    for b in $(blocks "$D"); do
      for f in $(src_of "$b"); do
        if [ "$f" = rtl/e10/sram_pool_25bank_2c_cg.v ]; then f=$W/pool_noload.v; fi
        SRC+=("$f")
      done
    done
    iverilog -g2012 -o "$W/${D}_rtl.vvp" -DE36_TOP=e36_"${D}"_top -DE36_DUMP=2 -s tb_e36_prot $E/tb/tb_e36_prot.v \
      $E/tb/e36_banks_sim.v rtl/e9/e9_rom.v $E/e36_"${D}"_top.v "${SRC[@]}"
    for M in $MODELS; do
      vvp -n "$W/${D}_rtl.vvp" $(args_of "$D" "$M") 2>&1 | grep -E "^E36|^RESULT|^cycle" > $OUT/logs/"${D}"_rtl_"$M".log
      echo "$D $M RTL: $(tr '\n' ' ' < $OUT/logs/"${D}"_rtl_"$M".log)"
    done
  done
}

yos() {   # yos <top>: the flow of E9.1 and E10.2
  cat > "$W/$1.ys" <<X
read_liberty -lib $LIB
read_verilog -sv rtl/e9/e9_rom_stub.v rtl/e10/sram_bank_128x8_stub.v $E/sram_bank_128x13_stub.v
read_verilog -sv -DSYNTHESIS $(src_of "$1")
hierarchy -top $1
synth -top $1
dfflegalize -cell \$_DFF_?_ 01 -cell \$_DFFE_??_ 01 -cell \$_DFF_???_ 01 -cell \$_DFFE_????_ 01 -cell \$_SDFFCE_????_ 01
opt_expr
opt_merge
opt_clean
clockgate -liberty $LIB -dont_use sky130_fd_sc_hd__sdlclkp*
dfflibmap -liberty $LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*
abc -liberty $LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*
clean
tee -o $OUT/syn/$1.stat stat -liberty $LIB
flatten
clean
write_verilog -noattr $W/$1.v
X
  $YOSYS -q -l "$W/$1.log" "$W/$1.ys" > "$W/$1.out" 2>&1
  echo "$1: $(grep -E "Chip area for (top )?module '.$1'" $OUT/syn/"$1".stat | tail -1 | sed 's/.*: //') um2"
}

synth() {
  need_lib
  local D b all=""
  for D in $DESIGNS; do all="$all $(blocks "$D")"; done
  for b in $(echo $all combiner combiner_hold | tr ' ' '\n' | sort -u); do yos "$b"; done
  for D in $DESIGNS; do
    { echo "read_liberty -lib $LIB"
      for b in $(blocks "$D"); do echo "read_verilog -lib $W/$b.v"; done
      echo "read_verilog -sv -DSYNTHESIS $E/e36_${D}_top.v"
      echo "hierarchy -top e36_${D}_top"
      echo "synth -top e36_${D}_top"
      echo "abc -liberty $LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*"
      echo "clean"
      echo "write_verilog -noattr $W/${D}_w.v"; } > "$W/${D}_w.ys"
    $YOSYS -q -l "$W/${D}_w.log" "$W/${D}_w.ys" > "$W/${D}_w.out" 2>&1
    cat "$W/${D}_w.v" $(for b in $(blocks "$D"); do echo "$W/$b.v"; done) > "$W/${D}_all.v"
    python3 $S/e36_tools.py plain --in "$W/${D}_all.v" --out "$W/${D}_net.v" --sta "$W/${D}_sta.v"
  done
  python3 $S/e36_tools.py cells --lib "$LIB" --out "$W/cells_sim.v" $(for D in $DESIGNS; do echo "$W/${D}_net.v"; done) "$W/combiner.v" "$W/combiner_hold.v"
}

power() {   # power <netlist> <top> <scope> <report prefix> [blocks]
  E36_LIB="$LIB" E36_NET="$1" E36_TOP="$2" E36_SCOPE="$3" E36_VCD="$W/wave.vcd" E36_REP="$4" ${5:+env E36_BLOCKS="$5"} \
    $STA -exit -no_splash $S/e36_power.tcl > "$W/$(basename "$4").sta.log" 2>&1
  echo "   $(basename "$4"): $(grep '^Total' "$4"_power.rpt)"
}

gate() {
  need_lib
  local D M x T U
  for D in $DESIGNS; do
    $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --trace --trace-underscore --timescale 1ns/1ps --top-module tb_e36_prot \
      --Mdir "$W/vg_$D" -o sim -DE36_TOP=e36_"${D}"_top -DE36_DUMP=0 $E/tb/tb_e36_prot.v $E/tb/e36_banks_sim.v $E/tb/e36_rom_sim.v \
      "$W/${D}_net.v" "$W/cells_sim.v" > "$W/vg_$D.build.log" 2>&1
    for M in $MODELS; do
      "$W/vg_$D/sim" $(args_of "$D" "$M") "+vcd=$W/wave.vcd" 2>&1 | grep -E "^E36|^RESULT|^cycle" > $OUT/logs/"${D}"_gate_"$M".log
      echo "$D $M gate level: $(tr '\n' ' ' < $OUT/logs/"${D}"_gate_"$M".log)"
      power "$W/${D}_sta.v" e36_"${D}"_top tb_e36_prot/DUT $OUT/power/"${D}"_"$M" "U_*"
      python3 $S/e36_port_nets.py --lib "$LIB" --net "$W/${D}_sta.v" --stim "$W/stim_${M}_in.txt" > $OUT/power/"${D}"_"$M"_ports.json
      if [ "$D" = map ]; then     # the blocks alone, without the load of the next block, as in E9.4 and E10.2
        for x in amu9_top:U_AMU sram_pool_25bank_2c:U_SPOOL sram_mac:U_SMAC; do
          T=${x%%:*}; U=${x##*:}
          python3 $S/e36_tools.py plain --in "$W/$T.v" --out "$W/$T.p.v" --sta "$W/${T}_sta.v" > /dev/null
          power "$W/${T}_sta.v" "$T" tb_e36_prot/DUT/"$U" $OUT/power/block_"${T}"_"$M"
        done
      fi
    done
  done
}

comb() {
  need_lib
  local M T
  for M in $MODELS; do
    full "$M" $E/tb/e36_comb_trace.v "comb_trace=$W/ct_$M.txt" comb
    grep -v R "$W/ct_$M.txt" > "$W/ci_$M.txt"; grep R "$W/ct_$M.txt" | cut -c3- > "$W/cr_$M.txt"
  done
  for T in combiner combiner_hold; do
    python3 $S/e36_tools.py plain --in "$W/$T.v" --out "$W/$T.p.v" --sta "$W/${T}_sta.v" > /dev/null
    iverilog -g2012 -o "$W/$T.rtl.vvp" -DCOMB=$T -s tb_e36_comb $E/tb/tb_e36_comb.v $(src_of $T)
    iverilog -g2012 -o "$W/$T.gate.vvp" -DCOMB=$T -s tb_e36_comb $E/tb/tb_e36_comb.v "$W/$T.p.v" "$W/cells_sim.v"
    for M in $MODELS; do
      { echo "RTL: $(vvp -n "$W/$T.rtl.vvp" +in="$W/ci_$M.txt" +res="$W/cr_$M.txt" | grep results)"
        echo "gate level: $(vvp -n "$W/$T.gate.vvp" +in="$W/ci_$M.txt" +res="$W/cr_$M.txt" +vcd="$W/wave.vcd" | grep results)"; } > $OUT/logs/${T}_"$M".log
      echo "$T $M $(tr '\n' ' ' < $OUT/logs/${T}_"$M".log)"
      power "$W/${T}_sta.v" $T tb_e36_comb/DUT $OUT/power/${T}_"$M"
    done
  done
}

summary() { python3 $S/e36_summary.py --root .; }

case "${1:-all}" in
  all) trace; tables; rtl; synth; gate; comb; summary ;;
  trace|tables|rtl|synth|gate|comb|summary) "$1" ;;
  *) echo "steps: all trace tables rtl synth gate comb summary" >&2; exit 1 ;;
esac
