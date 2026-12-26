#!/usr/bin/env python3
"""The law for a drift exponent that depends on the state of the cell, tested on the drift model with IBM's measured statistics that
E32 also ran (e32_core.ibm_level_stats: mean and spread of the exponent for the levels 1, 2 and 3).

One spread for all cells gives every cell the same relative error. Here a cell of level d is left, after the gain G of its layer, with
  mean      m_d = G a_d - 1            a_d = exp(-mu_d l + (sigma_d l)^2 / 2),    l = ln(t / t0)
  variance  V_d = G^2 (b_d - a_d^2)    b_d = exp(-2 mu_d l + 2 (sigma_d l)^2)
G is the ratio of the summed currents of the layer at t0 and t. The mean square error of weight i is the sum over its cells of
(4^j d_ij)^2 V_d plus the square of the sum of 4^j d_ij m_d. With 1/2 F_i in front this gives D without a new constant. The curve keeps
the constant of the single spread. With one mean and one spread for all levels it is the law of e42_law.py.

usage: python3 scripts/e42/e42_levels.py        (after e42_harm.py --net resnet50; writes reports/e42/levels.json)
"""
import json
import os

import numpy as np
import torch

import e42_common as C


def shift(layers, mu, sd, t):
    """D of a placement from the level sums of its layers"""
    l, total = np.log(t), 0.0
    a = np.exp(-mu * l + (sd * l) ** 2 / 2)
    b = np.exp(-2 * mu * l + 2 * (sd * l) ** 2)
    for x in layers.values():
        n = np.array(x["cells"]) * np.array([1, 2, 3])
        if not n.sum():
            continue
        g = n.sum() / (n * a).sum()
        total += float(np.dot(x["square"], g ** 2 * (b - a ** 2)) + (g * a - 1) @ np.array(x["cross"]) @ (g * a - 1))
    return total


def main():
    import e40_1_resnet as R
    H = json.load(open(os.path.join(C.OUT, "harm_resnet50.json")))
    net = C.network("resnet50")
    imc, _ = C.arrays(net)
    f = torch.load(os.path.join(C.WORK, "fisher_resnet50.pt"), weights_only=True)
    names = ["none"] + [f"{k}{b}" for k in ("la", "u") for b in (5, 10, 20, 30, 50)]
    sums = {al: {} for al in names}
    masks = {al: R.make_masks(imc, al, C.SENS) for al in names if al != "none"}
    for p in imc:
        code = C.codes(imc, p)
        half = (0.25 * (f["a"][p] + f["b"][p])).double().numpy() * imc[p].w_scale ** 2
        part = [sum(4.0 ** j * d * (((code >> (2 * j)) & 3) == d) for j in range(4)) for d in (1, 2, 3)]
        square = [sum((4.0 ** j * d) ** 2 * (((code >> (2 * j)) & 3) == d) for j in range(4)) for d in (1, 2, 3)]
        cells = [sum((((code >> (2 * j)) & 3) == d) for j in range(4)) for d in (1, 2, 3)]
        for al in names:
            on = np.ones(code.shape, bool) if al == "none" else ~masks[al][p]
            w = half[on]
            sums[al][p] = {"cells": [int(c[on].sum()) for c in cells], "square": [float((w * x[on]).sum()) for x in square],
                           "cross": [[float((w * x[on] * y[on]).sum()) for y in part] for x in part]}
    old = [r for k in ("e32", "e40") for r in C.measured(k) if r["draw"] == "c" and r["loop"] == "closed"]
    left = {k: sum(x["harm"].values()) for k, x in H["placements"].items()}
    q = C.fit(np.array([C.strength(r["s"]) * left[r["alloc"]] for r in old]), np.array([r["loss"] for r in old]), one=True)
    one = max(abs(shift(sums[al], np.full(3, .049), np.full(3, .016), 1e6) / (C.strength(.016 * np.log(1e6)) * left[al]) - 1) for al in names)
    print(f"one mean and one spread for all levels: largest relative difference from the law of e42_law.py {one:.1e}")
    out = {"c": q[0], "levels": {}, "cases": []}
    for r in C.measured("e32", family="ibm"):
        mu, sd = (x[1:] for x in R.E.ibm_level_stats(r["window"]))
        out["levels"][str(r["window"])] = {"mean": list(mu), "spread": list(sd)}
        d = shift(sums[r["alloc"]], mu, sd, r["t"])
        out["cases"].append({"alloc": r["alloc"], "window": r["window"], "t": r["t"], "D": d, "predicted": float(C.curve(d, *q)), "loss": r["loss"], "se": r["se"]})
    s = C.score([x["predicted"] for x in out["cases"]], [x["loss"] for x in out["cases"]])
    out["score"] = s
    print(f"{s['n']} cases, no new constant: rank {s['rank']:.3f}, rms {s['rms']:.2f} | below 10 points: n {s['n10']}, rms {s['rms10']:.2f}, bias {s['bias10']:+.2f}, max {s['max10']:.2f}")
    for x in out["cases"]:
        print(f"  {x['alloc']:5s} share of the range {x['window']:.2f}  t {x['t']:.0e}  predicted {x['predicted']:6.2f}  measured {x['loss']:6.2f} +- {x['se']:.2f}")
    json.dump(out, open(os.path.join(C.OUT, "levels.json"), "w"), indent=0)


if __name__ == "__main__":
    main()
