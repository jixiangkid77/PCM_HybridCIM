# e41_timing.tcl   (P2R-E41: longest path of every group before placement, against the cycles that the RTL gives it)
#   E41_NET netlist   E41_TOP its module   E41_LIB library of the corner
# No wires, ideal clock of 10 ns. A line per group: delay from the clock edge (or from the input, which changes with
# it) to the register, setup time included, and the time it has. The cycles are those of the header of
# rtl/e41/e41_exact.v; the benches keep them. The last line is the worst slack of the whole netlist with these cycles
# as exceptions, every other path and the enables of the clock gates in one cycle.
read_liberty $::env(E41_LIB)
read_verilog $::env(E41_NET)
link_design $::env(E41_TOP)
create_clock -name clk -period 100 [get_ports clk]
set_input_transition 0.15 [all_inputs]
set_input_delay 0 -clock clk [get_ports -quiet {mask* s0* num* row0* v_bus* bank_q* rd0 go rst_n}]
set_output_delay 0 -clock clk [all_outputs]
set_load 0.02 [all_outputs]
proc regs {patterns {not {}}} {                           ;# clock pins and data pins of the registers whose outputs drive the nets
    set ck {}; set d {}; array set had {}
    foreach n [get_nets -quiet $patterns] {
        if {$not ne {} && [string match $not [get_property $n full_name]]} { continue }
        foreach p [get_pins -of_objects $n] {
            set f [get_property $p full_name]
            if {[string match */Q $f]} { set c [string range $f 0 end-2]; if {[info exists had($c)]} { continue }; set had($c) 1; lappend ck [get_pins $c/CLK]; lappend d [get_pins $c/D] }
        }
    }
    return [list $ck $d]
}
proc longest {name cycles from to} {
    if {[llength $from] == 0 || [llength $to] == 0} { return }
    set p [find_timing_paths -from $from -to $to]
    if {[llength $p] == 0} { return }
    set x [expr {100.0 - [get_property [lindex $p 0] slack]}]
    puts [format "path %-34s %6.2f ns of %2d %s" $name $x [expr {10 * $cycles}] [expr {$x <= 10 * $cycles ? "" : "LONG"}]]
}
lassign [regs {q* w* U_SUM_v* U_SUM_w*}] pck pd
lassign [regs {*U_SUM*_h* *first_h}] hck hd
lassign [regs {sum* U_SUM_sum*}] sck sd
lassign [regs {*first} *first_h] fck fd
lassign [regs {row* *U_ROUTE_row* *U_PICK_row*}] rck rd
lassign [regs {row_n*}] nck nd
puts "registers: activations and weights [llength $pck], groups [llength $hck], sum [llength $sck], row [llength $rck]"
if {$::env(E41_TOP) eq {e41_exact} && !([llength $pck] && [llength $sck] && [llength $rck] && [llength $nck])} { puts "Error: a group of registers was not found"; exit 1 }
set pins [get_ports {bank_en* bank_row*}]
set in [get_ports -quiet {mask* s0* num* row0*}]
set other {}; set seen {}
foreach c [concat $pck $hck $sck $rck $fck] { dict set seen [get_property $c full_name] 1 }
foreach c [all_registers -clock_pins] { if {![dict exists $seen [get_property $c full_name]]} { lappend other $c } }
longest "first place and lanes to bank" 2 $in $pins
longest "lanes to activation" 4 $in $pd
longest "activation to its bank" 4 [get_ports v_bus*] $pd
longest "row to activation" 2 $rck $pd
longest "product, to group or sum" 2 $pck [concat $hd $sd]
longest "groups to sum" 2 $hck $sd
longest "sum to sum" 2 [concat $sck $fck] $sd
longest "control to bank" 1 [concat $other [get_ports {rd0 go}]] $pins
create_clock -name clk -period 10 [get_ports clk]
proc cycles {n from to} { if {[llength $from] && [llength $to]} { set_multicycle_path $n -setup -from $from -to $to } }
set_false_path -from [get_ports rst_n]
cycles 2 $in $pins
cycles 4 $in [concat $pd [all_registers -data_pins]]
cycles 2 $in $nd
cycles 4 [get_ports v_bus*] $pd
cycles 2 $rck [concat $pd [all_registers -data_pins]]
cycles 2 $pck [concat $hd $sd]
cycles 2 $hck $sd
cycles 2 [concat $sck $fck] $sd
set p [lindex [find_timing_paths -path_delay max] 0]
puts [format "worst slack %.2f ns, to %s" [get_property $p slack] [get_property [get_property $p endpoint] full_name]]
