#!/usr/bin/env bash
# =============================================================================
# e36_bank.sh <bits> <words per row>   (P2R-E36: an SRAM bank of 128 words after layout)
#
# The bank of E10.1 (variant S: the sense-side precharge drawn in the layout) with
# another word width: generation with OpenRAM, flat extraction with the capacitance
# of every net, LVS, and the read energy at tt, 25 C, 1.80 V with the sequence r10,
# by the scripts of E8.4c and E8.4f.
#   8 4    the bank of the accelerator, as a check of this installation
#   13 2   the bank of the list (64 rows x 26 columns, the smallest layout)
#   13 4   the same words in 32 rows x 52 columns
# With an odd word width OpenRAM e16d9eb mirrors the sense amplifier and the write
# driver of the spare column by the number of the data bit in place of the number of
# the column, which joins the two bit lines of that column; apply
# scripts/e36/openram_spare_column_mirror.patch to the OpenRAM folder first.
#
# Usage (from the repository root)
#   OPENRAM=<OpenRAM folder> PDK_ROOT=<folder with sky130A> bash scripts/e36/e36_bank.sh 13 2
#   magic, netgen and ngspice from the path; OPENRAM_PY: the python3 with numpy and scipy
# Work folder: E36_WORK (default work_e36). Results: reports/e36/bank/<macro>/
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
B=${1:?word width}; WPR=${2:?words per row}
: "${OPENRAM:?the OpenRAM folder}" "${PDK_ROOT:?the folder with sky130A}"
export PDK_ROOT; PY=${OPENRAM_PY:-python3}
NAME=sky130_sram_128x${B}_wpr$WPR
mkdir -p "${E36_WORK:-work_e36}/bank/$NAME/ext"; W=$(cd "${E36_WORK:-work_e36}/bank" && pwd)
MAC=$W/$NAME; X=$MAC/ext; S=$ROOT/scripts; OUT=reports/e36/bank/$NAME
mkdir -p "$W/configs" "$MAC/lvs" "$MAC/mc" "$OUT"
T=$PDK_ROOT/sky130A/libs.tech; MODELS=$T/ngspice/sky130.lib.spice

cp reports/e8_rom/e8_4f/configs/sky130_sram_common.py "$W/configs/"
cat > "$W/configs/$NAME.py" <<EOF
word_size = $B
num_words = 128
words_per_row = $WPR
human_byte_size = "128words"
write_size = $B
num_rw_ports = 1
num_r_ports = 0
num_w_ports = 0
ports_human = '1rw'
num_spare_cols = 1
num_spare_rows = 1

import os
exec(open(os.path.join(os.path.dirname(__file__), 'sky130_sram_common.py')).read())
output_name = "$NAME"
output_path = "$MAC/"
netlist_only = False
check_lvsdrc = False
EOF
( export OPENRAM_HOME=$OPENRAM/compiler OPENRAM_TECH=$OPENRAM/technology
  export PYTHONPATH=$OPENRAM/compiler:$OPENRAM/technology/sky130:$OPENRAM/technology/sky130/custom
  cd "$OPENRAM" && "$PY" -u "$S/e8/sram/e8_4f_openram_spc.py" -v "$W/configs/$NAME.py" ) > "$MAC/gen.log" 2>&1
grep -E "Rows:" "$MAC/gen.log" | tail -1 | sed 's/.*Rows/Rows/'; grep -m1 SIZE "$MAC/$NAME.lef"

cat > "$X/extract.tcl" <<EOF
drc off
gds flatten true
gds ordering true
gds read $MAC/$NAME.gds
load $NAME
select top cell
expand
readspice $MAC/$NAME.sp
extract do local
extract all
ext2spice hierarchy off
ext2spice format ngspice
ext2spice renumber off
ext2spice scale off
ext2spice blackbox on
ext2spice subcircuit top on
ext2spice global off
ext2spice rthresh infinite
ext2spice cthresh infinite
ext2spice -o $X/$NAME.flat_lvs.spice
ext2spice cthresh 0
ext2spice -o $X/$NAME.flat_pex.spice
quit -noprompt
EOF
( cd "$X" && magic -dnull -noconsole -rcfile "$T/magic/sky130A.magicrc" < extract.tcl > magic_extract.log 2>&1 )
python3 "$S/e8/sram/e8_4c_sram_tools.py" lvsprep --layout "$X/$NAME.flat_lvs.spice" --ref "$MAC/$NAME.lvs.sp" --out "$MAC/lvs" > /dev/null
( cd "$MAC/lvs" && netgen -batch lvs "layout.spice $NAME" "reference.spice $NAME" "$T/netgen/sky130A_setup.tcl" lvs_report.txt > netgen.log 2>&1 )
python3 "$S/e8/sram/e8_4c_sram_tools.py" lvscheck --report "$MAC/lvs/lvs_report.txt" --log "$MAC/lvs/netgen.log" --json "$MAC/lvs/lvscheck.json" > "$MAC/lvs/lvscheck.txt"
sed -n "1p" "$MAC/lvs/lvscheck.txt" | cut -c1-120
python3 "$S/e8/sram/e8_4c_sram_tools.py" modelcheck --sp "$X/$NAME.flat_pex.spice" --models "$MODELS" --corner tt --ngspice "$(command -v ngspice)" \
  --dir "$MAC/mc" --json "$MAC/mc/mc.json" --plain-nfet > /dev/null
AL=$(python3 -c "import json,sys; print('--pfet-pass-alias' if json.load(open(sys.argv[1]))['pfet_pass_alias'] else '')" "$MAC/mc/mc.json")
# eight words in eight rows and all columns, written and read back; every read is followed by a stopped clock, as in the system
SEQ=$(python3 - "$WPR" "$B" <<'EOF'
import sys
wpr, bits = int(sys.argv[1]), int(sys.argv[2])
rows, f = 128 // wpr, (1 << bits) - 1
rc = [(0, 0), (rows - 1, wpr - 1), (rows // 2, wpr // 2 - 1), (rows // 4, wpr // 2), (1, 3 % wpr),
      (3 * rows // 4, (wpr * 3) // 4), (rows // 8, 1 % wpr), (7 * rows // 8, wpr - 2)]
ad = []
for r, c in rc:
    a = (r % rows) * wpr + (c % wpr)
    if a not in ad:
        ad.append(a)
low = (1 << (bits // 2)) - 1
data = [0, f, 0, f, 0x15555 & f, 0xAAAA & f, low, f ^ low][:len(ad)]
print("i i " + " ".join(f"w:{a}:{d:x}" for a, d in zip(ad, data)) + " i " + " ".join(f"r:{a} s:10" for a in ad) + " i i s:60")
EOF
)
SUB=$(awk '{for (i = 2; i <= NF; i++) {if ($i == "VSUBS") v++; else if ($i == "SUB") s++}} END {print (v >= s) ? "VSUBS" : "SUB"}' "$X/$NAME.flat_pex.spice")
python3 "$S/e8/sram/e8_4c_sram_bench.py" bench --sp "$X/$NAME.flat_pex.spice" --top "$NAME" --models "$MODELS" --corner tt --out "$MAC/r10" --seq "$SEQ" \
  --period 10 --word-bits "$B" --sanitize --tie-cell-sub --substrate "$SUB" --tie-float-gates --plain-nfet --uic --ic-cells --threads 1 --tmax 0.05 $AL \
  --probe "__s_en0,__p_en_bar0,__wl_en0,__w_en0" > "$MAC/bench.txt" 2>&1
( cd "$MAC/r10" && ngspice -b tb.sp > ngspice.log 2>&1 )
python3 "$S/e8/sram/e8_4c_sram_bench.py" analyze --dir "$MAC/r10" > "$OUT/result.txt"
cp "$MAC/$NAME.lef" "$MAC/lvs/lvscheck.json" "$OUT/"
python3 - "$MAC/r10/result.json" "$OUT/result.json" <<'EOF'
import json, os, sys
def names(v):      # file names without their folders
    if isinstance(v, dict):
        return {k: names(x) for k, x in v.items()}
    if isinstance(v, list):
        return [names(x) for x in v]
    return os.path.basename(v) if isinstance(v, str) and v.startswith("/") else v
json.dump(names(json.load(open(sys.argv[1]))), open(sys.argv[2], "w"), indent=1)
EOF
tail -1 "$OUT/result.txt" | cut -c1-200
