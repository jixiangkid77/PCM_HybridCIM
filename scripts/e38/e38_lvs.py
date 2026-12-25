#!/usr/bin/env python3
"""e38_lvs.py   (P2R-E38: input of the comparison of layout and netlist)

  lef        the abstracts of the macros with their lower left corner at 0,0 (Magic shifts an abstract with another origin the
             wrong way); same shapes
  netlists   both sides made comparable: cells and macros are abstracts, so the wells (VPB, VNB) are left out of both, the tap
             cells, which connect only wells, and the fill cells, which hold no device, out of the netlist; the pins of every cell come from the process library, so that an
             output without a load counts as a pin
"""
import argparse
import glob
import os
import re

ap = argparse.ArgumentParser()
sp = ap.add_subparsers(dest="cmd", required=True)
p = sp.add_parser("lef")
p.add_argument("--src", required=True, help="folder")
p.add_argument("--out", required=True, help="folder")
p = sp.add_parser("netlists")
p.add_argument("--layout", required=True, help="netlist of the layout (SPICE, from Magic)")
p.add_argument("--netlist", required=True, help="netlist with supply pins (Verilog, from OpenROAD)")
p.add_argument("--cells", required=True, help="pins of the cells (sky130_fd_sc_hd__blackbox_pp.v)")
p.add_argument("--out", required=True, help="folder")
a = ap.parse_args()
WELLS = ("VPB", "VNB")
os.makedirs(a.out, exist_ok=True)

if a.cmd == "lef":
    for f in sorted(glob.glob(os.path.join(a.src, "*.lef"))):
        t = open(f).read()
        m = re.search(r"ORIGIN\s+(\S+)\s+(\S+)\s*;", t)
        if m:
            o = [float(m[1]), float(m[2])] * 2
            t = t.replace(m[0], "ORIGIN 0 0 ;")
            t = re.sub(r"RECT\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*;", lambda k: "RECT  " + " ".join(f"{float(k[i + 1]) + o[i]:.3f}" for i in range(4)) + " ;", t)
        open(os.path.join(a.out, os.path.basename(f)), "w").write(t)
else:
    pins, out = {}, []
    for ln in re.sub(r"\n\+", " ", open(a.layout).read()).split("\n"):
        w = ln.split()
        if ln.startswith(".subckt sky130_fd_sc_hd__"):
            pins[w[1]] = [i for i, x in enumerate(w[2:]) if x in WELLS]
            ln = " ".join(w[:2] + [x for x in w[2:] if x not in WELLS])
        elif ln[:1] == "X" and w[-1] in pins:
            ln = " ".join([w[0]] + [x for i, x in enumerate(w[1:-1]) if i not in pins[w[-1]]] + [w[-1]])
        out.append(ln)
    open(os.path.join(a.out, "layout_cmp.spice"), "w").write("\n".join(out))

    v = open(a.netlist).read()
    v = re.sub(r"\s*\.V[NP]B\s*\([^)]*\),?", "", v)
    v = re.sub(r",(\s*\);)", r"\1", v)
    v, taps = re.subn(r"^\s*sky130_fd_sc_hd__(?:tapvpwrvgnd|fill)_\d\s+(\\\S+ |\S+)\s*\(.*?\);\n", "", v, flags=re.M | re.S)
    used = set(re.findall(r"^\s*(sky130_fd_sc_hd__\w+)\s", v, re.M))
    lib = {m[1]: [x for x in re.split(r"[\s,]+", m[2].strip()) if x and x not in WELLS]
           for m in re.finditer(r"module (sky130_fd_sc_hd__\w+)\s*\((.*?)\);", open(a.cells).read(), re.S)}
    assert not used - set(lib), used - set(lib)
    for c in sorted(used):
        if lib[c]:
            v += f"\nmodule {c} ({', '.join(lib[c])});\n" + "".join(f"  inout {x};\n" for x in lib[c]) + "endmodule\n"
    open(os.path.join(a.out, "netlist_cmp.v"), "w").write(v)
    print(f"{len(used)} types of cells; {taps} tap and fill cells left out")
