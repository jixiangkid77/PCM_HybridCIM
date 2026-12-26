#!/usr/bin/env python3
"""Placements of E40 and E40.1 for ResNet-50, from reports/e40_1/analysis/e40_1_summary.json: accuracy lost to drift against the
protected share of the weight reads in an inference, at 5, 10 and 20 % of the weights, for a spread of the exponent of (a) 0.016 and
(b) 0.03 at 10^6 s. Five seeds, 95 % intervals.

Usage: python3 scripts/figures/e40_1/placement_reads.py --out figures/e40_1
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

KINDS = (("la", "layer-aware", "#1f5a9e", "o", "-"), ("gm", "largest weights", "#e0a83a", "D", "-"),
         ("gs", "score with layer sensitivity", "#3b8f7a", "^", "-"), ("ge", "score, reads as largest weights", "#9a6fb0", "s", (0, (5, 2))),
         ("gh", "score, half of those reads", "#b5643b", "v", (0, (5, 2))), ("gn", "largest after normalization scale", "#777777", "X", (0, (1.5, 1.5))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e40_1")
    a = ap.parse_args()
    d = json.load(open(os.path.join(a.root, "reports", "e40_1", "analysis", "e40_1_summary.json")))["table"]
    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 3.2), layout="constrained", sharey=True)
    for q, i in zip(ax, (2, 3)):
        for k, lab, col, mk, ls in KINDS:
            t = [d[f"{k}{b}"] for b in (5, 10, 20)]
            y = [r["loss"][i]["mean"] for r in t]
            e = [[v - r["loss"][i]["ci"][0] for r, v in zip(t, y)], [r["loss"][i]["ci"][1] - v for r, v in zip(t, y)]]
            q.errorbar([100 * r["reads"] for r in t], y, yerr=e, color=col, marker=mk, ms=5, lw=1.3, ls=ls, capsize=1.8, elinewidth=0.8, label=lab, mec="white", mew=0.5)
        q.set(xlim=(0, 50), yscale="log", ylim=(0.15, 80), xlabel="Protected share of the weight reads (%)")
        q.set_yticks([0.2, 0.5, 1, 2, 5, 10, 20, 50], ["0.2", "0.5", "1", "2", "5", "10", "20", "50"])
        q.minorticks_off()
        S.grid(q, axis="y")
    ax[0].set_ylabel("Accuracy lost to drift (points)")
    S.panel_title(ax[0], "(a) Spread 0.016")
    S.panel_title(ax[1], "(b) Spread 0.03")
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, loc="outside lower center", ncols=3, frameon=False, fontsize=S.FS, columnspacing=1.4, handlelength=2.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"placement_reads.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])
    print("placement_reads:", "; ".join(f"{n} {100 * d[n]['reads']:.1f} % of reads, {d[n]['loss'][3]['mean']:.2f} points" for n in ("la5", "gm5", "ge5", "gh5", "gn5", "la20", "ge20")))


if __name__ == "__main__":
    main()
