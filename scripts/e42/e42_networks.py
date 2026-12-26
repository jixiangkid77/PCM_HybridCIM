#!/usr/bin/env python3
"""The law on E42.1: DenseNet-121, and the placements that the law gives for ResNet-50.

scripts/colab/e42_1/e42_1_analyze.py makes the decisions A to E with the two constants that I had fixed before that run. This file
judges the form with one constant, loss = L (1 - exp(-c D)), by the rule of reports/e42/prediction_e42_1_one_constant.json: if one
constant passes A and its error below 10 points from the array without protection is not larger than that of two constants, the law
keeps one constant. I wrote this rule during the run. The first results of DenseNet-121 were stored by then, and I had not opened them.
The file adds the range above 10 points, the intervals of the seeds, the order within every drift model, simpler sums in the place of
the harm, and three comparisons of placements.

usage: python3 scripts/e42/e42_networks.py        (writes reports/e42_1/analysis/e42_1_law.txt and .json)
"""
import json
import os

import numpy as np
from scipy.stats import spearmanr

import e42_common as C

LOG = []
DIR = os.path.join(C.ROOT, "reports", "e42_1")


def say(x=""):
    LOG.append(x)
    print(x)


def line(tag, r):
    a = f"n {r['n_above']:2d}  rms {r['rms_above']:5.2f}  predicted/measured {r['ratio_above']:.2f}" if "n_above" in r else "none"
    say(f"  {tag:52s} n {r['n']:3d}  rank {r['rank']:.3f} | below 10 points: n {r['n10']:3d}  rms {r['rms10']:.2f}  bias {r['bias10']:+.2f}  max {r['max10']:.2f} | above: {a} | inside {r['inside']}/{r['n']}")
    return r


def sums(name, frozen):
    """What the placements of E42.1 leave in the arrays, by simpler measures: in every layer the largest weights are protected"""
    net = C.network(name)
    imc, _ = C.arrays(net)
    names, size = list(imc), {p: imc[p].w_orig.abs().reshape(imc[p].shape[0], -1).numpy().ravel() for p in imc}
    n, total = {p: size[p].size for p in names}, sum(x.size for x in size.values())
    counts = dict(frozen["counts"], none=dict.fromkeys(names, 0))
    if name == "densenet121":
        flat, edges = np.concatenate([size[p] for p in names]), np.cumsum([0] + [n[p] for p in names])
        for b in (5, 10, 20):
            k = int(round(b / 100 * total))
            counts[f"gm{b}"] = dict(zip(names, map(int, np.histogram(np.argpartition(flat, total - k)[total - k:], bins=edges)[0])))
        counts["u10"] = {p: round(.1 * n[p]) for p in names}
    left = {k: dict.fromkeys(counts, 0.0) for k in ("weights", "weight_power", "layer_share")}
    for p in names:
        order = np.argsort(-size[p], kind="stable")
        e = np.concatenate([[0], np.cumsum(C.CELL[C.codes(imc, p)].ravel()[order].astype(np.float64))])
        for a, c in counts.items():
            left["weights"][a] += n[p] - c[p]
            left["weight_power"][a] += (e[-1] - e[c[p]]) * imc[p].w_scale ** 2
            left["layer_share"][a] += (e[-1] - e[c[p]]) / e[-1] / len(names)
    return {k: {a: float(v) for a, v in x.items()} for k, x in left.items()}


def main():
    F = json.load(open(os.path.join(C.COLAB, "e42_1", "e42_1_frozen.json")))
    P = json.load(open(os.path.join(C.OUT, "prediction_e42_1_one_constant.json")))
    H, out = {k: F[k]["sum_h"] for k in C.NEW}, {}
    Y = lambda rs: np.array([r["loss"] for r in rs])
    D = lambda rs, h: np.array([C.strength(r["s"]) * h[r["alloc"]] for r in rs])
    test = lambda tag, pred, rs: line(tag, C.score(pred, Y(rs), [r["se"] for r in rs], [r["seeds"] for r in rs]))
    name = {v: k for k, v in C.MODELS.items()}

    dn = C.measured("densenet121")
    acc = [r["acc"] for r in map(json.loads, open(os.path.join(C.ROOT, C.NEW["densenet121"]))) if r["kind"] == "eval" and r["alloc"] == "none" and r["t"] == 1]
    top, h = 100 * float(np.mean(acc)) - 0.1, H["densenet121"]
    bare, rest = [r for r in dn if r["alloc"] == "none"], [r for r in dn if r["alloc"] != "none"]
    noise = lambda rs: float(np.sqrt(np.mean([r["se"] ** 2 for r in rs if r["loss"] < 10])))
    say(f"DenseNet-121: accuracy above chance at 1 s {top:.2f} points; standard error of the seeds below 10 points {noise(rest):.2f}")
    q, q1 = C.fit(D(bare, h), Y(bare), top), C.fit(D(bare, h), Y(bare), top, one=True)
    say(f"  constants from its array without protection: two c {q[0]:.4f}, p {q[1]:.4f}; one c {q1[0]:.4f}   (ResNet-50: two {F['c']:.4f}, {F['p']:.4f}; one {P['c_resnet50']:.4f})")
    out["densenet121"] = {"top": top, "two": q, "one": q1[0], "noise10": noise(rest),
                          "A": test("A  its own array without protection, two constants", C.curve(D(rest, h), *q, top), rest),
                          "A_one": test("A  the same, one constant", C.curve(D(rest, h), *q1, top), rest),
                          "B": test("B  constants of ResNet-50, two", C.curve(D(dn, h), F["c"], F["p"], top), dn),
                          "B_one": test("B  constant of ResNet-50, one", C.curve(D(dn, h), P["c_resnet50"], 1.0, top), dn)}
    a = out["densenet121"]["A_one"]
    keep = a["rank"] >= .95 and a["rms10"] <= 1 and a["rms10"] <= out["densenet121"]["A"]["rms10"]
    say(f"  rule: the law keeps {'one constant' if keep else 'two constants'}")
    out["one_constant"] = bool(keep)

    rn = [r for r in C.measured("resnet50") if r["alloc"] in P["predicted_loss_resnet50"] and r["alloc"][0] == "h"]
    say(f"\nResNet-50, placements of the law; standard error of the seeds {noise(rn):.2f}")
    out["resnet50"] = {"noise10": noise(rn), "C": test("C  prediction with two constants", [F["resnet50"]["predicted_loss"][r["alloc"]][name[r["sd"], r["t"]]] for r in rn], rn),
                       "C_one": test("C  prediction with one constant", [P["predicted_loss_resnet50"][r["alloc"]][name[r["sd"], r["t"]]] for r in rn], rn)}

    say("\nharm left against loss within one drift model, rank correlation")
    out["within"] = {}
    for tag, rs, hh in (("DenseNet-121, 9 placements", rest, h), ("ResNet-50, 6 placements of the law", rn, H["resnet50"])):
        w = {m: float(spearmanr(*zip(*[(hh[r["alloc"]], r["loss"]) for r in rs if (r["sd"], r["t"]) == v]))[0]) for m, v in C.MODELS.items()}
        out["within"][tag] = w
        say(f"  {tag}: " + ", ".join(f"{m} {v:.3f}" for m, v in w.items()))

    say("\nconstant of DenseNet-121 from other cases")
    small = [r for r in dn if r["loss"] < 10]
    out["densenet121"]["c_below_10"] = C.fit(D(small, h), Y(small), top, one=True)[0]
    say(f"  from its {len(small)} cases below 10 points: c {out['densenet121']['c_below_10']:.4f}; {sum(r['loss'] > 10 for r in bare)} of the {len(bare)} cases without protection lose more than 10 points")
    out["densenet121"]["B_one_L"] = test("constant and L of ResNet-50", C.curve(D(dn, h), P["c_resnet50"], 1.0, C.L_RESNET), dn)

    R50 = {k: {al: sum(x[k].values()) for al, x in json.load(open(os.path.join(C.OUT, "harm_resnet50.json")))["placements"].items()} for k in ("harm", "weight_power", "weights")}
    R50["harm"].update(H["resnet50"])
    ratio = []
    for k in ("e32", "e40", "e40_1", "resnet50", "densenet121"):
        hh, L = (h, top) if k == "densenet121" else (R50["harm"], C.L_RESNET)
        ratio += [float(C.curve(C.strength(r["s"]) * hh[r["alloc"]], P["c_resnet50"], 1.0, L)) / r["loss"] for r in C.measured(k)
                  if r["draw"] == "c" and r["loop"] == "closed" and r["s"] <= .42 and 1 < r["loss"] < 10]
    out["ratio"] = {"n": len(ratio), "p5": float(np.percentile(ratio, 5)), "p95": float(np.percentile(ratio, 95)), "min": min(ratio), "max": max(ratio)}
    say(f"\npredicted over measured loss with the constant of ResNet-50, all {len(ratio)} cases of 1 to 10 points up to s = 0.42: 5 % quantile {out['ratio']['p5']:.2f}, 95 % quantile {out['ratio']['p95']:.2f}, {min(ratio):.2f} to {max(ratio):.2f}")

    say("\nDenseNet-121, other sums in the place of the harm, one constant from its array without protection")
    out["sums"], out["other_sums"] = {k: sums(k, F[k]) for k in C.NEW}, {}
    for k, tag in (("harm", "harm"), ("layer_share", "share of the drift power, mean of the layers"), ("weight_power", "drift power, in units of the weights"), ("weights", "number of weights")):
        x = h if k == "harm" else out["sums"]["densenet121"][k]
        z = {al: v / x["none"] for al, v in x.items() if al in {r["alloc"] for r in dn}}
        out["other_sums"][k] = test(tag, C.curve(D(rest, z), *C.fit(D(bare, z), Y(bare), top, one=True), top), rest) if set(z) >= {r["alloc"] for r in rest} else None
    say("\nother sums with the constant that suits them best, fitted on the tested cases themselves")
    out["best"] = {}
    e401 = [r for r in C.measured("e40_1") if r["draw"] == "c"]
    for net, rs, L in (("ResNet-50, E40.1", e401, C.L_RESNET), ("DenseNet-121", rest, top)):
        for k, tag in (("harm", "harm"), ("weight_power", "drift power, in units of the weights"), ("weights", "number of weights")):
            x = R50[k] if net[0] == "R" else h if k == "harm" else out["sums"]["densenet121"][k]
            z = {al: v / x["none"] for al, v in x.items()}
            out["best"][f"{net} {k}"] = test(f"{net}: {tag}", C.curve(D(rs, z), *C.fit(D(rs, z), Y(rs), L, one=True), L), rs)

    say("\nplacements with a price per read against the largest weights of the network, at the same weights and nearly the same reads (added after the run)")
    say("  accuracy of the first less accuracy of the second in points, with the intervals and classes of e42_1_analyze.py; " + ", ".join(C.MODELS))
    import e42_1_analyze as A
    dt, rt, e4 = (A.cells(os.path.join(C.ROOT, f)) for f in (C.NEW["densenet121"], C.NEW["resnet50"], C.RECORDS["e40"]))
    out["hr_gm"] = {}
    for net, x, tx, z, tz in (("resnet50", "hr5", rt, "gm5", e4), ("resnet50", "hr10", rt, "gm10", e4), ("resnet50", "hr20", rt, "gm20", e4), ("densenet121", "hr10", dt, "gm10", dt)):
        c, r = A.compare(tx, x, tz, z, A.PL.MODELS), F[net]["read_share"]
        out["hr_gm"][f"{net} {x} - {z}"] = c
        say(f"  {net:11s} {x} - {z} (reads {100 * r[x]:.1f} and {100 * r[z]:.1f} %): " + ", ".join(f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] {w}" for m, lo, hi, w in c))
    say("\nwhat the price per read costs in accuracy: against the least harm at the same weights; and the largest weights against the layer-aware allocation")
    for net, x, tx, z, tz in (("resnet50", "hr5", rt, "hb5", rt), ("resnet50", "hr10", rt, "hb10", rt), ("resnet50", "hr20", rt, "hb20", rt), ("densenet121", "hr10", dt, "hb10", dt),
                              ("resnet50", "gm5", e4, "la5", e4), ("resnet50", "gm10", e4, "la10", e4), ("resnet50", "gm20", e4, "la20", e4)):
        c, r = A.compare(tx, x, tz, z, A.PL.MODELS), F[net]["read_share"]
        out["hr_gm"][f"{net} {x} - {z}"] = c
        say(f"  {net:11s} {x} - {z} (reads {100 * r[x]:.1f} and {100 * r[z]:.1f} %): " + ", ".join(f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] {w}" for m, lo, hi, w in c))
    open(os.path.join(DIR, "analysis", "e42_1_law.txt"), "w").write("\n".join(LOG) + "\n")
    json.dump(out, open(os.path.join(DIR, "analysis", "e42_1_law.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
