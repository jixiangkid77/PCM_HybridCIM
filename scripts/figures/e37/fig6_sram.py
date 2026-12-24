#!/usr/bin/env python3
"""Figure 6 of the final design (P2R-E37): energy per access of the 4-KB SRAM macro and of the 400-word bank, from the
compiler's timing library and from post-layout simulation, and of a ROM lookup. Figure 6 of scripts/figures/short with the
bank of the final design (reports/e37/e37_summary.json) in place of the 128-word bank.

Usage: python3 scripts/figures/e37/fig6_sram.py --out figures/e37
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

LIB_READ_PJ = 2 * 11.81819       # 4-KB macro: one rising and one falling transition of clk0 at the entry of its timing library
G, GL, R, N = "#2a6f7d", "#5f9ea8", "#b5643b", "#8a8a8a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e37")
    a = ap.parse_args()
    J = lambda *x: json.load(open(os.path.join(a.root, "reports", *x)))
    f = J("e8_6", "e8_6_summary.json")["e84f"]
    d = J("e37", "e37_summary.json")
    k, b = d["read_scale"], d["banks"][d["paths"]["8 banks, map, 5 %"]["bank"]]
    q = b["read"]["tt_25"]
    lookup = J("e9", "e9_5", "e9_5_summary.json")["lookup_read"]["models"]["A"]["mean_pJ"]
    vals = [LIB_READ_PJ, f["e_read_pJ"], b["library"]["l689"]["read_pJ"], q["pJ"] * k, lookup]
    rng = {1: (f["e_read_min_pJ"], f["e_read_max_pJ"]), 3: (q["pJ_min"] * k, q["pJ_max"] * k)}
    print("pJ per access: " + ", ".join(f"{v:.2f}" for v in vals) + f"; read over library {vals[1] / vals[0]:.2f} (4 KB), {vals[3] / vals[2]:.2f} (400 words)")
    fig = plt.figure(figsize=(S.COL1, 1.30))
    ax = fig.add_axes([0.375, 0.285, 0.605, 0.70])
    y = [4, 3, 2, 1, 0]
    ax.barh(y, vals, color=[N, G, N, GL, R], height=0.66)
    for i, (lo, hi) in rng.items():
        ax.errorbar([vals[i]], [y[i]], xerr=[[vals[i] - lo], [hi - vals[i]]], color="#333333", capsize=2, lw=0.7)
    for i, v in enumerate(vals):
        ax.text((rng[i][1] if i in rng else v) + 2.0, y[i], f"{v:.1f} pJ", va="center", fontsize=S.FS_SMALL)
    ax.set_yticks(y)
    ax.set_yticklabels(["4-KB macro, library", "4-KB macro, read", "400-word bank, library", "400-word bank, read", "ROM lookup read"], fontsize=S.FS_SMALL)
    ax.set_xlim(0, 115)
    ax.set_xlabel("Energy per access (pJ)")
    S.grid(ax, axis="x")
    S.save(fig, a.out, "fig6_sram")
    return fig


if __name__ == "__main__":
    main()
