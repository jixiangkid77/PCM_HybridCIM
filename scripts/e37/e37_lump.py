#!/usr/bin/env python3
"""e37_lump.py   (P2R-E37: the simulation netlist of a large bank with its unread rows lumped)

The sequence r10 reads and writes at most eight rows of a bank. The cells of all other rows keep their data with their
word lines at 0 V, so within a column the cells with the same data have the same node voltages at every time. I tie
these equal nodes together: their word lines become one net, the storage nodes on one bit line with the same data
become one net, identical transistors become one instance with the multiplier m, and capacitors between the same two nets are added.
Every transistor and every capacitor of the extracted bank stays in the netlist; only the number of nodes falls.

Usage
  e37_lump.py --dir <folder with netlist.sp and tb.sp of e8_4c_sram_bench.py> --out <folder> --rows 0,1,12
"""
import argparse
import collections
import os
import re
import shutil

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--rows", required=True, help="rows that the sequence reads or writes")
a = ap.parse_args()
used = {int(x) for x in a.rows.split(",")}
os.makedirs(a.out, exist_ok=True)
tb = open(os.path.join(a.dir, "tb.sp")).read()
ic = {n: float(v) for n, v in re.findall(r"v\(xsram\.(\S+?)\)=(\S+)", tb)}
lines = open(os.path.join(a.dir, "netlist.sp")).read().split("\n")
WL = re.compile(r"port_address_0__wl_(\d+)$")

name = {}                                    # net -> net after lumping
passes = []
for ln in lines:
    if ln[:1] == "X" and " sky130_fd_pr__special_nfet_pass " in ln:
        t = ln.split()
        w = WL.search(t[2])
        if w and int(w.group(1)) not in used:
            name[t[2]] = "wl_unread"
            passes.append((t[1], t[3]))
for d, s in passes:
    for q, bl in ((d, s), (s, d)):
        if q in ic and bl not in ic:
            n = f"cell_{bl}_{'0' if ic[q] == 0 else '1'}"
            assert name.get(q, n) == n, q
            name[q] = n
R = lambda x: name.get(x, x)

out, dev, cap, n0 = [], collections.OrderedDict(), collections.OrderedDict(), [0, 0]
scale = {"f": 1.0, "p": 1e3, "n": 1e6, "a": 1e-3}
for ln in lines:
    if ln[:1] == "X":
        t = ln.split()
        k = next(i for i, x in enumerate(t) if x.startswith("sky130_fd_pr__"))
        dev.setdefault((tuple(R(x) for x in t[1:k]), " ".join(t[k:])), []).append(t[0])
        n0[0] += 1
    elif ln[:1] == "C":
        t = ln.split()
        p, q = R(t[1]), R(t[2])
        v = float(t[3][:-1]) * scale[t[3][-1]] if t[3][-1].isalpha() else float(t[3]) * 1e15
        n0[1] += 1
        if p != q:
            key = (p, q) if p < q else (q, p)
            cap[key] = cap.get(key, 0.0) + v
    elif ln.startswith(".ends"):
        for (nodes, model), ids in dev.items():
            out.append(f"{ids[0]} {' '.join(nodes)} {model}" + (f" m={len(ids)}" if len(ids) > 1 else ""))
        out += [f"C{i} {p} {q} {v:.6g}f" for i, ((p, q), v) in enumerate(cap.items(), 1) if v > 0]
        out.append(ln)
    else:
        out.append(ln)
open(os.path.join(a.out, "netlist.sp"), "w").write("\n".join(out) + "\n")

new = []
for ln in tb.split("\n"):
    if ln.startswith(".ic"):
        for n, v in re.findall(r"v\(xsram\.(\S+?)\)=(\S+)", ln):
            if (R(n), v) not in new:
                new.append((R(n), v))
keep = [ln for ln in tb.split("\n") if not ln.startswith(".ic")]
i = next(k for k, ln in enumerate(keep) if ln.startswith(".options"))
new = list(dict.fromkeys(new))
keep[i:i] = [".ic " + " ".join(f"v(xsram.{n})={v}" for n, v in new[k:k + 8]) for k in range(0, len(new), 8)]
src = os.path.abspath(os.path.join(a.dir, "netlist.sp"))
text = "\n".join(keep)
assert src in text
open(os.path.join(a.out, "tb.sp"), "w").write(text.replace(src, os.path.abspath(os.path.join(a.out, "netlist.sp"))))
for f in ("tb_meta.json", ".spiceinit"):
    shutil.copy(os.path.join(a.dir, f), a.out)
print(f"transistors {n0[0]} in {len(dev)} instances, capacitors {n0[1]} in {len(cap)}, cells that start with {len(new) // 2} pairs of nodes")
