#!/usr/bin/env python3
"""Figures of the drift law (E42), from reports/e42 and the records of E32, E40 and E40.1.

law    (a) loss against the output shift D: one curve with one constant, fitted to the hollow points alone; (b) loss of the cases that
       were not used for the constant against the law: E40.1 and E42.1, DenseNet-121 with the constant of ResNet-50; (c) the same with
       the drift power left in the arrays in place of the harm, for each network with the constant that suits these cases best
harm   (a) harm of every layer of ResNet-50, without protection and after 5 % of the weights are protected layer by layer as in E33;
       (b) loss against time at a spread of 0.016: the law and the measured losses, those of other spreads at the time of equal s

Usage: python3 scripts/figures/e42/law_figures.py --out figures/e42
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "e42"))
import short_style as S  # noqa: E402
import e42_common as C  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

BLUE, TEAL, GOLD, RUST, PURPLE, GREY = "#1f5a9e", "#3b8f7a", "#d9982b", "#b5643b", "#7a4f9a", "#a9a9a9"
TICKS = ([0.1, 1, 10, 100], ["0.1", "1", "10", "100"])


def save(fig, out, name):
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(out, f"{name}.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/e42")
    a = ap.parse_args()
    H = json.load(open(os.path.join(C.OUT, "harm_resnet50.json")))
    F = json.load(open(os.path.join(C.COLAB, "e42_1", "e42_1_frozen.json")))
    E = json.load(open(os.path.join(C.ROOT, "reports", "e42_1", "analysis", "e42_1_law.json")))
    left = {k: {al: sum(x[k].values()) for al, x in H["placements"].items()} for k in ("harm", "weight_power")}
    left["harm"].update(F["resnet50"]["sum_h"])
    left["weight_power"].update({al: v for al, v in E["sums"]["resnet50"]["weight_power"].items() if al[0] == "h"})
    dense = {"harm": F["densenet121"]["sum_h"], "weight_power": E["sums"]["densenet121"]["weight_power"]}
    cell = lambda k: [r for r in C.measured(k) if r["draw"] == "c" and r["loop"] == "closed"]
    old, e401, dn = cell("e32") + cell("e40"), cell("e40_1"), C.measured("densenet121")
    law = [r for r in C.measured("resnet50") if r["alloc"][0] == "h"]
    d = lambda rs, h: np.array([C.strength(r["s"]) * h[r["alloc"]] for r in rs])
    y = lambda rs: np.array([r["loss"] for r in rs])
    top = E["densenet121"]["top"]
    q = C.fit(d(old, left["harm"]), y(old), one=True)
    w = C.fit(d(e401 + law, left["weight_power"]), y(e401 + law), one=True)
    wd = C.fit(d(dn, dense["weight_power"]), y(dn), top, one=True)
    groups = (("ResNet-50, E40.1", e401, BLUE, "o", left, C.L_RESNET, w), ("ResNet-50, placements of the law", law, TEAL, "^", left, C.L_RESNET, w), ("DenseNet-121", dn, RUST, "D", dense, top, wd))

    fig, ax = plt.subplots(1, 3, figsize=(S.COL2, 2.95), layout="constrained")
    low = 0.05
    ax[0].plot(d(old, left["harm"]), np.maximum(y(old), low), "o", ms=3.4, mfc="white", mec="#808080", mew=0.7, label="E32 and E40, used for the constant")
    ibm = json.load(open(os.path.join(C.OUT, "levels.json")))["cases"]
    ax[0].plot([r["D"] for r in ibm], [max(r["loss"], low) for r in ibm], "P", ms=5, color=GOLD, mec="white", mew=0.4, label="ResNet-50, measured device statistics")
    pred = {}
    for lab, rs, col, mk, h, L, cw in groups:
        ax[0].plot(d(rs, h["harm"]), np.maximum(y(rs), low), mk, ms=4, color=col, mec="white", mew=0.4)
        for p, key, c in ((ax[1], "harm", q), (ax[2], "weight_power", cw)):
            v, e = y(rs), 2.776 * np.array([r["se"] for r in rs])
            pred[lab, key] = C.curve(d(rs, h[key]), *c, L)
            p.errorbar(np.maximum(pred[lab, key], 0.06), np.maximum(v, low), yerr=[np.maximum(v, low) - np.maximum(v - e, low), e], fmt=mk, ms=4.2, color=col, mec="white", mew=0.4, elinewidth=0.7, label=lab)
    x = np.geomspace(3e-4, 40, 300)
    ax[0].plot(x, C.curve(x, *q), "-", color=S.INK, lw=1.1, zorder=0)
    ax[0].set(xscale="log", yscale="log", xlim=(4e-4, 40), ylim=(0.04, 130), xlabel="Output shift D", ylabel="Accuracy lost to drift (points)")
    ax[0].set_xticks([1e-3, 1e-2, 0.1, 1, 10], ["0.001", "0.01", "0.1", "1", "10"])
    for p in ax[1:]:
        p.plot([low, 100], [low, 100], "-", color=S.INK, lw=0.9, zorder=0)
        p.set(xscale="log", yscale="log", xlim=(0.05, 100), ylim=(0.04, 130), xlabel="Predicted loss (points)")
        p.set_xticks(*TICKS)
    ax[1].set_ylabel("Measured loss (points)")
    for p in ax:
        p.set_yticks(*TICKS)
        p.minorticks_off()
    S.panel_title(ax[0], "(a) One curve, one constant")
    S.panel_title(ax[1], "(b) New cases, harm")
    S.panel_title(ax[2], "(c) Drift power, best fit")
    hd, lb = ax[1].get_legend_handles_labels()
    h0, l0 = ax[0].get_legend_handles_labels()
    fig.legend(h0 + hd, l0 + lb, loc="outside lower center", ncols=3, frameon=False, fontsize=S.FS, columnspacing=1.4, handlelength=1.2)
    save(fig, a.out, "law")

    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 2.9), layout="constrained", width_ratios=(1.25, 1))
    LY = list(H["layers"])
    h_all, h5 = np.array([H["layers"][p]["harm"] for p in LY]), np.array([H["placements"]["la5"]["harm"][p] for p in LY])
    n, floor = np.arange(1, len(LY) + 1), 0.002
    ax[0].vlines(n, np.maximum(h5, floor), h_all, color="#c3d3e6", lw=1.1, zorder=1)
    ax[0].plot(n, h_all, "o", ms=4, mfc="white", mec=BLUE, mew=0.9, label="nothing protected")
    ok = h5 >= floor
    ax[0].plot(n[ok], h5[ok], "o", ms=4, color=BLUE, label="5 % protected")
    ax[0].plot(n[~ok], np.full((~ok).sum(), floor), "v", ms=4, color="#808080", label="below 0.002")
    ax[0].set(yscale="log", ylim=(0.0014, 60), xlim=(-1, 56), xlabel="Layer of ResNet-50, from input to output", ylabel="Harm of the layer")
    ax[0].set_yticks([0.01, 0.1, 1, 10], ["0.01", "0.1", "1", "10"])
    ax[0].annotate(f"first layer: {100 * h_all[0] / h_all.sum():.0f} % of the harm", (1.6, h_all[0]), (6, 30), va="center", fontsize=S.FS_SMALL, arrowprops=dict(arrowstyle="-", lw=0.6, color="#808080"))
    ax[0].legend(loc="lower right", ncols=1, frameon=True, facecolor="white", edgecolor="none", framealpha=0.9, bbox_to_anchor=(1.0, 0.0))
    t = np.geomspace(2, 3.2e8, 200)
    for al, col, lab in (("none", S.INK, "none"), ("la5", BLUE, "5 %"), ("la10", TEAL, "10 %"), ("la20", PURPLE, "20 %")):
        ax[1].plot(t, C.curve(C.strength(0.016 * np.log(t)) * left["harm"][al], *q), "-", color=col, lw=1.3)
        for r in old:
            if r["alloc"] == al and r["s"] <= 0.016 * np.log(3.2e8):
                ax[1].plot(np.exp(r["s"] / 0.016), max(r["loss"], low), "o", ms=4, mec=col, mew=0.9, mfc=col if abs(r["sd"] - 0.016) < 1e-9 else "white")
        ax[1].text(5e8, float(C.curve(C.strength(0.016 * np.log(3.2e8)) * left["harm"][al], *q)) * {"la10": 0.93, "la20": 0.7, "la5": 1.12}.get(al, 1), lab, color=col, va="center", fontsize=S.FS)
    for full, lab in ((True, "simulated at 0.016"), (False, "other spread, equal s")):
        ax[1].plot([], [], "o", ms=4, mec="#555555", mew=0.9, mfc="#555555" if full else "white", label=lab)
    ax[1].legend(loc="upper left", frameon=False, handletextpad=0.3, borderaxespad=0.3)
    ax[1].axhline(1, color="#808080", lw=0.7, ls=(0, (4, 3)), zorder=0)
    ax[1].set(xscale="log", yscale="log", xlim=(1.5, 3e10), ylim=(0.04, 400), xlabel="Time after programming", ylabel="Accuracy lost to drift (points)")
    ax[1].set_xticks([60, 86400, 3.156e7], ["1 min", "1 day", "1 year"])
    ax[1].set_yticks(*TICKS)
    ax[1].minorticks_off()
    S.panel_title(ax[0], "(a) Harm of the layers")
    S.panel_title(ax[1], "(b) Protection buys time (spread 0.016)")
    save(fig, a.out, "harm")
    for (lab, key), v in pred.items():
        g = next(x for x in groups if x[0] == lab)
        r = C.score(v, y(g[1]))
        print(f"law: {lab}, {key}: n {r['n']}, rank {r['rank']:.3f}, rms below 10 points {r['rms10']:.2f}")
    print(f"harm: first layer {100 * h_all[0] / h_all.sum():.1f} % of {h_all.sum():.2f}, left by la5 {h5.sum():.2f}")


if __name__ == "__main__":
    main()
