#!/usr/bin/env bash
# =============================================================================
# e38_run.sh   (P2R-E38: the protection path with two cycles for every bank read and every sum)
#
# The three protection paths of E37 with the schedule of rtl/e38: the first row of a step is
# read before its start, the words go through registers, and every bank read, every sum and
# the way from the buffered map word to the banks have two cycles:
#   map    the ROM of E9.2 unchanged (rtl/e38/e38_map.v), 8-bit words in eight banks
#   list   one pointer per four entries (rtl/e38/e38_ptr.v), 13-bit words with the lane
#   par    the map on 25 banks of 128 words with 25 multipliers in one turn (rtl/e38/e38_par.v)
# at 5 % and (map, list) at 20 % of the LeNet-5 weights, both models. ROM images, bank contents,
# stimulus and expected results are those of E37.
# Steps
#   rtl    the entry computation against its arithmetic; every path with addresses in any
#          order; every step of a full inference at RTL against the results of the accelerator
#   synth  Yosys with the flow of E37, mapped and sized with the library of the slowest corner
#          (ss, -40 C, 1.60 V); the products and the entry arithmetic for their own number of cycles
#   sta    the longest paths before placement at the corners of the library, with the access
#          times of the banks after layout at the same corners
#   gate   the check of rtl on the netlists, then again with the bank outputs moving as after
#          layout (+power), with the waveform; power with OpenSTA at tt
#   transit  the checks of rtl on the netlist of the final path in a four-state simulator, in which the
#          signals of the multicycle paths are unknown while they may still move (e38_transit.py)
#   full   the accelerator with the final path (rtl/e38/pcm_imc_unit_e38.v): one inference per
#          model against the golden outputs of every layer, and two without a reset in between
#   images E38_N (100) MNIST test images per model through the accelerator, as full
#   summary  reports/e38/e38_summary.txt and .json
# Placement and routing of the final path: scripts/e38/e38_layout.sh.
# Usage (from the repository root)
#   E36_LIB=<path of sky130_fd_sc_hd__tt_025C_1v80.lib> bash scripts/e38/e38_run.sh all
#   the libraries of the other corners are taken from the same folder
# First: scripts/e37/e37_run.sh tables with the same E37_WORK (default work_e37), and
#   scripts/e37/e37_bank.sh, scripts/e38/e38_bank_corner.sh for the banks,
#   scripts/e38/e38_rom_corner.sh for the ROM macros.
# Tools: YOSYS, VERILATOR, STA (OpenSTA); iverilog, vvp and python3 from the path.
#   Work folder: E38_WORK (default work_e38); the waveform there is overwritten by each run.
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
W=${E38_WORK:-work_e38}; W37=${E37_WORK:-work_e37}; OUT=reports/e38; E=rtl/e38; E7=rtl/e37; S=scripts/e38; T=reports/e37/tables
YOSYS=${YOSYS:-yosys}; VERILATOR=${VERILATOR:-verilator}; STA=${STA:-sta}; LIB=${E36_LIB:-}; SLOW=${LIB/tt_025C_1v80/ss_n40C_1v60}
MODELS=${E38_MODELS:-A B}; DESIGNS=${E38_DESIGNS:-map list par}; BUDGETS=${E38_BUDGETS:-5 20}
mkdir -p "$W" "$OUT/syn" "$OUT/logs" "$OUT/power"
VFLAGS=(--binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN -Wno-STMTDLY)
COMMON=(rtl/e8/amu_entry.v $E/e38_cells.v $E/e38_entry.v $E/e38_core.v $E/e38_ahead.v)
PATH_RTL=("${COMMON[@]}" $E/e38_map.v $E/e38_ptr.v $E/e38_dptr.v $E7/e37_count.v $E/e38_mac.v $E/e38_exact.v $E/e38_par.v $E7/e37_add.v)
SIM=($E/tb/e38_banks_sim.v $E/tb/e38_banks25_sim.v $E/tb/e38_rom_sim.v)
UNIT=($E/pcm_imc_unit_e38.v $E/e38_cells.v $E/e38_entry.v $E/e38_core.v $E/e38_ahead.v $E/e38_map.v $E7/e37_count.v $E/e38_mac.v $E/e38_exact.v $E7/e37_add.v
      $E/tb/e38_banks_sim.v $E7/tb/e37_crossbar_in_place.v $E/tb/e38_rom_sim.v)      # the accelerator's compute unit and its memories

need_lib() { if [ ! -f "$LIB" ] || [ ! -f "$SLOW" ]; then echo "set E36_LIB to sky130_fd_sc_hd__tt_025C_1v80.lib in the folder of the libraries" >&2; exit 1; fi; }
sw() { if [ "$1" = 5 ]; then echo 12; else echo 14; fi; }      # bits of a place in the SRAM
cw() { if [ "$1" = 5 ]; then echo 12; else echo 15; fi; }      # bits of the count of the map
cases() { local b D; for b in $BUDGETS; do for D in $DESIGNS; do if [ "$D" != par ] || [ "$b" = 5 ]; then echo "${D}_$b"; fi; done; done; }
args_of() {   # args_of <design> <model> <budget>
  echo "+stim=$W37/st_$2_$3 +base=$T/base_$2_$3.hex"
  case $1 in
    map)  echo "+e9_rom=$T/map_$2_$3.hex +bank8=$T/bank8_$2_$3" ;;
    list) echo "+e9_rom=$T/ptr_$2_$3.hex +bank13=$T/bank13_$2_$3" ;;
    par)  echo "+e9_rom=reports/e36/tables/e36dmap_$2.hex +pool=reports/e36/tables/pool_$2" ;;
  esac
}

rtl() {
  local n D M b
  iverilog -g2012 -s tb_e38_entry -o "$W/entry.vvp" $E/tb/tb_e38_entry.v $E/e38_entry.v $E/e38_cells.v rtl/e8/amu_entry.v
  vvp -n "$W/entry.vvp" | grep -E "^E38|^RESULT" | tee $OUT/logs/entry.txt
  : > $OUT/logs/order.txt
  for n in $(cases); do
    D=${n%_*}; b=${n#*_}
    $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique -DE37_SW="$(sw "$b")" -DE37_CW="$(cw "$b")" -DE37_TOP=e38_"${D}"_top \
      -DE37_NB=$(if [ "$D" = par ]; then echo 25; else echo 8; fi) --top-module tb_e37_path --Mdir "$W/v_$n" -o sim $E7/tb/tb_e37_path.v "${SIM[@]}" \
      "${PATH_RTL[@]}" $E/e38_"${D}"_top.v > "$W/v_$n.build.log" 2>&1
    $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique -DE37_SW="$(sw "$b")" -DE37_CW="$(cw "$b")" -DE38_TOP=e38_"${D}"_top \
      --top-module tb_e38_order --Mdir "$W/vo_$n" -o sim $E/tb/tb_e38_order.v "${SIM[@]}" "${PATH_RTL[@]}" $E/e38_"${D}"_top.v > "$W/vo_$n.build.log" 2>&1
    for M in $MODELS; do
      "$W/vo_$n/sim" $(args_of "$D" "$M" "$b") "+ref_rom=$T/map_${M}_$b.hex" "+ref_bank8=$T/bank8_${M}_$b" +verilator+rand+reset+2 2>&1 | grep -E "^E38|^RESULT" | sed "s/^/$D $M $b %: /" | tee -a $OUT/logs/order.txt
      "$W/v_$n/sim" $(args_of "$D" "$M" "$b") +verilator+rand+reset+2 2>&1 | grep -E "^E3[78]|^RESULT|^cycle" > $OUT/logs/"${D}"_rtl_"${M}_$b".log
      echo "$D $M $b % RTL: $(tr '\n' ' ' < $OUT/logs/"${D}"_rtl_"${M}_$b".log)"
    done
  done
  if grep -lE "ERROR|RESULT: FAIL" $OUT/logs/entry.txt $OUT/logs/order.txt $OUT/logs/*_rtl_*.log; then echo "a check of the design failed (files above)" >&2; exit 1; fi
}

yos() {   # yos <top> <name> <chparams> <sources>: the flow of E37 at the slow corner; delays in ps, without the registers
  cat > "$W/$2.ys" <<X
read_liberty -lib $LIB
read_verilog -sv rtl/e9/e9_rom_stub.v $E7/e37_banks_stub.v rtl/e10/sram_bank_128x8_stub.v
read_verilog -sv -DSYNTHESIS $4
hierarchy -top $1 $3
synth -top $1 $([ "$1" = e38_exact ] || [ "$1" = e38_par ] || echo "-extra-map +/choices/kogge-stone.v")
dfflegalize -cell \$_DFF_?_ 01 -cell \$_DFFE_??_ 01 -cell \$_DFF_???_ 01 -cell \$_DFFE_????_ 01 -cell \$_SDFFCE_????_ 01
opt_expr
opt_merge
opt_clean
clockgate -liberty $LIB -dont_use sky130_fd_sc_hd__sdlclkp*
dfflibmap -liberty $LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*
$(for m in "amu_entry 25000" "e38_mac $([[ $3 = *"LIST 1"* ]] && echo 12500 || echo 16000)" "e38_dot5 16000"; do
    if grep -q "module ${m% *} " $4; then echo "abc -liberty $SLOW -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe* -constr $W/abc.constr -D ${m#* } ${m% *}"; fi; done)
abc -liberty $SLOW -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe* -constr $W/abc.constr -D $([ "$1" = e37_add ] && echo 5500 || echo 7500) * amu_entry %d e38_mac %d e38_dot5 %d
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
  local D b n net=() SX="$E/e38_cells.v $E7/e37_count.v $E/e38_mac.v $E/e38_exact.v"
  printf 'set_driving_cell sky130_fd_sc_hd__buf_2\nset_load 10.0 [all_outputs]\n' > "$W/abc.constr"      # load in fF
  yos e37_add e38_add "" "$E7/e37_add.v"
  for n in $(cases); do
    D=${n%_*}; b=${n#*_}
    case $D in
      map)  yos e38_map "loc_$n" "-chparam CW $(cw "$b") -chparam SW $(sw "$b")" "${COMMON[*]} $E/e38_map.v"
            yos e38_exact "exact_$n" "-chparam LIST 0 -chparam SW $(sw "$b")" "$SX" ;;
      list) yos e38_ptr "loc_$n" "-chparam SW $(sw "$b")" "${COMMON[*]} $E/e38_ptr.v"
            yos e38_exact "exact_$n" "-chparam LIST 1 -chparam SW $(sw "$b")" "$SX" ;;
      par)  yos e38_dptr "loc_$n" "" "${COMMON[*]} $E/e38_map.v $E/e38_dptr.v"
            yos e38_par "exact_$n" "" "$E/e38_cells.v $E7/e37_count.v $E/e38_par.v" ;;
    esac
    { echo "read_liberty -lib $LIB"
      echo "read_verilog -lib $W/loc_$n.v $W/exact_$n.v $W/e38_add.v"
      echo "read_verilog -sv -DSYNTHESIS -DE38_NET -DE37_SW=$(sw "$b") -DE37_CW=$(cw "$b") $E/e38_${D}_top.v"
      echo "hierarchy -top e38_${D}_top"
      echo "synth -top e38_${D}_top"
      echo "abc -liberty $SLOW -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe* -constr $W/abc.constr -D 7500"
      echo "clean"
      echo "write_verilog -noattr $W/${n}_w.v"; } > "$W/${n}_w.ys"
    $YOSYS -q -l "$W/${n}_w.log" "$W/${n}_w.ys" > "$W/${n}_w.out" 2>&1
    cat "$W/${n}_w.v" "$W/loc_$n.v" "$W/exact_$n.v" "$W/e38_add.v" > "$W/${n}_all.v"
    python3 scripts/e36/e36_tools.py plain --in "$W/${n}_all.v" --out "$W/${n}_net.v" --sta "$W/${n}_sta.v"
    net+=("$W/${n}_net.v")
  done
  python3 scripts/e36/e36_tools.py cells --lib "$LIB" --out "$W/cells_sim.v" "${net[@]}"
}

order_netlist() {   # steps in any order on the netlists, with starts that are held
  local D M b n
  : > $OUT/logs/order_netlist.txt
  for n in $(cases); do
    D=${n%_*}; b=${n#*_}
    $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --timescale 1ns/1ps -DE37_SW="$(sw "$b")" -DE37_CW="$(cw "$b")" -DE38_TOP=e38_"${D}"_top \
      --top-module tb_e38_order --Mdir "$W/vog_$n" -o sim $E/tb/tb_e38_order.v "${SIM[@]}" "$W/${n}_net.v" "$W/cells_sim.v" > "$W/vog_$n.build.log" 2>&1
    for M in $MODELS; do
      "$W/vog_$n/sim" $(args_of "$D" "$M" "$b") "+ref_rom=$T/map_${M}_$b.hex" "+ref_bank8=$T/bank8_${M}_$b" 2>&1 | grep -E "^E38|^RESULT" | sed "s/^/$D $M $b %: /" | tee -a $OUT/logs/order_netlist.txt
    done
  done
}

gate() {
  need_lib
  local D M b n
  for n in $(cases); do
    D=${n%_*}; b=${n#*_}
    $VERILATOR "${VFLAGS[@]}" -CFLAGS "-fcoroutines -O1" --trace --trace-underscore --timescale 1ns/1ps --top-module tb_e37_path \
      --Mdir "$W/vg_$n" -o sim -DE37_TOP=e38_"${D}"_top -DE37_DUMP=0 $E7/tb/tb_e37_path.v "${SIM[@]}" \
      "$W/${n}_net.v" "$W/cells_sim.v" > "$W/vg_$n.build.log" 2>&1
    for M in $MODELS; do
      { "$W/vg_$n/sim" $(args_of "$D" "$M" "$b") 2>&1 | grep -E "^E3[78]|^RESULT|^cycle"
        "$W/vg_$n/sim" $(args_of "$D" "$M" "$b") +power "+vcd=$W/wave.vcd" 2>&1 | grep -E "^E3[78]|^RESULT|^cycle"; } > $OUT/logs/"${D}"_gate_"${M}_$b".log
      echo "$D $M $b % gate level: $(grep -c "RESULT: PASS" $OUT/logs/"${D}"_gate_"${M}_$b".log) of 2 runs pass"
      E36_LIB="$LIB" E36_NET="$W/${n}_sta.v" E36_TOP=e38_"${D}"_top E36_SCOPE=tb_e37_path/DUT E36_VCD="$W/wave.vcd" E36_REP=$OUT/power/"${D}_${M}_$b" E36_BLOCKS="U_*" \
        $STA -exit -no_splash scripts/e36/e36_power.tcl > "$W/${D}_${M}_$b.sta.log" 2>&1
      echo "   $(grep '^Total' $OUT/power/"${D}_${M}_$b"_power.rpt)"
    done
  done
  order_netlist
  if grep -lE "ERROR|RESULT: FAIL" $OUT/logs/*_gate_*.log $OUT/logs/order_netlist.txt; then echo "a check at gate level failed (files above)" >&2; exit 1; fi
}

transit() {   # the netlist of the final path with every signal of a multicycle path unknown while it may still move (scripts/e38/e38_transit.py)
  local M
  python3 $S/e38_transit.py --net "$W/map_5_net.v" --cells "$W/cells_sim.v" --out "$W/transit.v" --out-cells "$W/transit_cells.v" --bench "$W/tb_entry_x.v" | tee $OUT/logs/transit.txt
  iverilog -g2012 -s tb_e38_entry_x -o "$W/entry_x.vvp" "$W/tb_entry_x.v" $E/tb/e38_rom_sim.v "$W/map_5_net.v" "$W/cells_sim.v"
  vvp -n "$W/entry_x.vvp" "+e9_rom=$T/map_A_5.hex" | grep "^E38" | tee -a $OUT/logs/transit.txt
  iverilog -g2012 -DE37_TOP=e38_map_top -s tb_e37_path -o "$W/transit.vvp" $E7/tb/tb_e37_path.v $E/tb/e38_banks_sim.v $E/tb/e38_rom_sim.v "$W/transit.v" "$W/transit_cells.v"
  for M in $MODELS; do
    vvp -n "$W/transit.vvp" $(args_of map "$M" 5) +unknown 2>&1 | grep -E "^E3[78]|^RESULT|^cycle" | head -40 | sed "s/^/model $M: /" | tee -a $OUT/logs/transit.txt
  done
  iverilog -g2012 -DE38_TOP=e38_map_top -s tb_e38_order -o "$W/transit_order.vvp" $E/tb/tb_e38_order.v $E/tb/e38_banks_sim.v $E/tb/e38_rom_sim.v "$W/transit.v" "$W/transit_cells.v"
  for M in $MODELS; do      # with starts that are held
    vvp -n "$W/transit_order.vvp" $(args_of map "$M" 5) "+ref_rom=$T/map_${M}_5.hex" "+ref_bank8=$T/bank8_${M}_5" +steps=6000 +unknown 2>&1 | grep -E "^E38|^RESULT" | head -40 | sed "s/^/any order, model $M: /" | tee -a $OUT/logs/transit.txt
  done
  if grep -qE "ERROR|RESULT: FAIL" $OUT/logs/transit.txt; then echo "a multicycle path takes part in an edge in between" >&2; exit 1; fi
}

CORNERS=(tt_025C_1v80 ss_100C_1v60 ss_n40C_1v60 ff_n40C_1v95)
sta() {   # before placement: no wires, ideal clock
  need_lib
  local n c w
  for n in $(cases); do
    w=$(if [ "${n%_*}" = par ]; then echo 128; elif [ "${n#*_}" = 5 ]; then echo 400; else echo 1600; fi)
    for c in "${CORNERS[@]}"; do
      python3 $S/e38_banklib.py --corner "$c" --words "$w" --out "$W/b_$c.lib"
      echo "---- $n, $c"
      E38_KIND=${n%_*} E38_LIB=${LIB/tt_025C_1v80/$c} E38_BANKS="$W/b_$c.lib" E38_NET="$W/${n}_sta.v" E38_TOP=e38_"${n%_*}"_top \
        $STA -exit -no_splash $S/e38_timing.tcl 2>&1 | grep -E "^path|^exceptions|^Error"
    done
  done | tee $OUT/timing_netlist.txt
}

full() {
  local M D x
  for M in $MODELS; do
    D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT); if [ "$M" = B ]; then D+=(-DMODEL_B); fi
    mkdir -p "$W/golden_$M"; cp data/golden/golden_*_"${M}"_img1.hex "$W/golden_$M/"
    D+=("-DIMG_FILE_STR=\"data/rtl_inputs_$M/images/img_001.hex\"" "-DGOLDEN_DIR=\"$W/golden_$M\"")
    $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique "${D[@]}" \
      -Irtl/e9 -Irtl/e8 -Irtl/src -y rtl/src -y rtl/e8 +libext+.v --top-module tb_e34_full_inference \
      --Mdir "$W/obj_$M" -o sim rtl/e9/tb/tb_e34_full_inference.v "${UNIT[@]}" > "$W/full_$M.build.log" 2>&1
    for x in 0 1 2; do
      "$W/obj_$M/sim" "+e9_rom=$T/map_${M}_5.hex" "+bank8=$T/bank8_${M}_5" "+pcm_place=$T/place_${M}_5.hex" +verilator+rand+reset+$x +verilator+seed+$((x + 1)) > "$W/full_${M}_$x.log" 2>&1
      echo "model $M, registers without reset $(echo "at 0,at 1,random" | cut -d, -f$((x + 1))): $(grep -E "inference complete|^RESULT" "$W/full_${M}_$x.log" | tr '\n' ' ')lines with ERROR after the reset: $(sed '1,/after reset/d' "$W/full_${M}_$x.log" | grep -c ERROR)"
    done
  done | tee $OUT/logs/full_inference.txt
  for M in $MODELS; do      # two inferences without a reset in between
    D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT); if [ "$M" = B ]; then D+=(-DMODEL_B); fi
    $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique "${D[@]}" -Irtl/e9 -Irtl/e8 -Irtl/src -y rtl/src -y rtl/e8 +libext+.v \
      --top-module tb_e38_twice --Mdir "$W/twice_$M" -o sim $E/tb/tb_e38_twice.v rtl/tb/tb_lenet5_back_to_back_v3.v "${UNIT[@]}" > "$W/twice_$M.build.log" 2>&1
    "$W/twice_$M/sim" "+e9_rom=$T/map_${M}_5.hex" "+bank8=$T/bank8_${M}_5" "+pcm_place=$T/place_${M}_5.hex" +verilator+rand+reset+2 > "$W/twice_$M.log" 2>&1
    echo "model $M: $(grep -E "done_cycle[12] = [0-9]+$" "$W/twice_$M.log" | tr -s ' ' | tr '\n' ';') $(grep -E "^E38 twice" "$W/twice_$M.log" | tr '\n' ' ')lines with ERROR: $(grep -c ERROR "$W/twice_$M.log")"
  done | tee $OUT/logs/two_inferences.txt
}

images() {   # E38_N images per model (default 100), one build per model; every run in its own folder with its image and goldens
  local M D i k L N=${E38_N:-100} n=0
  python3 scripts/e34/e34_tools.py goldens --paper2 . --work "$W/images" --n "$N" | tail -1
  for M in $MODELS; do
    D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT '-DIMG_FILE_STR="run/img.hex"' '-DGOLDEN_DIR="run/golden"'); if [ "$M" = B ]; then D+=(-DMODEL_B); fi
    $VERILATOR "${VFLAGS[@]}" -CFLAGS -fcoroutines -O3 --x-assign unique --x-initial unique "${D[@]}" \
      -Irtl/e9 -Irtl/e8 -Irtl/src -y rtl/src -y rtl/e8 +libext+.v --top-module tb_e34_full_inference \
      --Mdir "$W/obj100_$M" -o sim rtl/e9/tb/tb_e34_full_inference.v "${UNIT[@]}" > "$W/obj100_$M.build.log" 2>&1
  done
  : > $OUT/logs/images.txt
  for M in $MODELS; do for i in $(seq 1 "$N"); do
    k=$(printf %03d "$i"); D=$W/images/run_${M}_$k; mkdir -p "$D/run"
    ln -sfn "$ROOT/data" "$D/data"; ln -sfn "$ROOT/reports" "$D/reports"; cp "data/rtl_inputs_$M/images/img_$k.hex" "$D/run/img.hex"
    ln -sfn "$(cd "$W/images/golden/$M/img_$k" && pwd)" "$D/run/golden"
    L=$(cd "$W" && pwd)
    (cd "$D" && "$L/obj100_$M/sim" "+e9_rom=reports/e37/tables/map_${M}_5.hex" "+bank8=reports/e37/tables/bank8_${M}_5" "+pcm_place=reports/e37/tables/place_${M}_5.hex" \
      +verilator+rand+reset+2 "+verilator+seed+$i" > sim.log 2>&1) || true
    echo "model $M image $k: $(sed '1,/after reset/d' "$D/sim.log" | grep -E "inference complete|predicted_class|^RESULT|ERROR" | sed 's/^ *//' | tr '\n' ' ')" >> $OUT/logs/images.txt
  done; done
  echo "$(grep -c "ALL TESTS PASSED" $OUT/logs/images.txt) of $(wc -l < $OUT/logs/images.txt) inferences equal the golden outputs of every layer" | tee -a $OUT/logs/images.txt
}

summary() { python3 $S/e38_summary.py --root .; }

case "${1:-all}" in
  all) rtl; synth; sta; gate; transit; full; images; summary ;;
  rtl|synth|sta|gate|order_netlist|transit|full|images|summary) "$1" ;;
  *) echo "steps: all rtl synth sta gate transit full images summary" >&2; exit 1 ;;
esac
