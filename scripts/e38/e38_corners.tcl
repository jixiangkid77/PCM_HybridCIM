# e38_corners.tcl   (P2R-E38: corners, libraries, wire values and reports for both steps of the layout, e38_layout.tcl and e38_connect.tcl)
#   E38_LIBS    folder of the standard-cell libraries      E38_MAC  folder with the macro abstracts (lef/) and timing (mac_*.lib)
#   E38_PDKREF  libs.ref/sky130_fd_sc_hd of the process    E38_OUT  folder of the results
# Corners of the timing repair: ss 100 C 1.60 V, tt 25 C 1.80 V, ff -40 C 1.95 V, and ss -40 C 1.60 V; the banks with the
# access times simulated at the same corners.
proc slacks {name} {                       ;# least slack of setup and hold over all corners, and the setup path at every corner
    puts "== $name"; report_worst_slack -max; report_tns -max; report_worst_slack -min; report_tns -min
    foreach c {slow cold typ fast} { puts "corner $c"; report_checks -path_delay max -corner $c -format end }
    puts "endpoints with the least slack"; report_checks -path_delay max -corner cold -group_path_count 25 -unique_paths_to_endpoint -format end
    foreach c {cold fast} { report_checks -path_delay min -corner $c -group_path_count 8 -unique_paths_to_endpoint -format end }
}
proc least {dir} {                         ;# least slack over all corners and path groups
    set s 1e9
    foreach p [find_timing_paths -path_delay $dir] { if {[get_property $p slack] < $s} { set s [get_property $p slack] } }
    return $s
}
set L $::env(E38_LIBS); set M $::env(E38_MAC); set R $::env(E38_PDKREF); set O $::env(E38_OUT)
set threads [expr {[info exists ::env(E38_THREADS)] ? $::env(E38_THREADS) : 2}]
set_thread_count $threads
define_corners slow cold typ fast
foreach {c l} {slow ss_100C_1v60 cold ss_n40C_1v60 typ tt_025C_1v80 fast ff_n40C_1v95} {
    read_liberty -corner $c $L/sky130_fd_sc_hd__$l.lib
    read_liberty -corner $c -max $M/mac_$l.lib
    read_liberty -corner $c -min $M/mac_min_$l.lib
}
proc e38_values {} {                       ;# cells left out, and the wires during placement and routing
    foreach c {sky130_fd_sc_hd__probe* sky130_fd_sc_hd__lpflow* sky130_fd_sc_hd__*_0 sky130_fd_sc_hd__dly* sky130_fd_sc_hd__sdlclkp*} { catch {set_dont_use $c} }
    # wires during placement and routing: least squares of the extracted nets of a first layout of this block at the thickest and
    # most resistive metal, coupling included (kohm/um, pF/um); the final analysis takes the extraction itself (e38_wires.tcl)
    set_layer_rc -layer met1 -resistance 1.67e-3 -capacitance 1.65e-4
    set_layer_rc -layer met2 -resistance 1.67e-3 -capacitance 1.83e-4
    set_layer_rc -layer met3 -resistance 2.31e-4 -capacitance 2.06e-4
    set_layer_rc -layer met4 -resistance 2.31e-4 -capacitance 2.03e-4
    set_wire_rc -signal -resistance 1.10e-3 -capacitance 1.85e-4
    set_wire_rc -clock  -layer met3
}
