# e37_timing.tcl   (P2R-E37: longest paths of a protection path at tt, before placement and without wires)
#   E36_LIB Liberty file   E37_BANKS the banks as cells (e37_banklib.py)   E36_NET netlist   E36_TOP top module
#   E37_OPS  names of the nets of the operand registers; without it only the longest path
# One line per group of paths: time after the clock edge that starts the path, slack with setup, start and end.
# A word is added two cycles after its read, and the entry arithmetic goes from register to register in two
# cycles (rtl/e37/e37_entry.v); all other paths have one cycle of 10 ns.
read_liberty $::env(E36_LIB)
read_liberty $::env(E37_BANKS)
read_verilog $::env(E36_NET)
link_design $::env(E36_TOP)
create_clock -name clk -period 10.0 [get_ports clk]
set_input_transition 0.1 [all_inputs]
set_false_path -from [get_ports rst_n]
set_input_delay 0 -clock clk [get_ports {rst_n layer_id* a0* start_req v_bus* base* pcm_partial* pcm_valid}]
set banks [get_pins -hierarchical *U_BANK/clk]
set_multicycle_path -setup 2 -from $banks
proc longest {name args} {
    set pe [eval find_timing_paths -path_delay max $args]
    if {[llength $pe] == 0} { puts "Error: no path: $name"; return }
    set p [lindex $pe 0]
    set arr [get_property [lindex [get_property $p points] end] arrival]
    set slack [get_property $p slack]
    set from [get_property [get_property $p startpoint] full_name]
    set to [get_property [get_property $p endpoint] full_name]
    puts [format "path %-46s %6.2f ns, slack %6.2f ns, %s   %s -> %s" $name $arr $slack [expr {$slack >= 0 ? "met" : "VIOLATED"}] $from $to]
}
proc registers {pattern} {                      # clock and data pins of the registers that drive the nets
    set ck {}; set d {}
    foreach n [get_nets -hierarchical $pattern] {
        foreach p [get_pins -of_objects $n] {
            if {[string match */Q [get_property $p full_name]]} {
                set c [string range [get_property $p full_name] 0 end-2]
                lappend ck [get_pins $c/CLK]; lappend d [get_pins $c/D]
            }
        }
    }
    if {[llength $ck] == 0} { puts "Error: no registers $pattern"; exit 1 }
    return [list $ck $d]
}
if {![info exists ::env(E37_OPS)]} {              # another design: its longest path only
    longest "all paths, least slack"
    exit
}
lassign [registers $::env(E37_OPS)] opck opd
lassign [registers *U_ENTRY_ar_*] arck ard
set_multicycle_path -setup 2 -to $ard
puts "path operand registers: [llength $opck], registers of the entry arithmetic: [llength $arck], banks: [llength $banks]"
if {[llength $banks] == 0} { puts "Error: banks not found"; exit 1 }
set entry [get_ports {a0* layer_id*}]
set gates [get_pins -hierarchical *U_BCG/GATE]
set pins [get_pins -hierarchical {*U_BANK/csb *U_BANK/addr*}]
longest "all paths, least slack"
longest "entry arithmetic, two cycles" -to $ard
longest "lane-0 address to the clock gates of the banks" -from $entry -to $gates
longest "lane-0 address to the registers" -from $entry
longest "bank read to the sum register, two cycles" -from $banks
longest "operand registers to the sum register" -from $opck
longest "map word to the clock gates of the banks" -to $gates
longest "map word to the pins of the banks" -to $pins
longest "map word to the operand registers" -to $opd
