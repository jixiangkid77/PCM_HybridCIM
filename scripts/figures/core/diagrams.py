#!/usr/bin/env python3
"""Core diagrams of the final design (E38), on the 6.5-in canvas and with the helpers of scripts/figures/v1/fig_diagrams.py:
datapath      one step of 25 weights through the exact path and the crossbar
map_word      word of the address map with an example, and the storage per weight (reports/e9/e9_5/e9_5_summary.json)
amu_path      address-map unit and exact path, and the read timing of a ROM macro (access time at ss, -40 C, 1.60 V: reports/e38)
step_turns    the turns of a step whose 25 weights are all protected

Usage: python3 scripts/figures/core/diagrams.py --out figures/core
"""
import argparse
import json
import math
import os
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--out", default="figures/core")
a = ap.parse_args()
sys.path.insert(0, os.path.join(a.root, "scripts", "figures", "v1"))
import fig_diagrams as D  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

box, arrow, save, ARROW = D.box, D.arrow, D.save, D.ARROW
G_EDGE, G_FILL, T_EDGE, T_FILL, P_EDGE, P_FILL = D.G_EDGE, D.G_FILL, D.T_EDGE, D.T_FILL, D.P_EDGE, D.P_FILL
N_EDGE, N_FILL, R_EDGE, R_FILL, RM_EDGE, RM_FILL = D.N_EDGE, D.N_FILL, D.R_EDGE, D.R_FILL, D.RM_EDGE, D.RM_FILL
GREY_TXT = "#555555"


def datapath(out):
    fig, ax = plt.subplots(figsize=(6.5, 9.0))
    ax.set_xlim(0, 10)
    ax.set_ylim(0.3, 13.6)
    ax.axis("off")
    box(ax, 5.0, 13.0, 5.4, 0.9, "step: 25 weights, 25 activations", N_EDGE, N_FILL, fs=14)
    box(ax, 2.35, 10.95, 4.5, 1.9, "address-map unit, 7 ROM macros:\nassignment bits and address of\nthe first protected weight,\nread ahead of use", R_EDGE, R_FILL, fs=12.5)
    arrow(ax, 3.6, 12.55, 2.6, 11.95)
    box(ax, 2.35, 8.55, 4.5, 1.35, "SRAM, 8 banks of 400 × 8 bits:\nup to 8 INT8 weights per turn", T_EDGE, T_FILL, fs=12.5)
    arrow(ax, 2.35, 10.0, 2.35, 9.27)
    box(ax, 2.35, 6.65, 4.5, 1.05, "8 multipliers, sum register,\nup to 4 turns", T_EDGE, T_FILL, fs=12.5)
    arrow(ax, 2.35, 7.87, 2.35, 7.22)
    box(ax, 7.75, 8.55, 4.1, 1.95, "PCM crossbar, every weight\nat its place, protected cells\nin the RESET state", P_EDGE, P_FILL, fs=12.5)
    ax.plot([6.9, 7.75], [12.55, 11.9], color=ARROW, lw=2.2)
    arrow(ax, 7.75, 11.9, 7.75, 9.57)
    ax.text(7.6, 10.75, "activations,\nposition", fontsize=12.5, ha="right", va="center", color=P_EDGE)
    box(ax, 7.75, 6.65, 4.1, 1.05, "5-bit ADC", P_EDGE, P_FILL, fs=13.5)
    arrow(ax, 7.75, 7.57, 7.75, 7.22)
    ax.plot([2.35, 2.35], [6.12, 5.6], color=ARROW, lw=2.2)
    ax.plot([7.75, 7.75], [6.12, 5.6], color=ARROW, lw=2.2)
    ax.plot([2.35, 7.75], [5.6, 5.6], color=ARROW, lw=2.2)
    ax.text(2.55, 5.84, "exact sum", fontsize=12.5, ha="left", va="center", color=T_EDGE)
    ax.text(7.55, 5.84, "digitized partial sum", fontsize=12.5, ha="right", va="center", color=P_EDGE)
    arrow(ax, 5.05, 5.6, 5.05, 5.22)
    box(ax, 5.05, 4.75, 5.6, 0.9, "24-bit combiner", G_EDGE, G_FILL, fs=14)
    arrow(ax, 5.05, 4.3, 5.05, 3.92)
    box(ax, 5.05, 3.4, 5.6, 1.0, "32-bit accumulator\nover the steps, with the bias", G_EDGE, G_FILL, fs=13.5)
    arrow(ax, 5.05, 2.9, 5.05, 2.52)
    box(ax, 5.05, 2.05, 5.6, 0.9, "requantize, ReLU", G_EDGE, G_FILL, fs=14)
    arrow(ax, 5.05, 1.6, 5.05, 1.24)
    box(ax, 5.05, 0.8, 5.6, 0.85, "feature buffer", G_EDGE, G_FILL, fs=14)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.995, bottom=0.01)
    save(fig, out, "datapath")


def map_word(out, summary):
    m = summary["map"]
    n_w = 61470
    content = m["tables"]["A"]["map_bits_content"]
    bound = tuple(math.ceil(m["tables"][M]["information_bound_bits"]) for M in "AB")
    W, H = 1950, 1800
    fig = plt.figure(figsize=(W / 300, H / 300))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    lw = 1.9
    ax.text(30, 52, "(a) One 40-bit word per entry c of 25 weights", ha="left", va="center", fontsize=15, fontweight="bold")
    y0, y1 = 209, 321
    ax.text(70, 163, "const.", ha="left", va="center", fontsize=12.5, color=GREY_TXT)
    ax.text(260, 163, "count of the layer", ha="left", va="center", fontsize=12.5, color=R_EDGE)
    ax.text(738, 163, "assignment bits b$_{c{,}24}$ … b$_{c{,}0}$ (shaded: protected)", ha="left", va="center", fontsize=12.5, color=T_EDGE)
    ax.add_patch(Rectangle((66, y0), 208 - 66, y1 - y0, fc=N_FILL, ec=N_EDGE, lw=lw, zorder=2))
    ax.text(137, 262, "3", ha="center", va="center", fontsize=14)
    ax.add_patch(Rectangle((208, y0), 704 - 208, y1 - y0, fc=R_FILL, ec=R_EDGE, lw=lw, zorder=2))
    ax.text(456, 262, "κ$_c$ (12 bits)", ha="center", va="center", fontsize=14)
    bits = [0, 0, 0, 1, 0, 0, 0, 1, 1]
    shaded = {24 - k for k, b in enumerate(bits) if b} | {3, 9}          # lanes 3, 7, 8 of the example, 15 and 21
    cw = (1884 - 704) / 25
    for i in range(25):
        ax.add_patch(Rectangle((704 + i * cw, y0), cw, y1 - y0, fc=T_FILL if i in shaded else "white", ec=T_EDGE, lw=1.0, zorder=2))
    ax.add_patch(Rectangle((704, y0), 1884 - 704, y1 - y0, fc="none", ec=T_EDGE, lw=lw, zorder=3))
    for x, t, ha in ((68, "39", "left"), (211, "36", "left"), (708, "24", "left"), (1884, "0", "right")):
        ax.text(x, 357, t, ha=ha, va="center", fontsize=11, color=GREY_TXT)
    ax.text(68, 497, "Example, κ$_c$ = 41:", ha="left", va="center", fontsize=14)
    ax.text(68, 558, "lane k", ha="left", va="center", fontsize=12.5, color=GREY_TXT)
    ax.text(68, 653, "b$_{c{,}k}$", ha="left", va="center", fontsize=14)
    ax.text(68, 778, "slot", ha="left", va="center", fontsize=12.5, color=GREY_TXT)
    s = 41
    for k, b in enumerate(bits):
        x = 413 + 160.5 * k
        ax.text(x, 558, str(k), ha="center", va="center", fontsize=13, color=GREY_TXT)
        ax.add_patch(Rectangle((x - 60, 610), 120, 93, fc=T_FILL if b else "white", ec=T_EDGE, lw=1.5))
        ax.text(x, 653, str(b), ha="center", va="center", fontsize=14, fontweight="bold" if b else "normal")
        ax.text(x, 778, str(s) if b else "–", ha="center", va="center", fontsize=13, color=T_EDGE if b else GREY_TXT, fontweight="bold" if b else "normal")
        s += b
    ax.text(1850, 660, "…", ha="center", va="center", fontsize=14)
    ax.text(68, 885, "slot = κ$_c$ + set bits of the lanes before;  –: read from the crossbar", ha="left", va="center", fontsize=13)
    ax.text(30, 1037, f"(b) Storage per weight ({n_w:,} weights)", ha="left", va="center", fontsize=15, fontweight="bold")
    bx = fig.add_axes([780 / W, 1 - 1642 / H, (1884 - 780) / W, (1642 - 1088) / H])
    rows = [("bit and 16-bit slot\nof every weight", 17.0, f"17.0  ({17 * n_w:,} bit)", "#bbbbbb", "#777777"),
            ("this map, 37 bits\nper 25 weights", content / n_w, f"{content / n_w:.2f}  ({content:,} bit)", R_FILL, R_EDGE),
            ("assignment\nbits alone", 1.0, f"1.00  ({n_w:,} bit)", T_FILL, T_EDGE)]
    x0 = 0.05
    for i, (lab, v, txt, fc, ec) in enumerate(rows):
        bx.barh(i, v - x0, left=x0, height=0.62, color=fc, edgecolor=ec, lw=2.0)
        bx.text(v * 1.2, i, txt, ha="left", va="center", fontsize=12.5)
    bA, bB = bound[0] / n_w, bound[1] / n_w
    bx.barh(3, bB - x0, left=x0, height=0.62, color="white", edgecolor=GREY_TXT, lw=2.0)
    bx.barh(3, bA - x0, left=x0, height=0.62, color="#e0e0e0", edgecolor=GREY_TXT, lw=2.0)
    bx.text(bB * 1.2, 3, f"{bA:.2f} / {bB:.2f}  ({bound[0]:,} / {bound[1]:,} bit)", ha="left", va="center", fontsize=12.5)
    bx.set_yticks(range(4))
    bx.set_yticklabels([r[0] for r in rows] + ["information bound,\nModel A / B"], fontsize=13, linespacing=1.15)
    bx.set_xscale("log")
    bx.set_xlim(x0, 2.0e3)
    bx.set_ylim(3.55, -0.54)
    bx.set_xticks([0.1, 1, 10, 100])
    bx.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, p: f"{v:g}"))
    bx.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    bx.tick_params(axis="x", labelsize=12.5)
    bx.set_xlabel("bits per weight (log scale)", fontsize=14)
    bx.grid(axis="x", color="#bbbbbb", lw=0.8, ls=":")
    bx.set_axisbelow(True)
    for sp in ("top", "right"):
        bx.spines[sp].set_visible(False)
    print(f"storage per weight: 17.00, {content / n_w:.3f}, 1.00, {bA:.3f} / {bB:.3f} bits; {17 * n_w}, {content}, {n_w}, {bound}")
    save(fig, out, "map_word")


def unit(out):
    fig = plt.figure(figsize=(6.5, 9.6))
    ax = fig.add_axes([0.01, 0.40, 0.98, 0.59])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    fig.text(0.015, 0.40 + 0.59 * 0.985, "(a) Address-map unit (1 to 3) and exact path (4 to 7)", fontsize=15, fontweight="bold", va="top")
    X, Y, w, h = (1.62, 5.0, 8.38), (8.05, 5.85, 3.65, 1.45), 2.95, 1.35
    box(ax, X[0], Y[0], w, h, "layer, index\nof lane 0", N_EDGE, N_FILL, fs=13)
    box(ax, X[1], Y[0], w, h, "1 entry\ncomputation", R_EDGE, R_FILL, fs=13)
    box(ax, X[1], Y[1], w, h, "2 entry buffer,\n8 words × 37 bits", R_EDGE, R_FILL, fs=13)
    box(ax, X[0], Y[1], w, h, "3 sequencer:\nread and park", R_EDGE, R_FILL, fs=13)
    box(ax, 3.31, Y[2], 5.0, h, "7 ROM macros, 48 rows ×\n8 words × 40 bits", RM_EDGE, RM_FILL, fs=13)
    box(ax, X[2], Y[0], w, h, "4 prefix counts,\nlane selection", T_EDGE, T_FILL, fs=13)
    box(ax, X[2], Y[1], w, h, "5 SRAM: 8 banks,\n400 × 8 bits", T_EDGE, T_FILL, fs=13)
    box(ax, X[2], Y[2], w, h, "6 eight exact\nmultipliers", T_EDGE, T_FILL, fs=13)
    box(ax, X[2], Y[3], w, h, "7 sum register", T_EDGE, T_FILL, fs=13)
    box(ax, X[1], Y[3], w, h, "combiner:\n+ crossbar result", G_EDGE, G_FILL, fs=13)
    box(ax, X[0], Y[3], w, h, "accumulator", N_EDGE, N_FILL, fs=13)
    hw, hh = w / 2, h / 2
    arrow(ax, X[0] + hw, Y[0], X[1] - hw, Y[0])
    arrow(ax, X[1], Y[0] - hh, X[1], Y[1] + hh)
    arrow(ax, X[1] - hw, Y[1], X[0] + hw, Y[1])
    arrow(ax, X[0], Y[1] - hh, X[0], Y[2] + hh)
    ax.text(X[0] + 0.14, (Y[1] + Y[2]) / 2, "address, clock", fontsize=13, va="center")
    arrow(ax, X[1] + 0.45, Y[2] + hh, X[1] + 0.45, Y[1] - hh)
    ax.text(X[1] + 0.32, (Y[1] + Y[2]) / 2, "word", fontsize=13, va="center", ha="right")
    xm = (X[1] + X[2]) / 2
    ax.plot([X[1] + hw, xm, xm], [Y[1], Y[1], Y[0]], color=ARROW, lw=2.2)
    arrow(ax, xm, Y[0], X[2] - hw, Y[0])
    for i in range(3):
        arrow(ax, X[2], Y[i] - hh, X[2], Y[i + 1] + hh)
    arrow(ax, X[2] - hw, Y[3], X[1] + hw, Y[3])
    arrow(ax, X[1] - hw, Y[3], X[0] + hw, Y[3])

    bx = fig.add_axes([0.235, 0.055, 0.74, 0.30])
    fig.text(0.015, 0.375, "(b) Read timing of a ROM macro", fontsize=15, fontweight="bold", va="bottom")
    t0, t1 = -100, 60
    t_data = 32.9                       # slowest access of E38 at a library corner (ss, -40 C, 1.60 V, 100 fF)
    for name, y in [("system clock", 6.0), ("macro clock", 4.5), ("address", 3.0), ("chip select", 1.5), ("data", 0.0)]:
        bx.text(t0 - 3, y + 0.35, name, ha="right", va="center", fontsize=13)
    xs, ys = [], []
    for k in range(-10, 6):
        q = k * 10
        xs += [q, q, q + 5, q + 5]
        ys += [6.0, 6.7, 6.7, 6.0]
    bx.plot(xs, ys, color="#666666", lw=1.2)
    bx.plot([t0, 0, 0, 50, 50, t1], [4.5, 4.5, 5.2, 5.2, 4.5, 4.5], color=R_EDGE, lw=2.2)
    bx.annotate("", xy=(-90, 4.25), xytext=(0, 4.25), arrowprops=dict(arrowstyle="<->", color="#444444", lw=1.2))
    bx.text(-45, 4.02, "low ≥ 90 ns: precharge", ha="center", va="top", fontsize=13)
    bx.plot([t0, -10], [3.35, 3.35], color="#999999", lw=1.4)
    bx.fill_between([-10, 50], 3.0, 3.7, color=R_FILL, ec=R_EDGE, lw=1.6)
    bx.text(20, 3.35, "address valid", ha="center", va="center", fontsize=13)
    bx.plot([t0, 10, 10, 50, 50, t1], [1.5, 1.5, 2.2, 2.2, 1.5, 1.5], color=R_EDGE, lw=2.2)
    bx.plot([0, 0], [-0.75, 5.2], color="#777777", lw=1.0, ls=(0, (1, 2)), zorder=0.5)
    bx.annotate("", xy=(0, 1.02), xytext=(10, 1.02), arrowprops=dict(arrowstyle="<->", color="#444444", lw=1.2, shrinkA=0, shrinkB=0))
    bx.text(-1.5, 1.02, "10 ns", ha="right", va="center", fontsize=13)
    bx.plot([t0, t_data], [0.35, 0.35], color="#999999", lw=1.4)
    bx.fill_between([t_data, 50], 0.0, 0.7, color=RM_FILL, ec=RM_EDGE, lw=1.6)
    bx.text((t_data + 50) / 2, 0.35, "word", ha="center", va="center", fontsize=13)
    bx.plot([50, 50], [-0.35, 7.05], color="#555555", lw=1.2, ls=(0, (3, 2)))
    bx.text(60, 7.15, "sample, 50 ns", ha="right", va="bottom", fontsize=13)
    bx.annotate("", xy=(0, -0.45), xytext=(t_data, -0.45), arrowprops=dict(arrowstyle="<->", color="#444444", lw=1.2, shrinkA=0, shrinkB=0))
    bx.text(-1.5, -0.45, f"≤ {t_data} ns", ha="right", va="center", fontsize=13)
    bx.set_xlim(t0, t1)
    bx.set_ylim(-1.4, 8.0)
    bx.set_yticks([])
    for s in ("left", "right", "top"):
        bx.spines[s].set_visible(False)
    bx.set_xticks([-100, -80, -60, -40, -20, 0, 20, 40, 60])
    bx.set_xlabel("Time from the rising edge of the macro clock (ns)", fontsize=14)
    bx.tick_params(labelsize=13)
    save(fig, out, "amu_path")


def turns(out):
    fig = plt.figure(figsize=(6.5, 2.75))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 6.5)
    ax.set_ylim(0, 2.75)
    ax.axis("off")
    x0, x1 = 1.55, 6.42
    dx = (x1 - x0) / 12
    X = lambda c: x0 + (c + 1) * dx
    rows = [2.10, 1.58, 1.06, 0.54]
    h = 0.36
    for c in range(-1, 12):
        ax.plot([X(c)] * 2, [0.25, 2.38], color="#dddddd", lw=0.9, zorder=0)
        if c < 11:
            ax.text(X(c + 0.5), 2.53, str(c).replace("-", "\u2212"), ha="center", va="center", fontsize=13, color=GREY_TXT)
    ax.text(0.06, 2.53, "cycle", fontsize=13, color=GREY_TXT, va="center")
    for t, y in zip(("crossbar", "bank reads", "products, sum", "result"), rows):
        ax.text(0.06, y, t, fontsize=13.5, va="center")

    def bar(c0, c1, r, text, e, f):
        ax.add_patch(Rectangle((X(c0), rows[r] - h / 2), X(c1) - X(c0), h, fc=f, ec=e, lw=1.7))
        ax.text(X((c0 + c1) / 2), rows[r], text, ha="center", va="center", fontsize=12.5)
    bar(0, 9, 0, "bit-serial reads and conversion", P_EDGE, P_FILL)
    bar(9, 10, 0, "out", P_EDGE, P_FILL)
    for r in range(4):
        bar(2 * r - 1, 2 * r + 1, 1, f"row {r}", T_EDGE, T_FILL)
        bar(2 * r + 1, 2 * r + 3, 2, f"row {r}", T_EDGE, "white")
    bar(9, 10, 2, "all", T_EDGE, T_FILL)
    bar(10, 11, 3, "sum", G_EDGE, G_FILL)
    save(fig, out, "step_turns")


os.makedirs(a.out, exist_ok=True)
datapath(a.out)
map_word(a.out, json.load(open(os.path.join(a.root, "reports", "e9", "e9_5", "e9_5_summary.json"), encoding="utf-8")))
unit(a.out)
turns(a.out)
