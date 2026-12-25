# e38_timing.tcl   (P2R-E38: longest and shortest paths of a protection path at one corner)
#   E38_LIB, E38_BANKS   the standard cells and the macros at the corner (scripts/e38/e38_banklib.py), E38_BANKS_MIN those
#                        for the hold analysis (--min)
#   E38_NET, E38_TOP     netlist and top module; E38_SPEF wires after routing (without: no wires, ideal clock)
#   E38_KIND, E38_PERIOD, E38_IN: scripts/e38/e38_constraints.tcl
# One line per group of paths: slack, start and end of the path with the least slack.
read_liberty $::env(E38_LIB)
if {[info exists ::env(E38_BANKS_MIN)]} { read_liberty -max $::env(E38_BANKS); read_liberty -min $::env(E38_BANKS_MIN) } else { read_liberty $::env(E38_BANKS) }
read_verilog $::env(E38_NET)
link_design $::env(E38_TOP)
source [file join [file dirname [info script]] e38_constraints.tcl]
if {[info exists ::env(E38_SPEF)]} {
    read_spef $::env(E38_SPEF)
    set_propagated_clock [all_clocks]
    e38_io 1
}
proc line {name dir args} {
    set pe [eval find_timing_paths -path_delay $dir $args]
    if {[llength $pe] == 0} { puts [format "path %-52s none" $name]; return }
    set s 1e9
    foreach q $pe { if {[get_property $q slack] < $s} { set p $q; set s [get_property $q slack] } }       ;# one path per group of the timer
    puts [format "path %-52s %7.2f ns  %s   %s -> %s" $name $s [expr {$s >= 0 ? "met" : "VIOLATED"}] \
        [get_property [get_property $p startpoint] full_name] [get_property [get_property $p endpoint] full_name]]
}
line "all, setup" max
line "bank read to the registers of the words" max -from $banks
line "operands, words and sum to the sum" max -to $sumd
line "word of the entry to the banks and operands" max -from $lsck
line "entry arithmetic" max -to $ard
line "to the pins and clock gates of the banks" max -to $banked
line "ROM clock to the buffer of the words" max -through $roms
line "address to the ROM macros" max -to $romaddr
line "from the address, layer and start" max -from [get_ports {a0* layer_id* start_req}]
line "from the activations" max -from [get_ports v_bus*]
if {$kind != "par"} {
    lassign [e38_regs {*rom_clk* *op_* *rq_* *lowc* *sq* *needs_park* *expect_more*}] cck cd
    line "within the controller of the ROM" max -to $cd
}
line "to the outputs" max -to [all_outputs]
if {[info exists ::env(E38_SPEF)]} {
    line "all, hold" min
    line "hold of the registers of the words" min -from $banks
    line "hold of the words of the ROM" min -through $roms
    line "hold of the bank pins" min -to $banked
    set lat {}
    foreach q {setup hold} { puts "clock skew, $q"; report_clock_skew -$q }
    set v "[llength [find_timing_paths -path_delay max -slack_max 0 -group_path_count 100000 -unique_paths_to_endpoint]] setup, [llength [find_timing_paths -path_delay min -slack_max 0 -group_path_count 100000 -unique_paths_to_endpoint]] hold"
    set behind {}; set edge 0                              ;# pins behind the ROM outputs, whose edges are simulated (e38_rom_edge.py)
    foreach p $roms { foreach q [get_pins -of_objects [get_nets -of_objects $p]] { dict set behind [get_property $q full_name] 1 } }
    foreach {k n} {max_slew slew max_capacitance capacitance} {
        with_output_to_variable t [list report_check_types -violators -$k -format end]
        set count 0
        foreach l [split $t "\n"] {
            if {$k eq "max_slew" && [string match *VIOLATED* $l] && [dict exists $behind [lindex $l 0]]} { incr edge; continue }
            incr count [string match *VIOLATED* $l]
            puts $l
        }
        append v ", $count $n"
    }
    puts "violations: $v; pins behind the ROM outputs with edges above the tables of the cells, simulated apart: $edge"
    lassign [e38_pulses] lo hi
    set f [open $::env(E38_BANKS)]; regexp {clock of the banks high for ([\d.]+) to ([\d.]+) ns} [read $f] -> l h; close $f
    puts [format "clock of the banks high for %.2f to %.2f ns, simulated from %.1f to %.1f ns: %s" $lo $hi $l $h [expr {$lo >= $l && $hi <= $h ? "met" : "VIOLATED"}]]
    set lo 1e9; set hi 0
    find_timing_paths -path_delay max
    foreach g [get_cells -hierarchical *U_PULSE*U_OR] {     ;# the pulse that the clock tree and the clock gate leave, before it is made longer
        with_output_to_variable t [list report_arrival -digits 4 [get_pins [get_property $g full_name]/A]]
        regexp {r (-?[\d.]+):} $t -> r; regexp {f (-?[\d.]+):} $t -> f
        set lo [expr {min($lo, $f - $r)}]; set hi [expr {max($hi, $f - $r)}]
    }
    puts [format "clock high for %.2f to %.2f ns in front of the pulse cells" $lo $hi]
    foreach p [lsort [lmap q $banks { get_property $q full_name }]] {
        with_output_to_variable t [list report_slews -digits 3 [get_pins $p]]
        puts "slew of the bank clock $t"
    }
}
