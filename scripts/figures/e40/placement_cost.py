#!/usr/bin/env python3
"""Placement of the protected weights of ResNet-50 (E40), from reports/analysis/protected_reads.json: accuracy lost to drift
for a spread of the exponent of 0.03 at 10^6 s (a) against the protected share of the weights, which sets the SRAM, and (b)
against the protected share of the weight reads in an inference, which sets the energy of the exact path. Five seeds, 95 %
intervals.

Usage: python3 scripts/figures/e40/placement_cost.py --out figures/e40
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

KINDS = (("la", "single weights, layer-aware", "#1f5a9e", "o", "-"), ("gm", "single weights, largest of the network", "#e0a83a", "D", "-"),
         ("mx", "whole layers and a tenth of the others", "#3b8f7a", "^", (0, (5, 2))), ("ci", "whole channels", "#9a6fb0", "v", (0, (1.5, 1.5))),
         ("lw", "whole layers", "#777777", "s", (0, (1.5, 1.5))), ("u", "a tenth of every layer", "#b5643b", "X", ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e40")
    a = ap.parse_args()
    d = json.load(open(os.path.join(a.root, "reports", "analysis", "protected_reads.json")))
    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 3.0), layout="constrained", sharey=True)
    for i, q in enumerate(ax):
        for k, lab, col, mk, ls in KINDS:
            al = ["u10"] if k == "u" else [f"{k}{b}" for b in (5, 10, 20, 50)]
            x = [100 * d["share"][n][i] for n in al]
            r = [d["loss"][n][3] for n in al]
            y = [v["mean"] for v in r]
            q.errorbar(x, y, yerr=[[v["mean"] - v["ci"][0] for v in r], [v["ci"][1] - v["mean"] for v in r]], color=col, marker=mk,
                       ms=5.5 if k == "u" else 4.5, lw=1.3, ls=ls if ls else "none", capsize=1.8, elinewidth=0.8, label=lab, mec="white" if k == "u" else col, mew=0.5)
        q.set(xlim=(0, 80 if i else 55), ylim=(0, 21))
        S.grid(q, axis="y")
    ax[0].set(xlabel="Protected share of the weights (%)", ylabel="Accuracy lost to drift (points)")
    ax[1].set(xlabel="Protected share of the weight reads (%)")
    S.panel_title(ax[0], "(a) Cost in SRAM")
    S.panel_title(ax[1], "(b) Cost in reads")
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, loc="outside lower center", ncols=2, frameon=False, fontsize=S.FS, columnspacing=1.6, handlelength=2.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"placement_cost.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])
    print("placement_cost:", "; ".join(f"{n} {100 * d['share'][n][0]:.1f} % of weights, {100 * d['share'][n][1]:.1f} % of reads, {d['loss'][n][3]['mean']:.2f} points"
                                       for n in ("la5", "gm5", "gm10", "gm20", "mx5", "u10")))


if __name__ == "__main__":
    main()
