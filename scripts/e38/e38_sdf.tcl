# e38_sdf.tcl   (P2R-E38: delays of the cells and wires of the routed block at tt, for the simulation with delays)
#   E38_LIB, E38_BANKS  cells and macros at tt   E38_NET netlist   E38_SPEF wires   E38_SDF output
read_liberty $::env(E38_LIB)
read_liberty $::env(E38_BANKS)
read_verilog $::env(E38_NET)
link_design e38_map_top
create_clock -name clk -period 10.0 [get_ports clk]
set_propagated_clock [all_clocks]
set_input_transition 0.15 [all_inputs]
read_spef $::env(E38_SPEF)
write_sdf -no_timestamp -no_version $::env(E38_SDF)
exit
