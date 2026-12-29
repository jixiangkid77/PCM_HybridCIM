#!/usr/bin/env python3
"""Core figures of the drift law and of the path that its placements need, drawn from the stored results. One colour for each way to
choose the protected weights in all figures.

  law_overview      the law, a placement that it gives (hr10 of E42.1) and the path
  law_test          the curve, and cases outside the fit from the harm and from the Fisher score alone (E42 to E42.3)
  law_need          smallest budget, and a limit of a tenth per layer (E32, E33)
  law_harm          harm of the layers of ResNet-50, and loss against time (E42)
  law_reads         loss against the share of the reads (E40, E42.1)
  law_converters    converters of 5, 6 and 8 bits (E43, E44)
  law_placements    thirteen placements on the accelerator (E39)
  law_accelerator   loss against the energy of the exact path (E43)
  law_wider_arrays  banks, logic and energy for 25 to 256 rows (E41)

usage: python3 scripts/figures/core/law.py --out figures/core [name ...]
"""
import argparse
import json
import math
import os
import re
import sys

import numpy as np

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path[:0] = [REPO + "/scripts/figures/short", REPO + "/scripts/e42"]
import short_style as S
import e42_common as C
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch
OUT = "figures/core"
LA, GM, HB, HR, GREY, RUST, INK = "#1f5a9e", "#d9982b", "#3b8f7a", "#7a4f9a", "#8a8a8a", "#b5643b", S.INK
J = lambda *p: json.load(open(os.path.join(REPO, *p)))
TICKS = ([0.1, 1, 10, 100], ["0.1", "1", "10", "100"])
plt.rcParams.update({"legend.fontsize": S.FS})


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".pdf"), metadata={"Creator": None, "Producer": None, "CreationDate": None})
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=300, metadata={"Software": None})
    plt.close(fig)


def law():
    H, F, E = J("reports/e42/harm_resnet50.json"), J("scripts/colab/e42_1/e42_1_frozen.json"), J("reports/e42_1/analysis/e42_1_law.json")
    left = {k: {al: sum(x[k].values()) for al, x in H["placements"].items()} for k in ("harm", "weight_power")}
    SC = J("reports/e42/scores.json")
    left["harm"].update(F["resnet50"]["sum_h"])
    left["weight_power"].update({al: v for al, v in E["sums"]["resnet50"]["weight_power"].items() if al[0] == "h"})
    dense = {"harm": F["densenet121"]["sum_h"], "weight_power": E["sums"]["densenet121"]["weight_power"]}
    cell = lambda k: [r for r in C.measured(k) if r["draw"] == "c" and r["loop"] == "closed"]
    old, e401, dn = cell("e32") + cell("e40"), cell("e40_1"), C.measured("densenet121")
    lw = [r for r in C.measured("resnet50") if r["alloc"][0] == "h"]
    d = lambda rs, h: np.array([C.strength(r["s"]) * h[r["alloc"]] for r in rs]); y = lambda rs: np.array([r["loss"] for r in rs])
    top = E["densenet121"]["top"]
    q = C.fit(d(old, left["harm"]), y(old), one=True)
    left["fisher"], dense["fisher"] = SC["left"]["resnet50"]["fisher"], SC["left"]["densenet121"]["fisher"]; qf = (SC["fisher"]["c"], 1.0)
    new = e401 + lw
    w, wd = C.fit(d(new, left["weight_power"]), y(new), one=True), C.fit(d(dn, dense["weight_power"]), y(dn), top, one=True)
    groups = (("ResNet-50, new placements", new, LA, "o", left, C.L_RESNET, w), ("DenseNet-121", dn, RUST, "D", dense, top, wd))
    fig, ax = plt.subplots(1, 3, figsize=(S.COL2, 2.75), layout="constrained"); low = 0.05
    ax[0].plot(d(old, left["harm"]), np.maximum(y(old), low), "o", ms=3.4, mfc="white", mec="#808080", mew=0.7, label="ResNet-50, used for the constant")
    ibm = J("reports/e42/levels.json")["cases"]
    ax[0].plot([r["D"] for r in ibm], [max(r["loss"], low) for r in ibm], "P", ms=5, color=GM, mec="white", mew=0.4, label="ResNet-50, statistics of a PCM device")
    for lab, rs, col, mk, h, L, cw in groups:
        ax[0].plot(d(rs, h["harm"]), np.maximum(y(rs), low), mk, ms=4, color=col, mec="white", mew=0.4)
        for p, key, c in ((ax[1], "harm", q), (ax[2], "fisher", qf)):
            v, e, x = y(rs), 2.776 * np.array([r["se"] for r in rs]), C.curve(d(rs, h[key]), *c, L)
            p.errorbar(np.maximum(x, 0.06), np.maximum(v, low), yerr=[np.maximum(v, low) - np.maximum(v - e, low), e], fmt=mk, ms=4.2, color=col, mec="white", mew=0.4, elinewidth=0.7, label=lab)
            r = C.score(x, v); print("law", lab, key, r["n"], r["n10"], "rank %.3f rms10 %.4f max %.2f" % (r["rank"], r["rms10"], r["max10"]), {k: v2 for k, v2 in r.items() if "above" in k})
    cnt = {"resnet50": {}, "densenet121": {}}
    P = J("scripts/colab/e42_1/e42_1_frozen.json"); ST40, ST401 = J("reports/e40/e40_stat.json"), J("reports/e40_1/e40_1_stat.json")
    fr = lambda al: 1 - float(re.search(r"\d+$", al).group()) / 100 if re.search(r"\d+$", al) else 1.0
    for lab, rs, L in (("ResNet-50", new, C.L_RESNET), ("DenseNet-121", dn, top)):
        dd = np.array([C.strength(r["s"]) * fr(r["alloc"]) for r in rs]); c = C.fit(dd, y(rs), L, one=True); r = C.score(C.curve(dd, *c, L), y(rs)); print("number of weights", lab, "rank %.3f rms10 %.2f" % (r["rank"], r["rms10"]))
    x = np.geomspace(3e-4, 40, 300)
    ax[0].plot(x, C.curve(x, *q), "-", color=INK, lw=1.1, zorder=0)
    ax[0].set(xscale="log", yscale="log", xlim=(4e-4, 40), ylim=(0.04, 130), xlabel="Output shift $D$", ylabel="Accuracy lost to drift (points)")
    ax[0].set_xticks([1e-3, 1e-2, 0.1, 1, 10], ["0.001", "0.01", "0.1", "1", "10"])
    for p in ax[1:]:
        p.plot([low, 100], [low, 100], "-", color=INK, lw=0.9, zorder=0)
        p.set(xscale="log", yscale="log", xlim=(0.05, 100), ylim=(0.04, 130), xlabel="Predicted loss (points)"); p.set_xticks(*TICKS)
    ax[1].set_ylabel("Measured loss (points)")
    for p in ax: p.set_yticks(*TICKS); p.minorticks_off()
    for p, t in zip(ax, ("(a) One curve, one constant", "(b) New cases, harm", "(c) New cases, score alone")): S.panel_title(p, t)
    hd, lb = ax[1].get_legend_handles_labels(); h0, l0 = ax[0].get_legend_handles_labels()
    fig.legend(h0 + hd, l0 + lb, loc="outside lower center", ncols=2, frameon=False, columnspacing=1.6, handlelength=1.2)
    save(fig, "law_test"); print("c = %.4f" % q[0], len(old))

    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 2.65), layout="constrained", width_ratios=(1.25, 1))
    LY = list(H["layers"]); ha, h5 = np.array([H["layers"][p]["harm"] for p in LY]), np.array([H["placements"]["la5"]["harm"][p] for p in LY]); n, fl = np.arange(1, len(LY) + 1), 0.002
    ax[0].vlines(n, np.maximum(h5, fl), ha, color="#c3d3e6", lw=1.1, zorder=1)
    ax[0].plot(n, ha, "o", ms=4, mfc="white", mec=LA, mew=0.9, label="nothing protected"); ok = h5 >= fl
    ax[0].plot(n[ok], h5[ok], "o", ms=4, color=LA, label="5% protected, layer-aware"); ax[0].plot(n[~ok], np.full((~ok).sum(), fl), "v", ms=4, color="#808080", label="below 0.002")
    ax[0].set(yscale="log", ylim=(0.0014, 200), xlim=(-1, 56), xlabel="Layer of ResNet-50, from input to output", ylabel="Harm of the layer")
    ax[0].set_yticks([0.01, 0.1, 1, 10], ["0.01", "0.1", "1", "10"])
    ax[0].annotate(f"first layer: {100 * ha[0] / ha.sum():.0f}% of the harm", (1.7, ha[0]), (5, 10), va="center", fontsize=S.FS, arrowprops=dict(arrowstyle="-", lw=0.6, color="#808080"))
    ax[0].legend(loc="upper right", ncols=2, frameon=False, columnspacing=0.8, borderaxespad=0.2)
    t = np.geomspace(2, 3.2e8, 200)
    for al, col, lab in (("none", INK, "none"), ("la5", LA, "5%"), ("la10", HB, "10%"), ("la20", RUST, "20%")):
        ax[1].plot(t, C.curve(C.strength(0.016 * np.log(t)) * left["harm"][al], *q), "-", color=col, lw=1.3)
        for r in old:
            if r["alloc"] == al and r["s"] <= 0.016 * np.log(3.2e8):
                ax[1].plot(np.exp(r["s"] / 0.016), max(r["loss"], low), "o", ms=4, mec=col, mew=0.9, mfc=col if abs(r["sd"] - 0.016) < 1e-9 else "white")
        ax[1].text(5e8, float(C.curve(C.strength(0.016 * np.log(3.2e8)) * left["harm"][al], *q)) * {"la10": 0.93, "la20": 0.66, "la5": 1.15}.get(al, 1), lab, color=col, va="center", fontsize=S.FS)
    for full, lab in ((True, "simulated at this spread"), (False, "other spreads, equal $s$")): ax[1].plot([], [], "o", ms=4, mec="#555555", mew=0.9, mfc="#555555" if full else "white", label=lab)
    ax[1].legend(loc="upper left", frameon=False, handletextpad=0.3, borderaxespad=0.2)
    ax[1].axhline(1, color="#808080", lw=0.7, ls=(0, (4, 3)), zorder=0)
    ax[1].set(xscale="log", yscale="log", xlim=(1.5, 3e10), ylim=(0.04, 900), xlabel="Time after programming", ylabel="Accuracy lost to drift (points)")
    ax[1].set_xticks([60, 86400, 3.156e7], ["1 min", "1 day", "1 year"]); ax[1].set_yticks(*TICKS); ax[1].minorticks_off()
    S.panel_title(ax[0], "(a) Harm of the layers"); S.panel_title(ax[1], "(b) Protection buys time")
    save(fig, "law_harm")


def need():
    d = J("reports/analysis/layer_limit.json")
    fig, (p, q) = plt.subplots(1, 2, figsize=(S.COL2, 2.6), layout="constrained")
    lev = {5: 0, 10: 1, 20: 2, 30: 3, 50: 4, 60: 5}
    # smallest budget whose interval lies within one point (Table of the budgets, per cell, closed loop): s, layer-aware, uniform
    T = [(0.004, 1e6, 5, 5), (0.008, 1e6, 5, 20), (0.012, 1e6, 5, 50), (0.016, 1e6, 20, 50), (0.02, 1e6, 30, 50), (0.03, 1e6, 50, 60), (0.045, 1e6, 60, 60), (0.008, 3e7, 5, 30), (0.016, 3e7, 30, 50), (0.03, 3e7, 60, 60)]
    for k, col, mk, lab, dy in ((3, GREY, "s", "same share of every layer", 0.06), (2, LA, "o", "layer-aware", -0.06)):
        z = sorted((r[0] * math.log(r[1]), lev[r[k]], r[1]) for r in T)
        p.step([a for a, _, _ in z], [b + dy for _, b, _ in z], where="mid", color=col, lw=1.2, ls="-" if k == 2 else (0, (4, 2)), zorder=1)
        for a, b, t in z: p.plot(a, b + dy, mk, ms=5, color=col, mfc=col if t == 1e6 else "white", mew=1, zorder=3)
        p.plot([], [], mk, ms=5, color=col, label=lab)
    p.plot([], [], "o", ms=5, mfc="white", mec="#555555", mew=1, label=r"hollow: $3\times10^7$ s")
    p.set(xlim=(0, 0.66), ylim=(-0.4, 5.5), xlabel=r"$s=\sigma\,\ln(t/t_0)$", ylabel="Smallest budget (% of the weights)"); p.yaxis.labelpad = 6; p.tick_params(axis="y", pad=2)
    p.set_yticks(range(6), ["5", "10", "20", "30", "50", ">50"]); S.grid(p, axis="y")
    p.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="none", framealpha=1, handletextpad=0.3)
    pts = []
    for r in d["drift_loss"]:
        m = re.fullmatch(r"g0\.049-([\d.]+)-c-cl", r["model"])
        if m: pts.append((float(m.group(1)) * math.log(r["t"]), r["contrasts"]))
    pts.sort(key=lambda x: x[0])
    for n, col, mk, ls, lab in (("u10", GREY, "s", (0, (4, 2)), "10% of every layer"), ("la5", LA, "o", "-", "5% of the network, layer-aware")):
        x, y = [s for s, _ in pts], [c[n]["mean"] for _, c in pts]; e = [[c[n]["mean"] - c[n]["ci"][0] for _, c in pts], [c[n]["ci"][1] - c[n]["mean"] for _, c in pts]]
        q.errorbar(x, y, yerr=e, color=col, marker=mk, ms=4.6, lw=1.3, ls=ls, capsize=2, elinewidth=0.8, label=lab)
    q.set(xlim=(0, 0.66), ylim=(-1, 60), xlabel=r"$s=\sigma\,\ln(t/t_0)$", ylabel="Accuracy lost to drift (points)"); q.legend(loc="upper left", frameon=False, labelspacing=0.5); S.grid(q, axis="y")
    S.panel_title(p, "(a) How much: loss within one point"); S.panel_title(q, "(b) Where: a limit per layer is not enough")
    save(fig, "law_need")


def reads():
    F = J("scripts/colab/e42_1/e42_1_frozen.json")
    ST = {"la": ("layer-aware", LA, "o"), "gm": ("largest weights of the network", GM, "D"), "hb": ("least harm", HB, "^"), "hr": ("least harm with a price per read", HR, "s"), "u": ("a tenth of every layer", GREY, "v"), "hl": ("whole layers of most harm", RUST, "X")}
    fig, ax = plt.subplots(1, 2, figsize=(S.COL2, 2.9), layout="constrained")
    for p, net, rows in ((ax[0], "resnet50", C.measured("e40") + C.measured("resnet50")), (ax[1], "densenet121", C.measured("densenet121"))):
        at = {r["alloc"]: r for r in rows if r["draw"] == "c" and (r["sd"], r["t"]) == (0.03, 1e6)}
        for k, (lab, col, mk) in ST.items():
            nm = [f"{k}{b}" for b in (5, 10, 20) if f"{k}{b}" in at and f"{k}{b}" in F[net]["read_share"]]
            if nm: p.errorbar([100 * F[net]["read_share"][n] for n in nm], [at[n]["loss"] for n in nm], yerr=[2.776 * at[n]["se"] for n in nm], color=col, marker=mk, ms=5.4, lw=1.3, capsize=1.8, elinewidth=0.8, mec="white", mew=0.5, label=lab)
        p.set(xlim=(0, 50), xlabel="Protected share of the weight reads (%)"); S.grid(p, axis="y")
    ax[0].set(ylim=(0, 9), ylabel="Accuracy lost to drift (points)"); ax[1].set(ylim=(0, 45), ylabel="Accuracy lost to drift (points)")
    for n, dx, dy in (("la5", 1.0, 0.35), ("la10", 1.0, 0.3), ("la20", -0.6, 0.75)):
        b = {"la5": "5%", "la10": "10%", "la20": "20%"}[n]; at = {r["alloc"]: r for r in C.measured("e40") if r["draw"] == "c" and (r["sd"], r["t"]) == (0.03, 1e6)}
        ax[0].text(100 * F["resnet50"]["read_share"][n] + dx, at[n]["loss"] + dy, b, color=LA, fontsize=S.FS)
    S.panel_title(ax[0], "(a) ResNet-50"); S.panel_title(ax[1], "(b) DenseNet-121")
    h = {l: x for p in ax for x, l in zip(*p.get_legend_handles_labels())}
    fig.legend(h.values(), h.keys(), loc="outside lower center", ncols=3, frameon=False, columnspacing=1.4, handlelength=2)
    save(fig, "law_reads")


def placements():
    LABEL = {"none": "no weight", "each": "one or more per entry", "un5": "5% of every layer", "rnd5": "5%, random places", "eight": "eight neurons", "chan": "whole channels", "la5": "5%, layer-aware", "conv": "two whole layers", "un20": "20% of every layer", "la20": "20%, layer-aware", "un50": "50% of every layer", "la50": "50%, layer-aware", "all": "every weight"}
    ROWS = ["#f1efe8", "#cfe0e4", "#8fb8c1", "#4d8794", "#1d5563"]; d = J("reports/e39/e39_summary.json"); q = {n: d["allocations"][n]["A"] for n in LABEL}
    fig, (p, e) = plt.subplots(1, 2, figsize=(S.COL2, 3.0), layout="constrained", gridspec_kw={"width_ratios": [1.25, 1]}); names = list(LABEL)
    for y, n in enumerate(names):
        x0, tot = 0.0, sum(q[n]["rows"])
        for r, v in enumerate(q[n]["rows"]): p.barh(y, 100 * v / tot, left=x0, height=0.74, color=ROWS[r], edgecolor="#777777", lw=0.4); x0 += 100 * v / tot
    p.set_yticks(range(len(names)), [LABEL[n] for n in names]); p.invert_yaxis(); p.set(xlim=(0, 100), xlabel="Steps of an inference (%)"); p.axhline(7.5, color="#333333", lw=0.8, ls=(0, (4, 2)))
    for y, t in ((3.5, "routed circuit"), (10, "wider fields")): p.text(1.015, y, t, transform=p.get_yaxis_transform(), rotation=270, ha="left", va="center", fontsize=S.FS)
    h = [Rectangle((0, 0), 1, 1, fc=c, ec="#777777", lw=0.4) for c in ROWS]
    fig.legend(h, ["0", "1", "2", "3", "4 rows of the banks per step"], loc="outside lower left", ncols=5, frameon=False, handlelength=1.2, columnspacing=1.0)
    fit = [n for n in names if "energy_uJ" in q[n]]
    for y, n in enumerate(fit):
        u = q[n]["energy_uJ"]; rest = u["logic"] + u["rom"] + u["static"]
        e.barh(y, rest, height=0.74, color="#e0a83a", edgecolor="#777777", lw=0.4, label="logic, ROM, static" if y == 0 else None); e.barh(y, u["reads"], left=rest, height=0.74, color="#2a6f7d", edgecolor="#777777", lw=0.4, label="bank reads" if y == 0 else None)
        e.text(u["total"] + 0.15, y, f"{u['total']:.1f}", ha="left", va="center", fontsize=S.FS)
    e.set_yticks(range(len(fit)), [LABEL[n] for n in fit]); e.invert_yaxis(); e.set(xlim=(0, 13), xlabel="Energy per inference (µJ)"); e.set_xticks([0, 4, 8, 12])
    h, lab = e.get_legend_handles_labels(); fig.legend(h, lab, loc="outside lower right", ncols=2, frameon=False, handlelength=1.2, columnspacing=1.0)
    S.panel_title(p, "(a) Every placement takes 617,573 cycles"); S.panel_title(e, "(b) Energy follows the reads")
    save(fig, "law_placements")


def wider():
    DARK, MID = "#1d5563", "#8fb8c1"; K = (25, 64, 128, 256)
    PATH = {25: "path_k25_m8_net", 64: "path_k64_m16_net_gaps", 128: "path_k128_m32_net_gaps", 256: "path_k256_m64_net_gaps"}; FULL = {25: "full_k25_m8", 64: "full_k64_m16", 128: "full_k128_m32", 256: "full_k256_m64"}
    d, b = J("reports/e41/e41_summary.json"), J("reports/e41/e41_banks.json")
    fig, (p, q, e) = plt.subplots(1, 3, figsize=(S.COL2, 3.0), layout="constrained", gridspec_kw={"width_ratios": [0.85, 0.95, 1.45]})
    p.plot(K, [b["dense"]["9"][str(k)][0] for k in K], color=GM, marker="s", ms=4.4, lw=1.3, ls=(0, (4, 2)), label="without gaps"); p.plot(K, [b["digital"]["9"][str(k)][0] for k in K], color=DARK, marker="o", ms=4.4, lw=1.3, label="with gaps")
    p.set_xscale("log", base=2); p.set_yscale("log", base=2); p.set_xticks(K, [str(k) for k in K]); p.set_yticks([8, 16, 32, 64], ["8", "16", "32", "64"]); p.minorticks_off(); p.set(xlabel="Rows of the array", ylabel="Banks for any placement", xlim=(21, 305), ylim=(5.5, 118)); p.legend(loc="upper left", frameon=False)
    w = 0.38
    for i, k in enumerate(K):
        for s, n in ((-1, PATH[k]), (1, FULL[k])):
            r = d["logic"][n]; m, o = r["products_um2"] / 1e6, r["rest_um2"] / 1e6
            q.bar(i + s * w / 2, m, w, color=DARK if s < 0 else "white", edgecolor=DARK, lw=0.7, hatch=None if s < 0 else "////"); q.bar(i + s * w / 2, o, w, bottom=m, color=MID if s < 0 else "white", edgecolor=DARK, lw=0.7)
    R = Rectangle
    q.legend([R((0, 0), 1, 1, fc=DARK, ec=DARK), R((0, 0), 1, 1, fc=MID, ec=DARK), R((0, 0), 1, 1, fc="white", ec=DARK, hatch="////"), R((0, 0), 1, 1, fc="white", ec=DARK)], ["path, products", "path, rest", "digital, products", "digital, rest"], loc="upper left", frameon=False, handlelength=1.1, labelspacing=0.25, borderaxespad=0.2)
    q.set_xticks(range(4), [str(k) for k in K]); q.set(xlabel="Rows of the array", ylabel="Logic area (mm²)", ylim=(0, 0.8), yticks=[0, 0.2, 0.4, 0.6])
    kinds = (("dense8", "8 bit,\n1,600 deep"), ("dense64", "64 bit,\n1,600 deep"), ("fast64", "64 bit,\n128 deep"))
    bars = (("la5", LA, "5%, layer-aware"), ("hr5", HR, "5%, half of the reads"), ("la20", "#9db7d6", "20%, layer-aware"), ("hr20", "#c3aed3", "20%, half of the reads"), ("digital", "white", "all weights digital"))
    get = lambda k, al: (d["law"] if f"128/{k}/{al}" in d["law"] else d["against"])[f"128/{k}/{al}"]
    for i, (k, _) in enumerate(kinds):
        for j, (al, col, _) in enumerate(bars):
            r = get(k, al); y = r["pJ" if al == "digital" else "path_pJ"] / 1e3
            e.bar(i + (j - 2) * 0.17, y, 0.17, color=col, edgecolor="#777777" if j < 4 else DARK, lw=0.6, hatch="////" if j == 4 else None); e.text(i + (j - 2) * 0.17, y + 0.08, f"{y:.1f}", ha="center", va="bottom", fontsize=S.FS_SMALL)
    e.set_xticks(range(3), [n for _, n in kinds]); e.set(ylabel="Energy per conversion (nJ)", ylim=(0, 11.2), yticks=[0, 2, 4, 6], xlim=(-0.55, 2.55), xlabel="Words of the memory, both sides")
    e.legend([R((0, 0), 1, 1, fc=c, ec="#777777" if i < 4 else DARK, hatch="////" if i == 4 else None) for i, (_, c, _) in enumerate(bars)], [n for _, _, n in bars], loc="upper right", ncols=1, frameon=False, handlelength=1.1, bbox_to_anchor=(1.01, 1.0), labelspacing=0.2)
    for x, t in ((p, "(a) Banks"), (q, "(b) Logic area"), (e, "(c) Energy, 128 rows")): S.panel_title(x, t)
    save(fig, "law_wider_arrays")


def accelerator():
    R = J("reports/e43/e43_summary.json")
    ST = {"gm5": ("largest weights", GM, "D"), "la5": ("layer-aware", LA, "o"), "hb5": ("least harm", HB, "^"), "hr5": ("with a price per read", HR, "s")}
    fig, p0 = plt.subplots(figsize=(S.COL1, 2.95), layout="constrained")
    for M, fill in (("A", True), ("B", False)):
        for p, (_, col, mk) in ST.items():
            m, lo, hi, _ = R["loss"][f"{M} {p} cell 0.03 5 set"]; x = R["energy_uJ"][f"{M} {p}"]["total"]
            p0.errorbar(x, m, yerr=[[m - lo], [hi - m]], fmt=mk, ms=6.2, color=col, mfc=col if fill else "white", mew=1.2, capsize=2, lw=1, zorder=3)
        a, b = (R["energy_uJ"][f"{M} {p}"]["total"] for p in ("la5", "hr5")); ya, yb = (R["loss"][f"{M} {p} cell 0.03 5 set"][0] for p in ("la5", "hr5"))
        p0.annotate("", (b + 0.3, yb), (a - 0.3, ya), arrowprops=dict(arrowstyle="->", color="#777777", lw=1)); p0.text(a + 0.3, ya + 0.14, f"Model {M}", fontsize=S.FS)
    p0.set(xlim=(3, 11), ylim=(0, 2.7), xlabel="Energy of the exact path per inference (µJ)", ylabel="Accuracy lost to drift (points)"); S.grid(p0, axis="y")
    for lab, col, mk in ST.values(): p0.plot([], [], mk, ms=6, color=col, label=lab)
    fig.legend(*p0.get_legend_handles_labels(), loc="outside lower center", ncols=2, frameon=False, columnspacing=1.2, handletextpad=0.3)
    save(fig, "law_accelerator")


def converters():
    PL = {"la10": ("layer-aware", LA, "o"), "hr10": ("with a price per read", HR, "s")}; COST = {"f5": "5 bits\nfixed", "f8": "8 bits\nfixed", "s5": "5 bits\nset", "s6": "6 bits\nset"}; LOSS = {"ideal": "ideal", "s6": "6 bits\nset", "s5": "5 bits\nset"}
    R, N = J("reports/e44/analysis/e44_summary.json"), J("reports/e43/e43_summary.json"); fig, (z, a0, a1) = plt.subplots(1, 3, figsize=(S.COL2, 2.75), layout="constrained", width_ratios=(1.05, 1, 0.85))
    ax = (a0, a1); NM = {"none": ("none", INK), "un5": ("equal\nshares", GREY), "gm5": ("largest\nweights", GM), "la5": ("layer-\naware", LA), "hr5": ("price\nper read", HR)}
    for i, (p, (_, col)) in enumerate(NM.items()):
        for k, M in enumerate("AB"):
            x = i - 0.15 + 0.3 * k; hi, lo = N["accuracy"][f"{M} cost 5"][p], N["accuracy"][f"{M} cost 5 set"][p]
            z.plot([x, x], [lo, hi], color=col, lw=1, alpha=0.5, zorder=1); z.plot(x, hi, "_", ms=8, mew=2, color=col, zorder=2); z.plot(x, lo, "o", ms=4.4, color=col, mfc=col if M == "A" else "white", mew=1.1, zorder=3)
    z.set(xticks=range(len(NM)), yscale="symlog", ylim=(-0.4, 260), xlim=(-0.5, 4.5), ylabel="Lost to the converter (points)"); z.set_xticklabels([v[0] for v in NM.values()], fontsize=S.FS_SMALL); z.set_yticks([0, 1, 3, 10, 30], ["0", "1", "3", "10", "30"]); z.yaxis.set_minor_locator(plt.NullLocator()); S.grid(z, axis="y")
    z.plot([], [], "_", ms=8, mew=2, color="#555555", label="fixed full scale"); z.plot([], [], "o", ms=4.4, color="#555555", label="set after programming"); z.legend(loc="upper right", frameon=False, borderaxespad=0.2, handletextpad=0.4)
    for k, (p, (name, col, mk)) in enumerate(PL.items()):
        for i, c in enumerate(COST):
            d = R["cost"][f"{p} {c}"]; m, (lo, hi) = d["mean"], d["ci"]; ax[0].errorbar(i - 0.14 + 0.28 * k, m, yerr=[[m - lo], [hi - m]], fmt=mk, ms=5.6, color=col, mfc="white" if d["n"] == 1 else col, mew=1.2, capsize=2.2, lw=1.1, zorder=3)
        for i, c in enumerate(LOSS):
            d, x = R["drift"][f"{p} {c}"], i - 0.18 + 0.36 * k; m, (lo, hi) = d["loss"], d["ci"]
            ax[1].plot([x - 0.14, x + 0.14], [d["law"]] * 2, color=col, lw=2.4, alpha=0.45, solid_capstyle="butt", zorder=2); ax[1].errorbar(x, m, yerr=[[m - lo], [hi - m]], fmt=mk, ms=5.6, color=col, capsize=2.2, lw=1.1, zorder=3)
        ax[1].plot([], [], mk, ms=6, color=col, label=name)
    ax[0].plot([], [], "o", ms=6, mfc="white", mec="#555555", mew=1.2, label="one seed"); ax[1].plot([], [], color="#777777", lw=2.4, alpha=0.6, label="prediction of the law"); ax[0].axhline(0, color="#999999", lw=0.7, zorder=1)
    ax[0].set(xticks=range(4), xticklabels=COST.values(), xlim=(-0.5, 3.5), ylim=(-2, 21), ylabel="Lost to the converter (points)"); ax[1].set(xticks=range(3), xticklabels=LOSS.values(), xlim=(-0.5, 2.5), ylim=(0, 5), ylabel="Lost to drift (points)")
    for p in ax: S.grid(p, axis="y")
    S.panel_title(z, "(a) LeNet-5, 5 bits, no drift"); S.panel_title(ax[0], "(b) ResNet-50, no drift"); S.panel_title(ax[1], "(c) ResNet-50, drift")
    h0, h1 = ax[0].get_legend_handles_labels(), ax[1].get_legend_handles_labels(); fig.legend(h1[0][:2] + h0[0] + h1[0][2:], h1[1][:2] + h0[1] + h1[1][2:], loc="outside lower center", ncols=4, frameon=False, columnspacing=1.4, handletextpad=0.4)
    save(fig, "law_converters")


def overview():
    F = J("scripts/colab/e42_1/e42_1_frozen.json"); H = J("reports/e42/harm_resnet50.json"); LY = list(H["layers"])
    import zlib
    size = {p: H["layers"][p].get("weights") or H["layers"][p].get("n") for p in LY}
    share = [100 * F["resnet50"]["counts"]["hr10"][p] / size[p] for p in LY]
    fig = plt.figure(figsize=(S.COL2, 2.75)); W, Ht = S.COL2, 2.75
    a = fig.add_axes([0, 0, 1, 1]); a.set(xlim=(0, W), ylim=(0, Ht)); a.axis("off")
    PU_E, PU_F, TE_E, TE_F, GO_E, GO_F = HR, "#eee7f4", S.T_EDGE, S.T_FILL, "#a8741a", "#fbf0dc"
    T = lambda x, y, t, **k: a.text(x, y, t, **{"fontsize": S.FS, "ha": "center", "va": "center", **k})
    T(0.04, 2.63, "(a) The law", ha="left", fontweight="bold")
    S.box(a, 0.86, 2.17, 1.62, 0.5, "strength $V$\ndevice and time", GO_E, GO_F); S.box(a, 0.86, 1.40, 1.62, 0.5, "harm $H$\nnetwork and placement", PU_E, PU_F)
    T(0.86, 1.785, "×", fontsize=11)
    S.box(a, 0.86, 0.72, 1.62, 0.36, "output shift  $D=V\\,H$", "#555555", "white"); S.arrow(a, 0.86, 1.14, 0.86, 0.91)
    S.box(a, 0.86, 0.17, 1.62, 0.28, "mean accuracy loss", "#555555", "white"); S.arrow(a, 0.86, 0.53, 0.86, 0.32); T(0.93, 0.425, "one constant $C$", ha="left")
    a.plot([1.82, 1.82], [0.05, 2.7], color="#bbbbbb", lw=0.6); a.plot([4.02, 4.02], [0.05, 2.7], color="#bbbbbb", lw=0.6)
    T(1.92, 2.63, "(b) The placement it gives", ha="left", fontweight="bold")
    b = fig.add_axes([2.36 / W, 0.42 / Ht, 1.56 / W, 1.55 / Ht])
    b.bar(range(1, len(LY) + 1), share, width=1.0, color=HR, lw=0); b.axhline(10, color="#444444", lw=0.9, ls=(0, (4, 2)))
    b.set(xlim=(0.3, len(LY) + 0.7), ylim=(0, 100), xlabel="Layer of ResNet-50", ylabel="Protected share (%)"); b.set_xticks([1, 20, 40]); b.set_yticks([0, 10, 50, 100])
    T(2.98, 2.30, "protect weight $i$ if  $h_i-\\lambda u_i$  is above\na threshold ($u_i$: reads per inference)", fontsize=S.FS_SMALL + 0.3)
    for sp in ("top", "right"): b.spines[sp].set_visible(False)
    print("overview: share of the layers of hr10 above a tenth:", sum(x > 10 for x in share), "largest %.0f" % max(share))
    T(4.12, 2.63, "(c) The path for any placement", ha="left", fontweight="bold")
    x0, y0, dx = 4.42, 1.42, 0.2
    a.add_patch(FancyBboxPatch((4.16, 1.18), 1.18, 1.18, boxstyle="round,pad=0,rounding_size=0.05", ec=S.P_EDGE, fc="#f7f2fa", lw=0.8))
    gone = {(0, 3), (1, 1), (2, 1), (3, 2), (3, 0)}
    for i in range(4):
        a.plot([x0 - 0.14, x0 + 3 * dx + 0.1], [y0 + 0.18 * i + 0.1] * 2, color="#999999", lw=0.6, zorder=1); a.plot([x0 + dx * i] * 2, [y0 - 0.02, y0 + 0.72], color="#999999", lw=0.6, zorder=1)
        for j in range(4): a.add_patch(Circle((x0 + dx * j, y0 + 0.18 * i + 0.1), 0.052, ec=S.P_EDGE if (i, j) not in gone else LA, fc="#b896cf" if (i, j) not in gone else "white", lw=0.9, ls="-" if (i, j) not in gone else (0, (1.5, 1)), zorder=3))
    T(4.75, 2.25, "PCM crossbar"); T(4.75, 1.27, "protected cells empty", fontsize=S.FS_SMALL, color=LA)
    S.box(a, 6.02, 1.75, 0.78, 0.42, "converter\n9 cycles", S.P_EDGE, S.P_FILL); S.arrow(a, 5.34, 1.75, 5.63, 1.75)
    S.box(a, 4.48, 0.62, 0.66, 0.5, "map\n(ROM)", S.R_EDGE, S.R_FILL); S.box(a, 5.30, 0.62, 0.70, 0.5, "protected\nweights\n(SRAM)", TE_E, TE_F, fs=S.FS_SMALL + 0.3); S.box(a, 6.17, 0.62, 0.72, 0.5, "exact\nproducts", TE_E, TE_F)
    S.arrow(a, 4.81, 0.62, 4.95, 0.62); S.arrow(a, 5.65, 0.62, 5.81, 0.62)
    a.add_patch(Circle((6.86, 1.2), 0.13, ec=INK, fc="white", lw=0.9)); T(6.86, 1.2, "+", fontsize=11)
    a.plot([6.41, 6.86], [1.75, 1.75], color=INK, lw=0.9); S.arrow(a, 6.86, 1.75, 6.86, 1.33); a.plot([6.53, 6.86], [0.62, 0.62], color=INK, lw=0.9); S.arrow(a, 6.86, 0.62, 6.86, 1.07); S.arrow(a, 6.99, 1.2, 7.15, 1.2)
    T(5.60, 0.17, "every placement: same time, no limit per layer", fontsize=S.FS, color=S.T_EDGE)
    save(fig, "law_overview")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("names", nargs="*", default=["overview", "law", "need", "reads", "placements", "wider", "accelerator", "converters"])
    a = ap.parse_args()
    OUT = a.out
    os.makedirs(OUT, exist_ok=True)
    for f in a.names:
        globals()[f]()
