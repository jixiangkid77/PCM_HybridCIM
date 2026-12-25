#!/usr/bin/env bash
# =============================================================================
# e39_rom.sh   (P2R-E39: the ROM macros of the address map with other contents)
#
# The map is mask-programmed, so another allocation needs seven other macros of the same size and
# pins. e39_rom.py rank finds, with a fit to the reads of E9.2, the macros whose bitlines keep the
# least margin; two of them are generated here as in E9.2 (OpenRAM), compared with their contents,
# extracted, compared with their netlist (LVS) and read after layout:
#   10 fF on every output, tt 25 C 1.80 V and fs -40 C 1.60 V (the condition with the least margin in
#   E9.2): lowest bitline of a one cell against the switching level, rule 0.10 V as in E9.2
#   100 fF, ss -40 C 1.60 V (the slowest in E38): access time; the word is taken 50 ns after the edge
# Usage (from the repository root, after step tables of e39_run.sh with the same E39_WORK)
#   PDK_ROOT=<folder with sky130A> OPENRAM=<OpenRAM e16d9eb with sky130 cells> bash scripts/e39/e39_rom.sh
#   OPENRAM_PY the python3 of OpenRAM; magic, netgen and ngspice from the path; E39_JOBS (2)
# Results: reports/e39/rom/
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
: "${PDK_ROOT:?the folder with sky130A}" "${OPENRAM:?the folder of OpenRAM}"
PY=${OPENRAM_PY:-python3}; T=$PDK_ROOT/sky130A/libs.tech; BENCH=$ROOT/scripts/e8/rom_margin/e8_4_rom_bench.py; OUT=reports/e39/rom
mkdir -p "$OUT" "${E39_WORK:-work_e39}/rom"; W=$(cd "${E39_WORK:-work_e39}/rom" && pwd); C=$(cd "$W/../contents" && pwd)

macro() {   # macro <model> <allocation> <number>: generated, checked, extracted, LVS
  local N=e39rom_$1_$2_k$3 D=$W/e39rom_$1_$2_k$3 REF=reports/e9_rom/e9_2/macros/e9rom_$1_40x2688_w8_r48k$3/e9rom_$1_40x2688_w8_r48k$3.lef
  mkdir -p "$D"; python3 -B scripts/e39/e39_rom.py bins --contents "$C" --model "$1" --alloc "$2" --out "$W"
  if [ ! -s "$D/$N.gds" ]; then
    { echo 'tech_name = "sky130"'; echo "nominal_corner_only = True"; echo 'route_supplies = "ring"'; echo "check_lvsdrc = False"; echo "word_size = 5"
      echo "rom_data = \"$W/$N.bin\""; echo 'data_type = "bin"'; echo "output_name = \"$N\""; echo "output_path = \"$D/\""; echo "words_per_row = 8"; echo "use_nix = False"; } > "$D/cfg_$N.py"
    ( export OPENRAM_HOME=$OPENRAM/compiler OPENRAM_TECH=$OPENRAM/technology
      export PYTHONPATH=$OPENRAM/compiler:$OPENRAM/technology/sky130:$OPENRAM/technology/sky130/custom
      cd "$OPENRAM" && "$PY" -u rom_compiler.py -v "$D/cfg_$N.py" ) > "$D/gen.log" 2>&1
  fi
  python3 -B "$BENCH" bitcheck --sp "$D/$N.sp" --top "$N" --bin "$W/$N.bin" --word-bytes 5 --words-per-row 8 > "$D/bitcheck.txt" 2>&1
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
ext2spice cthresh infinite
ext2spice -o $D/$N.flat_lvs.spice
ext2spice cthresh 0
ext2spice -o $D/$N.flat_pex.spice
quit -noprompt
EOF
    ( cd "$D" && magic -dnull -noconsole -rcfile "$T/magic/sky130A.magicrc" < extract.tcl > magic.log 2>&1 )
  fi
  sed 's/sky130_fd_pr__special_nfet_01v8/sky130_fd_pr__nfet_01v8/g' "$D/$N.flat_lvs.spice" > "$D/layout.spice"
  ( cd "$D" && netgen -batch lvs "layout.spice $N" "$N.sp $N" "$T/netgen/sky130A_setup.tcl" lvs_report.txt > netgen.log 2>&1 )
  { echo "$N"
    echo "  contents: $(grep -E "DATA" "$D/bitcheck.txt" | head -1 | sed 's/^ *//')"
    if cmp -s <(sed "s/$N/M/g" "$D/$N.lef" | sort) <(sed "s/$(basename "$REF" .lef)/M/g" "$REF" | sort); then echo "  size and pins: those of the macro of la5"; else echo "  size and pins: DIFFERENT from the macro of la5"; fi
    echo "  extraction errors: $(grep -m1 -oE "Total of [0-9]+ errors" "$D/magic.log" | grep -oE "[0-9]+" || echo 0)"
    echo "  layout against netlist: $(grep -m1 -E "match uniquely|do not match" "$D/netgen.log" || echo "no result")"; } | tee "$OUT/$N.txt"
}

run() {   # run <macro name> <words> <corner:temperature:supply> <load>
  local N=$1 D=$W/$1 S=$W/$1/${3//[:.]/_}_load$4 SEQ CR TC VD
  SEQ=$(python3 -B "$BENCH" pick --bin "$W/$N.bin" --word-bytes 5 --words-per-row 8 --mode words --waits 40 --addrs "$2" 2>/dev/null)
  IFS=: read -r CR TC VD <<< "$3"
  python3 -B "$BENCH" bench --sp "$D/$N.flat_pex.spice" --top "$N" --bin "$W/$N.bin" --word-bytes 5 --words-per-row 8 --out "$S" --models "$T/ngspice/sky130.lib.spice" \
    --period 100 --seq "$SEQ" --sanitize --plain-nfet --probes full --bitlines all --corner "$CR" --temp "$TC" --vdd "$VD" --cs-delay 10 --cload "$4" > "$S.bench.txt" 2>&1
  echo "$3" > "$S/cond"
  printf 'set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n' > "$S/.spiceinit"      # settings recommended for the models
  if [ ! -e "$S/tb_done" ]; then ( cd "$S" && ngspice -b tb.sp > ngspice.log 2>&1 ) || true; fi
  python3 -B "$BENCH" analyze --dir "$S" > "$S.txt" 2>&1
}

case "${1:-all}" in
  macro|run) "$@" ;;
  all)
    python3 -B scripts/e39/e39_rom.py rank --contents "$C" --pick "$W/pick.txt" | tee "$OUT/rank.txt"
    cut -d' ' -f1-3 "$W/pick.txt" | xargs -P "${E39_JOBS:-2}" -L 1 bash scripts/e39/e39_rom.sh macro
    while read -r M A K AD; do for c in "tt:25:1.80 10" "fs:-40:1.60 10" "ss:-40:1.60 100"; do echo "e39rom_${M}_${A}_k$K $AD $c"; done; done < "$W/pick.txt" \
      | xargs -P "${E39_JOBS:-2}" -L 1 bash scripts/e39/e39_rom.sh run
    python3 -B scripts/e39/e39_rom.py result $(while read -r M A K AD; do for c in tt_25_1_80_load10 fs_-40_1_60_load10 ss_-40_1_60_load100; do echo "$W/e39rom_${M}_${A}_k$K/$c"; done; done < "$W/pick.txt") | tee "$OUT/reads.txt" ;;
  *) echo "steps: all" >&2; exit 1 ;;
esac
