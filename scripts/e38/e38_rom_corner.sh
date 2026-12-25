#!/usr/bin/env bash
# =============================================================================
# e38_rom_corner.sh   (P2R-E38: access time of the ROM macros at the sign-off corners)
#
# For each model the macro whose words had the smallest margin in E9.2
# (reports/e9_rom/e9_2/<table>/worst_macro) is generated again from its stored bits,
# extracted with its parasitic capacitances and read with the sequence of E9.2 (the word
# of the first row and, after 40 ns of precharge each time, the words with the smallest
# margins). E9.2 gives tt 25 C 1.80 V, fs 25 C 1.80 V, tt 25 C 1.60 V and fs -40 C 1.60 V at a
# load of 10 fF; here ss 100 C 1.60 V, ss -40 C 1.60 V, ff -40 C 1.95 V and tt 25 C 1.80 V are read
# with 100 fF on every output and, with E38_LOAD=400, with 400 fF, more than any wire of the layout
# puts there. With E38_LOAD=10 a condition of E9.2 can be repeated. The controller (rtl/e38/e38_core.v) takes the word at the edge
# at which the clock of the macro falls, 50 ns after its rise; so the time is also measured at which
# the first output has moved by 10 % of the supply after that edge.
#
# Usage (from the repository root)
#   PDK_ROOT=<folder with sky130A> OPENRAM=<OpenRAM e16d9eb with sky130 cells> bash scripts/e38/e38_rom_corner.sh [corner:temperature:supply ...]
#   E38_MODELS (A B), E38_LOAD in fF, E38_EDGE the edges of clock and select in ns (0.1), E38_READS words after the word of the first row (default all, 8);
#   E38_MACRO another macro and E38_ADDRS its words (with one entry in E38_MODELS); OPENRAM_PY the python3 of OpenRAM; magic and ngspice from the path. Results: reports/e38/rom/ (one file per macro and condition)
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
: "${PDK_ROOT:?the folder with sky130A}" "${OPENRAM:?the folder of OpenRAM}"
PY=${OPENRAM_PY:-python3}; T=$PDK_ROOT/sky130A/libs.tech; BENCH=$ROOT/scripts/e8/rom_margin/e8_4_rom_bench.py; OUT=reports/e38/rom
mkdir -p "$OUT" "${E38_WORK:-work_e38}/rom"; W=$(cd "${E38_WORK:-work_e38}/rom" && pwd)
for M in ${E38_MODELS:-A B}; do
  R=reports/e9_rom/e9_2/e9rom_${M}_40x2688_w8; N=${E38_MACRO:-$(cat "$R/worst_macro")}; BIN=$ROOT/reports/e9_rom/e9_2/bins/$N.bin; D=$W/$N; mkdir -p "$D"
  if [ ! -s "$D/$N.gds" ]; then
    { echo 'tech_name = "sky130"'; echo "nominal_corner_only = True"; echo 'route_supplies = "ring"'; echo "check_lvsdrc = False"; echo "word_size = 5"
      echo "rom_data = \"$BIN\""; echo 'data_type = "bin"'; echo "output_name = \"$N\""; echo "output_path = \"$D/\""; echo "words_per_row = 8"; echo "use_nix = False"; } > "$D/cfg_$N.py"
    ( export OPENRAM_HOME=$OPENRAM/compiler OPENRAM_TECH=$OPENRAM/technology
      export PYTHONPATH=$OPENRAM/compiler:$OPENRAM/technology/sky130:$OPENRAM/technology/sky130/custom
      cd "$OPENRAM" && "$PY" -u rom_compiler.py -v "$D/cfg_$N.py" ) > "$D/gen.log" 2>&1
  fi
  if ! cmp -s <(sort "$D/$N.lef") <(sort "reports/e9_rom/e9_2/macros/$N/$N.lef"); then echo "$N: the abstract differs from the one of E9.2" >&2; fi     # the compiler writes the rings in any order
  if ! grep -q "^.ends" "$D/$N.flat_pex.spice" 2>/dev/null; then
    cat > "$D/extract.tcl" <<EOF
drc off
gds flatten true
gds ordering true
gds read $D/$N.gds
load $N
select top cell
expand
readspice $D/$N.sp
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
ext2spice cthresh 0
ext2spice -o $D/$N.flat_pex.spice
quit -noprompt
EOF
    ( cd "$D" && magic -dnull -noconsole -rcfile "$T/magic/sky130A.magicrc" < extract.tcl > magic.log 2>&1 )
  fi
  SEQ=$(python3 "$BENCH" pick --bin "$BIN" --word-bytes 5 --words-per-row 8 --mode words --waits 40 \
        --addrs "${E38_ADDRS:-$(cut -d, -f1-"${E38_READS:-8}" "$R/corner_words")}" 2>/dev/null)
  for C in "${@:-ss:100:1.60}"; do
    IFS=: read -r CR TC VD <<< "$C"; LD=${E38_LOAD:-100}; TAG=${CR}_${TC/-/m}_${VD/./p}_load$LD${E38_EDGE:+_edge}; S=$D/$TAG
    python3 "$BENCH" bench --sp "$D/$N.flat_pex.spice" --top "$N" --bin "$BIN" --word-bytes 5 --words-per-row 8 --out "$S" --models "$T/ngspice/sky130.lib.spice" \
      --period 100 --seq "$SEQ" --sanitize --plain-nfet --probes full --bitlines all --corner "$CR" --temp "$TC" --vdd "$VD" --cs-delay 10 --cload "$LD" --edge "${E38_EDGE:-0.1}" > "$S.bench.txt" 2>&1
    printf 'set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n' > "$S/.spiceinit"      # settings recommended for the models
    if [ ! -e "$S/tb_done" ]; then ( cd "$S" && ngspice -b tb.sp > ngspice.log 2>&1 ); fi          # a finished run is only evaluated again
    python3 "$BENCH" analyze --dir "$S" > "$S.txt" 2>&1
    python3 - "$S/result.json" "$OUT/${N}_$TAG.json" "$N" "$C" "$LD" <<'EOF'
import json, os, sys
d = json.load(open(sys.argv[1]))
def reads(v):
    if isinstance(v, dict):
        if "t_access_ns" in v: yield v
        for x in v.values(): yield from reads(x)
    elif isinstance(v, list):
        for x in v: yield from reads(x)
keep = ("addr", "row", "word", "zeros_in_word", "ok", "wrong_bits", "t_access_ns", "t_footer_on_ns", "t_wl_low_ns", "E_vdd_pJ", "dout_min_V", "dout_max_V")
r = [{k: x.get(k) for k in keep} for x in reads(d)]
run = os.path.dirname(sys.argv[1])
m, w = json.load(open(os.path.join(run, "tb_meta.json"))), open(os.path.join(run, "tb_out.txt"))
head = w.readline().split()
cols = [head.index("time")] + [head.index(f"v(d{i})") for i in range(m["data_bits"])]
rows = [[float(q[c]) for c in cols] for q in (x.split() for x in w) if q and (q[0][0].isdigit() or q[0][0] == "-")]
move = []
for c in m["cycles"]:
    if c["kind"] == "read":
        after = [x for x in rows if c["tfall"] < x[0] <= c["tfall"] + 20e-9]
        ref = [x for x in rows if x[0] <= c["tfall"]][-1]
        move += [(x[0] - c["tfall"]) * 1e9 for x in after if max(abs(p - q) for p, q in zip(x[1:], ref[1:])) > 0.1 * m["vdd"]][:1]
out = {"macro": sys.argv[3], "condition": sys.argv[4], "load_fF": float(sys.argv[5]), "reads": r, "correct": sum(bool(x["ok"]) for x in r), "t_access_max_ns": max(x["t_access_ns"] or 0 for x in r), "t_move_ns": round(min(move), 3)}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(f"{sys.argv[3]} {sys.argv[4]}, {sys.argv[5]} fF: {out['correct']} of {len(r)} words right, access at most {out['t_access_max_ns']:.2f} ns after the clock edge, outputs hold for {out['t_move_ns']:.2f} ns after its fall")
EOF
    python3 scripts/e38/e38_slew.py --dir "$S" --json "$OUT/${N}_$TAG.json"
  done
done
