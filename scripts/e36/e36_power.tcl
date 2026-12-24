# e36_power.tcl   (P2R-E36: power of a netlist from its gate-level waveform; the method of scripts/e8/cost/e8_7_power.tcl)
#   E36_LIB Liberty file   E36_NET netlist   E36_TOP top module   E36_SCOPE its place in the waveform
#   E36_VCD waveform       E36_REP prefix of the reports
# tt library, 10 ns clock, the activity of every pin from the waveform, no clock tree and no wires.
read_liberty $::env(E36_LIB)
read_verilog $::env(E36_NET)
link_design $::env(E36_TOP)
create_clock -name clk -period 10.0 [get_ports clk]
read_vcd -scope $::env(E36_SCOPE) $::env(E36_VCD)
report_activity_annotation -report_unannotated > $::env(E36_REP)_annotation.rpt
report_power -digits 6 > $::env(E36_REP)_power.rpt
if {[info exists ::env(E36_BLOCKS)]} {
    report_power -instances [get_cells $::env(E36_BLOCKS)] -digits 6 > $::env(E36_REP)_blocks.rpt
}
