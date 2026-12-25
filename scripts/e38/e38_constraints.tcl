# e38_constraints.tcl   (P2R-E38: clock and path exceptions of the protection path, for timing, placement and routing)
#   E38_PERIOD clock period in ns (10)   E38_KIND map, list or par
#   E38_IN     arrival of the inputs after the clock edge in ns (default 2.0), an assumption: they come from the registers of
#              the engines through the selection of the running one, and I take these registers to be clocked as the register of
#              the start (rdy) of this block, with its clock tree
# Every exception is a time that the RTL keeps and checks in simulation (rtl/e38/e38_exact.v, e38_par.v, e38_entry.v):
#   - the slot of the buffered word, the word itself and the first place of the layer (a register, written with
#     the slot) are stable for two cycles before any use (rtl/e38/e38_ahead.v); with 25 banks from the start to the read (rtl/e38/e38_par.v);
#   - a word is taken two cycles after its read; the products of a row are added two cycles after it was taken;
#   - the activations of the list are first used one cycle after the start of the step;
#   - the entry arithmetic goes from register to register in three cycles (rtl/e38/e38_entry.v);
#   - a ROM word is taken into the buffer five cycles after the edge of the clock register of its macro, at the edge at which
#     that register goes low again (rtl/e38/e38_core.v): the wire to the macro, its access, the wire back and the selection of
#     the macro, which is chosen at the first of the two edges, fit in between, and the outputs of the macro move only after
#     its clock has fallen (hold). The select rises one cycle after the clock: four cycles, and an access 10 ns shorter;
#   - the address of a ROM macro has to stand at its pins 2 ns before the clock register of the macro may switch.
# Where such a path ends at an enable or a selection, its last gate is kept (rtl/e38/e38_cells.v), and scripts/e38/e38_transit.py
# shows that nothing passes at the edges in between.
# The skew of the laid-out tree is in the timing after routing. With E38_MARGIN=1 a clock uncertainty of 0.25 ns (setup) and 0.10 ns
# (hold) is taken off, and every delay counts 5 % longer or shorter, whichever is worse (variation within the chip).
# The reset has to keep the hold time too: a register that left it a cycle before another would start the unit wrongly.
proc e38_regs {patterns} {                       ;# clock and data pins of the registers that drive the nets; a|b: either name
    set ck {}; set d {}
    foreach pattern $patterns {
        set found 0
        set nets {}
        foreach q [split $pattern |] { foreach n [get_nets -quiet -hierarchical $q] { lappend nets $n } }
        foreach n $nets {
            foreach p [get_pins -of_objects $n] {
                if {[string match */Q [get_property $p full_name]]} {
                    set c [string range [get_property $p full_name] 0 end-2]
                    lappend ck [get_pins $c/CLK]; lappend d [get_pins $c/D]; incr found
                }
            }
        }
        if {$found == 0} { puts "Error: no registers $pattern"; exit 1 }
    }
    return [list $ck $d]
}
set period [expr {[info exists ::env(E38_PERIOD)] ? $::env(E38_PERIOD) : 10.0}]
set kind   [expr {[info exists ::env(E38_KIND)] ? $::env(E38_KIND) : "map"}]
set in     [expr {[info exists ::env(E38_IN)] ? $::env(E38_IN) : 2.0}]
create_clock -name clk -period $period [get_ports clk]
if {[info exists ::env(E38_MARGIN)]} {
    set_clock_uncertainty -setup 0.25 [get_clocks clk]
    set_clock_uncertainty -hold 0.10 [get_clocks clk]
    set_timing_derate -early 0.95
    set_timing_derate -late 1.05
}
set_input_transition 0.15 [all_inputs]
set data [get_ports {layer_id* a0* start_req v_bus* base* pcm_partial* pcm_valid rst_n}]
lassign [e38_regs [expr {$kind == "par" ? "pend|*U_LOC*pend*" : "*U_AHEAD_rdy*"}]] refck refd
set ref [lindex $refck 0]
# The registers at both ends outside have the clock arrival of the register of the start. With the propagated clock the caller
# repeats e38_io after set_propagated_clock (scene: the corner whose arrival counts, where several are loaded).
proc e38_io {{propagated 0} {scene ""}} {
    global ref in data
    set early 0.0; set late 0.0
    if {$propagated} {
        find_timing_paths -path_delay max
        with_output_to_variable t [list eval report_arrival -digits 4 [expr {$scene eq "" ? "" : "-scene $scene"}] [list $ref]]
        if {![regexp {\(clk \^\) r (-?[\d.]+):(-?[\d.]+)} $t -> early late]} { puts "Error: no clock arrival at the reference register"; exit 1 }
        puts "clock arrival at the register of the start: $early to $late ns"
    }
    set_input_delay -max [expr {$in + $late}] -clock clk $data
    set_input_delay -min [expr {0.5 + $early}] -clock clk $data
    set_output_delay -max [expr {2.0 - $early}] -clock clk [all_outputs]
    set_output_delay -min [expr {0.0 - $late}] -clock clk [all_outputs]
}
e38_io
set_load 0.02 [all_outputs]
set banks [concat [get_pins -quiet -hierarchical *U_BANK/clk] [get_pins -quiet -hierarchical *U_BANK/clk0]]
if {[llength $banks] == 0} { puts "Error: no banks"; exit 1 }
# The clock pulse of a bank rises through the direct input of its OR gate and falls through the delayed one (rtl/e38/e38_cells.v).
# Every bank path starts at the rising edge, so the delayed input is left out; e38_pulses measures the pulse with both.
proc e38_arc {direct delayed} {
    foreach g [get_cells -hierarchical *U_PULSE*U_OR] {
        foreach {pin on} [list A $direct B $delayed] { if {$on} { catch {unset_disable_timing -from $pin -to X $g} } else { set_disable_timing -from $pin -to X $g } }
    }
}
if {[llength [get_cells -quiet -hierarchical *U_PULSE*U_OR]] != [llength $banks]} { puts "Error: a bank without its clock pulse"; exit 1 }
e38_arc 1 0
proc e38_pulses {{scene ""}} {                    ;# ns for which the clock is high at each bank, and whether the simulations of the banks cover it
    global banks
    set opt [expr {$scene eq "" ? "" : "-scene $scene"}]
    foreach {direct delayed edge var} {1 0 r up 0 1 f down} {
        e38_arc $direct $delayed
        find_timing_paths -path_delay max
        foreach p $banks {
            with_output_to_variable t [list eval report_arrival -digits 4 $opt [list $p]]
            if {![regexp [string map [list EDGE $edge] {EDGE (-?[\d.]+):(-?[\d.]+)}] $t -> a b]} { puts "Error: no clock arrival at [get_property $p full_name]: $t"; exit 1 }
            set ${var}([get_property $p full_name]) [list $a $b]
        }
    }
    e38_arc 1 0
    set lo 1e9; set hi 0
    foreach n [array names up] {
        set lo [expr {min($lo, [lindex $down($n) 0] - [lindex $up($n) 1])}]; set hi [expr {max($hi, [lindex $down($n) 1] - [lindex $up($n) 0])}]
    }
    return [list $lo $hi]
}

lassign [e38_regs {*U_ENTRY_k_a*|*U_ARITH_a0* *U_ENTRY_k_l*|*U_ARITH_layer_id*}] kck kd
lassign [e38_regs {*U_ENTRY_r_e* *U_ENTRY_r_v*|*U_ENTRY_v* *U_ENTRY_r_f*|*U_ENTRY_f_q*}] arck ard
set_multicycle_path -setup 3 -from $kck -to $ard
set_multicycle_path -hold  2 -from $kck -to $ard

if {$kind == "par"} {
    lassign [e38_regs {*cur_slot* *cur_v* *buf_w*|*U_PLACE_words*}] lsck lsd
} else {
    lassign [e38_regs {*U_AHEAD_ls* *U_AHEAD_lv* *buf_w*|*U_PLACE_words*}] lsck lsd
    lassign [e38_regs [expr {$kind == "list" ? "*U_AHEAD_lk*" : "*lbase*|*U_PLACE_base*"}]] lkck lkd
    set lsck [concat $lsck $lkck]
}
lassign [e38_regs {sum[*]|sum_*|*U_EXACT_sum_*}] sumck sumd
set banked [get_pins -hierarchical {*U_BANK/addr* *U_BCG/GATE}]
if {$kind == "par"} {
    # cur_slot also decides on the start: the exception is for the ways through the word of the entry only
    lassign [e38_regs {*BANK*q*}] opck opd
    set word [get_pins {U_EXACT/mask* U_EXACT/q0* U_EXACT/m0*}]
    set_multicycle_path -setup 2 -from $lsck -through $word
    set_multicycle_path -hold  1 -from $lsck -through $word
    set_multicycle_path -setup 4 -from $opck -to $sumd
    set_multicycle_path -hold  3 -from $opck -to $sumd
    set_multicycle_path -setup 5 -from $banks -to $sumd
    set_multicycle_path -hold  4 -from $banks -to $sumd
} else {
    set_multicycle_path -setup 2 -from $lsck
    set_multicycle_path -hold  1 -from $lsck
    if {$kind == "map"} { lassign [e38_regs {*g_m*q* w[*]|*U_MAC_w*|*U_EXACT_w_*}] opck opd } else {
        lassign [e38_regs {*g_l*on* w[*]|*U_MAC_w*|*U_EXACT_w_*}] opck opd
        set_multicycle_path -setup 2 -from [get_ports v_bus*]          ;# selected behind the word, from cycle s+1 on
        set_multicycle_path -hold  1 -from [get_ports v_bus*]
    }
    set_multicycle_path -setup 2 -from [concat $opck $sumck] -to $sumd
    set_multicycle_path -hold  1 -from [concat $opck $sumck] -to $sumd
    set_multicycle_path -setup 2 -from $banks
    # hold: the outputs of a bank move after its next read, at the same edge at which the words are taken
    set_multicycle_path -hold  1 -from $banks
}
set roms [get_pins -quiet -hierarchical *U_ROM/dout0*]
lassign [e38_regs {*cap_m*}] mck md
set_multicycle_path -setup 5 -through $roms
set_multicycle_path -hold  4 -through $roms
set_multicycle_path -setup 5 -from $mck
set_multicycle_path -hold  4 -from $mck
lassign [e38_regs {*rom_cs*}] sck sd
set_multicycle_path -setup 4 -from $sck -through $roms
set_multicycle_path -hold  3 -from $sck -through $roms
set romaddr [get_pins -hierarchical *U_ROM/addr0*]
set_max_delay -ignore_clock_latency 8.0 -to $romaddr
puts "exceptions: [llength $kck] address registers, [llength $lsck] registers of the word, [llength $opck] of operands and words, [llength $sumck] of the sum, [llength $banks] banks"
