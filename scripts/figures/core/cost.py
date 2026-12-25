#!/usr/bin/env python3
"""Cost of the protection of the final design, three panels from top to bottom, from reports/e38/e38_summary.json:
(a) area of the accelerator against the protection budget at the baseline converter scheme, (b) area of the protection
with the map and with the list of the protected weights, and with 25 banks, (c) accounted energy per inference with
eight and with 25 banks.

Usage: python3 scripts/figures/core/cost.py --out figures/core
"""
import argparse
import json
import os

import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--out", default="figures/core")
a = ap.parse_args()
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 15, "pdf.fonttype": 42})
C_SRAM, C_MAP, C_EXA = "#2a6f7d", "#b5643b", "#e0a83a"
C_XBAR, C_BUF, C_DIG = "#c3b1d6", "#e4d9b8", "#a9cdb9"
d = json.load(open(os.path.join(a.root, "reports", "e38", "e38_summary.json")))
P, fx = d["paths"], d["fixed_mm2"]
m5, l5, m20, l20, d25 = (P[k] for k in ("8 banks, map, 5 %", "8 banks, list, 5 %", "8 banks, map, 20 %", "8 banks, list, 20 %", "25 banks, new control"))
loc = m5["blocks_um2"]["location"] / 1e6
FS = 12.5
fig = plt.figure(figsize=(7.0, 11.6))
ax1, ax2, ax3 = (fig.add_axes(r) for r in ([0.125, 0.735, 0.85, 0.225], [0.125, 0.425, 0.85, 0.225], [0.125, 0.135, 0.85, 0.215]))

x = [c["budget_pct"] for c in d["curve"]]
y0 = 0.0
floor = fx["digital_periphery"] + fx["act_buffer_and_bias"] + fx["crossbar_baseline"]
for h, col in ((fx["digital_periphery"], C_DIG), (fx["act_buffer_and_bias"], C_BUF), (fx["crossbar_baseline"], C_XBAR), (fx["logic"] - loc, C_EXA), (fx["rom"] + loc, C_MAP)):
    ax1.fill_between([0, 50], y0, y0 + h, color=col, lw=0)
    y0 += h
top = [y0 + c["sram_mm2"] for c in d["curve"]]
ax1.fill_between(x, y0, top, color=C_SRAM, lw=0)
ax1.plot(x, top, color="#444444", lw=1.5)
ax1.axhline(floor, color="#555555", lw=1.4, ls=(0, (3, 2)))
for q, z in ((5, m5), (20, m20)):
    ax1.plot([q], [floor + z["area_mm2"]["total"]], "o", color="white", mec="#1f1f1f", mew=1.5, ms=8, zorder=5)
    ax1.text(q + 0.3, floor + z["area_mm2"]["total"] + 0.45, "built", fontsize=FS, ha="center", va="bottom")
ax1.text(49.3, floor - 0.13, "present without the protection", color="#333333", fontsize=FS, ha="right", va="top")
ax1.set(xlim=(0, 50), ylim=(0, 8), yticks=[0, 2, 4, 6, 8], xlabel="Protection budget (%)", ylabel="Area (mm$^2$)")
ax1.set_title("(a) Area of the accelerator, Model A", loc="left", fontsize=15, fontweight="bold")

for a5, a20, col, mk, ls, t, dy, va in ((m5, m20, C_MAP, "o", "-", "map", -0.05, "top"), (l5, l20, "#4a4a4a", "s", (0, (4, 2)), "list", 0.05, "bottom")):
    c = d["path_curve"][t]
    ax2.plot([q for q, _ in c], [v for _, v in c], color=col, lw=2.0, ls=ls)
    ax2.plot([5, 20], [a5["area_mm2"]["total"], a20["area_mm2"]["total"]], mk, color=col, ms=8, zorder=4)
    ax2.text(20.4 if t == "map" else 19.4, a20["area_mm2"]["total"] + dy, t, color=col, fontsize=14, ha="left" if t == "map" else "right", va=va)
ax2.plot([5], [d25["area_mm2"]["total"]], "D", color="#1f5a9e", ms=8, zorder=4)
ax2.text(5.6, d25["area_mm2"]["total"] + 0.03, "map, 25 banks", color="#1f5a9e", fontsize=14, ha="left", va="bottom")
ax2.set(xlim=(0, 25), ylim=(0, 2.0), yticks=[0, 0.5, 1.0, 1.5, 2.0], xlabel="Protected weights (%)", ylabel="Protection area (mm$^2$)")
ax2.set_title("(b) Protection with the map and with a list", loc="left", fontsize=15, fontweight="bold")

for i, m in enumerate("AB"):
    for j, n in enumerate(("8 banks, map, 5 %", "25 banks, new control")):
        e, r = P[n]["energy_uJ"][m], d["accelerator"][n][m]["rest_uJ"]
        lo = e["blocks"]["U_LOC"]
        b, xx = 0.0, i + (-0.20 if j == 0 else 0.20)
        for v, col in ((r - 0.263, C_DIG), (0.263, C_XBAR), (e["logic"] - lo, C_EXA), (lo + e["rom"], C_MAP), (e["reads"] + e["static"], C_SRAM)):
            ax3.bar(xx, v, 0.36, bottom=b, color=col, edgecolor="white", lw=0.8)
            b += v
        ax3.text(xx, b + 0.4, f"{b:.1f}", ha="center", va="bottom", fontsize=14)
        ax3.text(xx, 0.5, ("8 banks", "25 banks")[j], ha="center", va="bottom", fontsize=FS, color="#333333")
        print(f"model {m}, {n}: total {b:.2f} uJ")
ax3.set(xticks=[0, 1], xticklabels=["Model A", "Model B"], xlim=(-0.5, 1.5), ylim=(0, 28), ylabel="Energy per inference (µJ)")
ax3.set_title("(c) Energy with 8 and with 25 banks", loc="left", fontsize=15, fontweight="bold")
for ax in (ax1, ax2, ax3):
    ax.grid(axis="y", color="#cccccc", lw=0.8)
    ax.set_axisbelow(True)
fig.legend(handles=[Patch(color=C_SRAM, label="protected-weight SRAM (B)"), Patch(color=C_MAP, label="address map: ROM, AMU (D)"),
                    Patch(color=C_EXA, label="exact path: multipliers, sum (B)"), Patch(color=C_XBAR, label="PCM crossbar (C)"),
                    Patch(color=C_BUF, label="activation buffer, bias table"), Patch(color=C_DIG, label="digital periphery (A)")],
           loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.54, 0.0), columnspacing=1.6, handlelength=1.3, fontsize=13)
os.makedirs(a.out, exist_ok=True)
for ext in ("png", "pdf"):
    fig.savefig(os.path.join(a.out, "cost." + ext), dpi=300)
