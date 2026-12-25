#!/usr/bin/env bash
# =============================================================================
# e38_bank_corner.sh   (P2R-E38: the 400 x 8 bit bank at the supply of the slow and fast sign-off corners)
#
# The extracted netlist of the bank of the final design (scripts/e37/e37_bank.sh 400 8 4),
# read with the same sequence and the same lumping of the unread rows, now also at the
# supply voltages of the timing libraries of the standard cells:
#   ss 100 C 1.60 V, ss -40 C 1.60 V, ff -40 C 1.95 V, and tt 25 C 1.80 V as the check
# against E37. In every read the access time and the word are measured with the clock high
# for half a period of 10 ns and then stopped low, as the clock gates of the banks do.
#
# With two more fields, setup and hold in ns, the address and the select are applied only from
# setup before the clock edge to hold after it and inverted otherwise (e38_window.py); correct
# words then bound the setup and hold times that the layout has to keep.
#
# E38_LOAD (default 10) is the load of every output in fF; the access times of the timing
# library are those at 100 fF, the largest load that the layout may put on an output.
# E38_STOP: in place of that sequence two writes and one read, after which the clock stands for
# this many ns, to see that the word stays at the outputs. E38_REST: reads of two words in turn
# after the clock has stood for this many ns, when the bit lines of the row read last have been
# discharged fully, and for 10 ns. E38_HIGH and E38_SLEW: the clock high for this many ns and
# with edges of this many ns from 20 % to 80 %, as the layout may bring it to the clock pin during
# the reads; with two times (5.0,7.0) all words are read with the first and then again with the second,
# the least and the most of the layout. E38_WORDS: a name and eight other words of the bank, <name>:<row>.<column>,...
# E38_DST: another folder for the results; those in short_clock/ show the wrong words that follow when the clock is
# high for too short a time at ss, -40 C, 1.60 V (E38_HIGH=4.4 and 4.7, E38_SLEW=0.3).
#
# Usage (from the repository root, after scripts/e37/e37_bank.sh 400 8 4 with the same E37_WORK)
#   PDK_ROOT=<folder with sky130A> bash scripts/e38/e38_bank_corner.sh [corner:temperature:supply[:setup:hold] ...]
#   ngspice from the path. Results: reports/e38/bank/
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
: "${PDK_ROOT:?the folder with sky130A}"
NAME=sky130_sram_400x8_wpr4
MAC=$(cd "${E37_WORK:-work_e37}/bank/$NAME" && pwd); mkdir -p "${E38_WORK:-work_e38}/bank"; W=$(cd "${E38_WORK:-work_e38}/bank" && pwd)
MODELS=$PDK_ROOT/sky130A/libs.tech/ngspice/sky130.lib.spice; S=$ROOT/scripts; OUT=${E38_DST:-reports/e38/bank}; mkdir -p "$OUT"
SEQ=$(python3 - <<'EOF'
import os
wpr, bits, rows, f = 4, 8, 100, 255
stop, rest = (int(os.environ.get(k, "0")) for k in ("E38_STOP", "E38_REST"))
rc = [(0, 0), (rows - 1, wpr - 1), (rows // 2, wpr // 2 - 1), (rows // 4, wpr // 2), (1, 3), (3 * rows // 4, 3), (rows // 8, 1), (7 * rows // 8, wpr - 2)]
if os.environ.get("E38_WORDS"):
    rc = [tuple(int(v) for v in q.split(".")) for q in os.environ["E38_WORDS"].split(":")[1].split(",")]
    assert len(rc) == 8 and all(r < rows and c < wpr for r, c in rc)
ad = [r * wpr + c for r, c in rc]
data = [0, f, 0, f, 0x55, 0xAA, 0x0F, 0xF0]
if stop:
    print(f"i i w:{ad[5]}:aa w:{ad[4]}:55 i r:{ad[5]} s:{stop}")
elif rest:
    print(f"i i w:{ad[5]}:aa w:{ad[4]}:55 i i r:{ad[5]} s:{rest} r:{ad[4]} s:10 r:{ad[5]} s:{rest} r:{ad[5]} s:10 r:{ad[4]} s:10")
else:
    print("i i " + " ".join(f"w:{a}:{d:x}" for a, d in zip(ad, data)) + " i " + " ".join(f"r:{a} s:10" for a in ad * len(os.environ.get("E38_HIGH", "-").split(","))) + " i i s:60")
EOF
)
ROWS=0,99,50,25,1,75,12,87
[ -z "${E38_WORDS:-}" ] || ROWS=$(tr ',' '\n' <<< "${E38_WORDS#*:}" | cut -d. -f1 | paste -sd,)
SUB=$(awk '{for (i = 2; i <= NF; i++) {if ($i == "VSUBS") v++; else if ($i == "SUB") s++}} END {print (v >= s) ? "VSUBS" : "SUB"}' "$MAC/ext/$NAME.flat_pex.spice")
for C in "${@:-ss:100:1.60}"; do
  IFS=: read -r CR TC VD TS TH <<< "$C"; TAG=${CR}_${TC/-/m}_${VD/./p}${TS:+_window}${E38_LOAD:+_load$E38_LOAD}${E38_STOP:+_stop$E38_STOP}${E38_REST:+_rest$E38_REST}${E38_HIGH:+_clock${E38_HIGH//,/_}}${E38_WORDS:+_${E38_WORDS%%:*}}; D=$W/$TAG
  AL=$(python3 -c "import json,sys; print('--pfet-pass-alias' if json.load(open(sys.argv[1]))['pfet_pass_alias'] else '')" "$MAC/mc/mc_$CR.json")
  python3 "$S/e8/sram/e8_4c_sram_bench.py" bench --sp "$MAC/ext/$NAME.nets.spice" --top "$NAME" --models "$MODELS" --corner "$CR" --temp "$TC" --vdd "$VD" --out "$D" --seq "$SEQ" \
    --period 10 --word-bits 8 --cload "${E38_LOAD:-10}" --sanitize --tie-cell-sub --substrate "$SUB" --tie-float-gates --plain-nfet --uic --ic-cells --threads 1 --tmax "$(if [ -n "${E38_STOP:-}" ]; then echo 0.5; else echo 0.05; fi)" $AL \
    --probe "__s_en0,__p_en_bar0,__wl_en0,__w_en0" > "$D.bench.txt" 2>&1
  python3 "$S/e37/e37_lump.py" --dir "$D" --out "${D}_lump" --rows "$ROWS"
  if [ -n "$TS" ]; then python3 "$S/e38/e38_window.py" --deck "${D}_lump/tb.sp" --setup "$TS" --hold "$TH"; fi
  if [ -n "${E38_HIGH:-}" ]; then python3 "$S/e38/e38_window.py" --deck "${D}_lump/tb.sp" --high "$E38_HIGH" --slew "$E38_SLEW" --first 11 --each 8; fi       # the reads follow two idle cycles, eight writes and an idle cycle
  ( cd "${D}_lump" && ngspice -b tb.sp > ngspice.log 2>&1 )
  python3 "$S/e8/sram/e8_4c_sram_bench.py" analyze --dir "${D}_lump" > "$OUT/result_$TAG.txt"
  python3 - "${D}_lump/result.json" "$OUT/result_$TAG.json" ${TS:+"$TS" "$TH"} <<'EOF'
import json, os, sys
high, slew = os.environ.get("E38_HIGH"), os.environ.get("E38_SLEW")
def names(v):      # file names without their folders
    if isinstance(v, dict):
        return {k: names(x) for k, x in v.items()}
    if isinstance(v, list):
        return [names(x) for x in v]
    return os.path.basename(v) if isinstance(v, str) and v.startswith("/") else v
d = names(json.load(open(sys.argv[1])))
if len(sys.argv) > 3:
    d["summary"]["setup_ns"], d["summary"]["hold_ns"] = map(float, sys.argv[3:5])
if high:
    d["summary"]["clock_high_ns"], d["summary"]["clock_slew_ns"] = [float(x) for x in high.split(",")], float(slew)
json.dump(d, open(sys.argv[2], "w"), indent=1)
EOF
  python3 "$S/e38/e38_slew.py" --dir "${D}_lump" --json "$OUT/result_$TAG.json"
  [ -n "${E38_STOP:-}" ] || python3 "$S/e38/e38_move.py" --dir "${D}_lump" --json "$OUT/result_$TAG.json"
  echo "$NAME $TAG: $(tail -1 "$OUT/result_$TAG.txt" | cut -c1-240)"
done
