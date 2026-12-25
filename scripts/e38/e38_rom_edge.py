#!/usr/bin/env python3
"""e38_rom_edge.py   (P2R-E38: how much later the gates behind a ROM macro switch because of its slow edges)

At the slow corners an output of a ROM macro takes several ns from one level to the other, longer than the edges for which the
standard cells are characterized (at most 1.5 ns from 20 % to 80 %). For every kind of gate and input that the outputs of the ROM
macros drive in the routed netlist, this script simulates the gate and a NAND gate behind it with the slowest falling output of
the macro simulations, its waveform as simulated, and with a straight edge of 1.5 ns that crosses half the supply at the same
time. The side inputs let the output follow the input. Edges of up to 1.5 ns need nothing. The largest difference in the time at
which the second gate switches is added to the access time in the timing library (e38_banklib.py), whose edges then stay within
the tables of the cells. Each gate drives 3 fF and 15 fF, and, where a gate of its kind behind the ROM drives more in the layout,
the largest such load (wires at their thickest and input pins). The conditions are those with a result in reports/e38/rom; two are
simulated at a time.

Usage: e38_rom_edge.py --netlist block.v --spef block_max.spef --rom <folder with the runs of e38_rom_corner.sh> --pdk <...>/sky130A --work <folder> --out <json>
"""
import argparse
import bisect
import concurrent.futures
import glob
import itertools
import json
import os
import re
import subprocess

ap = argparse.ArgumentParser()
for k in ("netlist", "spef", "rom", "pdk", "work", "out"):
    ap.add_argument("--" + k, required=True)
a = ap.parse_args()
LIB = open(os.path.join(a.pdk, "libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib")).read()
SPICE = os.path.join(a.pdk, "libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice")
PORTS = {m[1]: m[2].split() for m in re.finditer(r"^\.subckt (\S+) (.*)$", open(SPICE).read(), re.M | re.I)}
V = open(a.netlist).read()
SLOPE = 1.5
LOADS = (3.0, 15.0)                                 # fF behind the second gate and between the two

nets, users, drives, pins = set(), {}, {}, {}
for m in re.finditer(r"^ (e9rom\w+) \S+ \((.*?)\);", V, re.M | re.S):
    nets |= {n for n in re.split(r"[\s,{}]+", re.search(r"\.dout0\((.*?)\)[,\s]*(?:\.|$)", m[2], re.S)[1]) if n}
for m in re.finditer(r"^ (sky130_fd_sc_hd__\w+) \S+ \((.*?)\);", V, re.M | re.S):
    con = {p: n.strip() for p, n in re.findall(r"\.(\w+)\(([^()]*)\)", m[2])}
    for p, n in con.items():
        pins.setdefault(n, []).append((m[1], p))
        if n in nets and p != "DIODE":
            users[m[1], p] = users.get((m[1], p), 0) + 1
            drives.setdefault((m[1], p), set()).add(con.get("X", con.get("Y")))
SPEF = open(a.spef).read()
names = {i: n.replace("\\", "") for i, n in re.findall(r"^\*(\d+) (\S+)$", SPEF, re.M)}
wire = {names[i]: 1e3 * float(c) for i, c in re.findall(r"^\*D_NET \*(\d+) (\S+)", SPEF, re.M)}        # fF


def pin_cap(cell, pin):                             # fF of an input pin, 0 for the output
    b = LIB[LIB.index(f'cell ("{cell}")'):]
    x = re.search(r'pin \("%s"\) \{(.*?)\n        \}' % pin, b, re.S)[1]
    c = re.search(r"\n\s+capacitance : ([\d.]+)", x)
    return 1e3 * float(c[1]) if c and 'direction : "input"' in x else 0.0


most = {k: max(wire.get(n, 0) + sum(pin_cap(*q) for q in pins[n] if not q[0].startswith("e9rom")) for n in v) for k, v in drives.items()}


def function(cell):                                 # inputs, output and its logic function
    b = LIB[LIB.index(f'cell ("{cell}")'):]
    b = b[:b.index('\n    cell (')] if '\n    cell (' in b else b
    pins = re.findall(r'pin \("(\w+)"\) \{(.*?)\n        \}', b, re.S)
    ins = [p for p, x in pins if 'direction : "input"' in x]
    out, f = next((p, re.search(r'\n\s+function : "([^"]*)"', x)[1]) for p, x in pins if 'direction : "output"' in x)
    return ins, out, re.sub(r"\b([A-Z]\w*)\b", r"v['\1']", f.replace("!", " not ").replace("&", " and ").replace("|", " or "))


def side(cell, pin):                                # values of the other inputs with which the output follows this one
    ins, out, f = function(cell)
    rest = [p for p in ins if p != pin]
    for w in itertools.product((0, 1), repeat=len(rest)):
        v = dict(zip(rest, w))
        y = [bool(eval(f, {"v": {**{k: bool(x) for k, x in v.items()}, pin: bool(q)}})) for q in (0, 1)]
        if y[0] != y[1]:
            yield out, v, y[0]                      # the output with the input at 0


def edges(run):
    """The slowest falling outputs of a run, measured from 80 % to 20 % and from 50 % to 20 % of the supply (often the same one).
    Of each the waveform (ns from its crossing of half the supply, V), and the longest time from 80 % to 20 %."""
    m = json.load(open(os.path.join(run, "tb_meta.json")))
    f = open(os.path.join(run, "tb_out.txt"))
    head = f.readline().split()
    rows = [[float(x) for x in q.split()] for q in f if q.strip() and (q.strip()[0].isdigit() or q.strip()[0] == "-")]
    t = [r[head.index("time")] * 1e9 for r in rows]
    best = [None, None]
    for c in m["cycles"]:
        if c["kind"] != "read":
            continue
        t0, t1 = c["trise"] * 1e9 + m["cs_delay_ns"], c["tfall"] * 1e9
        i0, i1 = bisect.bisect_left(t, t0), bisect.bisect_right(t, t1)
        for k, h in enumerate(head):
            if not re.fullmatch(r"v\(d\d+\)", h):
                continue
            v = [r[k] / m["vdd"] for r in rows[i0:i1]]

            def last(y):                            # the last fall through this level, between two points of the waveform in proportion
                n = max((q for q in range(1, len(v)) if v[q - 1] > y >= v[q]), default=0)
                return t[i0 + n - 1] + (v[n - 1] - y) / (v[n - 1] - v[n]) * (t[i0 + n] - t[i0 + n - 1]) if n else None
            hi, x, lo = last(0.8), last(0.5), last(0.2)
            if x is None or v[-1] > 0.5:
                continue
            lo = t1 + 10 if lo is None else lo
            wave = [(t[i0 + n] - x, v[n] * m["vdd"]) for n in range(len(v))]
            for q, d in ((0, lo - hi if hi is not None else 2 * (lo - x)), (1, lo - x)):
                if best[q] is None or d > best[q][0]:
                    best[q] = (d, wave, lo - x)
    waves = []
    for d, wave, half in best if best[0][1] != best[1][1] else best[:1]:
        w = [wave[0]]
        for p in wave[1:]:
            if p[0] - w[-1][0] > 0.05:
                w.append(p)
        end = w[-1][0] + 5 * max(0.1, 2 * half)     # beyond the time at which the word is taken: straight on to 0
        waves.append(w + ([(end, 0.0)] if w[-1][1] > 0.01 else []))
    return m, waves, best[0][0]


def one(key):
    run = os.path.join(a.rom, *re.match(r"(e9rom_\w+?_r\d+k\d+)_(\w+)$", key).groups())
    m, waves, slope = edges(run)
    vdd = m["vdd"]
    if slope <= SLOPE:                              # within the tables of the cells
        return {"edge_80_20_ns": round(slope, 3), "later_ns": 0.0}
    few = [(*k, q, q) for k in sorted(users) for q in LOADS]
    many = [(*k, round(c, 1), LOADS[0]) for k, c in sorted(most.items()) if c > LOADS[-1]]
    d = simulate(key, m, waves, few) + simulate(key + "_layout", m, waves, many)
    top = max(d)
    print(f"{key}: edge {slope:.2f} ns, {len(waves)} waveforms; {len(d)} gates switch {min(d)[0]:+.2f} to {top[0]:+.2f} ns against an edge of {SLOPE} ns, latest {top[1]}/{top[2]} with {top[3]} fF", flush=True)
    return {"edge_80_20_ns": round(slope, 3), "later_ns": round(max(0.0, top[0]), 3), "earliest_ns": round(min(d)[0], 3), "gate": f"{top[1]}/{top[2]}", "load_fF": top[3], "simulated": len(d)}


def simulate(key, m, waves, gates):                 # ns by which the gate behind each of these gates switches later with the slow edge
    vdd = m["vdd"]
    T = 4 - min(0, *(next(x for x, y in w if y < 0.99 * vdd) for w in waves))
    slow = [f"slow{q}" for q in range(len(waves))]
    s = [f"* gates behind {key}", f'.lib "{a.pdk}/libs.tech/ngspice/sky130.lib.spice" {m["corner"]}', f'.include "{SPICE}"', f".temp {m['temp']}", f"Vdd vdd 0 {vdd}"]
    r = SLOPE / 0.6 / 2
    for q, w in zip(slow, waves):
        s.append(f"V{q} {q} 0 PWL(" + " ".join(f"{(T + x) * 1e-9:.6e} {max(0.0, min(vdd, y)):.5f}" for x, y in w if T + x > 0) + ")")
    s.append(f"Vfast fast 0 PWL(0 {vdd} {(T - r) * 1e-9:.6e} {vdd} {(T + r) * 1e-9:.6e} 0)")
    probes, n = [], 0
    for cell, pin in dict.fromkeys(q[:2] for q in gates):
        for out, v, y0 in side(cell, pin):
            for load, last in (q[2:] for q in gates if q[:2] == (cell, pin)):
                for src in (*slow, "fast"):
                    con = {**{q: ("vdd" if x else "0") for q, x in v.items()}, pin: src, out: f"y{n}{src}", "VPWR": "vdd", "VPB": "vdd", "VGND": "0", "VNB": "0"}
                    s.append(f"X{n}{src} " + " ".join(con[q] for q in PORTS[cell]) + " " + cell)
                    s.append(f"C{n}{src} y{n}{src} 0 {load}f")
                    con = {"A": f"y{n}{src}", "B": "vdd", "Y": f"z{n}{src}", "VPWR": "vdd", "VPB": "vdd", "VGND": "0", "VNB": "0"}
                    s.append(f"Y{n}{src} ".replace("Y", "XN", 1) + " ".join(con[q] for q in PORTS["sky130_fd_sc_hd__nand2_1"]) + " sky130_fd_sc_hd__nand2_1")
                    s.append(f"CN{n}{src} z{n}{src} 0 {last}f")
                probes.append((cell, pin, load, "".join(str(v[q]) for q in sorted(v)), n, y0))
                n += 1
    stop = T + max(x for w in waves for x, _ in w) + 10
    s += [".options method=gear", f".tran 0.02n {stop}n 0 0.05n", ".control", "run"]
    for c, p, l, v, k, y0 in probes:
        for src in (*slow, "fast"):
            s.append(f"meas tran t{k}{src} when v(z{k}{src})={vdd / 2} {'fall' if y0 else 'rise'}=last")
    s += ["quit", ".endc", ".end"]
    deck, out, s = os.path.join(a.work, key + ".sp"), os.path.join(a.work, key + ".log"), "\n".join(s) + "\n"
    if not (os.path.exists(out) and open(deck).read() == s):                    # a finished run is only evaluated again
        open(deck, "w").write(s)
        log = subprocess.run(["ngspice", "-b", os.path.basename(deck)], cwd=a.work, capture_output=True, text=True).stdout
        open(out, "w").write(log)
    log = open(out).read()
    t = {x[0]: float(x[1]) * 1e9 for x in re.findall(r"^(t\d+(?:slow\d|fast))\s*=\s*(\S+)", log, re.M)}
    d = [(max(t[f"t{k}{q}"] for q in slow) - t[f"t{k}fast"], c, p, l, v) for c, p, l, v, k, y0 in probes if all(f"t{k}{q}" in t for q in (*slow, "fast"))]
    if len(d) != len(probes):
        raise SystemExit(f"{key}: {len(probes) - len(d)} of {len(probes)} gates without a crossing")
    return d


os.makedirs(a.work, exist_ok=True)
open(os.path.join(a.work, ".spiceinit"), "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\n")
keys = sorted(k for k in (os.path.basename(f)[:-5] for f in glob.glob("reports/e38/rom/e9rom_*.json")) if re.search(r"_load\d+(_edge)?$", k))
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    done = dict(zip(keys, pool.map(one, keys)))
json.dump({"gates": {f"{c}/{p}": n for (c, p), n in sorted(users.items())}, "largest_load_fF": {f"{c}/{p}": round(x, 1) for (c, p), x in sorted(most.items())}, "slope_ns": SLOPE, "conditions": done}, open(a.out, "w"), indent=1)
