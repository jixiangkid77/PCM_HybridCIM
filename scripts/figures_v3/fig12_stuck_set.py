#!/usr/bin/env python3
"""Figure 12 of figures/v3: scripts/figures_v2/fig12_stuck_set.py in the font of the other figures
(scripts/figures_v2/style_v2.py instead of DejaVu Sans) and with one wording in both legends: each blue series
is named by its loop and the mean crystalline exponent, "closed loop, mean nu_x = 0.005", the rust one "open
loop, drift of (4)", and the grey markers are explained as the fully protected layers not read; the legend of
(b) sits in its empty lower right. Points, error bars and axes are those of figures/v2. Data: reports/e22 (E22,
E22d, E22e), read by scripts/analysis/e22_values.py.

Usage: python3 scripts/figures_v3/fig12_stuck_set.py --reports reports --out figures/v3
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "figures_v2"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
import style_v2 as S  # noqa: E402
import e22_values as V  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mt  # noqa: E402

BLUE, RUST, GREY = "#1f5a9e", "#b4532a", "#9e9e9e"
TIMES = [1e3, 1e5, 1e6, 3e7]


def points(X, cond, model, nux):
    out = []
    for t in TIMES:
        if X.has(cond, t):
            m, lo, hi = V.tint({s: -float(v) for s, v in X.change(cond, t, "reenc:x").items()})
            out.append((X.residual(cond, model, nux, t), m, lo, hi, t))
    return out


def draw(ax, pts, marker, color, filled, err=True, ms=4.6, z=3):
    for x, m, lo, hi, t in pts:
        if err:
            ax.errorbar([x], [m], yerr=[[m - max(lo, 0.105)], [hi - m]], fmt="none", ecolor=color, elinewidth=0.9,
                        capsize=2.0, capthick=0.9, zorder=z)
        ax.plot([x], [m], marker=marker, ms=ms, color=color, mfc=color if filled else "white", mec=color,
                mew=1.0 if filled else 1.1, ls="none", zorder=z + 0.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", default="reports")
    ap.add_argument("--out", default="figures/v3")
    a = ap.parse_args()
    R = os.path.join(a.reports, "e22")
    X = V.E22(*V.load([os.path.join(R, "e22b_primary.jsonl"), os.path.join(R, "e22d", "e22d_resnet.jsonl"),
                       os.path.join(R, "e22e", "e22e_resnet.jsonl")]))
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(S.COL1, 4.75), sharex=True)
    fig.subplots_adjust(left=0.17, right=0.965, top=0.945, bottom=0.095, hspace=0.27)
    pa = {"c5": points(X, "RA1", "M2", 0.005), "c28": points(X, "RA1x", "M2", 0.028)}
    draw(ax1, pa["c5"], "o", BLUE, True)
    draw(ax1, pa["c28"], "s", BLUE, False)
    pb = {"c5": points(X, "RB2e", "M2", 0.005), "c28": points(X, "RB2xe", "M2", 0.028),
          "o5": points(X, "RB1e", "M1", 0.005), "g5": points(X, "RB2", "M2", 0.005),
          "g28": points(X, "RB2x", "M2", 0.028), "go5": points(X, "RB1", "M1", 0.005)}
    draw(ax2, pb["g5"], "o", GREY, True, err=False, ms=3.6, z=2)
    draw(ax2, pb["g28"], "s", GREY, False, err=False, ms=3.6, z=2)
    draw(ax2, pb["go5"], "^", GREY, True, err=False, ms=4.2, z=2)
    draw(ax2, pb["c5"], "o", BLUE, True)
    draw(ax2, pb["c28"], "s", BLUE, False)
    draw(ax2, pb["o5"], "^", RUST, True)
    # loss proportional to the square of the residual, through the closed-loop point of nu_x 0.028 at 1e6 s
    x0, y0 = next((x, m) for x, m, lo, hi, t in pb["c28"] if t == 1e6)
    xs = [25.0, 200.0]
    ax2.plot(xs, [y0 * (x / x0) ** 2 for x in xs], ls=(0, (1, 1.6)), color="#595959", lw=1.1, zorder=1.5)
    for ax in (ax1, ax2):
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(22, 1100)
        ax.set_ylim(0.1, 150)
        ax.yaxis.set_major_formatter(mt.FuncFormatter(lambda v, p: f"{v:g}"))
        ax.set_ylabel("Accuracy loss (points)")
        S.grid(ax)
        ax.grid(True, which="major", color="#e0e0e0", lw=0.5)
        for sp in ax.spines.values():
            sp.set_linewidth(0.9)
    ax2.set_xticks([30, 100, 300, 1000])
    ax2.xaxis.set_major_formatter(mt.FuncFormatter(lambda v, p: f"{v:g}"))
    ax2.set_xlabel("Residual of a cancelled ×64 cell (INT8 units)")
    for ax, txt in ((ax1, "(a) No protection"), (ax2, "(b) Layer-aware allocation, 50%")):
        ax.text(0.0, 1.03, txt, transform=ax.transAxes, ha="left", va="bottom", fontsize=8, fontweight="bold")
    h = lambda mk, c, filled, err=True: ax1.errorbar([], [], yerr=[] if err else None, fmt=mk, color=c,
                                                     mfc=c if filled else "white", mec=c, ms=4.6, capsize=2.0)
    ax1.legend([h("o", BLUE, True), h("s", BLUE, False)], ["closed loop, mean $\\nu_x$ = 0.005", "closed loop, mean $\\nu_x$ = 0.028"],
               loc="lower right", frameon=False, fontsize=7.5)
    hh = [ax2.errorbar([], [], yerr=[], fmt="o", color=BLUE, ms=4.6, capsize=2.0),
          ax2.errorbar([], [], yerr=[], fmt="s", color=BLUE, mfc="white", ms=4.6, capsize=2.0),
          ax2.errorbar([], [], yerr=[], fmt="^", color=RUST, ms=4.6, capsize=2.0),
          plt.Line2D([], [], ls=(0, (1, 1.6)), color="#595959", lw=1.1),
          plt.Line2D([], [], marker="o", ls="none", color=GREY, ms=3.6)]
    ax2.legend(hh, ["closed loop, mean $\\nu_x$ = 0.005", "closed loop, mean $\\nu_x$ = 0.028",
                    "open loop, drift of (4)", "$\\propto$ residual$^2$", "grey: fully protected layers not read"],
               loc="lower right", frameon=False, fontsize=6.8, handletextpad=0.5, labelspacing=0.2, borderaxespad=0.2)
    for k, pts in list(pa.items()) + list(pb.items()):
        print(k, " ".join(f"({x:.1f}, {m:.2f})" for x, m, lo, hi, t in pts))
    S.save(fig, a.out, "fig12_stuck_set", tight=True)


if __name__ == "__main__":
    main()
