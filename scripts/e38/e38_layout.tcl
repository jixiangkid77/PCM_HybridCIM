# e38_layout.tcl   (P2R-E38: floorplan, placement and clock tree of the final protection path with OpenROAD)
#   E38_NET     netlist with the macros; the others: e38_corners.tcl. Result: cts.odb, which e38_connect.tcl routes
# Block of 8 SRAM banks, 7 ROM macros and the logic.
source [file join [file dirname [info script]] e38_corners.tcl]
proc running {} {                          ;# the clock tree that runs in every cycle: from the pin through buffers only
    set q [list [[[[ord::get_db] getChip] getBlock] findNet clk]]; set nb 0; set ns 0
    while {[llength $q]} {
        set n [lindex $q 0]; set q [lrange $q 1 end]
        foreach t [$n getITerms] {
            if {[$t isOutputSignal]} { continue }
            if {![string match *buf* [[[$t getInst] getMaster] getName]]} { incr ns; continue }
            incr nb
            foreach o [[$t getInst] getITerms] { if {[$o isOutputSignal] && [$o getNet] ne "NULL"} { lappend q [$o getNet] } }
        }
    }
    puts "clock tree that runs in every cycle: $nb buffers, $ns registers and gates"
}
read_lef $R/techlef/sky130_fd_sc_hd__nom.tlef
read_lef $R/lef/sky130_fd_sc_hd.lef
foreach f [lsort [glob $M/lef/*.lef]] { read_lef $f }
read_verilog $::env(E38_NET)
link_design e38_map_top
e38_values
set pulse [get_cells *U_PULSE*]                         ;# the delay cell of a clock pulse is no buffer to be taken out or sized
set_dont_touch $pulse
source [file join [file dirname [info script]] e38_constraints.tcl]
write_sdc -no_timestamp $O/block.sdc

# ---------------------------------------------------------------- floorplan (um)
set WD 1390.12; set HD 1006.40
initialize_floorplan -die_area "0 0 $WD $HD" -core_area "5.52 5.44 [expr {$WD - 5.52}] [expr {$HD - 5.44}]" -site unithd
make_tracks li1  -x_offset 0.23 -x_pitch 0.46 -y_offset 0.17 -y_pitch 0.34
make_tracks met1 -x_offset 0.17 -x_pitch 0.34 -y_offset 0.17 -y_pitch 0.34
make_tracks met2 -x_offset 0.23 -x_pitch 0.46 -y_offset 0.23 -y_pitch 0.46
make_tracks met3 -x_offset 0.34 -x_pitch 0.68 -y_offset 0.34 -y_pitch 0.68
make_tracks met4 -x_offset 0.46 -x_pitch 0.92 -y_offset 0.46 -y_pitch 0.92
make_tracks met5 -x_offset 1.70 -x_pitch 3.40 -y_offset 1.70 -y_pitch 3.40
# the ROM macros in a column at the left, four banks below and four above the logic, the pins of all macros to the logic
for {set b 0} {$b < 4} {incr b} {
    set x [expr {470 + 230 * $b}]
    place_macro -macro_name U_EXACT/BANK_${b}__g_m_U_BANK -location "$x 10" -orientation MX
    place_macro -macro_name U_EXACT/BANK_[expr {$b + 4}]__g_m_U_BANK -location "$x 728" -orientation R0
}
for {set g 0} {$g < 7} {incr g} { place_macro -macro_name U_LOC/mac_${g}__U_ROM -location "10 [expr {9 + 144 * $g}]" -orientation MY }   ;# 21 um between them for 40 outputs and the address
cut_rows -halo_width_x 6 -halo_width_y 8          ;# no cells between the ROM macros, where their outputs run
tapcell -distance 13 -tapcell_master sky130_fd_sc_hd__tapvpwrvgnd_1 -endcap_master sky130_fd_sc_hd__decap_3

# ---------------------------------------------------------------- supply
add_global_connection -net VDD -pin_pattern {^VPWR$} -power
add_global_connection -net VDD -pin_pattern {^VPB$}
add_global_connection -net VDD -pin_pattern {^vccd1$}
add_global_connection -net VSS -pin_pattern {^VGND$} -ground
add_global_connection -net VSS -pin_pattern {^VNB$}
add_global_connection -net VSS -pin_pattern {^vssd1$}
global_connect
set_voltage_domain -name CORE -power VDD -ground VSS
define_pdn_grid -name grid -voltage_domains CORE -pins met5
add_pdn_stripe -grid grid -layer met1 -width 0.48 -pitch 5.44 -offset 0 -followpins
add_pdn_stripe -grid grid -layer met4 -width 1.60 -pitch 40.0 -offset 10.0
add_pdn_stripe -grid grid -layer met5 -width 1.60 -pitch 40.8 -offset 13.6
add_pdn_connect -grid grid -layers {met1 met4}
add_pdn_connect -grid grid -layers {met4 met5}
define_pdn_grid -name macros -voltage_domains CORE -macro -default -grid_over_pg_pins -halo {2 2 2 2}
add_pdn_connect -grid macros -layers {met4 met5}
pdngen

# ---------------------------------------------------------------- pins of the block
# the address, the start and the base next to the address-map unit, below and above the channel between the ROM macros and the
# banks, all others at the right side between the banks: the gaps of 10 um between two banks stay free
set_io_pin_constraint -region bottom:436-468 -pin_names {a0* layer_id* start_req start_go stall rst_n}
set_io_pin_constraint -region top:436-468 -pin_names {base*}
set_io_pin_constraint -region right:287-719 -pin_names {clk v_bus* pcm_partial* pcm_valid mac_result* result_valid}
place_pins -hor_layers met3 -ver_layers met2 -min_distance_in_tracks -min_distance 1

insert_tiecells sky130_fd_sc_hd__conb_1/HI -prefix TIEH
insert_tiecells sky130_fd_sc_hd__conb_1/LO -prefix TIEL

# ---------------------------------------------------------------- placement
global_placement -density 0.38 -routability_driven -timing_driven -pad_left 1 -pad_right 1
estimate_parasitics -placement
repair_design -slew_margin 10 -cap_margin 10
repair_tie_fanout -separation 0 sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout -separation 0 sky130_fd_sc_hd__conb_1/LO
detailed_placement
report_worst_slack -max; report_tns -max
write_db $O/placed.odb

# ---------------------------------------------------------------- timing before the clock tree, clock tree, timing with it
estimate_parasitics -placement
repair_timing -setup -setup_margin 0.6 -repair_tns 100 -skip_last_gasp
slacks "placed"
# no delay buffers: they would run in every cycle to line up the few ungated registers with the gated ones; hold is repaired in the data
unset_dont_touch $pulse                                 ;# the tree may put its buffers before them
clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_8 -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} -sink_clustering_enable -no_insertion_delay -apply_ndr none
set_dont_touch $pulse
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
detailed_placement
estimate_parasitics -placement
e38_io 1 cold
repair_design -slew_margin 10 -cap_margin 10
detailed_placement
estimate_parasitics -placement
slacks "clock tree"; report_clock_skew; running
repair_timing -setup -setup_margin 0.4 -repair_tns 100
repair_timing -hold -hold_margin 0.35 -allow_setup_violations
detailed_placement
check_placement -verbose
estimate_parasitics -placement
slacks "repaired"
write_db $O/cts.odb
exit
