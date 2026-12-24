#!/bin/bash
#===========================================================================
# e34v_icarus.sh   P2R-E34 with Verilator, gate GI: four images of the Verilator run again in Icarus Verilog
#===========================================================================
# What    : the images of scripts/e34/e34v_rtl_100.sh that reach the data-dependent paths, compiled and run in Icarus
#           Verilog exactly as in scripts/e34/e34_rtl_100.sh (same files, defines and options; one compile per image,
#           vvp -n with the ROM image of the model), then compared with run 0 of Verilator line for line
#           (scripts/e34/e34v_tools.py icarus). Default images: A 9 (the only image of A with an output above the INT8
#           limit 127), A 93 (the image that the software reference predicts wrongly), B 26 and B 49 (the images of
#           B with the most outputs above the limit 127: 54 and 40, B 80 also has 40; scripts/e34/e34_saturation.py).
# Gate    : GI  each image: Icarus compiles the same source files, passes all tests and prints the same log as
#               Verilator, without the end-of-simulation line of each simulator
# Inputs  : the work folder of scripts/e34/e34v_rtl_100.sh after its run (goldens and the Verilator logs)
# Outputs : reports/e34_verilator/  e34v_icarus.txt, e34v_icarus.json, icarus/ (compile log, compile list,
#           simulation log, exit code and run time of each image); a line per session in e34v_env.txt
# Place   : scripts/e34/
# Command : from the repository root
#           bash scripts/e34/e34v_icarus.sh 2>&1 | tee -a reports/e34_verilator/logs/e34v_icarus.log
# Options : E34_WORK (the work folder of scripts/e34/e34v_rtl_100.sh, default $HOME/p2r_e34v), E34_ICARUS_IMAGES
#           (default A:9,A:93,B:26,B:49), E34_JOBS (simulations at a time, default: the number of cores),
#           E34_PAPER2 (default: the folder above this script). A finished run is not repeated.
# Runtime : about 15-25 min per image and core (E9.1: 830 s per run)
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
IMAGES="${E34_ICARUS_IMAGES:-A:9,A:93,B:26,B:49}"
JOBS="${E34_JOBS:-$(nproc 2> /dev/null || echo 2)}"
case "$JOBS" in ''|*[!0-9]*) echo "ERROR: E34_JOBS must be a whole number (got '$JOBS')" >&2; exit 1 ;; esac
[ "$JOBS" -ge 1 ] || JOBS=1

T0=$(date +%s)
step_time() { echo "   [$(date '+%H:%M:%S'), $(( $(date +%s) - T0 )) s since the start]"; }
stop() { echo "STOPPED: $*"; echo "Finished $(date '+%Y-%m-%d %H:%M:%S') without a result."; exit 1; }

echo "=============================================================="
echo "P2R-E34 (Verilator) gate GI: images $IMAGES in Icarus Verilog, started $(date '+%Y-%m-%d %H:%M:%S')"
echo "=============================================================="
cd "$PAPER2" || exit 1
md5sum -c --quiet "$E9/manifests/e34_manifest.md5" || stop "a file differs from rtl/e9/manifests/e34_manifest.md5 (above)"
md5sum -c --quiet "$E9/manifests/e34v_inputs.md5" || stop "a file differs from rtl/e9/manifests/e34v_inputs.md5 (above)"
command -v iverilog > /dev/null && command -v vvp > /dev/null || stop "iverilog or vvp not found"
[ -f "$WORK/e34v.stamp" ] && [ -f "$OUT/e34v.stamp" ] && [ "$(cat "$WORK/e34v.stamp")" = "$(cat "$OUT/e34v.stamp")" ] \
  || stop "$WORK and $OUT are not from the same run of scripts/e34/e34v_rtl_100.sh"
{
  echo "---- e34v_icarus.sh session $(date '+%Y-%m-%d %H:%M:%S %z') ----"
  echo "iverilog : $(command -v iverilog)  $(iverilog -V 2>&1 | head -1)"
  echo "md5      : $(md5sum "$SCR/e34/e34v_icarus.sh" "$SCR/e34/e34v_tools.py" | sed "s#$PAPER2/##" | tr '\n' ' ')"
} | tee -a "$OUT/e34v_env.txt"
echo "images   : $IMAGES, at most $JOBS at a time"
mkdir -p "$WORK/icarus/A" "$WORK/icarus/B" "$OUT/icarus" || exit 1
cd "$WORK" || exit 1

one() {   # $1 = "<model>:<image>"
  local M=${1%%:*} K=${1##*:} D=() k3 t0
  k3=$(printf "%03d" "$K")
  [ -s "sim/$M/img_$k3.log" ] || { echo "   model $M, image $k3: no Verilator log"; return 1; }
  grep -q "^RESULT:" "icarus/$M/img_$k3.log" 2> /dev/null && return 0
  D=(-DLOAD_REAL_DATA -DE8_AS_PCM_IMC_UNIT)
  [ "$M" = B ] && D+=(-DMODEL_B)
  D+=("-DIMG_FILE_STR=\"data/rtl_inputs_$M/images/img_$k3.hex\"" "-DGOLDEN_DIR=\"$WORK/golden/$M/img_$k3\"")
  iverilog -g2012 "${D[@]}" -I "$E9" -I "$E10" -I "$E8" -I "$SRC" -y "$SRC" -y "$E8" -Y .v -s tb_e34_full_inference \
      -M "icarus/$M/deps_$k3.txt" -o "icarus/$M/img_$k3.vvp" "$E9/tb/tb_e34_full_inference.v" \
      "$E9/pcm_imc_unit_e9.v" "$E9/amu9_top.v" "$E9/amu9_core.v" "$E9/amu9_decode.v" "$E9/e9_rom.v" \
      "$E10/sram_pool_25bank_2c_cg.v" "$E10/sram_bank_128x8.v" > "icarus/$M/comp_$k3.log" 2>&1 \
    || { echo "   model $M, image $k3: compile failed (icarus/$M/comp_$k3.log)"; return 1; }
  sort -u "icarus/$M/deps_$k3.txt" -o "icarus/$M/deps_$k3.txt"
  t0=$(date +%s)
  timeout 7200 vvp -n "icarus/$M/img_$k3.vvp" "+e9_rom=$ROMT/e9rom_$M.hex" > "icarus/$M/img_$k3.log.tmp" 2>&1
  echo $? > "icarus/$M/img_$k3.rc"
  echo "$(( $(date +%s) - t0 )) s" > "icarus/$M/time_$k3.txt"
  mv "icarus/$M/img_$k3.log.tmp" "icarus/$M/img_$k3.log"
  echo "   model $M, image $k3: $(cat "icarus/$M/time_$k3.txt"), exit code $(cat "icarus/$M/img_$k3.rc"), $(grep -o 'RESULT: .*' "icarus/$M/img_$k3.log")"
}
ITEMS=(${IMAGES//,/ })
i=0
while [ $i -lt ${#ITEMS[@]} ]; do
  n=0
  while [ $n -lt "$JOBS" ] && [ $i -lt ${#ITEMS[@]} ]; do one "${ITEMS[$i]}" & i=$((i + 1)); n=$((n + 1)); done
  wait
done
for E in "${ITEMS[@]}"; do
  M=${E%%:*}; k3=$(printf "%03d" "${E##*:}")
  for f in comp deps img time; do
    case $f in comp) x=log ;; deps) x=txt ;; img) x=log ;; time) x=txt ;; esac
    cp -f "icarus/$M/${f}_$k3.$x" "$OUT/icarus/${f}_${M}_$k3.$x" 2> /dev/null
  done
  cp -f "icarus/$M/img_$k3.rc" "$OUT/icarus/rc_${M}_$k3.txt" 2> /dev/null
done
step_time
cd "$PAPER2" || exit 1
python3 "$SCR/e34/e34v_tools.py" icarus --paper2 "$PAPER2" --work "$WORK" --out "$OUT" --images "$IMAGES"
RC=$?
echo "Finished $(date '+%Y-%m-%d %H:%M:%S')."
exit $RC
