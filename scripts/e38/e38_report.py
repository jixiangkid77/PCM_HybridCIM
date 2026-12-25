#!/usr/bin/env python3
"""e38_report.py   (P2R-E38: figures of the routed block for scripts/e38/e38_summary.py and the layout figure)
Reads the results of scripts/e38/e38_layout.tcl, e38_connect.tcl, e38_shorten.tcl and e38_route.tcl (--run) and writes
reports/e38/layout/layout.json and placement.csv.gz: size of the block, area of macros and cells by kind, wires, vias,
violations of the routing and antenna rules, the largest load of the wires on an output of a bank and of a ROM macro, at the thickest
metal, result of the comparison of layout and netlist."""
import argparse
import csv
import gzip
import json
import os
import re

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True, help="work folder of the layout, with flow.log, connect.log, shorten.log and out/")
ap.add_argument("--dst", required=True, help="reports/e38/layout")
a = ap.parse_args()
O = os.path.join(a.run, "out")
d = open(os.path.join(O, "block.def")).read(4000)
u = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", d)[1])
x0, y0, x1, y1 = map(int, re.search(r"DIEAREA \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", d).groups())
die = [(x1 - x0) / u, (y1 - y0) / u]
rows = list(csv.DictReader(open(os.path.join(O, "placement.csv"))))
kind = {"macro": 0.0, "address map": 0.0, "exact path": 0.0, "clock tree": 0.0, "antenna diodes": 0.0, "other buffers and tie cells": 0.0}
count = dict.fromkeys(kind, 0)
for r in rows:
    w = (float(r["x1"]) - float(r["x0"])) * (float(r["y1"]) - float(r["y0"])) / 1e6
    n, c = r["name"], r["cell"]
    k = ("macro" if not c.startswith("sky130_fd_sc_hd__") else "antenna diodes" if "diode" in c else "clock tree" if n.startswith(("clkbuf", "clkload", "delaybuf", "delaynet"))
         else "address map" if n.startswith("U_LOC") else "exact path" if n.startswith(("U_EXACT", "U_ADD")) else "other buffers and tie cells")
    kind[k] += w
    count[k] += 1
log = "".join(open(os.path.join(a.run, f)).read() for f in ("flow.log", "connect.log", "shorten.log"))
last = lambda p: re.findall(p, log)[-1]
drc = open(os.path.join(O, "route_drc.rpt")).read() if os.path.exists(os.path.join(O, "route_drc.rpt")) else ""
ant = last(r"Found (\d+) net violations")
lvs = os.path.join(a.dst, "lvs.txt")
again = re.search(r"nets routed again: (\d+), (\d+) um before[\s\S]*nets routed again: \1, (\d+) um after", log)
out, names, load = {}, {}, {"bank": 0.0, "rom": 0.0}                       # nets of the macro outputs; pF of their wires
for m in re.finditer(r"^ (sky130_sram\w+|e9rom\w+) \S+ \((.*?)\);", open(os.path.join(O, "block.v")).read(), re.M | re.S):
    for n in re.split(r"[\s,{}]+", re.search(r"\.dout0\((.*?)\)[,\s]*(?:\.|$)", m[2], re.S)[1]):
        out[n] = "bank" if m[1].startswith("sky130_sram") else "rom"
for q in open(os.path.join(O, "block_max.spef")):
    w = q.split()
    if len(w) == 2 and re.fullmatch(r"\*\d+", w[0]):
        names[w[0]] = w[1].replace("\\", "")
    elif w and w[0] == "*D_NET" and out.get(names[w[1]]):
        load[out[names[w[1]]]] = max(load[out[names[w[1]]]], float(w[2]))
res = {"die_um": die, "die_mm2": die[0] * die[1] / 1e6, "macro_mm2": kind["macro"], "cell_mm2": sum(v for k, v in kind.items() if k != "macro"),
       "logic_mm2": sum(v for k, v in kind.items() if k != "macro"), "area_mm2": kind, "count": count,
       "wire_mm": float(last(r"Total wire length = (\d+) um")) / 1e3, "vias": int(last(r"Total number of vias = (\d+)")),
       "nets_again": dict(zip(("nets", "mm_before", "mm_after"), (int(again[1]), float(again[2]) / 1e3, float(again[3]) / 1e3))),
       "rom_buffers": dict(zip(("outputs", "um"), map(int, re.search(r"outputs of the ROM macros with a buffer: (\d+), at most (\d+) um", log).groups()))),
       "largest_wire_load_fF": {k: 1e3 * v for k, v in load.items()}, "route_violations": len(re.findall(r"^\s*violation type", drc, re.M)), "antenna_violations": int(ant),
       "lvs": open(lvs).read().strip().split("\n")[-1] if os.path.exists(lvs) else "not compared"}
json.dump(res, open(os.path.join(a.dst, "layout.json"), "w"), indent=1)
with gzip.GzipFile(os.path.join(a.dst, "placement.csv.gz"), "wb", mtime=0) as g:
    g.write(open(os.path.join(O, "placement.csv"), "rb").read())
print(json.dumps(res))
