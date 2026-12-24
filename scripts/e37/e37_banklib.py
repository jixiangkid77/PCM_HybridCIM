#!/usr/bin/env python3
"""P2R-E37: a Liberty file with the SRAM banks as cells for the timing analysis (clock to data, setup; scalar tables)

The clock to data is the largest access time after a stopped clock measured at tt, 25 C (reports/e37/bank)."""
import argparse
import glob
import json
import os
import re

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--out", required=True)
ap.add_argument("--words", type=int, default=400, help="words of the eight banks")
a = ap.parse_args()
acc = {}
for f in glob.glob(os.path.join(a.root, "reports/e37/bank/*/result_tt_25.json")):
    m = re.search(r"_(\d+)x(\d+)_", f)
    acc[int(m[1]), int(m[2])] = json.load(open(f))["summary"]["t_acc_gated_ns_max"]
if (1600, 13) not in acc:                       # not laid out: the 400-word list bank with the growth of the map bank
    acc[1600, 13] = acc[400, 13] + acc[1600, 8] - acc[400, 8]
acc = {"sram_bank_128x8": acc[128, 8], "e37_bank8": acc[a.words, 8], "e37_bank13": acc[a.words, 13]}


def cell(name, aw, dw, t):
    s = "rise_constraint(scalar) { values(\"0.1\"); } fall_constraint(scalar) { values(\"0.1\"); }"
    q = f"cell_rise(scalar) {{ values(\"{t:.3f}\"); }} cell_fall(scalar) {{ values(\"{t:.3f}\"); }}"
    return f"""  cell({name}) {{ area : 0; is_macro_cell : true; interface_timing : true;
    pin(clk) {{ direction : input; clock : true; capacitance : 0.015; }}
    pin(csb) {{ direction : input; capacitance : 0.005; timing() {{ related_pin : "clk"; timing_type : setup_rising; {s} }} }}
    bus(addr) {{ bus_type : B{aw}; direction : input; capacitance : 0.005; timing() {{ related_pin : "clk"; timing_type : setup_rising; {s} }} }}
    bus(dout) {{ bus_type : B{dw}; direction : output; max_capacitance : 0.3; timing() {{ related_pin : "clk"; timing_type : rising_edge; {q}
      rise_transition(scalar) {{ values("0.1"); }} fall_transition(scalar) {{ values("0.1"); }} }} }}
  }}
"""


t = """library(e37_banks) { delay_model : table_lookup; time_unit : "1ns"; voltage_unit : "1V"; current_unit : "1mA"; capacitive_load_unit(1, pf);
  pulling_resistance_unit : "1kohm"; leakage_power_unit : "1nW"; nom_voltage : 1.8; nom_temperature : 25; nom_process : 1;
  input_threshold_pct_rise : 50; input_threshold_pct_fall : 50; output_threshold_pct_rise : 50; output_threshold_pct_fall : 50;
  slew_lower_threshold_pct_rise : 20; slew_lower_threshold_pct_fall : 20; slew_upper_threshold_pct_rise : 80; slew_upper_threshold_pct_fall : 80;
"""
WIDTH = {"sram_bank_128x8": (7, 8), "e37_bank8": (11, 8), "e37_bank13": (11, 13)}
for w in (7, 8, 11, 13):
    t += f"  type(B{w}) {{ base_type : array; data_type : bit; bit_width : {w}; bit_from : {w - 1}; bit_to : 0; downto : true; }}\n"
with open(a.out, "w") as f:
    f.write(t + "".join(cell(n, *WIDTH[n], acc[n]) for n in WIDTH) + "}\n")
print("access times at tt, 25 C: " + ", ".join(f"{n} {acc[n]:.2f} ns" for n in WIDTH))
