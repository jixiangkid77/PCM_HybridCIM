#!/usr/bin/env python3
"""The exact path for arrays of 25 to 256 rows, from reports/e41/e41_summary.json and reports/e41/e41_banks.json, one output
per conversion of nine cycles: (a) fewest banks for any placement, stored without and with gaps, the latter also the number of
multipliers for all weights, and banks (powers of two) that make the 5 % of largest magnitude wait at most 1 % of the time;
(b) logic of the path and of the digital computation of all weights, before placement; (c) energy per conversion of 118 weights, the mean of ResNet-50 in arrays of 128 rows: logic, reads
and, for the path, the map, with the same kind of memory on both sides. The array and its converter are in neither.

Usage: python3 scripts/figures/e41/wider_arrays.py --out figures/e41
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style as S  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

DARK, MID, GOLD, GREY = "#1d5563", "#8fb8c1", "#e0a83a", "#777777"
ROWS = (25, 64, 128, 256)
PATH = {25: "path_k25_m8_net", 64: "path_k64_m16_net_gaps", 128: "path_k128_m32_net_gaps", 256: "path_k256_m64_net_gaps"}
FULL = {25: "full_k25_m8", 64: "full_k64_m16", 128: "full_k128_m32", 256: "full_k256_m64"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="figures/e41")
    a = ap.parse_args()
    d = json.load(open(os.path.join(a.root, "reports", "e41", "e41_summary.json")))
    b = json.load(open(os.path.join(a.root, "reports", "e41", "e41_banks.json")))
    fig, (p, q, e) = plt.subplots(1, 3, figsize=(S.COL2, 2.85), layout="constrained", gridspec_kw={"width_ratios": [0.95, 0.95, 1.3]})

    x = list(ROWS)
    p.plot(x, [b["dense"]["9"][str(k)][0] for k in x], color=GOLD, marker="s", ms=4, lw=1.3, ls=(0, (4, 2)), label="any placement, no gaps")
    p.plot(x, [b["digital"]["9"][str(k)][0] for k in x], color=DARK, marker="o", ms=4, lw=1.3, label="any placement, with gaps")
    p.plot(x, [b["alloc"]["gm5"]["T9"][str(k)]["m_all"] for k in x], color=GREY, marker="^", ms=4, lw=1.0, ls=":", label="largest 5 %, waits ≤ 1 %")
    p.set_xscale("log", base=2)
    p.set_yscale("log", base=2)
    p.set_xticks(x, [str(k) for k in x])
    p.set_yticks([4, 8, 16, 32, 64], ["4", "8", "16", "32", "64"])
    p.minorticks_off()
    p.set(xlabel="Rows of the array", ylabel="Banks and multipliers", xlim=(21, 305), ylim=(2.9, 118))
    S.panel_title(p, "(a) Banks")

    w = 0.38
    for i, k in enumerate(x):
        for s, n in ((-1, PATH[k]), (1, FULL[k])):
            r = d["logic"][n]
            m, o = r["products_um2"] / 1e6, r["rest_um2"] / 1e6
            q.bar(i + s * w / 2, m, w, color=DARK if s < 0 else "white", edgecolor=DARK, lw=0.7, hatch=None if s < 0 else "////")
            q.bar(i + s * w / 2, o, w, bottom=m, color=MID if s < 0 else "white", edgecolor=DARK, lw=0.7)
    q.set_xticks(range(len(x)), [str(k) for k in x])
    q.set(xlabel="Rows of the array", ylabel="Logic (mm²)", ylim=(0, 0.66))
    S.panel_title(q, "(b) Logic area")

    kinds = (("dense8", "8 bit,\n1,600 deep"), ("dense64", "64 bit,\n1,600 deep"), ("fast64", "64 bit,\n128 deep"))
    bars = (("la5", GOLD, "path, 5 % layer-aware"), ("gm20", "#c9d9c0", "path, 20 % largest"), ("la20", "#7fa36b", "path, 20 % layer-aware"), ("digital", "white", "all digital"))
    for i, (k, _) in enumerate(kinds):
        for j, (al, col, _) in enumerate(bars):
            r = d["against"][f"128/{k}/{al}"]
            y = r["pJ" if al == "digital" else "path_pJ"] / 1e3
            e.bar(i + (j - 1.5) * 0.21, y, 0.21, color=col, edgecolor=GREY if j < 3 else DARK, lw=0.6, hatch="////" if j == 3 else None)
            if j in (0, 3):
                e.text(i + (j - 1.5) * 0.21, y + 0.09, f"{y:.1f}", ha="center", va="bottom", fontsize=S.FS)
    e.set_xticks(range(3), [n for _, n in kinds])
    e.set(ylabel="Energy per conversion (nJ)", ylim=(0, 6.6), xlim=(-0.55, 2.55), xlabel="Words of the memory, both sides")
    S.panel_title(e, "(c) Energy, 128 rows")

    R = plt.Rectangle
    h1 = p.get_legend_handles_labels()
    h2 = [R((0, 0), 1, 1, fc=DARK, ec=DARK), R((0, 0), 1, 1, fc=MID, ec=DARK), R((0, 0), 1, 1, fc="white", ec=DARK, hatch="////"), R((0, 0), 1, 1, fc="white", ec=DARK)]
    h3 = [R((0, 0), 1, 1, fc=c, ec=GREY if i < 3 else DARK, hatch="////" if i == 3 else None) for i, (_, c, _) in enumerate(bars)]
    kw = {"frameon": False, "fontsize": S.FS, "handlelength": 1.3, "borderaxespad": 0, "labelspacing": 0.3}
    p.legend(*h1, loc="upper left", bbox_to_anchor=(-0.22, -0.27), **{**kw, "handlelength": 2.2})
    q.legend(h2, ["path: products", "path: rest", "all digital: products", "all digital: rest"], loc="upper left", bbox_to_anchor=(-0.15, -0.27), **kw)
    e.legend(h3, [n for _, _, n in bars], loc="upper left", bbox_to_anchor=(-0.05, -0.37), ncols=1, **kw)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(a.out, f"wider_arrays.{ext}"), metadata={"pdf": {"Creator": None, "Producer": None, "CreationDate": None}, "png": {"Software": None}}[ext])
    print("wider_arrays:", "; ".join(f"K = {k}: path {d['logic'][PATH[k]]['total_um2'] / 1e6:.3f}, digital {d['logic'][FULL[k]]['total_um2'] / 1e6:.3f} mm2" for k in x))


if __name__ == "__main__":
    main()
