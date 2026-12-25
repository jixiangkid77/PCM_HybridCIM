#!/usr/bin/env python3
"""Figure 9 of the final design (P2R-E38): the protection path after placement and routing, from
reports/e38/layout/placement.csv.gz (scripts/e38/e38_route.tcl): the memory macros as boxes, every standard cell of the
address-map unit and of the exact path at its place; clock and repair buffers in grey.

Usage: python3 scripts/figures/e38/fig9_layout.py --out figures/e38
"""
import argparse
import csv
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PatchCollection  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

COL = {"amu": "#b5643b", "exact": "#e0a83a", "buf": "#8a8a8a"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e38")
    a = ap.parse_args()
    d = os.path.join(a.root, "reports", "e38", "layout")
    W, H = json.load(open(os.path.join(d, "layout.json")))["die_um"]
    fw = S.COL1
    fh = (fw - 0.04) * H / W + 0.24
    fig = plt.figure(figsize=(fw, fh))
    ax = fig.add_axes([0.02 / fw, 0.22 / fh, (fw - 0.04) / fw, (fw - 0.04) * H / W / fh])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, fc="#fbfbfb", ec="#444444", lw=0.8, clip_on=False))
    group = {k: [] for k in COL}
    for r in csv.DictReader(gzip.open(os.path.join(d, "placement.csv.gz"), "rt")):
        x0, y0, x1, y1 = (float(r[k]) for k in ("x0", "y0", "x1", "y1"))
        n, c = r["name"], r["cell"]
        box = Rectangle((x0, y0), x1 - x0, y1 - y0)
        if c.startswith("e9rom"):
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=S.RM_FILL, ec=S.RM_EDGE, lw=0.8))
            ax.text((x0 + x1) / 2, (y0 + y1) / 2, "ROM " + c[-1], ha="center", va="center", fontsize=S.FS_SMALL)
        elif c.startswith("sky130_sram"):
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=S.T_FILL, ec=S.T_EDGE, lw=0.8))
            ax.text((x0 + x1) / 2, (y0 + y1) / 2, "SRAM\nbank " + n.split("BANK_")[1][0], ha="center", va="center", fontsize=S.FS_SMALL)
        else:
            group["amu" if n.startswith("U_LOC") else "exact" if n.startswith(("U_EXACT", "U_ADD")) else "buf"].append(box)
    for k, v in group.items():
        ax.add_collection(PatchCollection(v, facecolor=COL[k], edgecolor="none", rasterized=True))
    fig.legend(handles=[Patch(fc=COL["amu"], label="AMU logic"), Patch(fc=COL["exact"], label="exact path"), Patch(fc=COL["buf"], label="buffers, antenna diodes")],
               loc="lower center", ncol=3, frameon=False, fontsize=S.FS_SMALL, handlelength=1.0, columnspacing=1.2, borderaxespad=0.0)
    S.save(fig, a.out, "fig9_layout")
    print({k: len(v) for k, v in group.items()})


if __name__ == "__main__":
    main()
