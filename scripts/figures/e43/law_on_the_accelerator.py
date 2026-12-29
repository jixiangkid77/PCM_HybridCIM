#!/usr/bin/env python3
"""E43 on LeNet-5, models A and B. (a) What the 5-bit converter costs before drift: hollow, the full scale of the accelerator; full, a full
scale set after programming. (b) Accuracy lost to drift (spread 0.03, 10^6 s, 5 bits, full scale set after programming) against the energy
of the exact path for an inference, four placements of 3,074 protected weights.

Usage: python3 scripts/figures/e43/law_on_the_accelerator.py --out figures/e43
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

COL = {"A": "#1f5a9e", "B": "#b5643b"}
NAME = {"none": "none", "un5": "5 % of\nevery layer", "gm5": "largest\nweights", "la5": "layer-\naware", "hb5": "least\nharm", "hr5": "with\nprice"}
MARK = {"gm5": ("largest weights of the network", "D"), "la5": ("layer-aware", "o"), "hb5": ("least harm", "^"), "hr5": ("least harm with a price per read", "s")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="figures/e43")
    a = ap.parse_args()
    R = json.load(open(os.path.join(ROOT, "reports", "e43", "e43_summary.json")))
    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 3.1), layout="constrained")
    for i, p in enumerate(NAME):
        for k, M in enumerate("AB"):
            x = i - 0.13 + 0.26 * k
            hi, lo = R["accuracy"][f"{M} cost 5"][p], R["accuracy"][f"{M} cost 5 set"][p]
            ax[0].plot([x, x], [lo, hi], color=COL[M], lw=1, alpha=0.5, zorder=1)
            ax[0].plot(x, hi, "o", ms=5.4, mfc="white", mec=COL[M], mew=1.2, zorder=2)
            ax[0].plot(x, lo, "o", ms=5.4, color=COL[M], zorder=3)
        print(p, ", ".join(f"{M}: fixed {R['accuracy'][f'{M} cost 5'][p]:.2f}, set {R['accuracy'][f'{M} cost 5 set'][p]:.2f}" for M in "AB"))
    ax[0].set(xticks=range(len(NAME)), xticklabels=NAME.values(), yscale="symlog", ylim=(-0.4, 60), ylabel="Accuracy lost to the converter (points)")
    ax[0].set_yticks([0, 1, 3, 10, 30], ["0", "1", "3", "10", "30"])
    ax[0].yaxis.set_minor_locator(plt.NullLocator())
    for M in "AB":
        ax[0].plot([], [], "o", ms=5.4, color=COL[M], label=f"model {M}, set after programming")
        ax[0].plot([], [], "o", ms=5.4, mfc="white", mec=COL[M], mew=1.2, label=f"model {M}, fixed full scale")
        e, y = R["energy_uJ"], {p: R["loss"][f"{M} {p} cell 0.03 5 set"] for p in MARK}
        for p, (_, mk) in MARK.items():
            m, lo, hi, _ = y[p]
            ax[1].errorbar(e[f"{M} {p}"]["total"], m, yerr=[[m - lo], [hi - m]], fmt=mk, ms=6, color=COL[M], capsize=2, lw=1, mec="white", mew=0.5, zorder=3)
            print(f"model {M}, {p}: {e[f'{M} {p}']['total']:.2f} uJ, {m:.2f} points [{lo:.2f}, {hi:.2f}]")
        ax[1].annotate("", (e[f"{M} hr5"]["total"] + 0.22, y["hr5"][0]), (e[f"{M} la5"]["total"] - 0.22, y["la5"][0]), arrowprops=dict(arrowstyle="->", color=COL[M], lw=1, alpha=0.6))
        ax[1].text(e[f"{M} la5"]["total"] + 0.22, y["la5"][0] + 0.12, f"model {M}", color=COL[M], fontsize=S.FS)
    for lab, mk in MARK.values():
        ax[1].plot([], [], mk, ms=6, color="#555555", label=lab)
    ax[1].set(xlim=(3, 11), ylim=(-0.3, None), xlabel="Energy of the exact path per inference (µJ)", ylabel="Accuracy lost to drift (points)")
    ax[1].axhline(0, color="#999999", lw=0.7, zorder=1)
    for p in ax:
        S.grid(p, axis="y")
    S.panel_title(ax[0], "(a) 5-bit converter, before drift")
    S.panel_title(ax[1], "(b) Drift against energy")
    h0, h1 = ax[0].get_legend_handles_labels(), ax[1].get_legend_handles_labels()
    fig.legend(h0[0] + h1[0], h0[1] + h1[1], loc="outside lower center", ncols=2, frameon=False, fontsize=S.FS, columnspacing=1.6, handletextpad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"law_on_the_accelerator.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])


if __name__ == "__main__":
    main()
