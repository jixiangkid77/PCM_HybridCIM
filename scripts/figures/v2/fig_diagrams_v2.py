#!/usr/bin/env python3
"""Diagram figures 2 to 4 of figures/v2 on the 6.5-in canvas of scripts/figures/v1/fig_diagrams.py (same helpers,
colors and font sizes): figure 2 (top-level datapath with the address-map unit), figure 3 (the word of the
address map and the storage per weight), figure 4 (address-map unit and ROM read timing). Figures 5 to 8 of
this set are figures/v1/fig05_studies to fig08_rom_race (scripts/figures/v1/fig_diagrams.py, fig06 to fig08).

Figure 2: the address-map unit reads one 40-bit word per 25 weights from 7 ROM macros and gives each weight
its assignment bit and its slot by prefix counting (rtl/e9); the protected weights are read from 25 SRAM
banks of 128 x 8 bit; the partial sums meet in the 24-bit combiner and the layer accumulator is 32-bit
(rtl/src/combiner.v, conv_engine.v, fc_engine.v).
Figure 3: (a) the word of an entry c (scripts/e9/e9_1_tables.py): 3 constant bits, the 12-bit count kappa_c of
the protected weights of the layer before the entry, and 25 assignment bits b_c,k; an example of the slots
of the first lanes. (b) Bits per weight of LeNet-5 (61,470 weights): 16-bit slots of every weight in every
one of the 50 tables, 16-bit slots of the weights of each lane in its own tables, this map (37 bit of
content per 25 weights), the assignment bits alone, and the information bound of the per-layer counts
(reports/e9/e9_5/e9_5_summary.json 'map').
Figure 4: (a) the address-map unit (rtl/e9): the shared entry computation, the per-lane check (24
comparators), the entry buffer of 8 slots of 37 bit filled ahead, the ROM sequencer that reads and parks
the 7 macros, and the slot decoder with its prefix counts; (b) the read of a macro: precharge with the
macro clock low for at least 90 ns, chip select 10 ns after the rising edge, the word valid at most
22.2 ns after it (slowest read of E9.2), sampled at 40 ns.

Usage: python3 scripts/figures/v2/fig_diagrams_v2.py --summary reports/e9/e9_5/e9_5_summary.json --out figures/v2
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v1"))
import fig_diagrams as D  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

box, arrow, save, ARROW = D.box, D.arrow, D.save, D.ARROW
G_EDGE, G_FILL, T_EDGE, T_FILL, P_EDGE, P_FILL = D.G_EDGE, D.G_FILL, D.T_EDGE, D.T_FILL, D.P_EDGE, D.P_FILL
N_EDGE, N_FILL, R_EDGE, R_FILL, RM_EDGE, RM_FILL = D.N_EDGE, D.N_FILL, D.R_EDGE, D.R_FILL, D.RM_EDGE, D.RM_FILL
GREY_TXT = "#666666"


def fig2(out):
    fig, ax = plt.subplots(figsize=(6.5, 8.75))
    ax.set_xlim(0, 10)
    ax.set_ylim(0.3, 13.2)
    ax.axis("off")
    box(ax, 5.0, 12.55, 3.6, 0.9, "operand", N_EDGE, N_FILL)
    arrow(ax, 5.0, 12.1, 5.0, 11.62)
    box(ax, 5.0, 10.5, 6.2, 2.2, "address-map unit, 7 ROM macros:\none 40-bit word per 25 weights gives\nthe "
        "assignment bit of each weight\nand its slot by prefix counting", R_EDGE, R_FILL, fs=13.5)
    box(ax, 1.95, 7.55, 3.7, 1.8, "SRAM partition\n25 banks of\n128 × 8 bit\n(exact INT8)", T_EDGE, T_FILL, fs=13.5)
    box(ax, 8.05, 7.55, 3.7, 1.8, "PCM crossbar\n(5-bit ADC)", P_EDGE, P_FILL)
    arrow(ax, 3.3, 9.4, 1.95, 8.47)
    ax.text(2.35, 9.2, "protected", fontsize=13, color=T_EDGE, ha="right", va="center")
    arrow(ax, 6.7, 9.4, 8.05, 8.47)
    ax.text(7.65, 9.2, "unprotected", fontsize=13, color=P_EDGE, ha="left", va="center")
    ax.plot([1.95, 1.95], [6.65, 6.2], color=ARROW, lw=2.2)
    ax.plot([8.05, 8.05], [6.65, 6.2], color=ARROW, lw=2.2)
    ax.plot([1.95, 8.05], [6.2, 6.2], color=ARROW, lw=2.2)
    arrow(ax, 5.0, 6.2, 5.0, 5.82)
    box(ax, 5.0, 5.35, 5.6, 0.92, "24-bit combiner (SRAM + PCM)", G_EDGE, G_FILL, fs=14)
    arrow(ax, 5.0, 4.89, 5.0, 4.45)
    box(ax, 5.0, 3.92, 5.6, 1.05, "32-bit accumulator\nover the passes, with the bias", G_EDGE, G_FILL, fs=14)
    arrow(ax, 5.0, 3.39, 5.0, 2.93)
    box(ax, 5.0, 2.45, 5.6, 0.92, "requantize + ReLU", G_EDGE, G_FILL)
    arrow(ax, 5.0, 1.99, 5.0, 1.55)
    box(ax, 5.0, 1.08, 3.6, 0.9, "writeback", G_EDGE, G_FILL)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    save(fig, out, "fig02_datapath")


def fig3(out, summary):
    """canvas in pixels at 300 dpi, measured from the top left"""
    m = summary["map"]
    n_w = 61470
    flat, lane = m["flat_tables_bits"], m["per_lane_tables_bits"]
    content = m["tables"]["A"]["map_bits_content"]
    bound = tuple(math.ceil(m["tables"][M]["information_bound_bits"]) for M in "AB")   # no encoding uses fewer bits
    W, H = 1950, 1860
    fig = plt.figure(figsize=(W / 300, H / 300))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    lw = 1.9
    # (a) the word
    ax.text(30, 52, "(a) One 40-bit word per entry c of 25 weights", ha="left", va="center", fontsize=15,
            fontweight="bold")
    y0, y1 = 209, 321
    ax.text(70, 163, "const.", ha="left", va="center", fontsize=12.5, color="#555555")
    ax.text(260, 163, "count of the layer", ha="left", va="center", fontsize=12.5, color=R_EDGE)
    ax.text(738, 163, "assignment bits b$_{c,\\,24}$ … b$_{c,\\,0}$ (shaded: protected)", ha="left", va="center",
            fontsize=12.5, color=T_EDGE)
    ax.add_patch(Rectangle((66, y0), 208 - 66, y1 - y0, fc=N_FILL, ec=N_EDGE, lw=lw, zorder=2))
    ax.text(137, 262, "3", ha="center", va="center", fontsize=14)
    ax.add_patch(Rectangle((208, y0), 704 - 208, y1 - y0, fc=R_FILL, ec=R_EDGE, lw=lw, zorder=2))
    ax.text(456, 262, "κ$_c$ (12 bits)", ha="center", va="center", fontsize=14)
    cw = (1884 - 704) / 25
    shaded = {3, 9, 16, 17, 21}                     # cells from the left (bit 24 - i)
    for i in range(25):
        ax.add_patch(Rectangle((704 + i * cw, y0), cw, y1 - y0, fc=T_FILL if i in shaded else "white", ec=T_EDGE,
                               lw=1.0, zorder=2))
    ax.add_patch(Rectangle((704, y0), 1884 - 704, y1 - y0, fc="none", ec=T_EDGE, lw=lw, zorder=3))
    for x, t, ha in ((68, "39", "left"), (211, "36", "left"), (708, "24", "left"), (1884, "0", "right")):
        ax.text(x, 357, t, ha=ha, va="center", fontsize=11, color=GREY_TXT)
    # the example
    ax.text(68, 497, "Example, κ$_c$ = 41:", ha="left", va="center", fontsize=14)
    ax.text(68, 558, "lane k", ha="left", va="center", fontsize=12.5, color="#555555")
    ax.text(68, 653, "b$_{c,\\,k}$", ha="left", va="center", fontsize=14)
    ax.text(68, 778, "slot", ha="left", va="center", fontsize=12.5, color="#555555")
    bits = [0, 0, 0, 1, 0, 0, 0, 1, 1]
    s = 41
    for k, b in enumerate(bits):
        x = 413 + 160.5 * k
        ax.text(x, 558, str(k), ha="center", va="center", fontsize=13, color="#555555")
        ax.add_patch(Rectangle((x - 60, 610), 120, 93, fc=T_FILL if b else "white", ec=T_EDGE, lw=1.5))
        ax.text(x, 653, str(b), ha="center", va="center", fontsize=14, fontweight="bold" if b else "normal")
        if b:
            ax.text(x, 778, f"S{s}", ha="center", va="center", fontsize=12.5, color=T_EDGE, fontweight="bold")
            s += 1
        else:
            ax.text(x, 778, "P", ha="center", va="center", fontsize=12.5, color=P_EDGE)
    ax.text(1850, 660, "…", ha="center", va="center", fontsize=14)
    ax.text(68, 885, "S$s$: SRAM slot $s$ = κ$_c$ + set bits of the lanes before;  P: PCM slot $i_a - s_a$",
            ha="left", va="center", fontsize=13)
    # (b) storage per weight
    ax.text(30, 1037, f"(b) Storage per weight ({n_w:,} weights)", ha="left", va="center", fontsize=15,
            fontweight="bold")
    bx = fig.add_axes([780 / W, 1 - 1702 / H, (1884 - 780) / W, (1702 - 1088) / H])
    rows = [("16-bit slots of every\nweight in every table", flat / n_w, f"{flat / n_w:.0f}  ({flat / 1e6:.1f} Mbit)",
             "#bbbbbb", "#777777"),
            ("16-bit slots, each lane\nits own weights", lane / n_w, f"{lane / n_w:.1f}  ({lane / 1e6:.2f} Mbit)",
             "#bbbbbb", "#777777"),
            ("this map, 37 bit\nper 25 weights", content / n_w, f"{content / n_w:.2f}  ({content:,} bit)", R_FILL, R_EDGE),
            ("assignment\nbits alone", 1.0, f"1.00  ({n_w:,} bit)", T_FILL, T_EDGE)]
    x0 = 0.05
    for i, (lab, v, txt, fc, ec) in enumerate(rows):
        bx.barh(i, v - x0, left=x0, height=0.62, color=fc, edgecolor=ec, lw=2.0)
        bx.text(v * 1.25, i, txt, ha="left", va="center", fontsize=12.5)
    bA, bB = bound[0] / n_w, bound[1] / n_w
    bx.barh(4, bB - x0, left=x0, height=0.62, color="white", edgecolor="#555555", lw=2.0)
    bx.barh(4, bA - x0, left=x0, height=0.62, color="#e0e0e0", edgecolor="#555555", lw=2.0)
    bx.text(bB * 1.25, 4, f"{bA:.2f} / {bB:.2f}  ({bound[0]:,} / {bound[1]:,} bit)", ha="left", va="center",
            fontsize=12.5)
    bx.set_yticks(range(5))
    bx.set_yticklabels([r[0] for r in rows] + ["information bound,\nModel A / B"], fontsize=13, linespacing=1.15)
    bx.set_xscale("log")
    bx.set_xlim(x0, 3.1e5)
    bx.set_ylim(4.55, -0.54)
    bx.set_xticks([0.1, 1, 10, 100, 1000])
    bx.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, p: f"{v:g}"))
    bx.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    bx.tick_params(axis="x", labelsize=12.5)
    bx.set_xlabel("bit per weight (log scale)", fontsize=14)
    bx.grid(axis="x", color="#bbbbbb", lw=0.8, ls=":")
    bx.set_axisbelow(True)
    for sp in ("top", "right"):
        bx.spines[sp].set_visible(False)
    print(f"figure 3(b): {flat / n_w:.1f}, {lane / n_w:.2f}, {content / n_w:.3f}, 1.00, {bA:.3f} / {bB:.3f} bit per weight")
    save(fig, out, "fig03_map_word")


def fig4(out):
    fig = plt.figure(figsize=(6.5, 9.4))
    ax = fig.add_axes([0.01, 0.40, 0.98, 0.59])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    fig.text(0.015, 0.40 + 0.59 * 0.985, "(a) Address-map unit", fontsize=15, fontweight="bold", va="top")
    box(ax, 1.55, 7.6, 2.8, 1.25, "datapath:\nlayer, lane-0 index,\n25 lane indices", N_EDGE, N_FILL, fs=13)
    box(ax, 5.0, 7.6, 3.2, 1.25, "1 shared entry\ncomputation", R_EDGE, R_FILL, fs=13)
    box(ax, 8.45, 7.6, 2.8, 1.25, "2 per-lane check\n(24 comparators)", R_EDGE, R_FILL, fs=13)
    box(ax, 5.0, 5.15, 2.6, 1.35, "3 entry buffer\n8 slots × 37 bit,\nfilled ahead", R_EDGE, R_FILL, fs=13)
    box(ax, 1.55, 5.15, 2.8, 1.35, "4 ROM sequencer\nread and park", R_EDGE, R_FILL, fs=13)
    box(ax, 8.45, 5.15, 2.8, 1.35, "5 slot decoder\nprefix counts", R_EDGE, R_FILL, fs=13)
    box(ax, 3.29, 2.55, 3.8, 1.35, "7 ROM macros\n48 rows × 8 words\n× 40 bit", RM_EDGE, RM_FILL, fs=13)
    box(ax, 8.45, 2.55, 2.8, 1.35, "to datapath:\nhit and slot\nof 25 lanes", N_EDGE, N_FILL, fs=13)
    arrow(ax, 2.95, 7.6, 3.4, 7.6)
    ax.annotate("", xy=(8.45, 8.23), xytext=(1.55, 8.23),
                arrowprops=dict(arrowstyle="-|>", color=ARROW, lw=1.6, mutation_scale=14,
                                connectionstyle="arc3,rad=-0.18", shrinkA=0, shrinkB=0))
    ax.text(5.0, 9.05, "lane indices", fontsize=13, ha="center", va="bottom")
    arrow(ax, 6.6, 7.6, 7.05, 7.6)
    arrow(ax, 5.0, 6.97, 5.0, 5.83)
    ax.text(5.15, 6.4, "entry", fontsize=13, va="center")
    arrow(ax, 8.45, 6.97, 8.45, 5.83)
    ax.text(8.6, 6.4, "valid", fontsize=13, va="center")
    arrow(ax, 3.7, 5.15, 2.95, 5.15)
    ax.text(3.07, 5.48, "next", fontsize=13, va="center")
    arrow(ax, 6.3, 5.15, 7.05, 5.15)
    ax.text(6.37, 5.48, "word", fontsize=13, va="center")
    arrow(ax, 8.45, 4.47, 8.45, 3.23)
    ax.annotate("", xy=(2.28, 3.24), xytext=(1.55, 4.47),
                arrowprops=dict(arrowstyle="-|>", color=ARROW, lw=1.8, mutation_scale=14, shrinkA=0, shrinkB=0))
    ax.text(0.25, 4.38, "address,\nclocks,\nselects", fontsize=13, va="top", ha="left", linespacing=1.1)
    ax.annotate("", xy=(4.48, 4.48), xytext=(3.98, 3.23),
                arrowprops=dict(arrowstyle="-|>", color=ARROW, lw=1.8, mutation_scale=14, shrinkA=0, shrinkB=0))
    ax.text(4.44, 3.79, "word", fontsize=13, va="center")
    ax.text(0.15, 0.95, "The AMU reads each entry ahead of use; the datapath start is never held.", fontsize=13,
            color="#444444")

    # (b) ROM read timing
    bx = fig.add_axes([0.235, 0.055, 0.74, 0.30])
    fig.text(0.015, 0.375, "(b) ROM read timing", fontsize=15, fontweight="bold", va="bottom")
    t0, t1 = -100, 60
    t_data = 22.2                       # slowest read of E9.2 (fs, 25 C, 1.80 V), from the rising edge
    rows = [("system clock", 6.0), ("macro clock", 4.5), ("address", 3.0), ("chip select", 1.5), ("data", 0.0)]
    for name, y in rows:
        bx.text(t0 - 3, y + 0.35, name, ha="right", va="center", fontsize=13)
    xs, ys = [], []
    for k in range(-10, 6):
        a = k * 10
        xs += [a, a, a + 5, a + 5]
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
    bx.annotate("", xy=(0, 1.02), xytext=(10, 1.02), arrowprops=dict(arrowstyle="<->", color="#444444", lw=1.2,
                                                                    shrinkA=0, shrinkB=0))
    bx.text(-1.5, 1.02, "10 ns", ha="right", va="center", fontsize=13)
    bx.plot([t0, t_data], [0.35, 0.35], color="#999999", lw=1.4)
    bx.fill_between([t_data, 50], 0.0, 0.7, color=RM_FILL, ec=RM_EDGE, lw=1.6)
    bx.text(30.8, 0.35, "word", ha="center", va="center", fontsize=13)
    bx.plot([40, 40], [-0.35, 7.05], color="#555555", lw=1.2, ls=(0, (3, 2)))
    bx.text(40, 7.15, "sample, 40 ns", ha="center", va="bottom", fontsize=13)
    bx.annotate("", xy=(0, -0.45), xytext=(t_data, -0.45), arrowprops=dict(arrowstyle="<->", color="#444444",
                                                                          lw=1.2, shrinkA=0, shrinkB=0))
    bx.text(-1.5, -0.45, f"≤ {t_data} ns", ha="right", va="center", fontsize=13)
    bx.set_xlim(t0, t1)
    bx.set_ylim(-1.4, 8.0)
    bx.set_yticks([])
    for s in ("left", "right", "top"):
        bx.spines[s].set_visible(False)
    bx.set_xticks([-100, -80, -60, -40, -20, 0, 20, 40, 60])
    bx.set_xlabel("Time from the rising edge of the macro clock (ns)", fontsize=14)
    bx.tick_params(labelsize=13)
    save(fig, out, "fig04_amu")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", default="reports/e9/e9_5/e9_5_summary.json")
    ap.add_argument("--out", default="figures/v2")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fig2(a.out)
    fig3(a.out, json.load(open(a.summary, encoding="utf-8")))
    fig4(a.out)
    print("wrote", ", ".join(os.path.join(a.out, n + ".pdf") for n in ("fig02_datapath", "fig03_map_word", "fig04_amu")))


if __name__ == "__main__":
    main()
