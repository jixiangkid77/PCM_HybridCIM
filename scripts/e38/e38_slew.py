#!/usr/bin/env python3
"""e38_slew.py   (P2R-E38: edges of the outputs of a memory macro, from the waveforms of its simulation)

In every read, for every output that changes: the time from its last crossing of half the supply, with which the word is valid
(the access time ends with the latest one), until it has reached 80 % (a one) or 20 % of the supply (a zero), times two, which
is the edge from 20 % to 80 %. What an output does before, while the bit lines are precharged, does not count. The timing
library of the macros takes the longest of these times for the edges at the cells behind the macro.

Usage: e38_slew.py --dir <folder with tb_out.txt and tb_meta.json> --json <result file to extend>
"""
import argparse
import bisect
import json
import os

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--json", required=True)
a = ap.parse_args()
m = json.load(open(os.path.join(a.dir, "tb_meta.json")))
f = open(os.path.join(a.dir, "tb_out.txt"))
head = f.readline().split()
cols = [i for i, h in enumerate(head) if h.startswith("v(d") and h[3:-1].isdigit() and int(h[3:-1]) < m.get("word_bits", m.get("data_bits"))]
rows = [[float(v) for v in x.split()] for x in f if x.strip() and (x.strip()[0].isdigit() or x.strip()[0] == "-")]
t = [r[head.index("time")] * 1e9 for r in rows]
half = m["vdd"] / 2
worst = {"rise": 0.0, "fall": 0.0}
ROM = "word_bytes" in m
starts = [c["trise"] * 1e9 for c in m["cycles"] if "trise" in c]
for c in m["cycles"]:
    if c["kind"] != "read":
        continue
    t0 = c["trise"] * 1e9 + m.get("cs_delay_ns", 0)            # a ROM macro reads from its select on
    t1 = c["tfall"] * 1e9 if ROM else min([x for x in starts if x > t0 + 0.1] + [t[-1]])      # the ROM word is taken at the falling edge
    if not ROM:
        t1 = max(t1, min(t0 + 20.0, t[-1]))                                                               # that of a bank after two cycles
    i0, i1 = bisect.bisect_left(t, t0), bisect.bisect_right(t, t1)
    for k in cols:
        v = [r[k] for r in rows[i0:i1]]
        one = v[-1] > half
        last = [j for j in range(1, len(v)) if (v[j - 1] > half) != (v[j] > half)]
        if not last:
            continue
        j = last[-1]
        at = lambda q, y: t[i0 + q - 1] + (y - v[q - 1]) / (v[q] - v[q - 1]) * (t[i0 + q] - t[i0 + q - 1])
        end = (0.8 if one else 0.2) * m["vdd"]
        q = next((q for q in range(j, len(v)) if (v[q] >= end if one else v[q] <= end)), None)
        if q is None:
            q = len(v) - 1                                    # not yet there when the word is taken: in proportion to what it has covered
            worst["rise" if one else "fall"] = max(worst["rise" if one else "fall"], 0.6 * m["vdd"] / abs(v[q] - half) * (t1 - at(j, half)))
            continue
        e = "rise" if one else "fall"
        worst[e] = max(worst[e], 2 * (at(q, end) - at(j, half)))
d = json.load(open(a.json))
(d["summary"] if "summary" in d else d)["t_slew_ns"] = {k: round(v, 3) for k, v in worst.items()}
json.dump(d, open(a.json, "w"), indent=1)
print(f"{os.path.basename(a.json)}: edges of the outputs from 20 to 80 % take up to {worst['rise']:.2f} ns rising and {worst['fall']:.2f} ns falling")
