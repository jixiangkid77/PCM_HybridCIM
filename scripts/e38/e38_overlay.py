#!/usr/bin/env python3
"""e38_overlay.py   (P2R-E38: every wire of the block against the drawn metal inside the memory macros)

The router and the comparison of layout and netlist see the macros as abstracts. This check takes the wires, vias and supply
straps of the routed block (DEF) and the layouts of the macros (GDS), both in block coordinates, and looks on met1 to met5
for shapes of the block that touch a shape of a macro of another net or come closer to it than the spacing rule. The
nets inside a macro are followed from its pins through the metal layers and their vias. Exit status 1 if there is one.

Usage: e38_overlay.py --run <layout folder with lef/ and out/> --gds <macro.gds> [...] --tlef <technology LEF> --out <text file>
Python module: klayout
"""
import argparse
import collections
import glob
import os
import re
import sys

import klayout.db as kdb

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True)
ap.add_argument("--gds", required=True, nargs="+")
ap.add_argument("--tlef", required=True)
ap.add_argument("--def", dest="deff", default="", help="another DEF than out/block.def")
ap.add_argument("--out", default="")
a = ap.parse_args()
NUM = {"li1": 67, "met1": 68, "met2": 69, "met3": 70, "met4": 71, "met5": 72}
MET = ["met1", "met2", "met3", "met4", "met5"]
WIDTH = {"li1": 170, "met1": 140, "met2": 140, "met3": 300, "met4": 300, "met5": 1600}       # nm, wires of the router
SPACE = {"met1": 140, "met2": 140, "met3": 300, "met4": 300, "met5": 1600}
nm = lambda v: round(float(v) * 1000)

# ---------------------------------------------------------------- vias of the technology and of the block
via = {}
for m in re.finditer(r"^VIA (\S+)[^\n]*\n(.*?)^END \1", open(a.tlef).read(), re.M | re.S):
    layer, v = None, []
    for q in re.finditer(r"LAYER (\w+)|RECT\s+(\S+) (\S+) (\S+) (\S+)", m[2]):
        if q[1]:
            layer = q[1]
        elif layer in NUM:
            v.append((layer, kdb.Box(*map(nm, q.groups()[1:]))))
    via[m[1]] = v
text = open(a.deff or os.path.join(a.run, "out", "block.def")).read()
for m in re.finditer(r"^\s*- (\S+) \+ VIARULE \S+ \+ CUTSIZE (\d+) (\d+)\s+\+ LAYERS (\w+) \w+ (\w+)\s+\+ CUTSPACING (\d+) (\d+)\s+\+ ENCLOSURE (\d+) (\d+) (\d+) (\d+)\s+(?:\+ ROWCOL (\d+) (\d+))?", text, re.M):
    cx, cy, sx, sy, bx, by, tx, ty = map(int, (m[2], m[3], m[6], m[7], m[8], m[9], m[10], m[11]))
    rows, cols = int(m[12] or 1), int(m[13] or 1)
    w, h = cols * cx + (cols - 1) * sx, rows * cy + (rows - 1) * sy
    via[m[1]] = [(m[4], kdb.Box(-w // 2 - bx, -h // 2 - by, w // 2 + bx, h // 2 + by)), (m[5], kdb.Box(-w // 2 - tx, -h // 2 - ty, w // 2 + tx, h // 2 + ty))]

# ---------------------------------------------------------------- shapes of every net of the block
wires = collections.defaultdict(list)                                      # layer: (net, box)
TOK = re.compile(r"\(\s*(-?\d+|\*)\s+(-?\d+|\*)(?:\s+(-?\d+))?\s*\)|RECT \( (-?\d+) (-?\d+) (-?\d+) (-?\d+) \)|([A-Za-z_][\w$]*)")
for sec in ("SPECIALNETS", "NETS"):
    body = text[re.search(rf"^{sec} \d+ ;", text, re.M).end():re.search(rf"^END {sec}", text, re.M).start()]
    for item in re.split(r"^\s*- ", body, flags=re.M)[1:]:
        net = item.split(None, 1)[0].replace("\\", "")
        k = re.search(r"\+ (?:ROUTED|FIXED) ", item)
        if not k:
            continue
        for part in re.split(r"\sNEW\s", item[k.end():].rstrip().rstrip(";")):
            if part.lstrip().startswith("+"):
                continue
            part = re.split(r"\+ (?:USE|SOURCE|PROPERTY)", part)[0]
            f = part.split()
            layer, width = f[0], (int(f[1]) if sec == "SPECIALNETS" and f[1].isdigit() else WIDTH[f[0]])
            special, last, rest = sec == "SPECIALNETS", None, re.sub(r"\+ SHAPE \w+|TAPER(?:RULE \w+)?", "", part[part.index(layer) + len(layer):])
            for q in TOK.finditer(rest):
                if q[1] is not None:
                    p = (last[0] if q[1] == "*" else int(q[1]), last[1] if q[2] == "*" else int(q[2]))
                    if last and p != last:
                        e, h = (0 if special else width // 2), width // 2
                        dx, dy = (e, h) if p[1] == last[1] else (h, e)
                        assert p[0] == last[0] or p[1] == last[1]
                        wires[layer].append((net, kdb.Box(min(p[0], last[0]) - dx, min(p[1], last[1]) - dy, max(p[0], last[0]) + dx, max(p[1], last[1]) + dy)))
                    last = p
                elif q[4] is not None:
                    wires[layer].append((net, kdb.Box(last[0] + int(q[4]), last[1] + int(q[5]), last[0] + int(q[6]), last[1] + int(q[7]))))
                elif q[8] in via:
                    for n, b in via[q[8]]:
                        wires[n].append((net, b.moved(*last)))
                else:
                    raise SystemExit(f"unknown word in the wires of {net}: {q[8]}")

# ---------------------------------------------------------------- places and connections of the macros
gds = {os.path.basename(g)[:-4]: g for g in a.gds}
place = {}
for m in re.finditer(r"^\s*- (\S+) (\S+) .*?\+ (?:FIXED|PLACED) \( (-?\d+) (-?\d+) \) (\w+)", text[text.index("COMPONENTS "):text.index("END COMPONENTS")], re.M):
    if not m[2].startswith("sky130_fd_sc_hd__"):
        if m[2] not in gds:
            raise SystemExit("no layout for " + m[2])
        place[m[1].replace("\\", "")] = (m[2], int(m[3]), int(m[4]), m[5])
conn = {}
for item in re.split(r"^\s*- ", text[re.search(r"^NETS \d+ ;", text, re.M).end():re.search(r"^END NETS", text, re.M).start()], flags=re.M)[1:]:
    net = item.split(None, 1)[0].replace("\\", "")
    for i, p in re.findall(r"\( (\S+) (\S+) \)", re.split(r"\+ (?:ROUTED|USE)", item)[0]):
        if i.replace("\\", "") in place:
            conn[i.replace("\\", ""), p.replace("\\", "")] = net

say, bad, total = [], [], collections.Counter()
TURN = {"N": kdb.Trans.R0, "S": kdb.Trans.R180, "FN": kdb.Trans.M90, "FS": kdb.Trans.M0}
for cell in sorted({c for c, *_ in place.values()}):
    ly = kdb.Layout()
    ly.read(gds[cell])
    assert abs(ly.dbu - 0.001) < 1e-9
    top = ly.cell(cell)
    top.flatten(True)
    get = lambda n, d: kdb.Region(top.begin_shapes_rec(ly.layer(n, d)))
    met = {n: get(k, 20).merged() for n, k in NUM.items()}
    l2n = kdb.LayoutToNetlist(cell, ly.dbu)
    for n, r in met.items():
        l2n.register(r, n)
        l2n.connect(r)
    names = list(NUM)
    for lo, hi in zip(names, names[1:]):
        c = get(NUM[lo], 44).merged()
        l2n.register(c, lo + "_cut")
        l2n.connect(c)
        l2n.connect(met[lo], c)
        l2n.connect(c, met[hi])
    l2n.extract_netlist()
    lef = open(os.path.join(a.run, "lef", cell + ".lef")).read()
    size = [nm(v) for v in re.search(r"SIZE\s+(\S+)\s+BY\s+(\S+)", lef).groups()]
    og = re.search(r"ORIGIN\s+(\S+)\s+(\S+)", lef)
    og = [nm(v) for v in og.groups()] if og else [0, 0]
    pin = {}
    for m in re.finditer(r"PIN (\S+)(.*?)END\s+\1\s", lef, re.S):
        q = re.search(r"LAYER\s+(\w+) ;\s*RECT\s+(\S+) (\S+) (\S+) (\S+)", m[2])
        b = kdb.Box(*map(nm, q.groups()[1:]))
        inner = met[q[1]] & kdb.Region(b)
        if inner.is_empty():
            raise SystemExit(f"{cell}: no metal at pin {m[1]}")
        t = l2n.probe_net(met[q[1]], next(inner.each()).bbox().center())
        pin[m[1]] = t.cluster_id
    for inst, (c, x, y, o) in sorted(place.items()):
        if c != cell:
            continue
        t = TURN[o]
        box = kdb.Box(0, 0, *size).transformed(kdb.Trans(t))
        to = kdb.Trans(kdb.Vector(x - box.left, y - box.bottom)) * kdb.Trans(t)                  # the lower left corner goes to x, y
        tr, area = to * kdb.Trans(kdb.Vector(*og)), kdb.Box(0, 0, *size).transformed(to).enlarged(2000, 2000)
        back = tr.inverted()
        own = {}
        for p, k in pin.items():
            own.setdefault({"vccd1": "VDD", "vssd1": "VSS"}.get(p) or conn.get((inst, p)), set()).add(k)
        for n in MET:
            by = collections.defaultdict(kdb.Region)
            for net, b in wires[n]:
                if b.overlaps(area):
                    by[net].insert(b.transformed(back))
            for net, r in by.items():
                near = met[n].interacting(r.sized(SPACE[n] - 1))
                total[n] += r.count()
                for g in near.each():
                    one = kdb.Region(g)
                    touch = one.interacting(r).count() > 0
                    s = (one & r.sized(SPACE[n] - 1)).bbox()
                    k = l2n.probe_net(met[n], kdb.Point(*[(u + v) // 2 for u, v in ((s.left, s.right), (s.bottom, s.top))])) or l2n.probe_net(met[n], next(one.decompose_trapezoids_to_region().each()).bbox().center())
                    if k is not None and k.cluster_id in own.get(net, ()):
                        total["own"] += 1
                        continue
                    p = s.transformed(tr)
                    bad.append((inst, net, n, "touches" if touch else "too close", f"{p.left / 1000:.3f} {p.bottom / 1000:.3f} {p.right / 1000:.3f} {p.top / 1000:.3f}"))
    say.append(f"{cell}: {sum(c == cell for c, *_ in place.values())} in the block, metal shapes " + ", ".join(f"{n} {met[n].count()}" for n in MET))
say.append("shapes of the block at the macros: " + ", ".join(f"{n} {total[n]}" for n in MET) + f"; connections to the macros' own nets {total['own']}")
t, c = [b for b in bad if b[3] == "touches"], [b for b in bad if b[3] != "touches"]
say.append(f"contacts with another net inside a macro: {len(t)} ({len({b[1] for b in t})} nets); closer than the spacing rule: {len(c)}")
say += ["  " + " ".join(b) for b in bad[:20]]
print("\n".join(say))
if a.out:
    open(a.out, "w").write("\n".join(say) + "\n")
sys.exit(1 if bad else 0)
