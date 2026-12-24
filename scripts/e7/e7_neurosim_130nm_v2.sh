#!/usr/bin/env bash
# =============================================================================
# e7_neurosim_130nm_v2.sh
#
# Purpose : Run the crossbar model at 130 nm, to answer the choice of the node with
#           a measurement, and leave the tool with the configuration that was found.
#
# Configuration
#   The baseline is the archived configuration reports/12e_neurosim/configs/
#   Param_neurosim_cellBit_2.cpp. The archived configurations of the runs at 1, 2
#   and 4 bits per cell differ in one line only, the cell precision, so area from
#   one run and energy from another may be combined. The configuration found in the
#   tool is saved before anything is changed, put back at the end and compared.
#
# The gate
#   Before the node is changed, the 22 nm run must reproduce the stored run: a chip
#   area of 2.52208 mm² and a total read dynamic energy of 131429 pJ. If it does
#   not, the script stops there and still restores the configuration found.
#
# The change
#   Only the node and the wire width move. Sub-array size, converter levels,
#   sense amplifier type and cell precision keep their values, so the comparison
#   has one variable.
#
# Place   : scripts/e7/
# Runtime : two runs of about twenty minutes each, plus three short rebuilds.
# =============================================================================
set -uo pipefail

NS=$HOME/NeuroSim/Inference_pytorch
PDIR=$NS/NeuroSIM
P=$PDIR/Param.cpp
ARCH=reports/12e_neurosim/configs/Param_neurosim_cellBit_2.cpp
FOUND=$PDIR/Param.cpp.found
OUT=$HOME/p2r_e7
TRACE=$NS/layer_record_LeNet5/trace_command.sh
mkdir -p "$OUT"

show () { grep -nE "^[[:space:]]*(SARADC|technode|wireWidth|numRowSubArray|numColSubArray|levelOutput|cellBit|numColMuxed|memcelltype) = " "$P"; }
restore_found () {
    echo; echo "---- putting the configuration found back ----"
    cp "$FOUND" "$P" && cd "$PDIR" && make -j4 > "$OUT/make_restore.log" 2>&1
    echo "rebuild exit status: $?"
    echo "difference against the saved copy, which should be empty:"
    diff "$FOUND" "$P" && echo "  identical"
    show
}

echo "=============================================================="
echo "P2R-E7 v2, started $(date '+%F %T')"
echo "=============================================================="

for F in "$P" "$ARCH" "$TRACE" "$PDIR/makefile"; do
    [ -f "$F" ] || { echo "ERROR: missing $F" >&2; exit 1; }
done

echo
echo "---- 1. the configuration as found ----"
show

echo
echo "---- 2. saving it ----"
if [ -f "$FOUND" ]; then
    echo "a saved copy already exists; comparing it with what is on disk now"
    diff "$FOUND" "$P" || { echo "ERROR: the saved copy and the current file differ. Resolve this by hand." >&2; exit 1; }
    echo "  identical, keeping the existing copy"
else
    cp "$P" "$FOUND" && echo "saved to $FOUND"
fi

echo
echo "---- 3. installing the baseline from the archived configuration ----"
cp "$ARCH" "$P"
show
echo "expected: SARADC false, technode 22, wireWidth 40, 64 by 64, levelOutput 32, cellBit 2"

echo
echo "---- 4. rebuild ----"
cd "$PDIR" || { restore_found; exit 1; }
make -j4 > "$OUT/make_22nm.log" 2>&1
echo "make exit status: $?"
tail -5 "$OUT/make_22nm.log"
ls -la "$PDIR/main"

echo
echo "---- 5. run at 22 nm, started $(date '+%F %T') ----"
cd "$NS" || { restore_found; exit 1; }
bash "$TRACE" > "$OUT/result_22nm_repro.log" 2>&1
echo "exit status: $?   finished $(date '+%F %T')"
echo "---- RAW ----"
grep -iE "Total Chip Area|Chip total|Energy Efficiency|Throughput|Compute efficiency|readLatency \(per image\)|clock period" "$OUT/result_22nm_repro.log"

echo
echo "=============================================================="
echo "GATE: does this reproduce the stored run"
A=$(grep -c "Total Chip Area: 2.52208 mm\^2" "$OUT/result_22nm_repro.log")
E=$(grep -c "Chip total readDynamicEnergy is: 131429pJ" "$OUT/result_22nm_repro.log")
echo "  area line matching 2.52208 mm^2      : $A"
echo "  energy line matching 131429 pJ       : $E"
if [ "$A" -lt 1 ] || [ "$E" -lt 1 ]; then
    echo "  RESULT: FAIL. The configuration is not the one behind the stored"
    echo "  figures, so nothing measured after a node change would be comparable."
    restore_found
    exit 1
fi
echo "  RESULT: PASS"
echo "=============================================================="

echo
echo "---- 6. moving the node, and nothing else ----"
sed -i -e 's/^\([[:space:]]*\)technode = 22;/\1technode = 130;/' \
       -e 's/^\([[:space:]]*\)wireWidth = 40;/\1wireWidth = 175;/' "$P"
show
echo "expected: only the node and the wire width have moved"

echo
echo "---- 7. rebuild ----"
cd "$PDIR" && make -j4 > "$OUT/make_130nm.log" 2>&1
echo "make exit status: $?"
ls -la "$PDIR/main"

echo
echo "---- 8. run at 130 nm, started $(date '+%F %T') ----"
cd "$NS" || { restore_found; exit 1; }
bash "$TRACE" > "$OUT/result_130nm.log" 2>&1
echo "exit status: $?   finished $(date '+%F %T')"
echo "---- RAW ----"
grep -iE "Total Chip Area|Chip total|Energy Efficiency|Throughput|Compute efficiency|readLatency \(per image\)|clock period" "$OUT/result_130nm.log"

echo
echo "---- 9. the area and energy split, both nodes ----"
for L in "$OUT/result_22nm_repro.log" "$OUT/result_130nm.log"; do
    echo "== $(basename "$L")"
    grep -iE "ADC|Accumulation|Other Peripheries|CIM array|Chip area" "$L" | head -14
done

restore_found

echo
echo "=============================================================="
echo "Reference, 5 June, 22 nm, cellBit 2:"
echo "  Total Chip Area 2.52208 mm2, CIM array 60901.3 um2"
echo "  Chip total readDynamicEnergy 131429 pJ"
echo "  readLatency per image 52522.3 ns, Energy Efficiency 5.14439 TOPS/W"
echo "I report the array and its converters after the scheme"
echo "conversion, 2.1542 mm2 for the two-bit differential scheme."
echo "Finished $(date '+%F %T')"
