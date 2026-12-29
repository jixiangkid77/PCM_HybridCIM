#!/usr/bin/env python3
"""E44 on ResNet-50, 10 % of the weights protected. (a) What each converter costs before drift. (b) Accuracy lost to drift (spread 0.03,
10^6 s) with the ideal converter and behind 5 and 6 bits; the lines are the prediction of the law.

Usage: python3 scripts/figures/e44/converters_on_resnet50.py --out figures/e44
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

PLACE = {"la10": ("layer-aware", "#1f5a9e", "o"), "hr10": ("drift law, half of the reads", "#b5643b", "s")}
COST = {"f5": "5 bits\nfixed", "f8": "8 bits\nfixed", "s5": "5 bits\nset", "s6": "6 bits\nset"}
LOSS = {"ideal": "ideal", "s6": "6 bits\nset", "s5": "5 bits\nset"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/e44")
    a = ap.parse_args()
    R = json.load(open(os.path.join(ROOT, "reports", "e44", "analysis", "e44_summary.json")))
    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 3.0), layout="constrained")
    for k, (p, (name, col, mk)) in enumerate(PLACE.items()):
        for i, c in enumerate(COST):
            d = R["cost"][f"{p} {c}"]
            m, (lo, hi) = d["mean"], d["ci"]
            ax[0].errorbar(i - 0.12 + 0.24 * k, m, yerr=[[m - lo], [hi - m]], fmt=mk, ms=6, color=col, mfc="white" if d["n"] == 1 else col, mew=1.2, capsize=2.5, lw=1.1, zorder=3)
            print(f"{name}, {c}: {m:+.2f} points [{lo:+.2f}, {hi:+.2f}] before drift, {d['n']} seeds")
        for i, c in enumerate(LOSS):
            d, x = R["drift"][f"{p} {c}"], i - 0.16 + 0.32 * k
            m, (lo, hi) = d["loss"], d["ci"]
            ax[1].plot([x - 0.12, x + 0.12], [d["law"]] * 2, color=col, lw=2.2, alpha=0.45, solid_capstyle="butt", zorder=2)
            ax[1].errorbar(x, m, yerr=[[m - lo], [hi - m]], fmt=mk, ms=6, color=col, capsize=2.5, lw=1.1, zorder=3)
            print(f"{name}, {c}: loss {m:.2f} points [{lo:.2f}, {hi:.2f}], law {d['law']:.2f}, {d['n']} seeds")
        ax[1].plot([], [], mk, ms=6, color=col, label=name)
    ax[0].plot([], [], "o", ms=6, mfc="white", mec="#555555", mew=1.2, label="one seed")
    ax[1].plot([], [], color="#777777", lw=2.2, alpha=0.6, label="prediction of the law")
    ax[0].axhline(0, color="#999999", lw=0.7, zorder=1)
    ax[0].set(xticks=range(len(COST)), xticklabels=COST.values(), xlim=(-0.5, 3.5), ylim=(-2, 21), ylabel="Accuracy lost to the converter (points)")
    ax[1].set(xticks=range(len(LOSS)), xticklabels=LOSS.values(), xlim=(-0.5, 2.5), ylim=(0, 5), ylabel="Accuracy lost to drift (points)")
    for p in ax:
        S.grid(p, axis="y")
    S.panel_title(ax[0], "(a) Converter, before drift")
    S.panel_title(ax[1], "(b) Drift, behind the converter")
    h0, h1 = ax[0].get_legend_handles_labels(), ax[1].get_legend_handles_labels()
    fig.legend(h1[0][:2] + h0[0] + h1[0][2:], h1[1][:2] + h0[1] + h1[1][2:], loc="outside lower center", ncols=4, frameon=False, fontsize=S.FS, columnspacing=1.4, handletextpad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"converters_on_resnet50.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])


if __name__ == "__main__":
    main()
