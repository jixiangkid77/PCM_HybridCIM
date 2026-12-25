#!/usr/bin/env bash
# =============================================================================
# e38_periphery.sh   (P2R-E38: longest paths of blocks of the digital periphery at tt, before placement)
#
# The digital periphery is behavioral RTL, synthesized for its energy without a clock constraint.
# This script synthesizes blocks of it one by one in the same way (Yosys, rtl/synth) and reports the
# longest path of each at tt 25 C 1.80 V (OpenSTA, no wires), to show which of them do not
# fit a 10-ns clock as they are. The state machine of the top level and the fully connected engine
# are not among them.
#
# Usage (from the repository root): E36_LIB=<sky130_fd_sc_hd__tt_025C_1v80.lib> bash scripts/e38/e38_periphery.sh
# Tools: YOSYS, STA. Result: reports/e38/periphery_timing.txt
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
: "${E36_LIB:?the library of the standard cells at tt}"
YOSYS=${YOSYS:-yosys}; STA=${STA:-sta}
W=${E38_WORK:-work_e38}/periphery; mkdir -p "$W"; W=$(cd "$W" && pwd); OUT=reports/e38/periphery_timing.txt
SRC=(layer_config_regfile layer_desc_rom logit_rf mac_unit maxpool2x2 pool_wrapper relu argmax10 argmax_wrapper conv_engine)
echo "longest path (ns) of blocks of the digital periphery, tt 25 C 1.80 V, synthesized without a clock constraint, no wires" | tee "$OUT"
for M in relu maxpool2x2 pool_wrapper layer_config_regfile argmax10 argmax_wrapper; do
  { for f in "${SRC[@]}"; do echo "read_verilog -sv -DLOAD_REAL_DATA rtl/synth/$f.v"; done
    echo "synth -top $M -flatten"
    echo "clockgate -liberty $E36_LIB -dont_use sky130_fd_sc_hd__sdlclkp*"
    echo "dfflibmap -liberty $E36_LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*"
    echo "abc -liberty $E36_LIB -dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*"
    echo "clean"
    echo "write_verilog -noattr -noexpr $W/$M.v"; } > "$W/$M.ys"
  "$YOSYS" -q -l "$W/$M.log" "$W/$M.ys" > "$W/$M.out" 2>&1
  sed -i -E 's/\bsigned\b//g; s/^\(\*.*\*\)$//' "$W/$M.v"
  cat > "$W/$M.tcl" <<T
read_liberty $E36_LIB
read_verilog $W/$M.v
link_design $M
if {[llength [get_ports -quiet clk]]} { create_clock -name clk -period 10.0 [get_ports clk] } else { create_clock -name clk -period 10.0 }
set ins {}
foreach p [all_inputs] { if {[get_property \$p full_name] ne "clk"} { lappend ins \$p } }
set_input_delay 0 -clock clk \$ins
set_output_delay 0 -clock clk [all_outputs]
set_input_transition 0.1 [all_inputs]
if {[llength [get_ports -quiet rst_n]]} { set_false_path -from [get_ports rst_n] }
set p [lindex [find_timing_paths -path_delay max] 0]
puts [format "  %-22s %6.2f" $M [expr {10.0 - [get_property \$p slack]}]]
exit
T
  "$STA" -exit -no_splash "$W/$M.tcl" 2>"$W/$M.err" | grep -E "^  $M" | tee -a "$OUT"
done
