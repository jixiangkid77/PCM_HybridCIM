#!/usr/bin/env python3
"""P2R-E36: energy of the input nets of a protection path (the power tool charges a net to the cell that drives it,
so the nets driven by the ports of the path are not in its total)

  C V^2 / 2 per transition, C = the input capacitances of the cells on the net (Liberty file; no wires), transitions from the
  recorded inputs of one inference (stimulus files of the bench). The clock port is given apart.
usage: port_nets.py --lib <lib> --net <..._sta.v> --stim <stim_X_in.txt> [--cycles 617574.5]
"""
import argparse, json, re, collections
ap = argparse.ArgumentParser()
ap.add_argument("--lib"); ap.add_argument("--net"); ap.add_argument("--stim"); ap.add_argument("--cycles", type=float, default=617574.5)
a = ap.parse_args()
V = 1.8
cap, cell, pin = {}, None, None
for l in open(a.lib):
    m = re.match(r'\s*cell\s*\(\s*"?([\w$]+)', l)
    if m: cell = m.group(1); pin = None
    m = re.match(r'\s*pin\s*\(\s*"?([\w$]+)', l)
    if m: pin = m.group(1)
    m = re.match(r'\s*capacitance\s*:\s*"?([\d.eE+-]+)', l)
    if m and cell and pin and (cell, pin) not in cap: cap[cell, pin] = float(m.group(1))
txt = open(a.net).read()
mods = {m.group(1): m.group(2) for m in re.finditer(r"\nmodule (\w+)\s*\([^;]*;(.*?)\nendmodule", txt, re.S)}
inst = re.compile(r"\n\s*([A-Za-z_]\w*)\s+(\w+)\s*\(\s*(\.[^;]*)\);", re.S)

def width(mod, p):
    m = re.search(r"input (?:\[(\d+):0\] )?" + p + r";", mods[mod]); return int(m.group(1) or 0) + 1 if m else None

def bits(expr, w):
    """expression -> list of bits, msb first"""
    expr = expr.strip()
    if expr.startswith("{"):
        out = []
        for e in expr[1:-1].split(","): out += bits(e, None)
        return out
    m = re.fullmatch(r"(\w+)\s*\[(\d+):(\d+)\]", expr)
    if m: return [(m.group(1), i) for i in range(int(m.group(2)), int(m.group(3)) - 1, -1)]
    m = re.fullmatch(r"(\w+)\s*\[(\d+)\]", expr)
    if m: return [(m.group(1), int(m.group(2)))]
    m = re.match(r"(\d+)'", expr)
    if m: return [None] * int(m.group(1))
    return [(expr, i) for i in range((w or 1) - 1, -1, -1)]

def load(mod):
    """capacitance per bit of every input port of a module, its submodules included"""
    body, net, al = mods[mod], collections.Counter(), {}
    ports = re.findall(r"\n\s*input (?:\[\d+:0\] )?(\w+);", body)
    for m in re.finditer(r"\n\s*assign ([^=]+?) = ([^;]+);", body):          # aliases of input bits
        lhs, rhs = m.group(1).strip(), m.group(2).strip()
        wl = None
        n = re.fullmatch(r"\w+", lhs)
        if n:
            k = re.search(r"wire (?:\[(\d+):0\] )?" + lhs + r";", body); wl = int(k.group(1) or 0) + 1 if k else 1
        L, R = bits(lhs, wl), bits(rhs, wl)
        if len(L) == len(R):
            for x, y in zip(L, R):
                if y and y[0] in ports: al[x] = y
    n_inst = 0
    for m in inst.finditer(body):
        c = m.group(1)
        if c in ("module", "assign", "wire", "input", "output"): continue
        n_inst += 1
        for p, e in re.findall(r"\.(\w+)\s*\(([^()]*)\)", m.group(3)):
            if c.startswith("sky130_"):
                if (c, p) in cap:
                    for b in bits(e, 1): net[al.get(b, b)] += cap[c, p]
            elif c in mods:
                w = width(c, p)
                if w:
                    sub = LOAD[c] if c in LOAD else LOAD.setdefault(c, load(c))
                    for k, b in zip(range(w - 1, -1, -1), bits(e, w)):
                        if b: net[al.get(b, b)] += sub.get((p, k), 0)
    return {k: v for k, v in net.items() if k and k[0] in ports}
LOAD = {}
top = [m for m in mods if m.startswith("e36_") and m.endswith("_top")][0]
L = load(top)
# transitions per bit of the recorded inputs
tr = collections.Counter(); prev = None
for l in open(a.stim):
    t = l.split(); now = {"start_req": int(t[1]), "layer_id": int(t[3]), "v_bus": int(t[4], 16), "orig_addr_bus": int(t[5], 16)}
    if prev:
        for k in now:
            d = now[k] ^ prev[k]
            while d:
                b = d & -d; tr[k, b.bit_length() - 1] += 1; d ^= b
    prev = now
res = {}
for p in ("v_bus", "orig_addr_bus", "start_req", "layer_id"):
    c = sum(v for k, v in L.items() if k[0] == p); e = sum(v * tr[k] for k, v in L.items() if k[0] == p) * 0.5 * V * V * 1e-6
    res[p] = {"C_pF": round(c, 4), "E_uJ": round(e, 5)}
ck = sum(v for k, v in L.items() if k[0] == "clk")
res["clk"] = {"C_pF": round(ck, 4), "E_uJ": round(ck * V * V * a.cycles * 1e-6, 5)}
res["sum_without_clock_uJ"] = round(sum(res[p]["E_uJ"] for p in ("v_bus", "orig_addr_bus", "start_req", "layer_id")), 5)
print(json.dumps({"top": top, **res}))
