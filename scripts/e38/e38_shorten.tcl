# e38_shorten.tcl   (P2R-E38: buffers for the ROM outputs with long wires, new wires for the nets that the router led far around)
#   E38_OUT   folder with routed.odb (scripts/e38/e38_layout.tcl), which is written anew; the first one stays as routed_first.odb
#   E38_LONG  an output of a ROM macro whose wire is longer than this (350 um) gets a buffer in the nearest free place
#   E38_FAR   a net is routed again when its wire is longer than this multiple of the half perimeter of its pins (2) and than 400 um
# In the flow all nets compete for the channels between the ROM macros, and some go around the macros; at the end there is room
# for most of them. Only these nets change; cells stay, except for diodes that the new wires need.
# The outputs of the ROM macros are weak: with 400 fF they take 6 to 15 ns longer at the slow corners than with 100 fF. The buffer
# takes the place of a filler cell, so no other cell moves, and keeps the wire at the macro short.
set O $::env(E38_OUT)
set far [expr {[info exists ::env(E38_FAR)] ? $::env(E38_FAR) : 2.0}]
set long [expr {[info exists ::env(E38_LONG)] ? $::env(E38_LONG) : 350}]
file copy -force $O/routed.odb $O/routed_first.odb
read_db $O/routed_first.odb
set_thread_count 2
set block [[[ord::get_db] getChip] getBlock]
proc lengths {} {                          ;# um of wire of every net, from the routed wires
    report_wire_length -net * -detailed_route -file $::env(E38_OUT)/lengths.csv
    set f [open $::env(E38_OUT)/lengths.csv]; set d {}
    foreach l [lrange [split [read $f] "\n"] 1 end] { if {[llength [split $l]] >= 4} { dict set d [lindex [split $l] 1] [lindex [split $l] 2] } }
    close $f; return $d
}
proc reach {n} {                           ;# um, half perimeter of the pins of a net
    set x {}; set y {}
    foreach t [concat [$n getITerms] [$n getBTerms]] { set r [$t getBBox]; lappend x [$r xMin] [$r xMax]; lappend y [$r yMin] [$r yMax] }
    set x [lsort -integer $x]; set y [lsort -integer $y]
    return [expr {([lindex $x end] - [lindex $x 0] + [lindex $y end] - [lindex $y 0]) / 1000.0}]
}
set len [lengths]; set nets {}; set before 0; set near {}
set free {}
foreach i [$block getInsts] {
    if {[[$i getMaster] getName] eq "sky130_fd_sc_hd__fill_8"} { set b [$i getBBox]; lappend free [list [$b xMin] [$b yMin] [$i getOrient]] }
}
remove_fillers
set master [[ord::get_db] findMaster sky130_fd_sc_hd__buf_4]
foreach i [$block getInsts] {
    if {![string match e9rom* [[$i getMaster] getName]]} { continue }
    foreach t [$i getITerms] {
        set n [$t getNet]
        if {![string match dout0* [[$t getMTerm] getName]] || $n eq "NULL"} { continue }
        set name [string map {\\ {}} [$n getName]]
        if {![dict exists $len $name] || [dict get $len $name] <= $long} { continue }
        set r [$t getBBox]; set x [expr {([$r xMin] + [$r xMax]) / 2}]; set y [expr {([$r yMin] + [$r yMax]) / 2}]; set best 1e12
        for {set k 0} {$k < [llength $free]} {incr k} {
            lassign [lindex $free $k] fx fy
            set d [expr {abs($fx - $x) + abs($fy - $y)}]
            if {$d < $best} { set best $d; set at $k }
        }
        lassign [lindex $free $at] fx fy fo
        set free [lreplace $free $at $at]
        set k [llength $near]
        set b [odb::dbInst_create $block $master "U_LOC/near_$k"]
        $b setOrient $fo; $b setLocation $fx $fy; $b setPlacementStatus PLACED
        set m [odb::dbNet_create $block "U_LOC/dout_near_$k"]
        if {[$n getWire] ne "NULL"} { odb::dbWire_destroy [$n getWire] }
        $t disconnect; $t connect $m
        [$b findITerm A] connect $m; [$b findITerm X] connect $n
        lappend near [expr {$best / 1000.0}]
    }
}
puts "outputs of the ROM macros with a buffer: [llength $near], at most [format %.0f [lindex [lsort -real $near] end]] um from the macro"
global_connect
foreach n [$block getNets] {
    set name [string map {\\ {}} [$n getName]]
    if {[$n getSigType] in {POWER GROUND CLOCK} || ![dict exists $len $name] || [$n getWire] eq "NULL"} { continue }
    set l [dict get $len $name]
    if {$l > 400 && $l > $far * [reach $n]} { lappend nets $name; set before [expr {$before + $l}]; odb::dbWire_destroy [$n getWire] }
}
puts "nets routed again: [llength $nets], [format %.0f $before] um before"
set_routing_layers -signal met1-met4 -clock met3-met4
set_global_routing_layer_adjustment met1 0.3                    ;# with less room the router leads nets far around
set_global_routing_layer_adjustment met2-met4 0.1
global_route -guide_file $O/shorten.guide -congestion_iterations 50 -allow_congestion
detailed_route -output_drc $O/route_drc.rpt -output_maze $O/maze.log -verbose 1 -droute_end_iter 64
for {set k 0} {$k < 4 && [check_antennas] > 0} {incr k} {
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -allow_congestion
    detailed_route -output_drc $O/route_drc.rpt -output_maze $O/maze.log -verbose 1 -droute_end_iter 64
}
check_placement -verbose
filler_placement {sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8}
global_connect
set len [lengths]; set after 0
foreach n $nets { set after [expr {$after + [dict get $len $n]}] }
puts "nets routed again: [llength $nets], [format %.0f $after] um after"
write_db $O/routed.odb
puts "== antennas"; check_antennas -report_file $O/antenna.rpt
exit
