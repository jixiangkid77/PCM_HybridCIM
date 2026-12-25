#!/usr/bin/env python3
"""e38_banklib.py   (P2R-E38: the memory macros as cells for the timing analysis, one library per corner)

Two libraries per corner: for setup the outputs change last (default), for hold they change first (--min).
Banks: the access time after the clock edge is the largest of the post-layout simulation at the corner of the standard
cells with 100 fF on every output (reports/e38/bank), in reads one after the other, in the first read after a write, in
reads after a stop of the clock and in reads with the longest clock pulse, behind which the data come;
with --min, the time after the next edge at which the first output starts to move, with 10 fF. Setup and hold of address
and select are values with which every word is still written and read correctly (result_*_window.json). For the banks that
are not simulated at a corner (13-bit words, 1,600 and 128 words) the time after the fall of the clock at tt is scaled by that
of the 400 x 8 bit bank. The clock of a bank has to be high for a time between those of the simulations with a changed clock and with no slower
edges (result_*_clock*.json); e38_timing.tcl measures it (rtl/e38/e38_cells.v).
ROM macros: the longest access after the clock edge of the macro at the same corner, with 100 fF on every output, also with
slow edges of clock and select (*_edge.json), which counts for smaller loads too, and with 400 fF, and values between the two in proportion to the load (reports/e38/rom), as an arc
from its clock pin, which a register drives, to its outputs; with --min, the time at which they start to move after the
clock has fallen. The same from the select, which rises 10 ns after the clock, as in the simulation, and falls with it. The
address is held for whole cycles and carries none. Pin capacitances: the input buffers of the macros. The edges of the outputs
are those of the simulations (e38_slew.py), for the ROM macros at 100 fF and 400 fF; with --min 0.2 ns. Edges of the ROM outputs
that are longer than the tables of the cells reach (1.5 ns) enter as edges of 1.5 ns that come later by as much as the gates
behind them switch later in a simulation with the real ones (rom/rom_edges.json, e38_rom_edge.py). With --place, for placement
and routing, every load of a ROM output counts as 100 fF, because the last routing step puts buffers at those with long wires
(e38_shorten.tcl).
"""
import argparse
import glob
import json
import os

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--corner", required=True, choices=["tt_025C_1v80", "ss_100C_1v60", "ss_n40C_1v60", "ff_n40C_1v95"])
ap.add_argument("--words", type=int, default=400, help="words of the eight banks: 400 or 1600")
ap.add_argument("--layout", action="store_true", help="with the names and the pins of the macros in the layout")
ap.add_argument("--min", action="store_true", help="for the hold analysis")
ap.add_argument("--place", action="store_true", help="for placement and routing: the ROM outputs with 100 fF whatever their load")
ap.add_argument("--out", required=True)
a = ap.parse_args()
R = lambda *x: os.path.join(a.root, "reports", *x)
TAG = {"tt_025C_1v80": "tt_25_1p80", "ss_100C_1v60": "ss_100_1p60", "ss_n40C_1v60": "ss_m40_1p60", "ff_n40C_1v95": "ff_m40_1p95"}[a.corner]
VDD, TEMP = {"tt": (1.8, 25), "ss_100C": (1.6, 100), "ss_n40C": (1.6, -40), "ff": (1.95, -40)}[a.corner.rsplit("_", 1)[0] if a.corner[:2] == "ss" else a.corner[:2]]


def res(*x):
    return json.load(open(R(*x)))["summary"]


main = res("e38", "bank", f"result_{TAG}.json")
loads = [res("e38", "bank", os.path.basename(f)) for f in sorted(glob.glob(R("e38", "bank", f"result_{TAG}_load100*.json"))) if "_stop" not in f]
assert loads and all(x["reads_ok_after_stop"] == x["reads_gated"] for x in [main] + loads), "words wrong at this corner"
tt = lambda d: res("e37", "bank", d, "result_tt_25.json")["t_acc_gated_ns_max"]
clock = [res("e38", "bank", os.path.basename(f)) for f in sorted(glob.glob(R("e38", "bank", f"result_{TAG}_load100_clock*.json")))]
assert clock, "no simulation with a changed clock at this corner"
LOW, HIGH, SLEW = max(min(x["clock_high_ns"]) for x in clock), min(max(x["clock_high_ns"]) for x in clock), min(x["clock_slew_ns"] for x in clock)
ACC = max(x["t_acc_gated_ns_max"] for x in loads)
FALL = 5.0                                                               # ns for which the clock is high at tt in reports/e37/bank
scaled = lambda d: HIGH + (tt(d) - FALL) * (ACC - HIGH) / (tt("sky130_sram_400x8_wpr4") - FALL)
acc = {"sram_bank_128x8": scaled("sky130_sram_128x8_wpr4"),
       "e37_bank8": ACC if a.words == 400 else scaled("sky130_sram_1600x8_wpr8"),
       "e37_bank13": scaled("sky130_sram_400x13_wpr4" if a.words == 400 else "sky130_sram_1600x13_wpr8")}
MOVE = main["t_move_ns"]                                                 # outputs start to move
rom, heavy = ([json.load(open(f)) for f in glob.glob(R("e38", "rom", f"e9rom_*_{TAG}_load{q}.json"))] for q in ("100*", "400"))
for q in (rom, heavy):
    assert q and all(x["correct"] == len(x["reads"]) for x in q), "ROM words wrong at this corner"
late, TOP = {100: 0.0, 400: 0.0}, 1e9                                     # ns that the gates behind the ROM switch later, longest edge
if os.path.exists(R("e38", "rom", "rom_edges.json")):
    x = json.load(open(R("e38", "rom", "rom_edges.json")))
    TOP, x = x["slope_ns"], [(k, v["later_ns"]) for k, v in x["conditions"].items() if f"_{TAG}_" in k]
    for q in late:
        late[q] = max(v for k, v in x if f"_load{q}" in k)
ROM, ROM_MOVE = max(x["t_access_max_ns"] for x in rom) + late[100], min(x["t_move_ns"] for x in rom)
ROM400 = ROM if a.place else max(ROM, max(x["t_access_max_ns"] for x in heavy) + late[400])
win = R("e38", "bank", f"result_{TAG}_window.json")
w = json.load(open(win))["summary"]
assert w["reads_ok_after_stop"] == w["reads_gated"], "words wrong with these setup and hold times"
SU, HO = w["setup_ns"], w["hold_ns"]


def chk(ck):
    return "".join(f' timing() {{ related_pin : "{ck}"; timing_type : {k}_rising; rise_constraint(scalar) {{ values("{v}"); }} fall_constraint(scalar) {{ values("{v}"); }} }}'
                   for k, v in (("setup", SU), ("hold", HO)))


def out(ck, t):
    t = MOVE if a.min else t
    sr, sf = (0.2, 0.2) if a.min else (max(x["t_slew_ns"][k] for x in loads) for k in ("rise", "fall"))
    return (f' timing() {{ related_pin : "{ck}"; timing_type : rising_edge; cell_rise(scalar) {{ values("{t:.3f}"); }} cell_fall(scalar) {{ values("{t:.3f}"); }}'
            f' rise_transition(scalar) {{ values("{sr:.3f}"); }} fall_transition(scalar) {{ values("{sf:.3f}"); }} }}')


def bank(name, bits, addr, t):
    return f"""  cell({name}) {{ area : 0; is_macro_cell : true; interface_timing : true;
    pin(clk) {{ direction : input; clock : true; capacitance : 0.015; }}
    pin(csb) {{ direction : input; capacitance : 0.005;{chk('clk')} }}
    bus(addr) {{ bus_type : B{addr}; direction : input; capacitance : 0.005;{chk('clk')} }}
    bus(dout) {{ bus_type : B{bits}; direction : output; max_capacitance : 0.1;{out('clk', t)} }}
  }}
"""


def layout_bank(t):
    return f"""  cell(sky130_sram_400x8_wpr4) {{ area : {219.985 * 268.185:.0f}; is_macro_cell : true; interface_timing : true;
    pin(clk0) {{ direction : input; clock : true; capacitance : 0.015; max_transition : {SLEW}; }}
    pin(csb0) {{ direction : input; capacitance : 0.005;{chk('clk0')} }}
    pin(web0) {{ direction : input; capacitance : 0.005; }}
    pin(spare_wen0) {{ direction : input; capacitance : 0.005; }}
    bus(addr0) {{ bus_type : B9; direction : input; capacitance : 0.005;{chk("clk0")} }}
    bus(din0) {{ bus_type : B9; direction : input; capacitance : 0.005; }}
    bus(dout0) {{ bus_type : B9; direction : output; max_capacitance : 0.1;{out("clk0", t)} }}
  }}
"""


def rom_out():
    v = lambda d: f'"{ROM_MOVE:.3f}, {ROM_MOVE:.3f}, {ROM_MOVE:.3f}"' if a.min else f'"{ROM - d:.3f}, {ROM - d:.3f}, {ROM400 - d:.3f}"'
    e = {k: [max(x["t_slew_ns"][k] for x in q) for q in (rom, heavy)] for k in ("rise", "fall")}
    e = {k: [min(TOP, v) for v in (x[0], x[0], x[1] or max(x[0], e["fall"][1]))] for k, x in e.items()}      # no output rises in some runs with 400 fF
    z = lambda k: '"0.2, 0.2, 0.2"' if a.min else '"' + ", ".join(f"{max(v, 0.2):.3f}" for v in e[k]) + '"'
    return "".join(f' timing() {{ related_pin : "{pin}"; timing_type : combinational; timing_sense : non_unate; cell_rise(load) {{ values({v(d)}); }} cell_fall(load) {{ values({v(d)}); }}'
                   f' rise_transition(load) {{ values({z("rise")}); }} fall_transition(load) {{ values({z("fall")}); }} }}' for pin, d in (("clk0", 0), ("cs0", 10)))


EDGE = 1.26                                                               # ns from 20 % to 80 %, clock and select in the runs *_edge.json


def layout_rom(name):
    return f"""  cell({name}) {{ area : {391.25 * 122.84:.0f}; is_macro_cell : true; interface_timing : true;
    pin(clk0) {{ direction : input; capacitance : 0.015; max_transition : {EDGE}; }}
    pin(cs0) {{ direction : input; capacitance : 0.005; max_transition : {EDGE}; }}
    bus(addr0) {{ bus_type : B9; direction : input; capacitance : 0.005; }}
    bus(dout0) {{ bus_type : B40; direction : output; max_capacitance : {0.4 if a.place else 0.1};{rom_out()} }}
  }}
"""


types = "".join(f"  type(B{n}) {{ base_type : array; data_type : bit; bit_width : {n}; bit_from : {n - 1}; bit_to : 0; downto : true; }}\n" for n in (7, 8, 9, 11, 13, 40))
head = f"""/* clock of the banks high for {LOW} to {HIGH} ns */
library(e38_macros_{TAG}) {{ delay_model : table_lookup; time_unit : "1ns"; voltage_unit : "1V"; current_unit : "1mA"; capacitive_load_unit(1, pf);
  pulling_resistance_unit : "1kohm"; leakage_power_unit : "1nW"; nom_voltage : {VDD}; nom_temperature : {TEMP}; nom_process : 1;
  input_threshold_pct_rise : 50; input_threshold_pct_fall : 50; output_threshold_pct_rise : 50; output_threshold_pct_fall : 50;
  lu_table_template(load) {{ variable_1 : total_output_net_capacitance; index_1("0, 0.1, 0.4"); }}
  slew_lower_threshold_pct_rise : 20; slew_lower_threshold_pct_fall : 20; slew_upper_threshold_pct_rise : 80; slew_upper_threshold_pct_fall : 80;
"""
if a.layout:
    body = types + layout_bank(ACC) + "".join(layout_rom(f"e9rom_A_40x2688_w8_r48k{g}") for g in range(7))
else:
    body = types
    body += bank("sram_bank_128x8", 8, 7, acc["sram_bank_128x8"]) + bank("e37_bank8", 8, 11, acc["e37_bank8"]) + bank("e37_bank13", 13, 11, acc["e37_bank13"]) + layout_rom("e9_rom")
open(a.out, "w").write(head + body + "}\n")
if not a.min:
    print(f"{a.corner}: access " + ", ".join(f"{k} {v:.2f} ns" for k, v in acc.items()) + f"; ROM {ROM:.2f} ns, {ROM400:.2f} ns at 400 fF; outputs of the banks move after {MOVE:.2f} ns, of the ROM after {ROM_MOVE:.2f} ns; setup {SU} ns, hold {HO} ns")
