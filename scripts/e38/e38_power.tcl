# e38_power.tcl   (P2R-E38: power of the routed block from its gate-level waveform, with clock tree and wires)
#   E38_LIB, E38_BANKS  cells and macros at tt   E38_NET netlist   E38_SPEF wires   E38_VCD waveform   E38_REP prefix of the reports
# The macros count nothing here: their energy comes from their own simulations (scripts/e38/e38_summary.py).
read_liberty $::env(E38_LIB)
read_liberty $::env(E38_BANKS)
read_verilog $::env(E38_NET)
link_design e38_map_top
create_clock -name clk -period 10.0 [get_ports clk]
set_propagated_clock [all_clocks]
read_spef $::env(E38_SPEF)
read_vcd -scope tb_e37_path/DUT $::env(E38_VCD)
report_activity_annotation -report_unannotated > $::env(E38_REP)_annotation.rpt
report_power -digits 6 > $::env(E38_REP)_power.rpt
