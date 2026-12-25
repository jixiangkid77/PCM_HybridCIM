# e38_route.tcl   (P2R-E38: netlist and layout files of the routed block; the wires: e38_wires.tcl)
#   E38_OUT   folder with routed.odb (scripts/e38/e38_layout.tcl)
# Instances and inner nets get plain names (no brackets and slashes), so that netlist, wires and waveform name them alike.
set O $::env(E38_OUT)
read_db $O/routed.odb
set block [[[ord::get_db] getChip] getBlock]
foreach i [$block getInsts] { $i setDoNotTouch 0 }              ;# the supply pins of the cells kept in the flow are connected now
global_connect
set seen {}
foreach n [$block getNets] { dict set seen [$n getName] 1 }
foreach n [$block getNets] {
    if {[llength [$n getBTerms]] > 0 || [$n isSpecial]} { continue }
    set old [string map {\\ {}} [$n getName]]
    set new [string trimright [regsub -all {[^A-Za-z0-9_]+} $old _] _]
    while {$new ne [$n getName] && [dict exists $seen $new]} { append new _x }
    if {$new ne [$n getName]} { dict set seen $new 1; $n rename $new }
}
foreach i [$block getInsts] {
    set new [regsub -all {[^A-Za-z0-9_]+} [string map {\\ {}} [$i getName]] _]
    if {$new ne [$i getName]} {
        if {[$block findInst $new] ne "NULL"} { append new _x }
        $i rename $new
    }
}
write_db $O/block.odb
set f [open $O/placement.csv w]                                    ;# for the figure of the layout, in um
puts $f "name,cell,x0,y0,x1,y1"
foreach i [$block getInsts] {
    set m [[$i getMaster] getName]
    if {[string match *fill_* $m] || [string match *tapvpwrvgnd* $m] || [string match *decap* $m]} { continue }
    set b [$i getBBox]
    puts $f "[$i getName],$m,[format %.3f,%.3f,%.3f,%.3f [expr {[$b xMin] / 1000.0}] [expr {[$b yMin] / 1000.0}] [expr {[$b xMax] / 1000.0}] [expr {[$b yMax] / 1000.0}]]"
}
close $f
write_def $O/block.def
write_verilog -remove_cells {sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8 sky130_fd_sc_hd__tapvpwrvgnd_1 sky130_fd_sc_hd__decap_3} $O/block.v
write_verilog -include_pwr_gnd $O/block_pg.v
report_cell_usage -verbose
