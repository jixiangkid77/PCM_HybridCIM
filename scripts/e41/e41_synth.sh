#!/usr/bin/env bash
# =============================================================================
# e41_synth.sh   (P2R-E41: area and longest paths of the exact path for K lanes and M banks)
#   e41_synth.sh path K LM SEL EARLY GAPS NUM   rtl/e41/e41_exact.v
#   e41_synth.sh full K LM               rtl/e41/e41_full.v
#   e41_synth.sh dot8, dot4              the products of eight and of four banks, mapped once for every netlist above: run them first
#   e41_synth.sh pick K LM               one bank of SEL = 0: its area times M stands for the selection of
#                                        arrays for which the whole is too large to synthesize here
# Flow, library and corner of scripts/e38/e38_run.sh (yos): every module mapped by itself with the
# library of ss, -40 C, 1.60 V; the products for two cycles of 10 ns with the last addition behind them, the rest for one. Area from the
# hierarchical netlist, before placement. Writes reports/e41/syn/<name>.stat and .timing.
# E36_LIB as for scripts/e38/e38_run.sh. Work folder: E41_WORK (default work_e41).
# =============================================================================
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
W=${E41_WORK:-work_e41}; OUT=reports/e41/syn; mkdir -p "$W" "$OUT"
YOSYS=${YOSYS:-yosys}; STA=${STA:-sta}; LIB=${E36_LIB:?set E36_LIB}; SLOW=${LIB/tt_025C_1v80/ss_n40C_1v60}
printf 'set_driving_cell sky130_fd_sc_hd__buf_2\nset_load 10.0 [all_outputs]\n' > "$W/abc.constr"
case $1 in dot8) set -- dot8 8 3 ;; dot4) set -- dot4 4 2 ;; esac
K=$2; LM=$3; M=$((1 << LM)); PW=$(python3 -c "K,M=$K,$M; R=(K+2*M-2)//M; print((R*M-1).bit_length())")
case $1 in
  path) N=path_k${K}_m${M}_$([ "$4" = 1 ] && echo net || echo cmp)$([ "$5" = 1 ] && echo _early || true)$([ "$6" = 1 ] && echo _gaps || true); TOP=e41_exact; P="-chparam K $K -chparam LM $LM -chparam SEL $4 -chparam EARLY $5 -chparam GAPS $6 -chparam NUM $7" ;;
  full) N=full_k${K}_m$M; TOP=e41_full; P="-chparam K $K -chparam LM $LM" ;;
  dot8|dot4) N=$1; TOP=e41_$1; P="" ;;
  pick) N=pick_k${K}_m$M; TOP=e41_pick; P="-chparam K $K -chparam LM $LM -chparam PW $PW -chparam B 1" ;;
esac
DONT="-dont_use sky130_fd_sc_hd__lpflow_* -dont_use sky130_fd_sc_hd__probe*"
cat > "$W/$N.ys" <<X
read_liberty -lib $LIB
read_verilog -sv -DSYNTHESIS $([[ $1 = dot* ]] || echo -DE41_DOT8_NETLIST) rtl/e41/e41_exact.v rtl/e41/e41_full.v
hierarchy -top $TOP $P
synth -top $TOP
dfflegalize -cell \$_DFF_?_ 01 -cell \$_DFFE_??_ 01 -cell \$_DFF_???_ 01 -cell \$_DFFE_????_ 01 -cell \$_SDFFCE_????_ 01
opt_expr
opt_merge
opt_clean
clockgate -liberty $LIB -dont_use sky130_fd_sc_hd__sdlclkp*
dfflibmap -liberty $LIB $DONT
abc -liberty $SLOW $DONT -constr $W/abc.constr -D 2500 */m:*e41_add*
abc -liberty $SLOW $DONT -constr $W/abc.constr -D $([[ $1 = dot* ]] && echo 14000 || echo 7500) * */m:*e41_add* %d
clean
rename -top $TOP
tee -o $OUT/$N.stat stat -liberty $LIB
flatten
clean
write_verilog -noattr -noexpr $W/$N.v
X
$YOSYS -q -l "$W/$N.log" "$W/$N.ys" > "$W/$N.out" 2>&1 || { grep -m3 ERROR "$W/$N.log"; exit 1; }
area() { grep -E "Chip area for (top )?module '.$TOP'" "$OUT/$1.stat" | tail -1 | sed 's/.*: //'; }
case $1 in
  dot*|pick) echo "$N: $(area "$N") um2" ;;
  *) cat "$W/$N.v" "$W/$([ $M = 4 ] && echo dot4 || echo dot8).v" > "$W/${N}_all.v"
     python3 scripts/e36/e36_tools.py plain --in "$W/${N}_all.v" --out "$W/${N}_net.v" --sta "$W/${N}_sta.v"
     echo "$N: $(area "$N") um2 and $((M / 8 > 0 ? M / 8 : 1)) x $([ $M = 4 ] && echo e41_dot4 || echo e41_dot8)"
     for c in ss_n40C_1v60 tt_025C_1v80; do echo "corner $c"; E41_NET="$W/${N}_sta.v" E41_TOP=$TOP E41_LIB=${LIB/tt_025C_1v80/$c} $STA -exit -no_splash scripts/e41/e41_timing.tcl 2>&1 | grep -E "^path|^reg|^worst|^Error" || true; done > "$OUT/$N.timing"
     grep -E "LONG|worst" "$OUT/$N.timing" || true ;;
esac
