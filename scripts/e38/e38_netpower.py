#!/usr/bin/env python3
"""e38_netpower.py   (P2R-E38: energy of the nets of the routed block that no standard cell drives)

The power analysis (scripts/e38/e38_power.tcl) adds up the power of the standard cells, each with the net it drives. The nets
driven by the pins of the block and by the outputs of the memory macros belong to none of them: here every change of such a
net in the waveform of the inference costs half of C times the square of the supply, with C from the extracted wires and the
input pins on the net. The read energy of the banks already contains a load of 10 fF on every output, which is taken off.

Usage: e38_netpower.py --netlist block.v --spef block_nom.spef --vcd wave.vcd --lib <cells at tt> --macros <macros at tt>
                       --scope tb_e37_path/DUT --out routed_A_nets.json
"""
import argparse
import json
import re

ap = argparse.ArgumentParser()
for x in ("netlist", "spef", "vcd", "lib", "macros", "out"):
    ap.add_argument("--" + x, required=True)
ap.add_argument("--scope", default="tb_e37_path/DUT")
ap.add_argument("--vdd", type=float, default=1.8)
a = ap.parse_args()

# ---------------------------------------------------------------- capacitance of the input pins, pF
pin = {}
cell = p = None
for ln in open(a.lib):
    m = re.match(r'\s*(cell|pin)\s*\(\s*"?([\w\[\]]+)"?\s*\)', ln)
    if m:
        cell, p = (m[2], None) if m[1] == "cell" else (cell, m[2])
    m = re.match(r"\s*capacitance\s*:\s*([\d.eE+-]+)", ln)
    if m and p:
        pin.setdefault((cell, p), float(m[1]))
for m in re.finditer(r"cell\((\w+)\)(.*?)(?=\n  cell\(|\Z)", open(a.macros).read(), re.S):
    for q in re.finditer(r"(?:pin|bus)\((\w+)\) \{[^\n]*?capacitance : ([\d.]+)", m[2]):
        pin[m[1], q[1]] = float(q[2])

# ---------------------------------------------------------------- nets of the block pins and of the macro outputs
text = open(a.netlist).read()
group = {}
for m in re.finditer(r"^ (input|output) (?:\[(\d+):0\] )?(\w+);", text, re.M):
    if m[1] == "input":
        for n in ([m[3]] if m[2] is None else [f"{m[3]}[{i}]" for i in range(int(m[2]) + 1)]):
            group[n] = "clock pin" if m[3] == "clk" else "inputs"
for m in re.finditer(r"^ (sky130_sram\w+|e9rom\w+) \S+ \((.*?)\);", text, re.M | re.S):
    for n in re.split(r"[\s,]+", re.search(r"\.dout0\(\{(.*?)\}\)", m[2], re.S)[1].strip()):
        group[n] = "bank outputs" if m[1].startswith("sky130_sram") else "ROM outputs"

# ---------------------------------------------------------------- capacitance of these nets
names, cap, cur, open_pins = {}, {}, None, 0
for ln in open(a.spef):
    w = ln.split()
    if not w:
        continue
    if cur is None and re.match(r"\*\d+$", w[0]) and len(w) == 2:
        names[w[0]] = w[1].replace("\\", "")
    elif w[0] == "*D_NET":
        cur = names[w[1]]
        if cur in group:
            cap[cur] = float(w[2])
    elif w[0] == "*I" and cur in group and w[2] == "I" and "*D" in w:
        c, q = w[w.index("*D") + 1], w[1].split(":")[-1]
        cap[cur] += pin[c, re.sub(r"\\?\[\d+\\?\]", "", q) if not c.startswith("sky130_fd") else q]
loose = [n for n in group if n not in cap]          # outputs of a macro without a load

# ---------------------------------------------------------------- changes in the waveform
f = open(a.vcd)
scope, ids = [], {}
for ln in f:
    w = ln.split()
    if not w:
        continue
    if w[0] == "$scope":
        scope.append(w[2])
    elif w[0] == "$upscope":
        scope.pop()
    elif w[0] == "$var" and "/".join(scope[-len(a.scope.split("/")):]) == a.scope:
        n = w[4]
        bits = [n if int(w[2]) == 1 else f"{n}[{i}]" for i in range(int(w[2]))]
        if len(w) > 6 and int(w[2]) == 1:
            bits = [n + w[5]]
        if any(b in group for b in bits):
            ids.setdefault(w[3], []).append(bits)
    elif w[0] == "$enddefinitions":
        break
found = {b for v in ids.values() for x in v for b in x}
missing = [n for n in cap if n not in found]
if missing:
    raise SystemExit(f"{len(missing)} nets are not in the waveform: {missing[:5]}")
count, last = dict.fromkeys(cap, 0), {}
for ln in f:
    if ln[0] in "01xz":
        v, i = ln[0], ln[1:].rstrip()
    elif ln[0] == "b":
        v, i = ln[1:].split()
    else:
        continue
    if i not in ids:
        continue
    n = len(ids[i][0])
    v = v.rjust(n, "0" if v[0] in "01" else v[0])
    old = last.get(i)
    last[i] = v
    if old is None:
        continue
    for bits in ids[i]:
        for k, b in enumerate(bits):
            if b in count and old[n - 1 - k] != v[n - 1 - k] and {old[n - 1 - k], v[n - 1 - k]} == {"0", "1"}:
                count[b] += 1
res = {}
for n, c in cap.items():
    g = group[n]
    r = res.setdefault(g, {"nets": 0, "changes": 0, "cap_pF": 0.0, "uJ": 0.0})
    c = max(c - 0.010, 0) if g == "bank outputs" else c
    r["nets"] += 1
    r["changes"] += count[n]
    r["cap_pF"] += c
    r["uJ"] += 0.5 * c * a.vdd ** 2 * count[n] * 1e-6
res["total_uJ"] = sum(r["uJ"] for r in res.values())
json.dump(res, open(a.out, "w"), indent=1)
print("nets without a driving cell: " + ", ".join(f"{g} {r['uJ']:.3f} uJ ({r['nets']} nets, {r['cap_pF']:.2f} pF, {r['changes']} changes)" for g, r in res.items() if g != "total_uJ") + f"; total {res['total_uJ']:.3f} uJ")
