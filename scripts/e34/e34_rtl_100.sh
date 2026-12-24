#!/bin/bash
#===========================================================================
# e34_rtl_100.sh   P2R-E34: full LeNet-5 inference of 100 MNIST test images per model on the RTL of E9
#===========================================================================
# What    : the E9.1 unit (rtl/e9/pcm_imc_unit_e9.v with the address map of E9 and the 25-bank pool), exact
#           crossbar, normal mode, models A and B, MNIST test images 1-100 (data/rtl_inputs_{A,B}/images):
#           1. goldens of every layer of every image with scripts/data/gen_full_golden_v3.py (unchanged), through
#              scripts/e34/e34_tools.py goldens
#           2. one compile per image and model of rtl/e9/tb/tb_e34_full_inference.v (tb_lenet5_full_inference_v3
#              with the image and the golden folder set at compile time) with the files of E9.1, without its
#              monitors
#           3. images 1-3 of both models first (image 1 is the result of E9.1), then the other 194 runs
#           4. judgement (scripts/e34/e34_tools.py judge)
# Gates   : G0a the goldens of image 1 equal data/golden
#           G0  compile lists: the E9 unit, the address map of E9, the cg pool and the bank model; none of the
#               E8.5 address map, the conv1 cache or another unit (E9.1 G0)
#           P   images 1-3 of A and B: each run reads its own image and golden folder; image 1 passes all tests
#               at cycle 617573 (E9.1 G1); else stop
#           G1  every run: its own image and golden folder, all tests passed (7 layer streams equal to their
#               goldens, predicted class = argmax of the golden logits)
#           G2  predicted class of the RTL = prediction of the software reference, every run
#           G3  every run: completion cycle, SRAM reads, lane-cycles and the pool counters (reads, per-bank range,
#               conflicts, address errors, deepest row) equal those of E9.1 for its model
# Inputs  : rtl/src, rtl/e8, rtl/e9, rtl/e10, data/rtl_inputs_{A,B}, data/rtl_inputs_{A,B}_v3,
#           data/rtl_inputs_common, data/golden, reports/e9/e9_1/tables/e9rom_{A,B}.hex; the new files, the files
#           of the E9 unit and its address map, and the ROM images are checked against rtl/e9/manifests/e34_manifest.md5
# Outputs : reports/e34/  e34_summary.txt, e34_runs.json, rtl/ (compile logs and lists of image 1, every
#           simulation log, run times); the goldens and simulations stay in the work folder
# Place   : scripts/e34/  (with e34_tools.py)
# Command : from the repository root
#           E34_JOBS=6 bash scripts/e34/e34_rtl_100.sh 2>&1 | tee -a reports/e34/logs/e34_rtl_100.log
# Options : E34_JOBS (simulations at a time, default 6), E34_N (images per model, default 100), E34_PAPER2
#           (default: the folder above this script), E34_WORK (default: $HOME/p2r_e34). A run that already has a finished log is not repeated, so the script continues
#           where it stopped; a work folder made with other files (manifest) is refused.
# Runtime : my computer (8 cores), E34_JOBS=6: 6-8 h (34 rounds of one simulation, about 10-14 min each);
#           about 1-2 GB of compiled models in the work folder
# Status  : NEW FILE.
#===========================================================================

PAPER2="${E34_PAPER2:-$(cd "$(dirname "$0")/../.." && pwd)}"
SRC="$PAPER2/rtl/src"
E8="$PAPER2/rtl/e8"
E10="$PAPER2/rtl/e10"
E9="$PAPER2/rtl/e9"
SCR="$PAPER2/scripts"
ROMT="$PAPER2/reports/e9/e9_1/tables"
WORK="${E34_WORK:-$HOME/p2r_e34}"
WORK="${WORK%/}"
OUT="$PAPER2/reports/e34"
JOBS="${E34_JOBS:-6}"
N="${E34_N:-100}"
case "$JOBS" in ''|*[!0-9]*) echo "ERROR: E34_JOBS must be a whole number (got '$JOBS')" >&2; exit 1 ;; esac
case "$N" in ''|*[!0-9]*) echo "ERROR: E34_N must be a whole number (got '$N')" >&2; exit 1 ;; esac
[ "$JOBS" -ge 1 ] || JOBS=1
[ "$N" -ge 1 ] && [ "$N" -le 100 ] || { echo "ERROR: E34_N must be 1-100" >&2; exit 1; }

T0=$(date +%s)
step_time() { echo "   [$(date '+%H:%M:%S'), $(( $(date +%s) - T0 )) s since the start]"; }
stop() { echo "STOPPED: $*"; echo "Finished $(date '+%Y-%m-%d %H:%M:%S') without a result."; exit 1; }

echo "=============================================================="
echo "P2R-E34 100 MNIST images per model on the RTL of E9, started $(date '+%Y-%m-%d %H:%M:%S')"
echo "=============================================================="
cd "$PAPER2" || exit 1

echo
echo "==== 0. files, tools ===="
md5sum -c "$E9/manifests/e34_manifest.md5" || stop "a delivered or used file differs from rtl/e9/manifests/e34_manifest.md5 (above)"
command -v iverilog > /dev/null || stop "iverilog not found"
command -v vvp > /dev/null || stop "vvp not found"
command -v python3 > /dev/null || stop "python3 not found"
echo "iverilog : $(command -v iverilog)  $(iverilog -V 2>&1 | head -1)"
echo "python3  : $(command -v python3)  $(python3 -V 2>&1)"
echo "jobs     : at most $JOBS simulations at a time (E34_JOBS); images 1-$N per model (E34_N)"
mkdir -p "$WORK/sim/A" "$WORK/sim/B" "$OUT/rtl" || exit 1
STAMP=$(md5sum "$E9/manifests/e34_manifest.md5" | cut -c1-32)
if [ -f "$WORK/manifest.stamp" ] && [ "$(cat "$WORK/manifest.stamp")" != "$STAMP" ]; then
  stop "$WORK was made with other files (rtl/e9/manifests/e34_manifest.md5 changed): set E34_WORK to a new folder"
fi
echo "$STAMP" > "$WORK/manifest.stamp"
[ -e "$WORK/data" ] || ln -s "$PAPER2/data" "$WORK/data"
[ "$(readlink -f "$WORK/data")" = "$(readlink -f "$PAPER2/data")" ] || stop "$WORK/data does not point to $PAPER2/data"
if command -v /usr/bin/time > /dev/null 2>&1; then TIMECMD=(/usr/bin/time -f "%e s wall, %M kB peak"); else TIMECMD=(); fi
step_time

echo
echo "==== 1. goldens (scripts/data/gen_full_golden_v3.py through scripts/e34/e34_tools.py) ===="
python3 "$SCR/e34/e34_tools.py" goldens --paper2 "$PAPER2" --work "$WORK" --n "$N" || stop "goldens"
step_time

echo
echo "==== 2. compile (one per image and model) ===="
cd "$WORK" || exit 1
compile_one() {   # $1 = "<model>:<image>"
  local M=${1%%:*} K=${1##*:} D=() k3
  k3=$(printf "%03d" "$K")
  [ -s "sim/$M/img_$k3.vvp" ] && return 0
  D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT)
  [ "$M" = B ] && D+=(-DMODEL_B)
  D+=("-DIMG_FILE_STR=\"data/rtl_inputs_$M/images/img_$k3.hex\"" "-DGOLDEN_DIR=\"$WORK/golden/$M/img_$k3\"")
  iverilog -g2012 "${D[@]}" -I "$E9" -I "$E10" -I "$E8" -I "$SRC" -y "$SRC" -y "$E8" -Y .v -s tb_e34_full_inference \
      -M "sim/$M/deps_$k3.txt" -o "sim/$M/img_$k3.vvp.tmp" "$E9/tb/tb_e34_full_inference.v" \
      "$E9/pcm_imc_unit_e9.v" "$E9/amu9_top.v" "$E9/amu9_core.v" "$E9/amu9_decode.v" "$E9/e9_rom.v" \
      "$E10/sram_pool_25bank_2c_cg.v" "$E10/sram_bank_128x8.v" > "sim/$M/comp_$k3.log" 2>&1 \
    && mv "sim/$M/img_$k3.vvp.tmp" "sim/$M/img_$k3.vvp"
}
in_parallel() {   # $1 = function, then the items, JOBS at a time
  local fn=$1; shift
  local items=("$@") i=0 n
  while [ $i -lt ${#items[@]} ]; do
    n=0
    while [ $n -lt "$JOBS" ] && [ $i -lt ${#items[@]} ]; do
      "$fn" "${items[$i]}" &
      i=$((i + 1)); n=$((n + 1))
    done
    wait
  done
}
ALL=()
for M in A B; do for K in $(seq 1 "$N"); do ALL+=("$M:$K"); done; done
in_parallel compile_one "${ALL[@]}"
NC=0
for E in "${ALL[@]}"; do
  M=${E%%:*}; k3=$(printf "%03d" "${E##*:}")
  if [ ! -s "sim/$M/img_$k3.vvp" ]; then
    echo "   compile failed: model $M, image $k3"; sed 's/^/      /' "sim/$M/comp_$k3.log" | head -20; NC=$((NC + 1))
  fi
done
[ $NC -eq 0 ] || stop "$NC compiles failed"
NG=0
for E in "${ALL[@]}"; do
  M=${E%%:*}; k3=$(printf "%03d" "${E##*:}"); D="sim/$M/deps_$k3.txt"
  for f in pcm_imc_unit_e9.v amu9_top.v amu9_core.v amu9_decode.v e9_rom.v sram_pool_25bank_2c_cg.v sram_bank_128x8.v; do
    grep -q "/$f\$" "$D" || { echo "   model $M, image $k3: missing in the compile list: $f"; NG=$((NG + 1)); }
  done
  if grep -vE "/(pcm_imc_unit_e9|sram_pool_25bank_2c_cg)\.v$" "$D" | \
       grep -qE "/(amu_top|amu_core|amu_table|amu_buf|amu_pflags|e8_rom_r48[a-z_]*|conv1_cache|sram_pool_25bank_2c|sram_pool_25lane[a-z0-9_]*|pcm_imc_unit[a-z0-9_]*)\.v$"; then
    echo "   model $M, image $k3: the compile list has a file of the E8.5 address map, the conv1 cache, the ng pool or another unit"
    NG=$((NG + 1))
  fi
done
if [ $NG -eq 0 ]; then echo "  PASS  G0 compile lists (${#ALL[@]} compiles): the E9 unit, the address map of E9, the cg pool and the bank model only"
else stop "G0 compile lists ($NG problems)"; fi
for M in A B; do cp -f "sim/$M/comp_001.log" "$OUT/rtl/comp_${M}_001.log"; cp -f "sim/$M/deps_001.txt" "$OUT/rtl/deps_${M}_001.txt"; done
echo "---- the files of the unit and the address map in the compile (model A, image 1), with checksums ----"
sort -u sim/A/deps_001.txt | grep -E "/rtl/e9/|amu_|sram_pool|sram_bank|pcm_imc_unit|lenet5_top" | \
  while read -r f; do printf "   %s  %s\n" "$(md5sum "$f" | cut -c1-12)" "$f"; done
step_time

echo
echo "==== 3. simulate ===="
run_one() {   # $1 = "<model>:<image>"
  local M=${1%%:*} K=${1##*:} k3 t0
  k3=$(printf "%03d" "$K")
  grep -q "^RESULT:" "sim/$M/img_$k3.log" 2> /dev/null && return 0
  t0=$(date +%s)
  ${TIMECMD[@]+"${TIMECMD[@]}"} vvp -n "sim/$M/img_$k3.vvp" "+e9_rom=$ROMT/e9rom_$M.hex" \
      > "sim/$M/img_$k3.log.tmp" 2> "sim/$M/time_$k3.txt"
  echo $? > "sim/$M/img_$k3.rc"
  echo "$(( $(date +%s) - t0 )) s" >> "sim/$M/time_$k3.txt"
  mv "sim/$M/img_$k3.log.tmp" "sim/$M/img_$k3.log"
}
echo "---- images 1-3 of both models first (image 1 = E9.1: all tests passed at cycle 617573), started $(date '+%F %T') ----"
PILOT=()
for K in 1 2 3; do [ "$K" -le "$N" ] && PILOT+=("A:$K" "B:$K"); done
in_parallel run_one "${PILOT[@]}"
for E in "${PILOT[@]}"; do
  M=${E%%:*}; k3=$(printf "%03d" "${E##*:}"); L="sim/$M/img_$k3.log"
  grep -E "IMG  |GOLDEN_DIR|inference complete|RESULT:|FAIL" "$L" | sed "s/^/   model $M, image $k3: /"
  grep -qF "IMG        = data/rtl_inputs_$M/images/img_$k3.hex" "$L" && grep -qF "GOLDEN_DIR = $WORK/golden/$M/img_$k3" "$L" \
    || stop "P model $M, image $k3 did not read its own image and golden folder (log: $WORK/$L)"
done
for M in A B; do
  L="sim/$M/img_001.log"
  grep -q "RESULT: ALL TESTS PASSED" "$L" && grep -q "inference complete at cycle 617573" "$L" \
    || stop "P model $M, image 1 does not reproduce E9.1 (log: $WORK/$L)"
done
echo "  PASS  P images 1-3 of A and B read their own image and golden folder; image 1 passes all tests at cycle 617573"
echo "---- the other runs, started $(date '+%F %T') ----"
REST=()
for E in "${ALL[@]}"; do [ "${E##*:}" -le 3 ] || REST+=("$E"); done
in_parallel run_one "${REST[@]}"
for M in A B; do
  for K in $(seq 1 "$N"); do
    k3=$(printf "%03d" "$K")
    cp -f "sim/$M/img_$k3.log" "$OUT/rtl/sim_${M}_$k3.log" 2> /dev/null
    cp -f "sim/$M/time_$k3.txt" "$OUT/rtl/time_${M}_$k3.txt" 2> /dev/null
  done
done
step_time

echo
echo "==== 4. judgement (scripts/e34/e34_tools.py judge) ===="
cd "$PAPER2" || exit 1
python3 "$SCR/e34/e34_tools.py" judge --paper2 "$PAPER2" --work "$WORK" --out "$OUT" --n "$N"
RC=$?
step_time
if [ $RC -eq 0 ]; then echo "All gates pass"; else echo "Some gates fail (above)"; fi
echo "Finished $(date '+%Y-%m-%d %H:%M:%S')."
exit $RC
