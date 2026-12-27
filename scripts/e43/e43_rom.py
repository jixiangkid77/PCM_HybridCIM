#!/usr/bin/env python3
"""E43: the lowest level that a bitline of the address map keeps with the contents of the placements of the law, from the fit of E39
(scripts/e39/e39_rom.py rank), next to the lowest one that E39 simulated after layout.
usage: python3 scripts/e43/e43_rom.py --contents <E39_WORK>/contents        (writes reports/e43/rom_levels.txt)"""
import argparse
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "e39"))
import e39_rom as R  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--contents", required=True)
a = ap.parse_args()
X, Y, _ = R.measured()
c, vm = np.linalg.lstsq(X, Y, rcond=None)[0], R.switching()["tt:25:1.80"]
low = min(float(x) for x in re.findall(r"fitted ([\d.]+) V", open("reports/e39/rom/rank.txt").read()))
out = [f"lowest level of a one cell at tt, 25 C, 1.80 V from the fit of E39, in V; switching level {vm:.3f}; lowest contents simulated after layout in E39: {low:.3f}"]
for M in "AB":
    for al in ("la5", "hb5", "hr5", "gm5"):
        v = []
        for d in R.image(f"{a.contents}/map_{M}_{al}.hex"):
            f, w = R.cells(R.bits(d))
            v.append((f @ c).min() if len(w) else np.inf)
        out.append(f"model {M}, {al}: " + " ".join("  -  " if np.isinf(x) else f"{x:.3f}" for x in v) + f"; lowest {min(v):.3f}, {'above' if min(v) > low else 'BELOW'} that of E39")
print("\n".join(out))
open("reports/e43/rom_levels.txt", "w").write("\n".join(out) + "\n")
