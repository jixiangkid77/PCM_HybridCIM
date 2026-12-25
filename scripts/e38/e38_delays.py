#!/usr/bin/env python3
"""e38_delays.py   (P2R-E38: the routed netlist with the delays of its cells and wires, for the energy with glitches)

Every cell gets one rise and one fall delay at its output: the mean of its paths in the SDF file of the timing analysis plus
the mean delay of the wires that its output drives. A pulse shorter than the delay of a cell does not pass it, as in the
cell. The cells are the functional models of scripts/e36/e36_tools.py cells.

Usage: e38_delays.py --netlist block.v --sdf block.sdf --cells cells_sim.v --out <prefix>      writes <prefix>.v and <prefix>_cells.v
"""
import argparse
import collections
import re
import statistics

ap = argparse.ArgumentParser()
for x in ("netlist", "sdf", "cells", "out"):
    ap.add_argument("--" + x, required=True)
a = ap.parse_args()
num = lambda s: [float(q) for q in re.findall(r"\((-?[\d.]+)(?::[^)]*)?\)", s)]
cell, wire, inst = collections.defaultdict(lambda: ([], [])), collections.defaultdict(lambda: ([], [])), None
for ln in open(a.sdf):
    m = re.search(r"\(INSTANCE\s+(\S+)\)", ln)
    if m:
        inst = m[1].replace("\\", "")
        continue
    m = re.search(r"\((IOPATH|INTERCONNECT)\s+(\((?:pos|neg)edge \w+\)|\S+)\s+(\S+)\s+(.*)\)\s*$", ln)
    if m:
        v = num(m[4])
        if v:
            t = cell[inst] if m[1] == "IOPATH" else wire[m[2].rsplit("/", 1)[0].replace("\\", "")]
            t[0].append(v[0])
            t[1].append(v[1] if len(v) > 1 else v[0])
mean = lambda v: sum(v) / len(v) if v else 0.0
s, n, all_ = open(a.netlist).read(), 0, []


def delay(m):
    global n
    i = m[2].replace("\\", "")
    if i not in cell or "conb" in m[1] or "diode" in m[1]:
        return m[0]
    r, f = (mean(cell[i][k]) + mean(wire[i][k]) if i in wire else mean(cell[i][k]) for k in (0, 1))
    n += 1
    all_.append((r + f) / 2)
    return f" {m[1]} #(.R({r:.3f}), .F({f:.3f})) {m[2]} ("


s = re.sub(r"^ (sky130_fd_sc_hd__\w+) (\S+) \(", delay, s, flags=re.M)
open(a.out + ".v", "w").write(s)
c = open(a.cells).read()
c = re.sub(r"module (sky130_fd_sc_hd__\w+) \(", r"module \1 #(parameter real R = 0.0, parameter real F = 0.0) (", c)
c = re.sub(r"^  assign (X|Y|Q|Q_N|GCLK|COUT|SUM|HI|LO) = ", r"  assign #(R, F) \1 = ", c, flags=re.M)
open(a.out + "_cells.v", "w").write(c)
print(f"{n} cells with delays, median {statistics.median(all_):.2f} ns, longest {max(all_):.2f} ns")
