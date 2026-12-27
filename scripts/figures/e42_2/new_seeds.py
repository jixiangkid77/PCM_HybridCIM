#!/usr/bin/env python3
"""E42.2: difference in accuracy between two placements at a spread of 0.03 after 10^6 s, seed by seed (105 to 114), with the mean and the
95 % interval of reports/e42_2/analysis/e42_2_summary.json. The band is the margin of one point.

Usage: python3 scripts/figures/e42_2/new_seeds.py --out figures/e42_2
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

BLUE, GOLD = "#1f5a9e", "#d9982b"
ROWS = (("resnet", "hr5", "la5", "F", "ResNet-50, 5 %:\nhalf of the reads\n– layer-aware", BLUE), ("resnet", "hr5", "gm5", "G5", "ResNet-50, 5 %:\nlaw – largest weights", GOLD),
        ("resnet", "hr10", "gm10", "G10", "ResNet-50, 10 %:\nlaw – largest weights", GOLD), ("densenet", "hr10", "gm10", "H", "DenseNet-121, 10 %:\nlaw – largest weights", GOLD))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/e42_2")
    a = ap.parse_args()
    res = json.load(open(os.path.join(ROOT, "reports", "e42_2", "analysis", "e42_2_summary.json")))
    acc = {}
    for net in ("resnet", "densenet"):
        for line in open(os.path.join(ROOT, "reports", "e42_2", f"e42_2_{net}.jsonl")):
            r = json.loads(line)
            if r["kind"] == "eval" and r["part"] != "check" and r["t"] == 1e6:
                acc[net, r["alloc"], r["seed"]] = 100 * r["acc"]
    seeds = sorted({k[2] for k in acc})
    fig, ax = plt.subplots(figsize=(S.COL1, 3.0), layout="constrained")
    ax.axvspan(-1, 1, color="#ececec", lw=0, zorder=0)
    ax.axvline(0, color="#555555", lw=0.8, zorder=1)
    for i, (net, x, z, key, lab, col) in enumerate(ROWS):
        d = sorted(acc[net, x, s] - acc[net, z, s] for s in seeds)
        m, lo, hi, _ = res[f"{key} new seeds"]
        assert len(d) == 10 and abs(sum(d) / 10 - m) < 1e-6
        ax.plot(d, [i + 0.12 + 0.12 * (j % 2) for j in range(10)], "o", ms=3.4, mfc="white", mec=col, mew=0.9, zorder=2)
        ax.errorbar(m, i - 0.14, xerr=[[m - lo], [hi - m]], fmt="D", ms=4.6, color=col, capsize=2.5, lw=1.4, zorder=3)
        print(f"{net} {x} - {z}: {m:+.2f} [{lo:+.2f}, {hi:+.2f}], {sum(v > 0 for v in d)} of 10 seeds above zero")
    ax.set(yticks=range(len(ROWS)), yticklabels=[r[4] for r in ROWS], ylim=(len(ROWS) - 0.5, -0.5), xlim=(-2, 5), xlabel="Accuracy difference after drift (points)")
    ax.tick_params(axis="y", length=0)
    S.grid(ax, axis="x")
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"new_seeds.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])


if __name__ == "__main__":
    main()
