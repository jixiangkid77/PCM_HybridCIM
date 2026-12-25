#!/usr/bin/env bash
# =============================================================================
# e38_layout.sh   (P2R-E38: placement, routing and checks of the final protection path)
#
# The path of scripts/e38/e38_run.sh (map, 5 %) as one block: eight 400 x 8 bit SRAM banks, the
# seven ROM macros of the map of model A, and the logic in SKY130 standard cells.
# Steps
#   abstracts  the abstracts of the macros with all of their drawn metal, from their layouts (e38_abstract.py);
#           stored in reports/e38/layout/abstracts, so that the next step runs without the memory compiler
#   place   timing of the macros; floorplan, placement and clock tree (OpenROAD, scripts/e38/e38_layout.tcl);
#           routing with timing repair and antenna diodes (e38_connect.tcl); buffers at the ROM outputs with
#           long wires and new wires for nets with long detours (e38_shorten.tcl); wires at three corners of
#           the metal (e38_route.tcl, e38_wires.tcl)
#   edges   how much later the gates behind the ROM macros switch because of the slow edges of these macros
#           (e38_rom_edge.py), from the runs of scripts/e38/e38_rom_corner.sh; stored in reports/e38/rom/rom_edges.json
#   time    setup and hold after routing with the extracted wires and the clock tree, at
#           tt 25 C 1.80 V, ss 100 C 1.60 V, ff -40 C 1.95 V and ss -40 C 1.60 V, each with the
#           thinnest and the thickest wires (scripts/e38/e38_timing.tcl); once as it is and once with
#           0.25 ns / 0.10 ns of clock uncertainty and 5 % of variation within the chip; and for how long
#           the clock of each bank is high
#   lvs     the supply grid; the layout read back with Magic (cells and macros as abstracts) against
#           the netlist, with netgen
#   overlay every wire of the block against the drawn metal inside the macros (e38_overlay.py)
#   report  size, areas, wires and violations of the block, placement of every cell (layout.json, placement.csv.gz),
#           netlist, layout and wires of the routed block (block/)
#   gate    every step of a full inference on the routed netlist, both models, with the waveform, and
#           steps in any order; power with the wires and the clock tree at tt (OpenSTA), and the nets
#           that no cell drives (e38_netpower.py)
#   delays  the same inferences with the delays of cells and wires at tt (e38_sdf.tcl, e38_delays.py), so
#           that the power contains the glitches; the waveform goes through a pipe, not to the disk
# Usage (from the repository root, after "e38_run.sh synth" with the same E38_WORK)
#   PDK=<...>/sky130A bash scripts/e38/e38_layout.sh all
# The steps abstracts and overlay need the layouts of the macros: scripts/e38/e38_rom_gds.sh and
# scripts/e37/e37_bank.sh 400 8 4 layout.
# Tools: OPENROAD, STA, VERILATOR, iverilog, magic, netgen, klayout (Python module). Results: reports/e38/layout
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
W=${E38_WORK:-work_e38}; mkdir -p "$W"; W=$(cd "$W" && pwd); P=$W/pnr; O=$P/out; OUT=reports/e38/layout; S=scripts/e38; E=rtl/e38; T=reports/e37/tables
PDK=${PDK:?set PDK to the folder sky130A}; REF=$PDK/libs.ref/sky130_fd_sc_hd; W37=${E37_WORK:-work_e37}
OPENROAD=${OPENROAD:-openroad}; STA=${STA:-sta}; VERILATOR=${VERILATOR:-verilator}
export E38_LIBS=$REF/lib E38_MAC=$P E38_PDKREF=$REF E38_NET=$P/net.v E38_OUT=$O
B400=sky130_sram_400x8_wpr4; BANK=$W37/bank/$B400/$B400
CORNERS=(tt_025C_1v80 ss_100C_1v60 ff_n40C_1v95 ss_n40C_1v60)
mkdir -p "$O" "$OUT" "$OUT/power" reports/e38/logs

abstracts() {
  local g N
  mkdir -p "$OUT/abstracts"
  for g in 0 1 2 3 4 5 6; do
    N=e9rom_A_40x2688_w8_r48k$g
    python3 $S/e38_abstract.py --gds "$W/romgds/$N/$N.gds" --sp "$W/romgds/$N/$N.lvs.sp" --lef "$W/romgds/$N/$N.lef" --out "$OUT/abstracts/$N.lef"
  done
  python3 $S/e38_abstract.py --gds "$BANK.gds" --sp "$BANK.lvs.sp" --lef reports/e37/bank/$B400/$B400.lef --out "$OUT/abstracts/$B400.lef"
}

libs() {
  local c
  for c in "${CORNERS[@]}"; do
    python3 $S/e38_banklib.py --corner "$c" --layout "$@" --out "$P/mac_$c.lib"; python3 $S/e38_banklib.py --corner "$c" --layout --min "$@" --out "$P/mac_min_$c.lib"
  done
}

place() {
  mkdir -p "$P/lef"; cp "$OUT"/abstracts/*.lef "$P/lef/"
  python3 $S/e38_macros.py netlist --in "$W/map_5_sta.v" --out "$P/net.v"
  libs --place
  "$OPENROAD" -exit -no_splash $S/e38_layout.tcl > "$P/flow.log" 2>&1
  "$OPENROAD" -exit -no_splash $S/e38_connect.tcl > "$P/connect.log" 2>&1
  "$OPENROAD" -exit -no_splash $S/e38_shorten.tcl > "$P/shorten.log" 2>&1
  "$OPENROAD" -exit -no_splash $S/e38_route.tcl > "$P/route.log" 2>&1
  wires
}

wires() {   # the thinnest, nominal and thickest wires of the process
  local w
  for w in min nom max; do
    E38_RCX=$PDK/libs.tech/librelane/rules.openrcx.sky130A.$w.calibre E38_WIRES=$w "$OPENROAD" -exit -no_splash $S/e38_wires.tcl > "$P/wires_$w.log" 2>&1
  done
}

corners() {
  local c w
  for c in "${CORNERS[@]}"; do for w in min max; do
    echo "---- $c, wires $w"
    E38_KIND=map E38_LIB=$REF/lib/sky130_fd_sc_hd__$c.lib E38_BANKS=$P/mac_$c.lib E38_BANKS_MIN=$P/mac_min_$c.lib E38_NET=$O/block.v E38_TOP=e38_map_top E38_SPEF=$O/block_$w.spef \
      "$STA" -exit -no_splash $S/e38_timing.tcl 2>&1 | grep -vE "^Warning|^$"
  done; done
}

edges() {
  python3 $S/e38_rom_edge.py --netlist "$O/block.v" --spef "$O/block_max.spef" --rom "$W/rom" --pdk "$PDK" --work "$P/edges" --out reports/e38/rom/rom_edges.json
}

time_() {
  libs
  corners | tee "$OUT/timing_routed.txt"
  E38_MARGIN=1 corners > "$OUT/timing_routed_margin.txt"
}

overlay() {
  python3 $S/e38_overlay.py --run "$P" --tlef "$REF/techlef/sky130_fd_sc_hd__nom.tlef" --gds "$W"/romgds/*/e9rom_A_*.gds "$BANK.gds" --out "$OUT/overlay.txt"
}

lvs() {   # cells and macros as abstracts: every connection of the layout against the netlist
  local L=$P/lvs
  mkdir -p "$L"
  { echo "read_db $O/block.odb"; echo 'foreach n {VDD VSS} { check_power_grid -net $n; puts "supply $n: every cell and macro connected" }'; } > "$L/supply.tcl"
  "$OPENROAD" -exit -no_splash "$L/supply.tcl" > "$L/supply.log" 2>&1
  python3 $S/e38_lvs.py lef --src "$P/lef" --out "$L/lef"
  { echo "drc off"
    echo "addpath $REF/maglef"
    echo "lef read $REF/techlef/sky130_fd_sc_hd__nom.tlef"
    for f in "$L"/lef/*.lef; do echo "lef read $f"; done
    echo "def read $O/block.def"
    echo "load e38_map_top"
    echo "select top cell"
    echo "extract no all"
    echo "extract unique notopports"
    echo "extract all"
    echo "ext2spice lvs"
    echo "ext2spice -o layout.spice"
    echo "quit -noprompt"; } > "$L/extract.tcl"
  ( cd "$L" && magic -dnull -noconsole -rcfile "$PDK/libs.tech/magic/sky130A.magicrc" < extract.tcl > magic.log 2>&1 )
  python3 $S/e38_lvs.py netlists --layout "$L/layout.spice" --netlist "$O/block_pg.v" --cells "$REF/verilog/sky130_fd_sc_hd__blackbox_pp.v" --out "$L"
  ( cd "$L" && netgen -batch lvs "layout_cmp.spice e38_map_top" "netlist_cmp.v e38_map_top" "$PDK/libs.tech/netgen/sky130A_setup.tcl" lvs.rpt -blackbox > netgen.log 2>&1 )
  grep -E "^Number of (devices|nets)|Final result" "$L/lvs.rpt" | tail -3 | sed 's/ *$//' | tee "$OUT/lvs.txt"
  grep "^supply" "$L/supply.log" | tee "$OUT/supply.txt"
  [ "$(wc -l < "$OUT/supply.txt")" = 2 ] || { echo "the supply grid has a gap ($L/supply.log)" >&2; exit 1; }
  grep -q "Circuits match uniquely" "$OUT/lvs.txt" || { echo "layout and netlist differ" >&2; exit 1; }
}

report() {
  local f
  python3 $S/e38_report.py --run "$P" --dst "$OUT"
  mkdir -p "$OUT/block"     # with these files the steps time and gate run without a new layout, unpacked into $W/pnr/out
  for f in block.v block.def block_min.spef block_nom.spef block_max.spef; do
    sed -E '1,12s/^\*(DATE|VERSION) .*/*\1 ""/' "$O/$f" | gzip -9nc > "$OUT/block/$f.gz"
  done
}

gate() {
  local M
  python3 scripts/e36/e36_tools.py cells --lib "$REF/lib/sky130_fd_sc_hd__tt_025C_1v80.lib" --out "$P/cells_sim.v" "$O/block.v"
  "$VERILATOR" --binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN -Wno-STMTDLY -CFLAGS "-fcoroutines -O1" --trace --trace-underscore --timescale 1ns/1ps \
    --top-module tb_e37_path --Mdir "$W/vg_routed" -o sim -DE37_TOP=e38_map_top -DE37_DUMP=0 rtl/e37/tb/tb_e37_path.v $E/tb/e38_banks_sim.v $E/tb/e38_rom_sim.v $E/tb/e38_macros_sim.v \
    "$O/block.v" "$P/cells_sim.v" > "$W/vg_routed.build.log" 2>&1
  for M in A B; do
    A=("+stim=$W37/st_${M}_5" "+base=$T/base_${M}_5.hex" "+e9_rom=$T/map_${M}_5.hex" "+bank8=$T/bank8_${M}_5")
    { "$W/vg_routed/sim" "${A[@]}" 2>&1 | grep -E "^E3[78]|^RESULT|^cycle"
      "$W/vg_routed/sim" "${A[@]}" +power "+vcd=$W/wave.vcd" 2>&1 | grep -E "^E3[78]|^RESULT|^cycle"; } > reports/e38/logs/routed_gate_"${M}"_5.log
    echo "model $M, routed netlist: $(grep -c "RESULT: PASS" reports/e38/logs/routed_gate_"${M}"_5.log) of 2 runs pass"
    E38_LIB=$REF/lib/sky130_fd_sc_hd__tt_025C_1v80.lib E38_BANKS=$P/mac_tt_025C_1v80.lib E38_NET=$O/block.v E38_SPEF=$O/block_nom.spef E38_VCD=$W/wave.vcd E38_REP=$OUT/power/routed_$M \
      "$STA" -exit -no_splash $S/e38_power.tcl > "$W/routed_$M.sta.log" 2>&1
    grep "^Total" "$OUT/power/routed_${M}_power.rpt"
    python3 $S/e38_netpower.py --netlist "$O/block.v" --spef "$O/block_nom.spef" --vcd "$W/wave.vcd" --lib "$REF/lib/sky130_fd_sc_hd__tt_025C_1v80.lib" --macros "$P/mac_tt_025C_1v80.lib" --out "$OUT/power/routed_${M}_nets.json"
  done
  "$VERILATOR" --binary --timing -j 2 -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN -Wno-STMTDLY -CFLAGS "-fcoroutines -O1" --timescale 1ns/1ps \
    --top-module tb_e38_order --Mdir "$W/vog_routed" -o sim -DE38_TOP=e38_map_top $E/tb/tb_e38_order.v $E/tb/e38_banks_sim.v $E/tb/e38_rom_sim.v $E/tb/e38_macros_sim.v \
    "$O/block.v" "$P/cells_sim.v" > "$W/vog_routed.build.log" 2>&1
  for M in A B; do      # steps in any order, with starts that are held
    "$W/vog_routed/sim" "+base=$T/base_${M}_5.hex" "+e9_rom=$T/map_${M}_5.hex" "+bank8=$T/bank8_${M}_5" "+ref_rom=$T/map_${M}_5.hex" "+ref_bank8=$T/bank8_${M}_5" 2>&1 | grep -E "^E38|^RESULT" | sed "s/^/map $M 5 %, routed: /"
  done | tee reports/e38/logs/order_routed.txt
  if grep -lE "ERROR|RESULT: FAIL" reports/e38/logs/routed_gate_*.log reports/e38/logs/order_routed.txt; then echo "a check of the routed netlist failed (files above)" >&2; exit 1; fi
}

delays() {
  local M D=$P/delays R
  mkdir -p "$D"
  E38_LIB=$REF/lib/sky130_fd_sc_hd__tt_025C_1v80.lib E38_BANKS=$P/mac_tt_025C_1v80.lib E38_NET=$O/block.v E38_SPEF=$O/block_nom.spef E38_SDF=$D/block.sdf "$STA" -exit -no_splash $S/e38_sdf.tcl > "$D/sdf.log" 2>&1
  python3 $S/e38_delays.py --netlist "$O/block.v" --sdf "$D/block.sdf" --cells "$P/cells_sim.v" --out "$D/block"
  iverilog -g2012 -DE37_TOP=e38_map_top -DE37_DUMP=2 -DE37_IN=2.5 -DE37_CHECK=3 -DE38_ROM_TOL=1.0 -s tb_e37_path -o "$D/sim.vvp" rtl/e37/tb/tb_e37_path.v $E/tb/e38_banks_sim.v $E/tb/e38_rom_sim.v \
    $E/tb/e38_macros_sim.v "$D/block.v" "$D/block_cells.v"
  for M in A B; do      # one after the other; each run writes its waveform into two pipes
    R=$OUT/power/delays_$M; rm -f "$D/$M.vcd" "$D/$M.1" "$D/$M.2"; mkfifo "$D/$M.vcd" "$D/$M.1" "$D/$M.2"
    tee "$D/$M.1" < "$D/$M.vcd" > "$D/$M.2" &
    E38_LIB=$REF/lib/sky130_fd_sc_hd__tt_025C_1v80.lib E38_BANKS=$P/mac_tt_025C_1v80.lib E38_NET=$O/block.v E38_SPEF=$O/block_nom.spef E38_VCD=$D/$M.1 E38_REP=$R "$STA" -exit -no_splash $S/e38_power.tcl > "$D/$M.sta.log" 2>&1 &
    python3 $S/e38_netpower.py --netlist "$O/block.v" --spef "$O/block_nom.spef" --vcd "$D/$M.2" --lib "$REF/lib/sky130_fd_sc_hd__tt_025C_1v80.lib" --macros "$P/mac_tt_025C_1v80.lib" --out "${R}_nets.json" > "$D/$M.nets.log" &
    vvp "$D/sim.vvp" "+stim=$W37/st_${M}_5" "+base=$T/base_${M}_5.hex" "+e9_rom=$T/map_${M}_5.hex" "+bank8=$T/bank8_${M}_5" +power "+vcd=$D/$M.vcd" 2>&1 | grep -E "^E3[78]|^RESULT|^cycle" > reports/e38/logs/routed_delays_"${M}"_5.log
    wait
    rm -f "$D/$M.vcd" "$D/$M.1" "$D/$M.2"
    echo "model $M, routed netlist with delays: $(grep "^RESULT" reports/e38/logs/routed_delays_"${M}"_5.log); $(grep "^Total" "${R}_power.rpt"); $(cat "$D/$M.nets.log")"
  done
  if grep -lE "ERROR|RESULT: FAIL" reports/e38/logs/routed_delays_*.log; then echo "a check of the routed netlist with delays failed (files above)" >&2; exit 1; fi
}

case "${1:-all}" in
  all) place; edges; time_; lvs; overlay; report; gate; delays ;;
  abstracts|place|wires|edges|lvs|overlay|report|gate|delays) "$1" ;;
  time) time_ ;;
  *) echo "steps: abstracts all place wires edges time lvs overlay report gate delays" >&2; exit 1 ;;
esac
