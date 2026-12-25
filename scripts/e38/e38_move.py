#!/usr/bin/env python3
"""e38_move.py   (P2R-E38: how long the outputs of a bank hold the last word after the clock edge of the next read)

From the waveforms of a deck of scripts/e8/sram/e8_4c_sram_bench.py: after the clock edge of every read, the first time at
which an output has moved by 10 % of the supply from its level at the edge. The smallest value goes into the result file as
t_move_ns; a register that takes the word at the same edge needs less hold time than this.

Usage: e38_move.py --dir <folder with tb_out.txt and tb_meta.json> --json <result file to extend>
"""
import argparse
import json
import os

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--json", required=True)
a = ap.parse_args()
m = json.load(open(os.path.join(a.dir, "tb_meta.json")))
f = open(os.path.join(a.dir, "tb_out.txt"))
head = f.readline().split()
cols = [head.index("time")] + [head.index(f"v(d{i})") for i in range(m["word_bits"])]
rows = [[float(x.split()[c]) for c in cols] for x in f if x.strip()[:1].isdigit() or x.strip()[:1] == "-"]
out = []
for c in m["cycles"]:
    if c["kind"] != "read":
        continue
    t0 = c["trise"]
    ref = None
    for r in rows:
        if r[0] <= t0:
            ref = r
        elif max(abs(x - y) for x, y in zip(r[1:], ref[1:])) > 0.1 * m["vdd"]:
            out.append((r[0] - t0) * 1e9)
            break
        elif r[0] > t0 + 5e-9:
            break
d = json.load(open(a.json))
d["summary"]["t_move_ns"] = round(min(out), 3)
json.dump(d, open(a.json, "w"), indent=1)
print(f"{os.path.basename(a.json)}: outputs move {min(out):.2f} to {max(out):.2f} ns after the edge in {len(out)} reads")
