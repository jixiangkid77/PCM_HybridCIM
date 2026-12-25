#!/usr/bin/env bash
# =============================================================================
# e38_rom_gds.sh   (P2R-E38: the layouts of the seven ROM macros of model A)
#
# E9 keeps of every ROM macro its stored bits, abstract and records. For the abstracts with every
# piece of drawn metal (e38_abstract.py) and for the check of the wires of the block against the
# inside of the macros (e38_overlay.py) the layouts are generated again from the stored bits. The
# compiler does not always lead an output to the border at the same place, so the block takes the
# pins of these layouts; each of them is compared with its netlist (step lvs).
#
# Usage (from the repository root)
#   PDK_ROOT=<folder with sky130A> OPENRAM=<OpenRAM e16d9eb with sky130 cells> bash scripts/e38/e38_rom_gds.sh [gds | lvs]
#   gds (default) generates the layouts, lvs extracts and compares them; magic and netgen from the path
# Results: $E38_WORK/romgds/<macro>/<macro>.gds, .lef and .lvs.sp; reports/e38/layout/rom_lvs.txt
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
: "${PDK_ROOT:?the folder with sky130A}" "${OPENRAM:?the folder of OpenRAM}"
export PDK_ROOT; PY=${OPENRAM_PY:-python3}; W=${E38_WORK:-work_e38}/romgds; mkdir -p "$W"; W=$(cd "$W" && pwd); T=$PDK_ROOT/sky130A/libs.tech
OUT=reports/e38/layout/rom_lvs.txt

gds() {
  local g N D
  for g in 0 1 2 3 4 5 6; do
    N=e9rom_A_40x2688_w8_r48k$g; D=$W/$N; mkdir -p "$D"
    if [ ! -s "$D/$N.gds" ]; then
      { echo 'tech_name = "sky130"'; echo "nominal_corner_only = True"; echo 'route_supplies = "ring"'; echo "check_lvsdrc = False"; echo "word_size = 5"
        echo "rom_data = \"$ROOT/reports/e9_rom/e9_2/bins/$N.bin\""; echo 'data_type = "bin"'; echo "output_name = \"$N\""; echo "output_path = \"$D/\""; echo "words_per_row = 8"; echo "use_nix = False"; } > "$D/cfg_$N.py"
      ( export OPENRAM_HOME=$OPENRAM/compiler OPENRAM_TECH=$OPENRAM/technology
        export PYTHONPATH=$OPENRAM/compiler:$OPENRAM/technology/sky130:$OPENRAM/technology/sky130/custom
        cd "$OPENRAM" && "$PY" -u rom_compiler.py -v "$D/cfg_$N.py" ) > "$D/gen.log" 2>&1
    fi
    echo "$N: $(grep -c "PIN dout0" "$D/$N.lef") outputs, $(stat -c %s "$D/$N.gds") bytes"
  done
}

lvs() {   # flat extraction and comparison as in E9
  local g N D
  : > "$OUT"
  for g in 0 1 2 3 4 5 6; do
    N=e9rom_A_40x2688_w8_r48k$g; D=$W/$N; mkdir -p "$D/lvs"
    { echo "drc off"; echo "gds flatten true"; echo "gds ordering true"; echo "gds read $D/$N.gds"; echo "load $N"; echo "select top cell"; echo "expand"; echo "readspice $D/$N.sp"
      echo "extract do local"; echo "extract all"
      echo "ext2spice hierarchy off"; echo "ext2spice format ngspice"; echo "ext2spice renumber off"; echo "ext2spice scale off"; echo "ext2spice blackbox on"; echo "ext2spice subcircuit top on"
      echo "ext2spice global off"; echo "ext2spice rthresh infinite"; echo "ext2spice cthresh infinite"; echo "ext2spice -o $D/lvs/flat.spice"; echo "quit -noprompt"; } > "$D/lvs/extract.tcl"
    ( cd "$D/lvs" && magic -dnull -noconsole -rcfile "$T/magic/sky130A.magicrc" < extract.tcl > magic.log 2>&1 )
    sed 's/sky130_fd_pr__special_nfet_01v8/sky130_fd_pr__nfet_01v8/g' "$D/lvs/flat.spice" > "$D/lvs/layout.spice"
    ( cd "$D/lvs" && netgen -batch lvs "layout.spice $N" "$D/$N.sp $N" "$T/netgen/sky130A_setup.tcl" lvs_report.txt > netgen.log 2>&1 )
    echo "$N: $(grep -E "^Number of devices" "$D/lvs/lvs_report.txt" | tail -1 | tr -s ' |' ' '); $(grep -E "Final result|match uniquely|do not match" "$D/lvs/netgen.log" | tail -1)" | tee -a "$OUT"
  done
  [ "$(grep -c "match uniquely" "$OUT")" = 7 ]
}

case "${1:-gds}" in gds|lvs) "$1" ;; *) echo "steps: gds lvs" >&2; exit 1 ;; esac
