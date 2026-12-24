#!/usr/bin/env python3
"""Figure 2 of the compact figure set: the word of the address map (a) and the address-map unit (b).

(a) One 40-bit word per entry c of 25 weights, as in rtl/e9: three constant bits (39 to 37), the count
kappa_c of the protected weights of the layer in the entries before c (36 to 25, 12 bits) and the
assignment bits b_{c,24} ... b_{c,0} (24 to 0). The example uses kappa_c = 41 and sets lanes 3, 7, 8, 15
and 21, the same example as figure 3 of figures/v3; the slot of a protected lane is kappa_c plus the set
bits of the lanes before it, the other lanes take PCM slots.
(b) The five parts of the AMU as in scripts/figures/short/fig2_amu.py (rtl/e9/amu9_top.v), with the output named
by what the datapath receives: the assignment bit and the slot of each of the 25 lanes.

Usage: python3 scripts/figures/compact/fig2_map_amu.py --out figures/compact
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

KAPPA = 41
SET_LANES = {3, 7, 8, 15, 21}
BLUE_D = "#1f5a9e"


def word_panel(ax, y_top):
    fs, fsm = S.FS, S.FS_SMALL
    ax.text(0.04, y_top, f"(a) One word per entry of 25 weights; example with $\\kappa_c$ = {KAPPA}",
            ha="left", va="top", fontsize=fs, fontweight="bold")
    x0, x1 = 0.20, 3.40                     # bit 39 at x0, bit 0 ends at x1
    bw = (x1 - x0) / 40.0
    yb0, yb1 = y_top - 0.46, y_top - 0.31
    ax.text(x0 + 1.5 * bw, yb1 + 0.04, "const.", ha="center", va="bottom", fontsize=fsm, color="#555555")
    ax.text(x0 + 3 * bw + 6 * bw, yb1 + 0.04, "count", ha="center", va="bottom", fontsize=fsm, color=S.R_EDGE)
    ax.text(x0 + 15 * bw + 12.5 * bw, yb1 + 0.04, "assignment bits of lanes 24 to 0", ha="center", va="bottom",
            fontsize=fsm, color=S.T_EDGE)
    ax.add_patch(Rectangle((x0, yb0), 3 * bw, yb1 - yb0, fc="#ececec", ec="#777777", lw=0.8))
    ax.text(x0 + 1.5 * bw, (yb0 + yb1) / 2, "3", ha="center", va="center", fontsize=fsm)
    ax.add_patch(Rectangle((x0 + 3 * bw, yb0), 12 * bw, yb1 - yb0, fc=S.R_FILL, ec=S.R_EDGE, lw=0.8))
    ax.text(x0 + 9 * bw, (yb0 + yb1) / 2, "$\\kappa_c$, 12 bits", ha="center", va="center", fontsize=fsm)
    for i in range(25):                     # cell i from the left holds bit 24 - i
        lane = 24 - i
        ax.add_patch(Rectangle((x0 + (15 + i) * bw, yb0), bw, yb1 - yb0,
                               fc=S.T_FILL if lane in SET_LANES else "white", ec=S.T_EDGE, lw=0.5))
    for bit, x in ((39, x0), (36, x0 + 3 * bw), (24, x0 + 15 * bw), (0, x1)):
        ax.text(x, yb0 - 0.03, str(bit), ha="center", va="top", fontsize=6.5, color="#555555")
    # lane example
    yk, yb, ys = yb0 - 0.20, yb0 - 0.37, yb0 - 0.54
    xl = 0.95
    dx = 0.29
    ax.text(0.30, yk, "lane $k$", ha="left", va="center", fontsize=fsm, color="#555555")
    ax.text(0.30, yb, "$b_{c,k}$", ha="left", va="center", fontsize=fsm)
    ax.text(0.30, ys, "slot", ha="left", va="center", fontsize=fsm, color="#555555")
    s = KAPPA
    for k in range(9):
        x = xl + dx * k
        on = k in SET_LANES
        ax.text(x, yk, str(k), ha="center", va="center", fontsize=fsm)
        ax.add_patch(Rectangle((x - 0.11, yb - 0.075), 0.22, 0.15, fc=S.T_FILL if on else "white", ec=S.T_EDGE,
                               lw=0.8))
        ax.text(x, yb, "1" if on else "0", ha="center", va="center", fontsize=fsm,
                fontweight="bold" if on else "normal")
        if on:
            ax.text(x, ys, f"S{s}", ha="center", va="center", fontsize=fsm, fontweight="bold", color=BLUE_D)
            s += 1
        else:
            ax.text(x, ys, "P", ha="center", va="center", fontsize=fsm, color=S.P_EDGE)
    ax.text(xl + dx * 9 - 0.04, yb, "…", ha="left", va="center", fontsize=fsm)
    ax.text(0.30, ys - 0.17, "S: SRAM slot = $\\kappa_c$ + set bits of lanes 0 to $k-1$;  P: PCM slot",
            ha="left", va="center", fontsize=fsm)


def amu_panel(ax, y_top):
    fsm = S.FS_SMALL
    ax.text(0.04, y_top, "(b) Address-map unit", ha="left", va="top", fontsize=S.FS, fontweight="bold")
    bw, bh = 1.02, 0.34
    cx = [0.58, 1.75, 2.92]
    ry = [y_top - 0.37, y_top - 0.91, y_top - 1.47]
    S.box(ax, cx[0], ry[0], bw, bh, "datapath: layer,\n25 weight indices", S.N_EDGE, S.N_FILL, fs=fsm)
    S.box(ax, cx[1], ry[0], bw, bh, "1 shared entry\ncomputation", S.R_EDGE, S.R_FILL, fs=fsm)
    S.box(ax, cx[2], ry[0], bw, bh, "2 per-lane check\n(24 comparators)", S.R_EDGE, S.R_FILL, fs=fsm)
    S.box(ax, cx[1], ry[1], bw, bh, "3 entry buffer,\n8 slots × 37 bits", S.R_EDGE, S.R_FILL, fs=fsm)
    S.box(ax, cx[0], ry[1], bw, bh, "4 sequencer:\nread, park", S.R_EDGE, S.R_FILL, fs=fsm)
    S.box(ax, cx[2], ry[1], bw, bh, "5 slot decoder,\nprefix counts", S.R_EDGE, S.R_FILL, fs=fsm)
    S.box(ax, cx[2], ry[2] - 0.05, bw, bh + 0.10, "to datapath:\nassignment bit and\nslot of 25 lanes", S.N_EDGE,
          S.N_FILL, fs=fsm)
    S.box(ax, (cx[0] + cx[1]) / 2, ry[2], bw + 0.55, bh, "7 ROM macros, 48 rows ×\n8 words × 40 bits", S.RM_EDGE,
          S.RM_FILL, fs=fsm)
    hw, hh = bw / 2, bh / 2
    S.arrow(ax, cx[0] + hw, ry[0], cx[1] - hw, ry[0], ms=5)
    S.arrow(ax, cx[1] + hw, ry[0], cx[2] - hw, ry[0], ms=5)
    S.arrow(ax, cx[1], ry[0] - hh, cx[1], ry[1] + hh, ms=5)
    ax.text(cx[1] + 0.05, (ry[0] + ry[1]) / 2, "entry", ha="left", va="center", fontsize=fsm)
    S.arrow(ax, cx[2], ry[0] - hh, cx[2], ry[1] + hh, ms=5)
    ax.text(cx[2] + 0.05, (ry[0] + ry[1]) / 2, "valid", ha="left", va="center", fontsize=fsm)
    S.arrow(ax, cx[1] + hw, ry[1], cx[2] - hw, ry[1], ms=5)
    S.arrow(ax, cx[1] - hw, ry[1], cx[0] + hw, ry[1], ms=5)
    S.arrow(ax, cx[2], ry[1] - hh, cx[2], ry[2] + hh, ms=5)
    S.arrow(ax, cx[0], ry[1] - hh, cx[0], ry[2] + hh, ms=5)
    ax.text(cx[0] + 0.05, (ry[1] + ry[2]) / 2, "address,\nclock, select", ha="left", va="center", fontsize=fsm,
            linespacing=1.0)
    S.arrow(ax, cx[1] + 0.25, ry[2] + hh, cx[1] + 0.25, ry[1] - hh, ms=5)
    ax.text(cx[1] + 0.30, (ry[1] + ry[2]) / 2, "word", ha="left", va="center", fontsize=fsm)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/compact")
    a = ap.parse_args()
    W, H = S.COL1, 3.12
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    word_panel(ax, H - 0.03)
    amu_panel(ax, H - 1.33)
    S.save(fig, a.out, "fig2_map_amu")


if __name__ == "__main__":
    main()
