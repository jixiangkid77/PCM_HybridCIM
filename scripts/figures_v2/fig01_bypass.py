#!/usr/bin/env python3
"""Figure 1 of figures/v2: (a) a fixed PCM crossbar, in which the drift-sensitive weights stay in the
analog column sum; (b) the per-weight analog-sum bypass of this design.

Drawn at the full page width (7.16 in by 2.2 in); the axis unit is one pixel at 600 dpi, measured from the
top left. The blocks follow the RTL: the address-map unit (rtl/e9) reads one word per entry ahead of use
from the 7 ROM macros of the map and gives each weight index a its assignment bit b_a and its slot by
prefix counting; a protected weight (b_a = 1) is read as an exact INT8 value from one of the 25 single-port
SRAM banks of 128 x 8 bit and multiplied in the digital datapath, so that it bypasses the analog column
sum; an unprotected weight (b_a = 0) takes part in the analog multiply-accumulate of the crossbar, whose
cells at protected positions stay in the RESET state, and the 5-bit ADC reads the addressed column; the
two partial sums meet in the 24-bit combiner and are accumulated with the bias (rtl/src/combiner.v,
conv_engine.v, fc_engine.v). The crossbar and the converter are behavioral models.

Usage: python3 scripts/figures_v2/fig01_bypass.py --out figures/v2
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import style_v2 as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

W, H = 4296, 1320            # pixels at 600 dpi
INK, BLUE, FILL = "#1a1a1a", "#1f5a9e", "#e6e6e6"
CELL, GRID, DASH, SEP, DARK = "#4d4d4d", "#8c8c8c", "#9a9a9a", "#c8c8c8", "#3a3a3a"
PT = 72.0 / 600.0            # points per pixel
FT, FB, FL, FS_ = 9.5, 9.0, 8.5, 8.0      # title, box text, labels, small labels


def box(ax, x0, y0, x1, y1, text, edge=INK, fill="white", fs=FB, lw=6):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=fill, ec=edge, lw=lw * PT, zorder=2))
    if text:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2, text, ha="center", va="center", fontsize=fs, color=INK,
                linespacing=1.17, zorder=3)


def arrow(ax, pts, color=INK, lw=6, ms=9):
    """polyline through pts with an arrow head at the last point"""
    xs, ys = zip(*pts)
    if len(pts) > 2:
        ax.plot(xs[:-1], ys[:-1], color=color, lw=lw * PT, solid_capstyle="butt", zorder=1.5)
    ax.annotate("", xy=pts[-1], xytext=pts[-2],
                arrowprops=dict(arrowstyle="-|>", color=color, lw=lw * PT, mutation_scale=ms, shrinkA=0, shrinkB=0),
                zorder=1.5)


def crossbar(ax, xs, ys, r, marked, vacated, bus_col, top, bottom, left, right, tri_x):
    for y in ys:
        ax.plot([left, right], [y, y], color=GRID, lw=3 * PT, zorder=1)
        ax.add_patch(Polygon([[tri_x, y - 19], [tri_x, y + 19], [tri_x + 38, y]], closed=True, fc=INK, ec="none"))
    for i, x in enumerate(xs):
        if i == bus_col:
            ax.plot([x, x], [top, bottom], color=INK, lw=11 * PT, zorder=1.2, solid_capstyle="butt")
        else:
            ax.plot([x, x], [top, bottom], color=GRID, lw=3 * PT, zorder=1)
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            if (i, j) in marked:
                if vacated:
                    ax.add_patch(Circle((x, y), r, fc="white", ec=BLUE, lw=5 * PT, ls=(0, (1.2, 1.0)), zorder=3))
                else:
                    ax.add_patch(Circle((x, y), r + 1, fc=BLUE, ec="none", zorder=3))
            else:
                ax.add_patch(Circle((x, y), r, fc="white", ec=CELL, lw=5 * PT, zorder=3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/v2")
    a = ap.parse_args()
    fig = plt.figure(figsize=(W / 600, H / 600))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    # ---------------- (a) a fixed PCM crossbar ----------------
    ax.text(32, 68, "(a) Fixed PCM crossbar", ha="left", va="center", fontsize=FT, fontweight="bold")
    ax.text(138, 190, "$x_i$", ha="left", va="center", fontsize=FL)
    xs = [252 + 120 * i for i in range(5)]
    ys = [312 + 120 * j for j in range(5)]
    crossbar(ax, xs, ys, 29, {(1, 0), (3, 1), (0, 3), (3, 3), (2, 4)}, False, 3, 265, 852, 192, 780, 147)
    ax.add_patch(Circle((882, 323), 30, fc=BLUE, ec="none"))
    ax.text(944, 322, "drift-sensitive\nweight", ha="left", va="center", fontsize=FL, color=BLUE, linespacing=1.12)
    ax.text(842, 660, "stays in the\ncolumn sum", ha="left", va="center", fontsize=FL, color=DARK, linespacing=1.15)
    arrow(ax, [(612, 852), (612, 1106)])
    ax.text(655, 978, "$\\Sigma_i\\,G_i x_i$", ha="left", va="center", fontsize=FL)
    box(ax, 409, 1108, 815, 1243, "5-bit ADC")
    ax.plot([1398, 1398], [48, 1272], color=SEP, lw=6 * PT)

    # ---------------- (b) the per-weight analog-sum bypass ----------------
    ax.text(1485, 68, "(b) Per-weight analog-sum bypass (this work)", ha="left", va="center", fontsize=FT,
            fontweight="bold")
    ax.text(1812, 213, "weight index $a$", ha="center", va="center", fontsize=FL)
    arrow(ax, [(1812, 255), (1812, 509)])
    box(ax, 1518, 511, 2106, 808, "AMU:\nread-ahead,\nprefix count")
    box(ax, 1518, 1031, 2106, 1248, "ROM map,\n7 macros", fill=FILL)
    arrow(ax, [(1740, 808), (1740, 1029)])
    arrow(ax, [(1884, 1031), (1884, 810)])
    ax.text(2243, 203, "protected weights bypass the analog column sum", ha="left", va="center", fontsize=FL,
            color=BLUE, style="italic")
    # b_a = 1: SRAM, exact product, combiner
    arrow(ax, [(2106, 580), (2184, 580), (2184, 420), (2437, 420)], color=BLUE)
    ax.text(2295, 357, "$b_a = 1$", ha="center", va="center", fontsize=FL, color=BLUE)
    box(ax, 2440, 272, 3020, 568, "SRAM:\n25 single-port\nbanks, 128 × 8", edge=BLUE, fill=FILL)
    arrow(ax, [(3020, 420), (3146, 420)], color=BLUE)
    box(ax, 3148, 312, 3596, 528, "exact INT8\n$w_a x_a$", edge=BLUE)
    arrow(ax, [(3596, 420), (3766, 420)], color=BLUE)
    # b_a = 0: the crossbar row of the weight
    arrow(ax, [(2106, 738), (2184, 738), (2184, 936), (2396, 936)])
    ax.text(2295, 872, "$b_a = 0$", ha="center", va="center", fontsize=FL)
    ax.add_patch(Rectangle((2335, 658), 3616 - 2335, 1290 - 658, fc="none", ec=DASH, lw=4 * PT, ls=(0, (3, 2)),
                           zorder=0.5))
    ax.text(2366, 1235, "behavioral models", ha="left", va="center", fontsize=FL, color="#6d6d6d")
    ax.text(2418, 745, "PCM crossbar", ha="left", va="center", fontsize=FL)
    xs2 = [2502 + 96 * i for i in range(4)]
    ys2 = [840 + 96 * j for j in range(4)]
    crossbar(ax, xs2, ys2, 24, {(1, 0), (3, 1), (0, 3)}, True, 3, 803, 1175, 2455, 2828, 2410)
    ax.add_patch(Circle((2776 + 148, 803), 24, fc="white", ec=BLUE, lw=5 * PT, ls=(0, (1.2, 1.0))))
    ax.text(2974, 805, "RESET cell of a\nprotected weight", ha="left", va="center", fontsize=FL, color=BLUE,
            linespacing=1.12)
    arrow(ax, [(2790, 1175), (2790, 1188), (3166, 1188)])
    box(ax, 3170, 1120, 3574, 1255, "5-bit ADC")
    arrow(ax, [(3574, 1188), (3678, 1188), (3678, 497), (3766, 497)])
    ax.text(3375, 600, "analog partial sum", ha="center", va="center", fontsize=FS_, color=DARK)
    # combiner, accumulator, requantization
    box(ax, 3768, 312, 4272, 528, "24-bit\ncombiner")
    box(ax, 3768, 696, 4272, 912, "accumulator\nwith bias")
    box(ax, 3768, 1080, 4272, 1296, "requantize,\nReLU")
    arrow(ax, [(4020, 528), (4020, 694)])
    arrow(ax, [(4020, 912), (4020, 1078)])
    S.save(fig, a.out, "fig01_bypass")


if __name__ == "__main__":
    main()
