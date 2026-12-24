#!/usr/bin/env bash
# =============================================================================
# e37_bank.sh <words> <bits> <words per row> [layout | lib | read]   (P2R-E37: an SRAM bank after layout)
#
# "lib" writes the timing libraries of the netlist alone, with the output load of 6.89 fF
# and with the default loads of the compiler, as E10.1.
# The bank of E10.1 (variant S: the sense-side precharge drawn in the layout) with more
# words. "layout" only generates it (its size, for the choice of the words per row);
# "read" (default) goes on with the extraction of the flattened layout with the capacitance
# of every net, LVS, and the read energy and access time with the sequence r10, by the
# scripts of E8.4c and E8.4f, as scripts/e36/e36_bank.sh. The unread rows of the simulated
# netlist are lumped (e37_lump.py; E37_FULL=1 keeps every cell). A finished layout,
# extraction or netlist is not repeated.
#   128 8 4                the bank of E10.1, to check the extraction and the lumping
#   400 8 4                a bank of the final design (5 % of the weights in 8 banks)
#   400 13 4               a bank of the list
#   1600 8 8               a bank of the map at 20 %
#   400 8 2, 400 8 8, 400 13 8, 800 8 8, 800 13 8: other words per row, and the size at 10 %
# E37_CONDS: the conditions corner:temperature, default "tt:25"; the bank of the final
#   design also at ss:25 ff:25 ff:85 tt:85 tt:-40, as E10.1c.
# With an odd word width apply scripts/e36/openram_spare_column_mirror.patch to the
# OpenRAM folder first (scripts/e36/e36_bank.sh).
#
# Usage (from the repository root)
#   OPENRAM=<OpenRAM folder> PDK_ROOT=<folder with sky130A> bash scripts/e37/e37_bank.sh 400 8 4
#   magic, netgen and ngspice from the path; OPENRAM_PY: the python3 with numpy and scipy
# Work folder: E37_WORK (default work_e37). Results: reports/e37/bank/<macro>/
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
N=${1:?words}; B=${2:?word width}; WPR=${3:?words per row}; STEP=${4:-read}
: "${OPENRAM:?the OpenRAM folder}" "${PDK_ROOT:?the folder with sky130A}"
export PDK_ROOT; PY=${OPENRAM_PY:-python3}
NAME=sky130_sram_${N}x${B}_wpr$WPR
mkdir -p "${E37_WORK:-work_e37}/bank/$NAME/ext"; W=$(cd "${E37_WORK:-work_e37}/bank" && pwd)
MAC=$W/$NAME; X=$MAC/ext; S=$ROOT/scripts; OUT=reports/e37/bank/$NAME
mkdir -p "$W/configs" "$MAC/lvs" "$MAC/mc" "$OUT"
T=$PDK_ROOT/sky130A/libs.tech; MODELS=$T/ngspice/sky130.lib.spice

cp reports/e8_rom/e8_4f/configs/sky130_sram_common.py "$W/configs/"
cat > "$W/configs/$NAME.py" <<EOF
word_size = $B
num_words = $N
words_per_row = $WPR
human_byte_size = "${N}words"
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
if [ ! -s "$MAC/$NAME.lef" ]; then
( export OPENRAM_HOME=$OPENRAM/compiler OPENRAM_TECH=$OPENRAM/technology
  export PYTHONPATH=$OPENRAM/compiler:$OPENRAM/technology/sky130:$OPENRAM/technology/sky130/custom
  cd "$OPENRAM" && "$PY" -u "$S/e8/sram/e8_4f_openram_spc.py" -v "$W/configs/$NAME.py" ) > "$MAC/gen.log" 2>&1
fi
cp "$MAC/$NAME.lef" "$OUT/"
echo "$NAME $(grep -m1 SIZE "$MAC/$NAME.lef")"
if [ "$STEP" = layout ]; then exit 0; fi
if [ "$STEP" = lib ]; then
  for LV in l689 ldef; do
    D=$MAC/lib_$LV; mkdir -p "$D/configs" "$D/out"
    cp reports/e8_rom/e8_4f/configs/sky130_sram_common.py "$D/configs/"
    { grep -v "^output_path\|^netlist_only" "$W/configs/$NAME.py"
      if [ "$LV" = ldef ]; then echo "use_specified_load_slew = None"; fi
      echo "output_path = \"$D/out/\""; echo "netlist_only = True"; } > "$D/configs/$NAME.py"
    ( export OPENRAM_HOME=$OPENRAM/compiler OPENRAM_TECH=$OPENRAM/technology
      export PYTHONPATH=$OPENRAM/compiler:$OPENRAM/technology/sky130:$OPENRAM/technology/sky130/custom
      cd "$OPENRAM" && "$PY" -u sram_compiler.py -v "$D/configs/$NAME.py" ) > "$D/gen.log" 2>&1
    cp "$D"/out/*.lib "$OUT/lib_$LV.lib"
    echo "$NAME $LV: $(grep -m1 -oE "Loads: \[[^]]*\]" "$D/gen.log") $(grep -m1 -oE "Dynamic Power: [0-9.eE+-]+ mW" "$D/gen.log") $(grep -m1 -oE "Leakage Power: [0-9.eE+-]+ mW" "$D/gen.log")"
  done | tee "$OUT/lib.txt"
  exit 0
fi

tcl() { ( cd "$X" && magic -dnull -noconsole -rcfile "$T/magic/sky130A.magicrc" < "$1.tcl" > "magic_$1.log" 2>&1 ); }
if [ ! -e "$X/extract.done" ]; then
cat > "$X/extract.tcl" <<EOF
drc off
gds flatten true
gds ordering true
gds read $MAC/$NAME.gds
load $NAME
select top cell
expand
flatten ${NAME}_f
load ${NAME}_f
select top cell
cellname delete $NAME
cellname rename ${NAME}_f $NAME
readspice $MAC/$NAME.sp
extract do local
extract all
quit -noprompt
EOF
tcl extract
grep -q "^Total of" "$X/magic_extract.log" && touch "$X/extract.done"
fi
if [ ! -e "$X/spice.done" ]; then
cat > "$X/spice.tcl" <<EOF
drc off
load $NAME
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
tcl spice
grep -q "^.ends" "$X/$NAME.flat_pex.spice" && touch "$X/spice.done"
fi
# the nets of the flattened layout with the separator that the bench of E8.4c expects
python3 - "$X/$NAME.flat_pex.spice" "$X/$NAME.nets.spice" <<'EOF'
import sys
out = []
for ln in open(sys.argv[1]):
    if ln[:1] in "XC":
        ln = " ".join(x.replace(".", "/") if x[:1].isalpha() and "=" not in x else x for x in ln.split(" "))
    out.append(ln)
open(sys.argv[2], "w").writelines(out)
EOF
python3 "$S/e8/sram/e8_4c_sram_tools.py" lvsprep --layout "$X/$NAME.flat_lvs.spice" --ref "$MAC/$NAME.lvs.sp" --out "$MAC/lvs" > /dev/null
( cd "$MAC/lvs" && netgen -batch lvs "layout.spice $NAME" "reference.spice $NAME" "$T/netgen/sky130A_setup.tcl" lvs_report.txt > netgen.log 2>&1 )
python3 "$S/e8/sram/e8_4c_sram_tools.py" lvscheck --report "$MAC/lvs/lvs_report.txt" --log "$MAC/lvs/netgen.log" --json "$MAC/lvs/lvscheck.json" > "$MAC/lvs/lvscheck.txt"
sed -n '1s/ *(.*//p' "$MAC/lvs/lvscheck.txt"
# eight words in eight rows and all columns, written and read back; every read is followed by a stopped clock, as in the system
SEQ=$(python3 - "$WPR" "$B" "$N" <<'EOF'
import sys
wpr, bits = int(sys.argv[1]), int(sys.argv[2])
rows, f = int(sys.argv[3]) // wpr, (1 << bits) - 1
rc = [(0, 0), (rows - 1, wpr - 1), (rows // 2, wpr // 2 - 1), (rows // 4, wpr // 2), (1, 3 % wpr),
      (3 * rows // 4, (wpr * 3) // 4), (rows // 8, 1 % wpr), (7 * rows // 8, wpr - 2)]
ad = []
for r, c in rc:
    a = (r % rows) * wpr + (c % wpr)
    if a not in ad:
        ad.append(a)
low = (1 << (bits // 2)) - 1
data = [0, f, 0, f, 0x15555 & f, 0xAAAA & f, low, f ^ low][:len(ad)]
print(",".join(str(a // wpr) for a in ad))
print("i i " + " ".join(f"w:{a}:{d:x}" for a, d in zip(ad, data)) + " i " + " ".join(f"r:{a} s:10" for a in ad) + " i i s:60")
EOF
)
ROWS=$(head -1 <<< "$SEQ"); SEQ=$(tail -1 <<< "$SEQ")
SUB=$(awk '{for (i = 2; i <= NF; i++) {if ($i == "VSUBS") v++; else if ($i == "SUB") s++}} END {print (v >= s) ? "VSUBS" : "SUB"}' "$X/$NAME.flat_pex.spice")
cp "$MAC/lvs/lvscheck.json" "$OUT/"
for C in ${E37_CONDS:-tt:25}; do
  CR=${C%%:*}; TC=${C##*:}; TAG=${CR}_${TC/-/m}; D=$MAC/r10_$TAG
  python3 "$S/e8/sram/e8_4c_sram_tools.py" modelcheck --sp "$X/$NAME.nets.spice" --models "$MODELS" --corner "$CR" --ngspice "$(command -v ngspice)" \
    --dir "$MAC/mc" --json "$MAC/mc/mc_$CR.json" --plain-nfet > /dev/null
  AL=$(python3 -c "import json,sys; print('--pfet-pass-alias' if json.load(open(sys.argv[1]))['pfet_pass_alias'] else '')" "$MAC/mc/mc_$CR.json")
  python3 "$S/e8/sram/e8_4c_sram_bench.py" bench --sp "$X/$NAME.nets.spice" --top "$NAME" --models "$MODELS" --corner "$CR" --temp "$TC" --out "$D" --seq "$SEQ" \
    --period 10 --word-bits "$B" --sanitize --tie-cell-sub --substrate "$SUB" --tie-float-gates --plain-nfet --uic --ic-cells --threads 1 --tmax 0.05 $AL \
    --probe "__s_en0,__p_en_bar0,__wl_en0,__w_en0" > "$D.bench.txt" 2>&1
  if [ "${E37_FULL:-0}" = 0 ]; then
    python3 "$S/e37/e37_lump.py" --dir "$D" --out "${D}_lump" --rows "$ROWS"; D=${D}_lump
  fi
  ( cd "$D" && ngspice -b tb.sp > ngspice.log 2>&1 )
  python3 "$S/e8/sram/e8_4c_sram_bench.py" analyze --dir "$D" > "$OUT/result_$TAG.txt"
  python3 - "$D/result.json" "$OUT/result_$TAG.json" <<'EOF'
import json, os, sys
def names(v):      # file names without their folders
    if isinstance(v, dict):
        return {k: names(x) for k, x in v.items()}
    if isinstance(v, list):
        return [names(x) for x in v]
    return os.path.basename(v) if isinstance(v, str) and v.startswith("/") else v
json.dump(names(json.load(open(sys.argv[1]))), open(sys.argv[2], "w"), indent=1)
EOF
  echo "$NAME $TAG: $(tail -1 "$OUT/result_$TAG.txt" | cut -c1-200)"
done
