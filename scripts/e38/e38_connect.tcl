# e38_connect.tcl   (P2R-E38: routing of the placed protection path with OpenROAD, timing repair and antenna diodes)
#   E38_OUT   folder with cts.odb (scripts/e38/e38_layout.tcl); result: routed.odb. The others: e38_corners.tcl
source [file join [file dirname [info script]] e38_corners.tcl]
read_db $O/cts.odb
e38_values
unset_dont_use sky130_fd_sc_hd__dly*                    ;# also short delays, for the last repairs of hold on paths with little setup slack
source [file join [file dirname [info script]] e38_constraints.tcl]
set_propagated_clock [all_clocks]
estimate_parasitics -placement
e38_io 1 cold
# met5 carries the supply only: over the macros it would be the one open layer and draw wires across them
set_routing_layers -signal met1-met4 -clock met3-met4
set_global_routing_layer_adjustment met1 0.3                    ;# with less room the router leads nets far around
set_global_routing_layer_adjustment met2-met4 0.1
set_propagated_clock [all_clocks]
global_route -guide_file $O/route.guide -congestion_iterations 50 -allow_congestion
# repair and legal places in turn until the slacks hold; only the nets that change get new routes
proc legal {} {
    global_route -start_incremental -allow_congestion
    detailed_placement
    global_route -end_incremental -allow_congestion -congestion_iterations 50 -guide_file $::env(E38_OUT)/route.guide
    estimate_parasitics -global_routing
}
estimate_parasitics -global_routing
e38_io 1 cold
slacks "global routing"
repair_design -slew_margin 5 -cap_margin 5
legal
set diodes 0
for {set k 1} {$k <= 10} {incr k} {
    repair_timing -setup -setup_margin 0.5 -repair_tns 100
    repair_timing -hold -hold_margin 0.35 -allow_setup_violations
    legal
    e38_io 1 cold
    slacks "repair $k"
    if {$diodes && [least max] >= 0.05 && [least min] >= 0.20} { break }
    if {$k < 10 && ([least max] < 0.1 || [least min] < 0.25)} { continue }
    write_db $O/grt.odb
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -allow_congestion
    set diodes 1
    estimate_parasitics -placement                  ;# the timer starts anew with the nets of the diodes
    legal
    e38_io 1 cold
    slacks "antenna diodes $k"
    if {[least max] >= 0.05 && [least min] >= 0.20} { break }
}
check_placement -verbose
write_db $O/ant.odb
detailed_route -output_drc $O/route_drc.rpt -output_maze $O/maze.log -verbose 1 -droute_end_iter 64
write_db $O/drt.odb
for {set k 0} {$k < 4 && [check_antennas] > 0} {incr k} {
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -allow_congestion
    detailed_route -output_drc $O/route_drc.rpt -output_maze $O/maze.log -verbose 1 -droute_end_iter 64
}
filler_placement {sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8}
global_connect
write_db $O/routed.odb
puts "== antennas"; check_antennas -report_file $O/antenna.rpt
exit
