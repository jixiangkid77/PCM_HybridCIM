#!/usr/bin/env python3
"""Figure 2 of the final design (P2R-E38): the word of the address map (a), the address-map unit with the exact path
(b), and the turns of a step on the eight SRAM banks (c).

(a) One 40-bit word per entry c of 25 weights: three constant bits (39 to 37), the count kappa_c of the protected
weights of the layer in the entries before c (36 to 25) and the assignment bits b_{c,24} ... b_{c,0} (24 to 0). The
example uses kappa_c = 41 and sets lanes 3, 7, 8, 15 and 21, the same example as figure 2 of figures/compact.
(b) rtl/e38/e38_map.v, e38_exact.v and rtl/e37/e37_add.v.
(c) The cycles of a step counted from its start (rtl/e38/e38_exact.v): the first row is read before the start, row r is
taken at the end of cycle 2r and its products are added at the end of cycle 2r + 2, r = 0 to 3; the PCM result is valid
in cycle 9 and the result of the step in cycle 10.

Usage: python3 scripts/figures/e38/fig2_map_path.py --out figures/e38
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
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
    ax.text(x0 + 9 * bw, yb1 + 0.04, "count", ha="center", va="bottom", fontsize=fsm, color=S.R_EDGE)
    ax.text(x0 + 27.5 * bw, yb1 + 0.04, "assignment bits of lanes 24 to 0", ha="center", va="bottom", fontsize=fsm,
            color=S.T_EDGE)
    ax.add_patch(Rectangle((x0, yb0), 3 * bw, yb1 - yb0, fc="#ececec", ec="#777777", lw=0.8))
    ax.text(x0 + 1.5 * bw, (yb0 + yb1) / 2, "3", ha="center", va="center", fontsize=fsm)
    ax.add_patch(Rectangle((x0 + 3 * bw, yb0), 12 * bw, yb1 - yb0, fc=S.R_FILL, ec=S.R_EDGE, lw=0.8))
    ax.text(x0 + 9 * bw, (yb0 + yb1) / 2, "$\\kappa_c$, 12 bits", ha="center", va="center", fontsize=fsm)
    for i in range(25):                     # cell i from the left holds bit 24 - i
        ax.add_patch(Rectangle((x0 + (15 + i) * bw, yb0), bw, yb1 - yb0,
                               fc=S.T_FILL if 24 - i in SET_LANES else "white", ec=S.T_EDGE, lw=0.5))
    for bit, x in ((39, x0), (36, x0 + 3 * bw), (24, x0 + 15 * bw), (0, x1)):
        ax.text(x, yb0 - 0.03, str(bit), ha="center", va="top", fontsize=fsm, color="#555555")
    yk, yb, ys = yb0 - 0.22, yb0 - 0.39, yb0 - 0.56
    xl, dx = 0.95, 0.29
    ax.text(0.30, yk, "lane $k$", ha="left", va="center", fontsize=fsm, color="#555555")
    ax.text(0.30, yb, "$b_{c,k}$", ha="left", va="center", fontsize=fsm)
    ax.text(0.30, ys, "slot", ha="left", va="center", fontsize=fsm, color="#555555")
    s = KAPPA
    for k in range(9):
        x, on = xl + dx * k, k in SET_LANES
        ax.text(x, yk, str(k), ha="center", va="center", fontsize=fsm)
        ax.add_patch(Rectangle((x - 0.11, yb - 0.075), 0.22, 0.15, fc=S.T_FILL if on else "white", ec=S.T_EDGE, lw=0.8))
        ax.text(x, yb, "1" if on else "0", ha="center", va="center", fontsize=fsm, fontweight="bold" if on else "normal")
        ax.text(x, ys, str(s) if on else "–", ha="center", va="center", fontsize=fsm, fontweight="bold" if on else "normal",
                color=BLUE_D if on else "#777777")
        s += on
    ax.text(xl + dx * 9 - 0.04, yb, "…", ha="left", va="center", fontsize=fsm)


def path_panel(ax, y_top):
    fsm = S.FS_SMALL
    ax.text(0.04, y_top, "(b) Address-map unit (1 to 3) and exact path (4 to 7)", ha="left", va="top", fontsize=S.FS,
            fontweight="bold")
    bw, bh, cx = 1.02, 0.34, [0.58, 1.75, 2.92]
    ry = [y_top - 0.37, y_top - 0.89, y_top - 1.41, y_top - 1.93]
    B = lambda c, r, t, e, f, w=bw: S.box(ax, c, ry[r], w, bh, t, e, f, fs=fsm)
    B(cx[0], 0, "layer, index\nof lane 0", S.N_EDGE, S.N_FILL)
    B(cx[1], 0, "1 entry\ncomputation", S.R_EDGE, S.R_FILL)
    B(cx[2], 0, "4 prefix counts,\nlane selection", S.T_EDGE, S.T_FILL)
    B(cx[0], 1, "3 sequencer:\nread, park", S.R_EDGE, S.R_FILL)
    B(cx[1], 1, "2 entry buffer,\n8 words × 37 bits", S.R_EDGE, S.R_FILL)
    B(cx[2], 1, "5 SRAM: 8 banks,\n400 × 8 bits", S.T_EDGE, S.T_FILL)
    B((cx[0] + cx[1]) / 2, 2, "7 ROM macros, 48 rows ×\n8 words × 40 bits", S.RM_EDGE, S.RM_FILL, bw + 0.55)
    B(cx[2], 2, "6 eight exact\nmultipliers", S.T_EDGE, S.T_FILL)
    B(cx[2], 3, "7 sum register", S.T_EDGE, S.T_FILL)
    B(cx[1], 3, "combiner:\n+ PCM result", S.G_EDGE, S.G_FILL)
    B(cx[0], 3, "accumulator", S.N_EDGE, S.N_FILL)
    hw, hh = bw / 2, bh / 2
    A = lambda x0, y0, x1, y1: S.arrow(ax, x0, y0, x1, y1, ms=5)
    A(cx[0] + hw, ry[0], cx[1] - hw, ry[0])
    A(cx[1], ry[0] - hh, cx[1], ry[1] + hh)
    A(cx[1] - hw, ry[1], cx[0] + hw, ry[1])
    A(cx[0], ry[1] - hh, cx[0], ry[2] + hh)
    ax.text(cx[0] + 0.05, (ry[1] + ry[2]) / 2, "address, clock", ha="left", va="center", fontsize=fsm)
    A(cx[1] + 0.25, ry[2] + hh, cx[1] + 0.25, ry[1] - hh)
    ax.text(cx[1] + 0.20, (ry[1] + ry[2]) / 2, "word", ha="right", va="center", fontsize=fsm)
    xm = (cx[1] + cx[2]) / 2                 # word of the current entry to the prefix counts
    ax.plot([cx[1] + hw, xm, xm], [ry[1], ry[1], ry[0]], color=S.INK, lw=0.9)
    A(xm, ry[0], cx[2] - hw, ry[0])
    A(cx[2], ry[0] - hh, cx[2], ry[1] + hh)
    A(cx[2], ry[1] - hh, cx[2], ry[2] + hh)
    A(cx[2], ry[2] - hh, cx[2], ry[3] + hh)
    A(cx[2] - hw, ry[3], cx[1] + hw, ry[3])
    A(cx[1] - hw, ry[3], cx[0] + hw, ry[3])


def turn_panel(ax, y_top):
    fsm = S.FS_SMALL
    ax.text(0.04, y_top, "(c) A step whose 25 weights are all protected", ha="left", va="top", fontsize=S.FS, fontweight="bold")
    x0, x1 = 0.93, 3.42
    dx = (x1 - x0) / 12.0
    X = lambda c: x0 + (c + 1) * dx                     # from cycle -1 on
    rows = [y_top - 0.40, y_top - 0.61, y_top - 0.82, y_top - 1.03]
    for c in range(-1, 12):
        ax.plot([X(c)] * 2, [rows[-1] - 0.10, rows[0] + 0.10], color="#dddddd", lw=0.5, zorder=0)
        if c < 11:
            ax.text(X(c + 0.5), y_top - 0.235, str(c).replace("-", "\u2212"), ha="center", va="center", fontsize=fsm, color="#555555")
    ax.text(0.04, y_top - 0.235, "cycle", ha="left", va="center", fontsize=fsm, color="#555555")
    h = 0.15

    def bar(c0, c1, r, text, e, f, bold=False):
        ax.add_patch(Rectangle((X(c0), rows[r] - h / 2), X(c1) - X(c0), h, fc=f, ec=e, lw=0.8))
        ax.text(X((c0 + c1) / 2), rows[r], text, ha="center", va="center", fontsize=fsm, fontweight="bold" if bold else "normal")
    for t, r in zip(("crossbar", "bank reads", "multiply, add", "result"), range(4)):
        ax.text(0.04, rows[r], t, ha="left", va="center", fontsize=fsm)
    bar(0, 9, 0, "bit-serial reads and conversion", S.P_EDGE, S.P_FILL)
    bar(9, 10, 0, "out", S.P_EDGE, S.P_FILL)
    for r in range(4):
        bar(2 * r - 1, 2 * r + 1, 1, f"row {r}", S.T_EDGE, S.T_FILL)
        bar(2 * r + 1, 2 * r + 3, 2, f"row {r}", S.T_EDGE, "white")
    bar(9, 10, 2, "all", S.T_EDGE, S.T_FILL)
    bar(10, 11, 3, "sum", S.G_EDGE, S.G_FILL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/e38")
    a = ap.parse_args()
    W, H = S.COL1, 4.62
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    word_panel(ax, H - 0.03)
    path_panel(ax, H - 1.18)
    turn_panel(ax, H - 3.42)
    S.save(fig, a.out, "fig2_map_path")
    return fig


if __name__ == "__main__":
    main()
