#!/usr/bin/env python3
"""Figure 5 of figures/v3: the two studies, drawn as figures/v1/fig05_studies by scripts/figures/v1/fig_diagrams.py (same
helpers, colors, canvas and boxes), with the first box of the accuracy study named "behavioral compute model"
instead of "behavioral IMC model", so that the figure uses no abbreviation of its own.

Usage: python3 scripts/figures/v3/fig05_studies.py --out figures/v3
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v1"))
import fig_diagrams as D  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

box, arrow, save, ARROW = D.box, D.arrow, D.save, D.ARROW


def fig5(out):
    fig, ax = plt.subplots(figsize=(6.5, 6.9))
    ax.set_xlim(0, 10)
    ax.set_ylim(1.15, 11.6)
    ax.axis("off")
    PE, PF = "#6a4c9c", "#e9e1f2"
    box(ax, 5.0, 10.6, 5.0, 1.3, "trained network\n+ protection map", "#888888", "#e6e6e6", fs=15)
    ax.plot([5.0, 5.0], [9.95, 9.45], color=ARROW, lw=3)
    ax.plot([2.55, 7.45], [9.45, 9.45], color=ARROW, lw=3)
    arrow(ax, 2.55, 9.45, 2.55, 8.9, lw=3)
    arrow(ax, 7.45, 9.45, 7.45, 8.9, lw=3)
    box(ax, 2.55, 8.15, 4.3, 1.4, "behavioral\ncompute model", PE, PF, lw=3)
    box(ax, 2.55, 5.65, 4.3, 1.4, "LeNet-5\nResNet-50", PE, PF, lw=3)
    box(ax, 2.55, 3.15, 4.3, 1.4, "accuracy\nunder drift", PE, PF, lw=3)
    box(ax, 7.45, 8.15, 4.3, 1.4, "RTL (Verilog),\nverified bit for bit", D.G_EDGE, D.G_FILL, lw=3)
    box(ax, 7.45, 5.65, 4.3, 1.4, "logic: gate level\nmemories: post-layout", D.G_EDGE, D.G_FILL, lw=3)
    box(ax, 7.45, 3.15, 4.3, 1.4, "latency, area\nand energy", D.G_EDGE, D.G_FILL, lw=3)
    for x in (2.55, 7.45):
        arrow(ax, x, 7.45, x, 6.38, lw=3)
        arrow(ax, x, 4.95, x, 3.88, lw=3)
    ax.text(2.55, 1.9, "Accuracy study\n(Section IV)", ha="center", va="center", fontsize=14, style="italic", color=PE)
    ax.text(7.45, 1.9, "Hardware study\n(Section V)", ha="center", va="center", fontsize=14, style="italic",
            color=D.G_EDGE)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    save(fig, out, "fig05_studies")
    print("wrote", os.path.join(out, "fig05_studies.pdf"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fig5(a.out)


if __name__ == "__main__":
    main()
