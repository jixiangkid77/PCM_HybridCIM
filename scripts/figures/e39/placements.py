#!/usr/bin/env python3
"""The final circuit with other allocations of the protected weights, from reports/e39/e39_summary.json (model A):
(a) steps of an inference by the number of bank rows that they read, 0 to 4, for all allocations: every one takes the same
cycles (below the dashed line with deeper banks and wider fields); (b) energy of the protection path per inference for the allocations that fit the final circuit, logic at gate
level before placement, ROM and static power of the banks, and bank reads after layout.

Usage: python3 scripts/figures/e39/placements.py --out figures/e39
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

LABEL = {"none": "no weight", "each": "one or more per entry", "un5": "5 % of every layer", "rnd5": "5 %, random places", "eight": "eight neurons", "chan": "whole channels", "la5": "5 %, layer-aware",
         "conv": "two whole layers", "un20": "20 % of every layer", "la20": "20 %, layer-aware", "un50": "50 % of every layer", "la50": "50 %, layer-aware", "all": "every weight"}
ROWS = ["#f1efe8", "#cfe0e4", "#8fb8c1", "#4d8794", "#1d5563"]      # 0 to 4 rows of the banks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e39")
    a = ap.parse_args()
    d = json.load(open(os.path.join(a.root, "reports", "e39", "e39_summary.json")))
    q = {n: d["allocations"][n]["A"] for n in LABEL}
    cycle = d["all"]["last_cycle"]
    assert len(cycle) == 1
    fig, (p, e) = plt.subplots(1, 2, figsize=(S.COL2, 3.15), layout="constrained", gridspec_kw={"width_ratios": [1.25, 1]})

    names = list(LABEL)
    for y, n in enumerate(names):
        x0, tot = 0.0, sum(q[n]["rows"])
        for r, v in enumerate(q[n]["rows"]):
            p.barh(y, 100 * v / tot, left=x0, height=0.72, color=ROWS[r], edgecolor="#777777", lw=0.4)
            x0 += 100 * v / tot
    p.set_yticks(range(len(names)), [f"{LABEL[n]}" for n in names])
    p.invert_yaxis()
    p.set(xlim=(0, 100), xlabel="Steps of an inference (%)")
    p.axhline(7.5, color="#333333", lw=0.8, ls=(0, (4, 2)))
    for y, t in ((3.5, "final circuit"), (10, "wider fields")):
        p.text(1.015, y, t, transform=p.get_yaxis_transform(), rotation=270, ha="left", va="center", fontsize=S.FS)
    h = [plt.Rectangle((0, 0), 1, 1, fc=c, ec="#777777", lw=0.4) for c in ROWS]
    fig.legend(h, ["0", "1", "2", "3", "4 rows of the banks per step"], loc="outside lower left", ncols=5, frameon=False, fontsize=S.FS, handlelength=1.2, columnspacing=1.0)
    S.panel_title(p, f"(a) All take {cycle[0]:,d} cycles")

    fit = [n for n in names if "energy_uJ" in q[n]]
    for y, n in enumerate(fit):
        u = q[n]["energy_uJ"]
        rest = u["logic"] + u["rom"] + u["static"]
        e.barh(y, rest, height=0.72, color="#e0a83a", edgecolor="#777777", lw=0.4, label="logic, ROM, static" if y == 0 else None)
        e.barh(y, u["reads"], left=rest, height=0.72, color="#2a6f7d", edgecolor="#777777", lw=0.4, label="bank reads" if y == 0 else None)
        e.text(u["total"] + 0.15, y, f"{u['total']:.1f}", ha="left", va="center", fontsize=S.FS)
    e.set_yticks(range(len(fit)), [LABEL[n] for n in fit])
    e.invert_yaxis()
    e.set(xlim=(0, 13), xlabel="Energy per inference (µJ)")
    e.set_xticks([0, 4, 8, 12])
    h, lab = e.get_legend_handles_labels()
    fig.legend(h, lab, loc="outside lower right", ncols=2, frameon=False, fontsize=S.FS, handlelength=1.2, columnspacing=1.0)
    S.panel_title(e, "(b) Energy in the final circuit")
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"placements.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])
    print("placements:", "; ".join(f"{n} {q[n]['energy_uJ']['total']:.2f} uJ" for n in fit))


if __name__ == "__main__":
    main()
