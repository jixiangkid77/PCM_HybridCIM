#!/usr/bin/env python3
"""Need for protection under drift on ResNet-50, from reports/analysis/layer_limit.json (scripts/analysis/layer_limit.py):
(a) share of every layer that the layer-aware allocation of 5 % of the network protects, in descending order, against a
limit of a tenth per layer; (b) accuracy lost to drift with the 10 % of largest magnitude in every layer and with 5 % of
the network without a limit per layer, against the spread of the drift exponent times the logarithm of time (per cell,
closed loop, ideal converter, five seeds, 95 % intervals; t0 = 1 s).

Usage: python3 scripts/figures/e39/protection_need.py --out figures/e39
"""
import argparse
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

BLUE, RUST = "#1f5a9e", "#b5643b"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e39")
    a = ap.parse_args()
    d = json.load(open(os.path.join(a.root, "reports", "analysis", "layer_limit.json")))
    fig, (p, q) = plt.subplots(1, 2, figsize=(S.COL2, 2.75), layout="constrained")

    v = sorted((100 * x for x in d["shares"]["la5"].values()), reverse=True)
    k = range(1, len(v) + 1)
    p.axhspan(0.15, 10, color="#efefef", lw=0, zorder=0)
    p.axhline(10, color="#555555", lw=0.9, ls=(0, (4, 2)), zorder=1)
    p.scatter(k, v, s=16, facecolor=[BLUE if x > 10 else "white" for x in v], edgecolor=BLUE, linewidth=0.9, zorder=3)
    p.set_yscale("log")
    p.set(xlim=(0, 55.5), ylim=(0.15, 160), xlabel="Layers of ResNet-50, in descending order", ylabel="Protected share of the layer (%)")
    p.set_yticks([0.2, 1, 10, 100], ["0.2", "1", "10", "100"])
    p.text(54.5, 12.5, f"{sum(x > 10 for x in v)} layers above a tenth, {sum(x > 99.99 for x in v)} in full", ha="right", va="bottom", fontsize=S.FS)
    p.text(2, 0.2, "within a limit of a tenth", ha="left", va="bottom", fontsize=S.FS)
    S.panel_title(p, "(a) 5 % of the network, layer-aware")

    pts = []
    for r in d["drift_loss"]:
        m = re.fullmatch(r"g0\.049-([\d.]+)-c-cl", r["model"])
        if m:
            pts.append((float(m.group(1)) * math.log(r["t"]), r["contrasts"]))
    pts.sort(key=lambda x: x[0])
    for n, col, mk, ls, lab in (("u10", RUST, "s", (0, (4, 2)), "10 % of every layer"), ("la5", BLUE, "o", "-", "5 % of the network, no limit per layer")):
        x, y = [s for s, _ in pts], [c[n]["mean"] for _, c in pts]
        e = [[c[n]["mean"] - c[n]["ci"][0] for _, c in pts], [c[n]["ci"][1] - c[n]["mean"] for _, c in pts]]
        q.errorbar(x, y, yerr=e, color=col, marker=mk, ms=4, lw=1.2, ls=ls, capsize=2, elinewidth=0.8, label=lab)
    q.set(xlim=(0, 0.66), ylim=(-1, 60), xlabel=r"Spread of the exponent × logarithm of time, $\sigma\,\ln(t/t_0)$", ylabel="Accuracy lost to drift (points)")
    q.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="none", framealpha=1, fontsize=S.FS, labelspacing=0.7)
    S.grid(q, axis="y")
    S.panel_title(q, "(b) Loss of ImageNet top-1 accuracy")
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"protection_need.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])
    print("protection_need:", "; ".join(f"s = {s:.3f}: {c['u10']['mean']:.2f} / {c['la5']['mean']:.2f}" for s, c in pts))


if __name__ == "__main__":
    main()
