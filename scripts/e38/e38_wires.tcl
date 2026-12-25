# e38_wires.tcl   (P2R-E38: capacitance and resistance of the wires of the routed block at one corner of the wires)
#   E38_OUT   folder with block.odb (scripts/e38/e38_route.tcl)
#   E38_RCX   extraction rules of the corner; those that the process kit prefers, with the coupling of neighbouring wires
#   E38_WIRES name of the corner in the output, block_<name>.spef: min, nom or max
# One run per corner: the rules are read once in a run.
read_db $::env(E38_OUT)/block.odb
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(E38_RCX)
write_spef $::env(E38_OUT)/block_$::env(E38_WIRES).spef
exit
