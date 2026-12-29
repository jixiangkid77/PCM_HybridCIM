#!/usr/bin/env python3
"""The drift law against every measured loss.

  D = (exp(s^2) - 1) * sum of h_i over the weights that are not protected,   s = sigma ln(t / t0)
  loss = L (1 - exp(-c D))

The first factor of D holds the device and the time, the second the network and the placement. h_i comes from e42_harm.py. c is the only
fitted constant. I started with two, L (1 - exp(-(c D)^p)), and fixed the predictions of E40.1 and E42.1 with them; E42.1 decided for one
(e42_networks.py). Both forms are listed. I fit them on some cases and predict others:

  1  constants from E32, tested on the placements of E40 that E32 does not have, on E40.1 and on the further seeds of E35
  2  constants from the array without protection, tested on all placements
  3  the prediction of E40.1 that I fixed before I read its results (reports/e42/prediction_e40_1.json, c and p from E32 and E40)
  4  one exponent per weight in place of one per cell; mean and spread that depend on the level (e42_levels.py): no new constant
  5  simpler sums in place of the harm, treated in the same way
  6  order of the placements, between drift models and within one
  7  predicted over measured loss at different s
  8  the harm of the layers against their measured sensitivity and against the direct measurement of e42_layers.py
  9  LeNet-5, with constants from its array without protection
  10 the time until a placement has lost one point, from the law and from the measured losses

usage: python3 scripts/e42/e42_law.py        (writes reports/e42/analysis)
"""
import glob
import json
import os

import numpy as np
from scipy.stats import spearmanr

import e42_common as C

LOG = []


def say(x=""):
    LOG.append(x)
    print(x)


def line(tag, r):
    a = f"n {r['n_above']:2d}  rms {r['rms_above']:5.2f}  predicted/measured {r['ratio_above']:.2f}" if "n_above" in r else "none"
    i = f" | inside {r['inside']}/{r['n']}" if "inside" in r else ""
    say(f"  {tag:52s} n {r['n']:3d}  rank {r['rank']:.3f} | below 10 points: n {r['n10']:3d}  rms {r['rms10']:.2f}  bias {r['bias10']:+.2f}  max {r['max10']:.2f} | above: {a}{i}")
    return r


def main():
    H = json.load(open(os.path.join(C.OUT, "harm_resnet50.json")))
    PL, LY = H["placements"], list(H["layers"])
    left = {k: {a: sum(x[k].values()) for a, x in PL.items()} for k in ("harm", "harm_layer_mean", "harm_per_weight_draw", "cell_power", "weight_power", "weights")}
    left["layer_share"] = {a: float(np.mean([x["cell_power"][p] / H["layers"][p]["cell_power"] for p in LY])) for a, x in PL.items()}
    rows = [r for k in C.RECORDS for r in C.measured(k)]
    cell = [r for r in rows if r["draw"] == "c" and r["loop"] == "closed"]
    e32, e40, e401, e35 = ([r for r in cell if r["record"] == k] for k in ("e32", "e40", "e40_1", "e35"))
    known = {r["alloc"] for r in e32}
    new40, bare = [r for r in e40 if r["alloc"] not in known], [r for r in e32 + e40 if r["alloc"] == "none"]
    rest, old = [r for r in e32 + e40 + e401 if r["alloc"] != "none"], e32 + e40
    D = lambda rs, k="harm": np.array([C.strength(r["s"]) * left[k][r["alloc"]] for r in rs])
    Y = lambda rs: np.array([r["loss"] for r in rs])
    test = lambda tag, rs, q, k="harm": line(tag, C.score(C.curve(D(rs, k), *q), Y(rs), [r["se"] for r in rs], [r["seeds"] for r in rs]))
    out = {}

    say(f"ResNet-50, loss in points; harm from {H['images']} images without labels; inside: 95 % interval of the seeds")
    say("harm left in the array: " + ", ".join(f"{a} {left['harm'][a]:.2f}" for a in ("none", "la5", "mx5", "gm5", "lw5", "ci5", "ld5", "u5", "u10", "gn5")))
    h, n = (np.array([H["layers"][p][k] for p in LY]) for k in ("harm", "weights"))
    say(f"first layer: {100 * h[0] / h.sum():.1f} % of the harm, {100 * n[0] / n.sum():.3f} % of the weights")

    for num, tag, src, tests in ((1, "E32", e32, (("E40, placements that E32 does not have", new40), ("E40.1", e401), ("E35, new seeds", e35))),
                                 (2, "the array without protection", bare, (("all placements of E32, E40 and E40.1", rest),))):
        say(f"\n{num}  constants from {tag}")
        for one in (False, True):
            q = C.fit(D(src), Y(src), one=one)
            say(f"  {'one constant' if one else 'two constants'}: c {q[0]:.4f}, p {q[1]:.4f}")
            out[f"from_{'e32' if num == 1 else 'bare'}{'_one' if one else ''}"] = {"c": q[0], "p": q[1], "fit": test("the cases of the fit", src, q), **{t: test(t, z, q) for t, z in tests}}

    say("\n3  prediction of E40.1, fixed before I read its results")
    P = json.load(open(os.path.join(C.OUT, "prediction_e40_1.json")))
    name = {v: k for k, v in C.MODELS.items()}
    x = np.array([P["predicted_drift_loss_points"][r["alloc"]][name[r["sd"], r["t"]]] for r in e401])
    out["frozen"] = line("12 placements, four drift models", C.score(x, Y(e401), [r["se"] for r in e401]))
    out["frozen"]["seed_noise10"] = float(np.sqrt(np.mean([r["se"] ** 2 for r in e401 if r["loss"] < 10])))
    say(f"  standard error of the five seeds below 10 points: {out['frozen']['seed_noise10']:.2f}")
    out["e40_1_one"] = test("one constant from E32 and E40, chosen later", e401, C.fit(D(old), Y(old), one=True))
    first = json.load(open(os.path.join(C.OUT, "prediction_e40_1_first.json")))
    out["frozen_first"] = {}
    for i, k in enumerate(first["laws"]):
        z = np.array([first["predicted_drift_loss_points"][r["alloc"]][name[r["sd"], r["t"]]][i] for r in e401])
        out["frozen_first"][k] = line("earlier form: " + k, C.score(z, Y(e401), [r["se"] for r in e401]))
    say("  placement: " + ", ".join(C.MODELS) + "; predicted / measured")
    for a in dict.fromkeys(r["alloc"] for r in e401):
        t = {name[r["sd"], r["t"]]: r["loss"] for r in e401 if r["alloc"] == a}
        say(f"    {a:5s}" + "".join(f"{P['predicted_drift_loss_points'][a][m]:9.2f} /{t[m]:6.2f}" for m in C.MODELS))

    say("\n4  other drift models, constants from E32 and E40")
    q, q1 = C.fit(D(old), Y(old)), C.fit(D(old), Y(old), one=True)
    out["all_208"] = {"c": q[0], "p": q[1], "c_one": q1[0]}
    say(f"  two constants: c {q[0]:.4f}, p {q[1]:.4f}; one constant: c {q1[0]:.4f}")
    per = [r for r in rows if r["draw"] == "w" and r["loop"] == "closed" and r["record"] == "e32"]
    out["per_weight_two"] = test("one exponent per weight, two constants", per, q, "harm_per_weight_draw")
    out["per_weight"] = test("one exponent per weight, one constant", per, q1, "harm_per_weight_draw")
    v = json.load(open(os.path.join(C.OUT, "levels.json")))["cases"]
    for k, qq in (("levels_two", q), ("levels", q1)):
        out[k] = line(f"mean and spread by level (IBM's statistics), {'two constants' if k[-1] == 'o' else 'one constant'}", C.score(C.curve([r["D"] for r in v], *qq), [r["loss"] for r in v], [r["se"] for r in v]))

    say("\n5  other sums in the place of the harm: one constant from E32 and E40, tested on E40.1")
    out["other_sums"] = {}
    for k, tag in (("harm", "harm of every weight"), ("harm_layer_mean", "harm, mean Fisher information of the layer"), ("layer_share", "share of the drift power, mean of the layers"),
                   ("weight_power", "drift power, in units of the weights"), ("cell_power", "drift power, in levels of the cells"), ("weights", "number of weights")):
        d0 = {a: v / left[k]["none"] for a, v in left[k].items()}
        dd = lambda rs: np.array([C.strength(r["s"]) * d0[r["alloc"]] for r in rs])
        out["other_sums"][k] = line(tag, C.score(C.curve(dd(e401), *C.fit(dd(old), Y(old), one=True)), Y(e401), [r["se"] for r in e401]))

    say("\n6  order of the placements")
    M = list(C.MODELS)
    by = {m: {r["alloc"]: r["loss"] for r in e40 if (r["sd"], r["t"]) == v} for m, v in C.MODELS.items()}
    al = sorted(set.intersection(*(set(x) for x in by.values())))
    out["order"] = {f"{a} | {b}": float(spearmanr([by[a][k] for k in al], [by[b][k] for k in al])[0]) for i, a in enumerate(M) for b in M[i + 1:]}
    say(f"  measured, between two drift models, {len(al)} placements of E40: " + ", ".join(f"{v:.3f}" for v in out["order"].values()))
    out["within"] = {}
    for tag, rs in (("E40, new placements", new40), ("E40.1", e401)):
        w = {m: [(left["harm"][r["alloc"]], r["loss"]) for r in rs if (r["sd"], r["t"]) == v] for m, v in C.MODELS.items()}
        out["within"][tag] = {m: float(spearmanr(*zip(*x))[0]) for m, x in w.items()}
        say(f"  harm against loss within one drift model, {tag} ({len(w[M[0]])}): " + ", ".join(f"{m} {v:.3f}" for m, v in out["within"][tag].items()))

    say("\n7  predicted over measured loss, losses above 1 point, one constant of 4")
    allr = old + e401
    s, r_ = np.array([r["s"] for r in allr]), C.curve(D(allr), *q1) / np.maximum(Y(allr), 1e-9)
    out["by_s"] = {}
    for a, b in ((0, .2), (.2, .3), (.3, .42), (.42, .8)):
        m = (s >= a) & (s < b) & (Y(allr) > 1)
        out["by_s"][f"{a}-{b}"] = [int(m.sum()), *(float(v) for v in np.percentile(r_[m], (0, 50, 100)))]
        say(f"  s {a:.2f} to {b:.2f}: n {m.sum():3d}, median {np.median(r_[m]):.2f}, {r_[m].min():.2f} to {r_[m].max():.2f}")

    say("\n8  layers of ResNet-50")
    import e40_1_resnet as R
    S = R.E.load_sensitivity(C.SENS)[0]
    sens, halves = np.array([S[p + ".weight"] for p in LY]), np.array([H["layers"][p]["halves"] for p in LY])
    out["layers"] = {"rank_with_measured_sensitivity": float(spearmanr(h, sens)[0]), "rank_per_weight": float(spearmanr(h / n, sens / n)[0]), "rank_of_the_halves": float(spearmanr(*halves.T)[0])}
    say(f"  harm against the measured sensitivity: rank {out['layers']['rank_with_measured_sensitivity']:.3f}, per weight {out['layers']['rank_per_weight']:.3f}; one half of the images against the other: {out['layers']['rank_of_the_halves']:.3f}")
    for f in sorted(glob.glob(os.path.join(C.OUT, "layers_s*.json"))):
        r = json.load(open(f))
        m, e, k = np.array([np.mean(r["layer"][p]) for p in LY]), C.strength(r["s"]) * h, len(r["together"])
        tot = np.array([sum(r["layer"][p][i] for p in LY) for i in range(k)])
        d = {"draws": k, "rank": float(spearmanr(m, e)[0]), "median_ratio": float(np.median(m / e)), "sum": float(tot.mean()), "sum_se": float(tot.std(ddof=1) / k ** .5),
             "together": float(np.mean(r["together"])), "together_se": float(np.std(r["together"], ddof=1) / k ** .5), "computed": float(e.sum())}
        out["layers"][f"direct_s{r['s']:g}"] = d
        say(f"  one layer drifts at a time, s = {r['s']:g}, {k} draws: rank {d['rank']:.3f}, median of measured over computed {d['median_ratio']:.2f}; sum {d['sum']:.3f} +- {d['sum_se']:.3f}, all together {d['together']:.3f} +- {d['together_se']:.3f}, computed {d['computed']:.3f}")

    say("\n9  LeNet-5, constants from its array without protection")
    N = json.load(open(os.path.join(C.OUT, "lenet5.json")))
    top, pts = np.mean(N["accuracy"]["none"]["0.0"]) - 10, []
    for a, acc in N["accuracy"].items():
        for k in acc:
            if float(k) > 0:
                x = np.array(acc["0.0"]) - np.array(acc[k])
                pts.append((a, float(k), x.mean(), x.std(ddof=1) / len(x) ** .5))
    dl = lambda z: np.array([C.strength(k) * N["harm_left"][a] for a, k, *_ in z])
    col = lambda z, i: np.array([x[i] for x in z])
    b, o = [z for z in pts if z[0] == "none"], [z for z in pts if z[0] != "none"]
    out["lenet5"] = {"top": float(top)}
    for one in (False, True):
        ql = C.fit(dl(b), col(b, 2), top, 0.1, one)
        say(f"  {'one constant' if one else 'two constants'}: c {ql[0]:.4f}, p {ql[1]:.4f}")
        for lim in (0.5, 0.7, 1.4):
            z = [x for x in o if x[1] <= lim]
            out["lenet5"][f"s_to_{lim}{'_one' if one else ''}"] = line(f"24 placements, s up to {lim}", C.score(C.curve(dl(z), *ql, top), col(z, 2), col(z, 3)))

    for top_s in (0.35, 0.5):
        z = [x for x in b if x[1] <= top_s]
        c = C.fit(dl(z), col(z, 2), top, 0.1, True)[0]
        say(f"  one constant from s up to {top_s} alone: c {c:.4f}")
        z = [x for x in o if x[1] <= 0.5]
        out["lenet5"][f"fit_to_{top_s}"] = {"c": c, **line("24 placements, s up to 0.5", C.score(C.curve(dl(z), c, 1.0, top), col(z, 2), col(z, 3)))}

    say("\n10 time until one point is lost at a spread of 0.016")
    say("   law: constants of 4; measured: between the losses at the s on both sides, any spread, the time of equal s at 0.016")
    out["one_point"] = {}
    for a in ("none", "u10", "la5", "la10", "la20"):
        t = [float(np.exp(np.sqrt(np.log(1 + (-np.log(1 - 1 / C.L_RESNET)) ** (1 / k[1]) / k[0] / left["harm"][a])) / 0.016)) for k in (q, q1)]
        z = sorted((r["s"], r["loss"]) for r in old if r["alloc"] == a)
        ss = np.array(sorted({round(s, 6) for s, _ in z}))
        yy = np.array([np.mean([l for s, l in z if round(s, 6) == k]) for k in ss])
        i = int(np.argmax(yy >= 1))
        m = float(np.exp((ss[i - 1] + (1 - yy[i - 1]) / (yy[i] - yy[i - 1]) * (ss[i] - ss[i - 1])) / 0.016)) if yy.max() >= 1 and i > 0 else None
        out["one_point"][a] = {"two_constants": t[0], "one_constant": t[1], "measured": m}
        say(f"  {a:5s} two constants {t[0]:.3g} s, one constant {t[1]:.3g} s, measured " + (f"{m:.3g} s" if m else "below the smallest s"))
    os.makedirs(os.path.join(C.OUT, "analysis"), exist_ok=True)
    open(os.path.join(C.OUT, "analysis", "e42_summary.txt"), "w").write("\n".join(LOG) + "\n")
    json.dump(out, open(os.path.join(C.OUT, "analysis", "e42_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
