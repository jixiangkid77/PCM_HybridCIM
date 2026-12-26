#!/usr/bin/env python3
"""Placements of E42.1 at a spread of 0.03 after 10^6 s: accuracy lost to drift against the protected share of the weight reads, at 5, 10
and 20 % of the weights, five seeds with 95 % intervals. (a) ResNet-50 with la and gm of E40, (b) DenseNet-121.

Usage: python3 scripts/figures/e42_1/placements_of_the_law.py --out figures/e42_1
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "e42"))
import short_style as S  # noqa: E402
import e42_common as C  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

STYLE = {"la": ("layer-aware", "#1f5a9e", "o"), "gm": ("largest weights of the network", "#d9982b", "D"), "hb": ("least harm", "#3b8f7a", "^"),
         "hr": ("least harm with a price per read", "#7a4f9a", "s"), "u": ("a tenth of every layer", "#808080", "v"), "hl": ("whole layers of most harm", "#b5643b", "X")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/e42_1")
    a = ap.parse_args()
    F = json.load(open(os.path.join(C.COLAB, "e42_1", "e42_1_frozen.json")))
    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 3.0), layout="constrained")
    for p, net, rows in ((ax[0], "resnet50", C.measured("e40") + C.measured("resnet50")), (ax[1], "densenet121", C.measured("densenet121"))):
        at = {r["alloc"]: r for r in rows if r["draw"] == "c" and (r["sd"], r["t"]) == (0.03, 1e6)}
        for k, (lab, col, mk) in STYLE.items():
            names = [f"{k}{b}" for b in (5, 10, 20) if f"{k}{b}" in at and f"{k}{b}" in F[net]["read_share"]]
            if names:
                p.errorbar([100 * F[net]["read_share"][n] for n in names], [at[n]["loss"] for n in names], yerr=[2.776 * at[n]["se"] for n in names], color=col, marker=mk, ms=5.2,
                           lw=1.3, capsize=1.8, elinewidth=0.8, mec="white", mew=0.5, label=lab)
                print(net, ", ".join(f"{n} {100 * F[net]['read_share'][n]:.1f} % of reads, {at[n]['loss']:.2f} points" for n in names))
        p.set(xlim=(0, 50), xlabel="Protected share of the weight reads (%)")
        S.grid(p, axis="y")
    ax[0].set(ylim=(0, 9), ylabel="Accuracy lost to drift (points)")
    ax[1].set(ylim=(0, 45))
    S.panel_title(ax[0], "(a) ResNet-50")
    S.panel_title(ax[1], "(b) DenseNet-121")
    h = {l: x for p in ax for x, l in zip(*p.get_legend_handles_labels())}
    fig.legend(h.values(), h.keys(), loc="outside lower center", ncols=3, frameon=False, fontsize=S.FS, columnspacing=1.4, handlelength=2)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"placements_of_the_law.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])


if __name__ == "__main__":
    main()
