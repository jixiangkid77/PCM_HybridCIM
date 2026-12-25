#!/usr/bin/env python3
"""e38_abstract.py   (P2R-E38: abstracts of the memory macros with all of their drawn metal)

The compiler writes one rectangle per layer over the core of a ROM macro as its obstruction and gives the size of the core.
Between the core and the supply rings, and in the rings, lie further wires on met1 to met4 that are neither pin nor
obstruction. Here the abstract is made from the layout (GDS):

  size          the drawn extents
  obstructions  on met1 to met4 the whole extents but for a margin around the pins, and in the margin every drawn shape
  pins          those of the compiler; a drawn shape that touches a pin within the margin becomes part of it
  gates         the gate area behind every input pin, from the netlist, for the antenna rules

Usage: e38_abstract.py --gds <macro.gds> --lef <macro.lef> --sp <macro.lvs.sp> --out <macro.lef>      (Python module: klayout)
"""
import argparse
import collections
import re

import klayout.db as kdb

ap = argparse.ArgumentParser()
for x in ("gds", "lef", "sp", "out"):
    ap.add_argument("--" + x, required=True)
a = ap.parse_args()
LAYER = {"met1": 68, "met2": 69, "met3": 70, "met4": 71}
MARGIN = {"signal": 0.8, "supply": 0.4}                                    # um around a pin that stay open for its connection
SUPPLY = ("vccd1", "vssd1")

# ---------------------------------------------------------------- the compiler's abstract
lef = open(a.lef).read()
name = re.search(r"^MACRO\s+(\S+)", lef, re.M)[1]
pins = {}
for m in re.finditer(r"PIN (\S+)(.*?)END\s+\1\s", lef, re.S):
    r, layer = [], None
    for q in re.finditer(r"LAYER\s+(\w+)|RECT\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", m[2]):
        if q[1]:
            layer = q[1]
        else:
            r.append((layer, kdb.DBox(*map(float, q.groups()[1:]))))
    pins[m[1]] = (re.search(r"DIRECTION\s+(\w+)", m[2])[1], r)
sx, sy = map(float, re.search(r"SIZE\s+(\S+)\s+BY\s+(\S+)", lef).groups())

# ---------------------------------------------------------------- the layout
ly = kdb.Layout()
ly.read(a.gds)
u, top = ly.dbu, ly.cell(name)
R = lambda boxes: kdb.Region([b.to_itype(u) for b in boxes]).merged()
drawn = {n: kdb.Region(top.begin_shapes_rec(ly.find_layer(k, 20))).merged() for n, k in LAYER.items()}
ext = kdb.DBox(0, 0, sx, sy)
for g in drawn.values():
    ext += g.bbox().to_dtype(u)
for _, r in pins.values():
    for _, b in r:
        ext += b
full = R([ext])
signal = R([b for p, (_, r) in pins.items() if p not in SUPPLY for _, b in r]).sized(round(MARGIN["signal"] / u))
port = collections.defaultdict(lambda: collections.defaultdict(kdb.Region))
obs = {}
for n in LAYER:
    mine = {p: R([b for l, b in r if l == n]) for p, (_, r) in pins.items()}
    supply = kdb.Region()
    for p in SUPPLY:
        supply += mine[p]
    open_ = (signal + supply.merged().sized(round(MARGIN["supply"] / u))).merged() & full
    left = (drawn[n] & open_).merged()                                     # drawn shapes in the margins
    for p, r in mine.items():
        if r.is_empty():
            continue
        own = left.interacting(r) if p not in SUPPLY else r & full         # the rings stay as the compiler gives them
        port[p][n] = (own + r).merged()
        left = left - port[p][n]
    obs[n] = ((full - open_) + left).merged()


def rects(region):
    out = region.decompose_trapezoids_to_region()
    out.merged_semantics = False
    for q in out.each():
        assert q.is_box(), "a slanted edge"
    b = [q.bbox().to_dtype(u) for q in out.each()]
    return sorted(((x.left, x.bottom, x.right, x.top) for x in b))


# ---------------------------------------------------------------- gate area behind the input pins (um2)
sp = re.sub(r"\n\+", " ", re.sub(r"\n\*[^\n]*", "", open(a.sp).read()))
sub, cur = {}, None
for ln in sp.split("\n"):
    w = ln.split()
    if not w:
        continue
    if w[0].lower() == ".subckt":
        cur = sub[w[1].lower()] = ([x.lower() for x in w[2:]], [])
    elif w[0].lower() == ".ends":
        cur = None
    elif cur and w[0][0] in "XxMm":
        cur[1].append([x for x in w if "=" not in x] + [{x.split("=")[0].lower(): x.split("=")[1] for x in w if "=" in x}])
memo = {}


def gates(cell, net):
    k = (cell, net)
    if k not in memo:
        memo[k] = 0.0
        for d in sub[cell][1]:
            kind, node, par = d[-2].lower(), [x.lower() for x in d[1:-2]], d[-1]
            if kind in sub:
                memo[k] += sum(gates(kind, sub[kind][0][i]) for i, x in enumerate(node) if x == net)
            elif node[1] == net and "l" in par:                            # drain, gate, source, bulk
                f = lambda v: float(re.match(r"[\d.]+", v)[0]) * (1e6 if "e-" in v.lower() else 1) if not v.lower().endswith("n") else float(v[:-1]) / 1e3
                memo[k] += f(par["w"]) * f(par["l"]) * float(par.get("m", 1))
    return memo[k]


ox, oy = 0 - ext.left, 0 - ext.bottom
o = [f"VERSION 5.7 ;\nNAMESCASESENSITIVE ON ;\nBUSBITCHARS \"[]\" ;\nDIVIDERCHAR \"/\" ;\nUNITS\n  DATABASE MICRONS 1000 ;\nEND UNITS\nMACRO {name}\n  CLASS BLOCK ;\n  ORIGIN {ox:.3f} {oy:.3f} ;"
     f"\n  SIZE {ext.width():.3f} BY {ext.height():.3f} ;\n  SYMMETRY X Y R90 ;"]
total = {}
for p, (d, _) in pins.items():
    o.append(f"  PIN {p}\n    DIRECTION {d} ;\n    USE {'POWER' if p == 'vccd1' else 'GROUND' if p == 'vssd1' else 'SIGNAL'} ;")
    if d == "INPUT":
        total[p] = gates(name.lower(), p.lower())
        if total[p]:                                                       # else a transmission gate: diffusion, no gate
            o.append(f"    ANTENNAGATEAREA {total[p]:.4f} ;")
    o.append("    PORT")
    for n in LAYER:
        if p in port and n in port[p] and not port[p][n].is_empty():
            o.append(f"      LAYER {n} ;")
            o += [f"        RECT {x0:.3f} {y0:.3f} {x1:.3f} {y1:.3f} ;" for x0, y0, x1, y1 in rects(port[p][n])]
    o.append(f"    END\n  END {p}")
o.append("  OBS")
for n in LAYER:
    o.append(f"    LAYER {n} ;")
    o += [f"      RECT {x0:.3f} {y0:.3f} {x1:.3f} {y1:.3f} ;" for x0, y0, x1, y1 in rects(obs[n])]
o.append(f"  END\nEND {name}\nEND LIBRARY")
open(a.out, "w").write("\n".join(o) + "\n")
print(f"{name}: {ext.width():.2f} x {ext.height():.2f} um, " + ", ".join(f"{n} {len(rects(obs[n]))} obstructions" for n in LAYER)
      + "; gate area behind " + ", ".join(f"{p} {v:.2f}" for p, v in list(total.items())[:4]) + " um2; pins without a gate: " + (", ".join(p for p, v in total.items() if not v) or "none"))
