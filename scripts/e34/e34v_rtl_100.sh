#!/bin/bash
#===========================================================================
# e34v_rtl_100.sh   P2R-E34 with Verilator: full LeNet-5 inference of 100 MNIST test images per model on the
#                   RTL of E9
#===========================================================================
# What    : the runs of scripts/e34/e34_rtl_100.sh (the E9.1 unit, exact crossbar, normal mode, models A and B, MNIST
#           test images 1-100) with Verilator in place of Icarus Verilog. One simulation takes about 2 s in
#           Verilator and 830 s in Icarus (E9.1: reports/e9/e9_1/rtl/time_normal_A.txt), so E34 runs in about an
#           hour on 2 cores.
#           1. goldens of every layer of every image (scripts/e34/e34_tools.py goldens, unchanged)
#           2. one build per image and model of rtl/e9/tb/tb_e34_full_inference.v with the files and defines of
#              scripts/e34/e34_rtl_100.sh; --x-assign unique and --x-initial unique leave the initial value of every
#              variable without a reset to the run
#           3. every run three times: the variables without a reset at 0, at all ones and at random values, each
#              run with its own seed, which also sets the values that the RTL assigns as X (run I of image K of
#              model A: seed 100000 (I + 1) + 1000 + K; model B: + 2000 + K); images 1-3 of both models first
#           4. judgement: scripts/e34/e34_tools.py judge (unchanged) on run 0, then scripts/e34/e34v_tools.py check
# Gates   : G0a  the goldens of image 1 equal data/golden
#           IN   the compiled files and the data of the runs equal rtl/e9/manifests/e34v_inputs.md5
#           X0   a register without a reset reads 0, all ones and a random value under the three settings, and a
#                value assigned as X differs between the three seeds
#           G0   compile lists as in scripts/e34/e34_rtl_100.sh, from the dependency file of each build
#           P    images 1-3 of A and B read their own image and golden folder; image 1 passes all tests at cycle
#                617573 (E9.1 G1)
#           PV   the log of image 1 equals the Icarus log of E9.1 line for line (scripts/e34/e34v_tools.py pv)
#           G1-G3 as in scripts/e34/e34_rtl_100.sh (scripts/e34/e34_tools.py judge)
#           G0v  the source list of every build equals the compile list of E9.1 without its three monitors, with the
#                E34 testbench
#           GW   every build of a model reports the same warnings of Verilator
#           GR   every run ends with exit code 0, without a message of Verilator, with 14 tests passed
#           GS   the schedule of every run (first and last cycle of each layer) equals that of image 1
#           GX   the three runs of every image give the same log
#           (GI, the Icarus check of four images, is scripts/e34/e34v_icarus.sh)
# Inputs  : those of scripts/e34/e34_rtl_100.sh and the compile lists and logs of E9.1 (reports/e9/e9_1/rtl/
#           deps_normal_{A,B}.txt, sim_normal_{A,B}.log), checked against rtl/e9/manifests/e34_manifest.md5 and
#           rtl/e9/manifests/e34v_inputs.md5
# Outputs : reports/e34_verilator/  e34_summary.txt and e34_runs.json (G1-G3), e34v_summary.txt and
#           e34v_checks.json (G0v, GW, PV, GR, GS, GX and the coverage of the data-dependent paths), e34v_env.txt
#           (tools, machine, folders and commit of every session), e34v_goldens.sha256, rtl/ (build log of image 1,
#           the source list of every build, every simulation log and run time); goldens and builds stay in the
#           work folder
# Place   : scripts/e34/  (with e34_tools.py and e34v_tools.py)
# Command : from the repository root
#           bash scripts/e34/e34v_rtl_100.sh 2>&1 | tee -a reports/e34_verilator/logs/e34v_rtl_100.log
# Options : E34_JOBS (builds and simulations at a time, default: the number of cores), E34_N (images per model,
#           default 100), E34_PAPER2 (default: the folder above this script), E34_WORK (default: $HOME/p2r_e34v),
#           VERILATOR (default: verilator, else verilator-cli). A finished build or run is not repeated, so the
#           script continues where it stopped; a work folder or an output folder made with other files or another
#           Verilator is refused.
# Runtime : 2 cores: about 1 h (200 builds of about 20 s, 600 simulations of about 2 s); about 0.2 GB of builds in
#           the work folder (each build folder is removed once its program is copied)
# Status  : NEW FILE.
#===========================================================================

PAPER2="${E34_PAPER2:-$(cd "$(dirname "$0")/../.." && pwd)}"
SRC="$PAPER2/rtl/src"
E8="$PAPER2/rtl/e8"
E10="$PAPER2/rtl/e10"
E9="$PAPER2/rtl/e9"
SCR="$PAPER2/scripts"
ROMT="$PAPER2/reports/e9/e9_1/tables"
WORK="${E34_WORK:-$HOME/p2r_e34v}"
WORK="${WORK%/}"
OUT="$PAPER2/reports/e34_verilator"
JOBS="${E34_JOBS:-$(nproc 2> /dev/null || echo 2)}"
N="${E34_N:-100}"
VL="${VERILATOR:-$(command -v verilator || command -v verilator-cli)}"
VFLAGS=(--binary --timing -Wno-fatal -O3 -j 1 --x-assign unique --x-initial unique)
case "$JOBS" in ''|*[!0-9]*) echo "ERROR: E34_JOBS must be a whole number (got '$JOBS')" >&2; exit 1 ;; esac
case "$N" in ''|*[!0-9]*) echo "ERROR: E34_N must be a whole number (got '$N')" >&2; exit 1 ;; esac
[ "$JOBS" -ge 1 ] || JOBS=1
[ "$N" -ge 1 ] && [ "$N" -le 100 ] || { echo "ERROR: E34_N must be 1-100" >&2; exit 1; }

T0=$(date +%s)
step_time() { echo "   [$(date '+%H:%M:%S'), $(( $(date +%s) - T0 )) s since the start]"; }
stop() { echo "STOPPED: $*"; echo "Finished $(date '+%Y-%m-%d %H:%M:%S') without a result."; exit 1; }

echo "=============================================================="
echo "P2R-E34 (Verilator) 100 MNIST images per model on the RTL of E9, started $(date '+%Y-%m-%d %H:%M:%S')"
echo "=============================================================="
cd "$PAPER2" || exit 1

echo
echo "==== 0. files, tools ===="
md5sum -c "$E9/manifests/e34_manifest.md5" || stop "a delivered or used file differs from rtl/e9/manifests/e34_manifest.md5 (above)"
md5sum -c --quiet "$E9/manifests/e34v_inputs.md5" || stop "a compiled file or a data file differs from rtl/e9/manifests/e34v_inputs.md5 (above)"
echo "  PASS  IN the $(wc -l < "$E9/manifests/e34v_inputs.md5") compiled files and data files equal rtl/e9/manifests/e34v_inputs.md5"
[ -n "$VL" ] && command -v "$VL" > /dev/null || stop "Verilator not found (set VERILATOR to its command)"
command -v python3 > /dev/null || stop "python3 not found"
command -v make > /dev/null || stop "make not found"
command -v timeout > /dev/null || stop "timeout not found"
VLV=$("$VL" --version 2>&1 | head -1)
STAMP=$( (cat "$E9/manifests/e34_manifest.md5" "$E9/manifests/e34v_inputs.md5" "$SCR/e34/e34v_rtl_100.sh" "$SCR/e34/e34v_tools.py"; echo "$VLV"; \
          echo "${VFLAGS[*]}") | md5sum | cut -c1-32)
for F in "$WORK" "$OUT"; do
  if [ -f "$F/e34v.stamp" ] && [ "$(cat "$F/e34v.stamp")" != "$STAMP" ]; then
    stop "$F was made with other files or another Verilator: set E34_WORK to a new folder and move $F away"
  fi
done
if [ -d "$OUT" ] && [ ! -f "$OUT/e34v.stamp" ]; then stop "$OUT exists from an earlier run: move it away"; fi
mkdir -p "$WORK/sim/A" "$WORK/sim/B" "$OUT/rtl" || exit 1
echo "$STAMP" > "$WORK/e34v.stamp"
echo "$STAMP" > "$OUT/e34v.stamp"
{
  echo "---- session $(date '+%Y-%m-%d %H:%M:%S %z') ----"
  echo "paper2    : $PAPER2  (commit $(git -C "$PAPER2" rev-parse --short HEAD 2> /dev/null || echo none); the E34 files are new)"
  echo "work      : $WORK"
  echo "verilator : $VL  $VLV"
  python3 -m pip show verilator 2> /dev/null | grep -E "^(Name|Version|Summary|Home-page|Location):" | sed 's/^/            /'
  echo "c++       : $( (c++ --version || g++ --version) 2>&1 | head -1)"
  echo "python3   : $(python3 -V 2>&1)"
  echo "machine   : $(uname -srm), $(nproc) cores, $(grep -m1 'model name' /proc/cpuinfo | sed 's/.*: //')"
  echo "flags     : ${VFLAGS[*]}"
  echo "md5       : $(md5sum "$E9/manifests/e34_manifest.md5" "$E9/manifests/e34v_inputs.md5" "$SCR/e34/e34v_rtl_100.sh" "$SCR/e34/e34v_tools.py" | sed "s#$PAPER2/##" | tr '\n' ' ')"
  echo "jobs      : at most $JOBS builds or simulations at a time (E34_JOBS); images 1-$N per model (E34_N)"
} | tee -a "$OUT/e34v_env.txt"
[ -e "$WORK/data" ] || ln -s "$PAPER2/data" "$WORK/data"
[ "$(readlink -f "$WORK/data")" = "$(readlink -f "$PAPER2/data")" ] || stop "$WORK/data does not point to $PAPER2/data"

echo "---- X0: a register without a reset and a value assigned as X under the three settings and seeds ----"
mkdir -p "$WORK/probe"
printf 'module e34v_probe;\n  reg [31:0] r;   // no reset and no initial value\n  reg [31:0] x;\n  initial begin x = 32%sbx; #1; $display("PROBE %%08x %%08x", r, x); $finish; end\nendmodule\n' "'" \
  > "$WORK/probe/e34v_probe.v"
timeout 1800 "$VL" "${VFLAGS[@]}" --top-module e34v_probe --Mdir "$WORK/probe/obj" -o probe "$WORK/probe/e34v_probe.v" \
  > "$WORK/probe/build.log" 2>&1 || stop "X0 the probe does not build (log: $WORK/probe/build.log)"
R=(); X=()
for I in 0 1 2; do
  V=$(timeout 60 "$WORK/probe/obj/probe" "+verilator+rand+reset+$I" "+verilator+seed+$((100000 * (I + 1) + 7))" | sed -n 's/^PROBE //p')
  R+=("${V%% *}"); X+=("${V##* }")
  echo "   setting $I, seed $((100000 * (I + 1) + 7)): register without a reset ${R[$I]}, value assigned as X ${X[$I]}"
done
[ "${R[0]}" = 00000000 ] && [ "${R[1]}" = ffffffff ] && [ -n "${R[2]}" ] && [ "${R[2]}" != 00000000 ] && \
  [ "${R[2]}" != ffffffff ] || stop "X0 the three settings do not set the initial value"
[ -n "${X[0]}" ] && [ "${X[0]}" != "${X[1]}" ] && [ "${X[1]}" != "${X[2]}" ] && [ "${X[0]}" != "${X[2]}" ] \
  || stop "X0 the three seeds do not change the values assigned as X"
echo "  PASS  X0 a register without a reset reads 0, all ones and a random value; a value assigned as X differs between the seeds"
step_time

echo
echo "==== 1. goldens (scripts/data/gen_full_golden_v3.py through scripts/e34/e34_tools.py) ===="
python3 "$SCR/e34/e34_tools.py" goldens --paper2 "$PAPER2" --work "$WORK" --n "$N" || stop "goldens"
step_time

echo
echo "==== 2. build (one per image and model) ===="
cd "$WORK" || exit 1
build_one() {   # $1 = "<model>:<image>"
  local M=${1%%:*} K=${1##*:} D=() k3 O
  k3=$(printf "%03d" "$K")
  O="sim/$M/obj_$k3"
  [ -x "sim/$M/img_$k3.bin" ] && [ -s "sim/$M/deps_$k3.txt" ] && return 0
  D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT)
  [ "$M" = B ] && D+=(-DMODEL_B)
  D+=("-DIMG_FILE_STR=\"data/rtl_inputs_$M/images/img_$k3.hex\"" "-DGOLDEN_DIR=\"$WORK/golden/$M/img_$k3\"")
  rm -rf "$O"
  timeout 1800 "$VL" "${VFLAGS[@]}" "${D[@]}" "-I$E9" "-I$E10" "-I$E8" "-I$SRC" -y "$SRC" -y "$E8" +libext+.v \
      --top-module tb_e34_full_inference --Mdir "$O" -o sim "$E9/tb/tb_e34_full_inference.v" \
      "$E9/pcm_imc_unit_e9.v" "$E9/amu9_top.v" "$E9/amu9_core.v" "$E9/amu9_decode.v" "$E9/e9_rom.v" \
      "$E10/sram_pool_25bank_2c_cg.v" "$E10/sram_bank_128x8.v" > "sim/$M/comp_$k3.log" 2>&1 \
    && tr ' ' '\n' < "$O/Vtb_e34_full_inference__ver.d" | grep '\.v$' | sort -u > "sim/$M/deps_$k3.txt.tmp" \
    && cp "$O/sim" "sim/$M/img_$k3.bin.tmp" && mv "sim/$M/img_$k3.bin.tmp" "sim/$M/img_$k3.bin" \
    && mv "sim/$M/deps_$k3.txt.tmp" "sim/$M/deps_$k3.txt" && rm -rf "$O"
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
in_parallel build_one "${ALL[@]}"
NC=0
for E in "${ALL[@]}"; do
  M=${E%%:*}; k3=$(printf "%03d" "${E##*:}")
  if [ ! -x "sim/$M/img_$k3.bin" ] || [ ! -s "sim/$M/deps_$k3.txt" ]; then
    echo "   build failed: model $M, image $k3"; grep -E "%Error" "sim/$M/comp_$k3.log" | head -20 | sed 's/^/      /'
    NC=$((NC + 1))
  fi
done
[ $NC -eq 0 ] || stop "$NC builds failed"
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
if [ $NG -eq 0 ]; then echo "  PASS  G0 compile lists (${#ALL[@]} builds): the E9 unit, the address map of E9, the cg pool and the bank model only"
else stop "G0 compile lists ($NG problems)"; fi
for M in A B; do cp -f "sim/$M/comp_001.log" "$OUT/rtl/comp_${M}_001.log"; cp -f "sim/$M/deps_001.txt" "$OUT/rtl/deps_${M}_001.txt"; done
echo "   warnings of Verilator in the build of image 1: A $(grep -c '^%Warning' sim/A/comp_001.log), B $(grep -c '^%Warning' sim/B/comp_001.log) (in $OUT/rtl/comp_*_001.log)"
echo "---- the files of the unit and the address map in the build (model A, image 1), with checksums ----"
grep -E "/rtl/e9/|amu_|sram_pool|sram_bank|pcm_imc_unit|lenet5_top" sim/A/deps_001.txt | \
  while read -r f; do printf "   %s  %s\n" "$(md5sum "$f" | cut -c1-12)" "${f#$PAPER2/}"; done
step_time

echo
echo "==== 3. simulate (each run from 0, all ones and random initial values, each with its own seed) ===="
run_one() {   # $1 = "<model>:<image>"
  local M=${1%%:*} K=${1##*:} k3 I s L t0 seed
  k3=$(printf "%03d" "$K")
  for I in 0 1 2; do
    if [ "$M" = A ]; then seed=$((100000 * (I + 1) + 1000 + K)); else seed=$((100000 * (I + 1) + 2000 + K)); fi
    s=""; [ $I -gt 0 ] && s="_r$I"
    L="sim/$M/img_$k3$s.log"
    grep -q "^RESULT:" "$L" 2> /dev/null && continue
    t0=$(date +%s%N)
    timeout 900 "sim/$M/img_$k3.bin" "+e9_rom=$ROMT/e9rom_$M.hex" "+verilator+rand+reset+$I" "+verilator+seed+$seed" > "$L.tmp" 2>&1
    echo $? > "sim/$M/img_$k3$s.rc"
    echo "$(( ($(date +%s%N) - t0) / 1000000 )) ms" > "sim/$M/time_$k3$s.txt"
    mv "$L.tmp" "$L"
  done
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
python3 "$SCR/e34/e34v_tools.py" pv --paper2 "$PAPER2" --work "$WORK" || stop "PV image 1 differs from the Icarus log of E9.1"
echo "---- the other runs, started $(date '+%F %T') ----"
REST=()
for E in "${ALL[@]}"; do [ "${E##*:}" -le 3 ] || REST+=("$E"); done
in_parallel run_one "${REST[@]}"
for M in A B; do
  for K in $(seq 1 "$N"); do
    k3=$(printf "%03d" "$K")
    for s in "" _r1 _r2; do
      cp -f "sim/$M/img_$k3$s.log" "$OUT/rtl/sim_${M}_$k3$s.log" 2> /dev/null
      cp -f "sim/$M/time_$k3$s.txt" "$OUT/rtl/time_${M}_$k3$s.txt" 2> /dev/null
      cp -f "sim/$M/img_$k3$s.rc" "$OUT/rtl/rc_${M}_$k3$s.txt" 2> /dev/null
    done
    cp -f "sim/$M/deps_$k3.txt" "$OUT/rtl/deps_${M}_$k3.txt"
  done
done
(cd "$WORK" && find golden -type f -name "*.hex" -o -type f -name "golden_pred_*" | sort | xargs sha256sum) > "$OUT/e34v_goldens.sha256"
echo "   $(wc -l < "$OUT/e34v_goldens.sha256") golden files hashed in $OUT/e34v_goldens.sha256"
step_time

echo
echo "==== 4. judgement (scripts/e34/e34_tools.py judge, scripts/e34/e34v_tools.py check) ===="
cd "$PAPER2" || exit 1
python3 "$SCR/e34/e34_tools.py" judge --paper2 "$PAPER2" --work "$WORK" --out "$OUT" --n "$N"
RC1=$?
python3 "$SCR/e34/e34v_tools.py" check --paper2 "$PAPER2" --work "$WORK" --out "$OUT" --n "$N"
RC2=$?
step_time
if [ $RC1 -eq 0 ] && [ $RC2 -eq 0 ]; then echo "All gates pass"; RC=0; else echo "Some gates fail (above)"; RC=1; fi
echo "Finished $(date '+%Y-%m-%d %H:%M:%S')."
exit $RC
