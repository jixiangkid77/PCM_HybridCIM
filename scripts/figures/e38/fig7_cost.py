#!/usr/bin/env python3
"""Figure 7 of the final design (P2R-E38), from reports/e38/e38_summary.json: (a) area of the accelerator against the
protection budget at the baseline converter scheme, with the SRAM of the eight banks interpolated between the laid-out
macros; (b) area of the protection with the map and with the list of the protected weights at 5 and 20 %, the SRAM area
between them interpolated between banks of 400, 800 and 1,600 words, and with 25 banks and 25 multipliers behind the same controller; (c) accounted energy per inference of both models with the final
path and with those 25 banks.

Usage: python3 scripts/figures/e38/fig7_cost.py --out figures/e38
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

C_SRAM, C_MAP, C_EXA = "#2a6f7d", "#b5643b", "#e0a83a"      # SRAM; ROM and address-map unit; exact path
C_XBAR, C_BUF, C_DIG = "#c3b1d6", "#e4d9b8", "#a9cdb9"      # crossbar; activation buffer and bias table; digital periphery


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e38")
    a = ap.parse_args()
    d = json.load(open(os.path.join(a.root, "reports", "e38", "e38_summary.json")))
    P, fx = d["paths"], d["fixed_mm2"]
    m5, l5, m20, l20, d25 = (P[k] for k in ("8 banks, map, 5 %", "8 banks, list, 5 %", "8 banks, map, 20 %", "8 banks, list, 20 %", "25 banks, new control"))
    loc = m5["blocks_um2"]["location"] / 1e6
    fig = plt.figure(figsize=(S.COL2, 2.20))
    ax1, ax2, ax3 = (fig.add_axes(r) for r in ([0.050, 0.335, 0.265, 0.575], [0.385, 0.335, 0.255, 0.575], [0.715, 0.335, 0.275, 0.575]))

    # (a) stacked areas against the budget
    x = [c["budget_pct"] for c in d["curve"]]
    y0 = 0.0
    floor = fx["digital_periphery"] + fx["act_buffer_and_bias"] + fx["crossbar_baseline"]
    for h, col in ((fx["digital_periphery"], C_DIG), (fx["act_buffer_and_bias"], C_BUF), (fx["crossbar_baseline"], C_XBAR), (fx["logic"] - loc, C_EXA), (fx["rom"] + loc, C_MAP)):
        ax1.fill_between([0, 50], y0, y0 + h, color=col, lw=0)
        y0 += h
    top = [y0 + c["sram_mm2"] for c in d["curve"]]
    ax1.fill_between(x, y0, top, color=C_SRAM, lw=0)
    ax1.plot(x, top, color="#444444", lw=0.8)
    ax1.axhline(floor, color="#555555", lw=0.8, ls=(0, (3, 2)))
    for q, z in ((5, m5), (20, m20)):
        ax1.plot([q], [floor + z["area_mm2"]["total"]], "o", color="white", mec="#1f1f1f", mew=0.9, ms=4, zorder=5)
    ax1.text(5.5, floor + m5["area_mm2"]["total"] + 0.55, "built", fontsize=S.FS_SMALL, ha="center", va="bottom")
    ax1.text(20, floor + m20["area_mm2"]["total"] + 0.40, "built", fontsize=S.FS_SMALL, ha="center", va="bottom")
    ax1.text(49.3, floor - 0.13, "present without protection", color="#333333", fontsize=S.FS_SMALL, ha="right", va="top")
    ax1.set_xlim(0, 50)
    ax1.set_ylim(0, 8)
    ax1.set_yticks([0, 2, 4, 6, 8])
    ax1.set_xlabel("Protection budget (%)")
    ax1.set_ylabel("Area (mm$^2$)")
    S.panel_title(ax1, "(a) Area of the accelerator")
    S.grid(ax1, axis="y")

    # (b) map against list, built at 5 and 20 %
    for a5, a20, col, mk, ls, t, dy, va in ((m5, m20, C_MAP, "o", "-", "map", -0.06, "top"), (l5, l20, "#4a4a4a", "s", (0, (4, 2)), "list", 0.03, "bottom")):
        y5, y20 = a5["area_mm2"]["total"], a20["area_mm2"]["total"]
        c = d["path_curve"][t]
        ax2.plot([q for q, _ in c], [v for _, v in c], color=col, lw=1.1, ls=ls)
        ax2.plot([5, 20], [y5, y20], mk, color=col, ms=4.5, zorder=4)
        ax2.text(20.3 if t == "map" else 19.0, y20 + dy, t, color=col, fontsize=S.FS_SMALL, ha="left" if t == "map" else "right", va=va)
    ax2.plot([5], [d25["area_mm2"]["total"]], "D", color="#1f5a9e", ms=4.5, zorder=4)
    ax2.text(6.0, d25["area_mm2"]["total"] + 0.03, "map, 25 banks", color="#1f5a9e", fontsize=S.FS_SMALL, ha="left", va="bottom")
    ax2.set_xlim(0, 25)
    ax2.set_ylim(0, 2.0)
    ax2.set_yticks([0, 0.5, 1.0, 1.5, 2.0])
    ax2.set_xlabel("Protected weights (%)")
    ax2.set_ylabel("Protection area (mm$^2$)")
    S.panel_title(ax2, "(b) Map against list")
    S.grid(ax2, axis="y")

    # (c) energy per inference; right bar of each pair: 25 banks
    for i, m in enumerate("AB"):
        for j, n in enumerate(("8 banks, map, 5 %", "25 banks, new control")):
            e, r = P[n]["energy_uJ"][m], d["accelerator"][n][m]["rest_uJ"]
            lo = e["blocks"]["U_LOC"]
            parts = [(r - 0.263, C_DIG), (0.263, C_XBAR), (e["logic"] - lo, C_EXA), (lo + e["rom"], C_MAP), (e["reads"] + e["static"], C_SRAM)]
            b, xx = 0.0, i + (-0.20 if j == 0 else 0.20)
            for v, col in parts:
                ax3.bar(xx, v, 0.36, bottom=b, color=col, edgecolor="white", lw=0.4)
                b += v
            ax3.text(xx, b + 0.5, f"{b:.1f}", ha="center", va="bottom", fontsize=S.FS_SMALL)
            ax3.text(xx, 0.5, ("8", "25")[j], ha="center", va="bottom", fontsize=S.FS_SMALL, color="#333333")
            print(f"model {m}, {n}: " + ", ".join(f"{v:.2f}" for v, _ in parts) + f"; total {b:.2f} uJ")
    ax3.set_xticks([0, 1])
    ax3.set_xticklabels(["Model A", "Model B"])
    ax3.set_xlim(-0.55, 1.55)
    ax3.set_ylim(0, 32)
    ax3.set_ylabel("Energy per inference (µJ)")
    S.panel_title(ax3, "(c) Energy with 8 and 25 banks")
    S.grid(ax3, axis="y")
    fig.legend(handles=[Patch(color=C_SRAM, label="protected-weight SRAM (B)"), Patch(color=C_MAP, label="address map: ROM and AMU (D)"),
                        Patch(color=C_EXA, label="exact path: multipliers, sum (B)"), Patch(color=C_XBAR, label="PCM crossbar (C)"),
                        Patch(color=C_BUF, label="activation buffer, bias table"), Patch(color=C_DIG, label="digital periphery (A)")],
               loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.015), columnspacing=2.0, handlelength=1.2, fontsize=S.FS_SMALL)
    S.save(fig, a.out, "fig7_cost")
    return fig


if __name__ == "__main__":
    main()
