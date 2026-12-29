#!/usr/bin/env python3
"""How the constant of the law depends on the weights of its fit.

The fit is one of least squares in which a loss counts with an error of 0.3 points and 8 % of its value (e42_common.py). I repeat it
with other weights, for the constant from the 208 cases of ResNet-50 in E32 and E40 and for the constants from the arrays without
protection, and predict the same cases as before: the 72 new cases of ResNet-50 in E40.1 and E42.1, the 42 of DenseNet-121 in E42.1,
and all placements with protection.

usage: python3 scripts/e42/e42_fit_weights.py        (writes reports/e42/analysis/fit_weights.txt and .json)
"""
import json
import os

import numpy as np
from scipy.optimize import least_squares

import e42_common as C

LOG, RULES = [], (("0.3 points and 8 %, the rule", lambda y: np.hypot(0.3, 0.08 * y)), ("0.1 points and 8 %", lambda y: np.hypot(0.1, 0.08 * y)),
                  ("0.3 points and 15 %", lambda y: np.hypot(0.3, 0.15 * y)), ("all losses alike", lambda y: np.ones_like(y)))


def say(x=""):
    LOG.append(x)
    print(x)


def main():
    F = json.load(open(os.path.join(C.COLAB, "e42_1", "e42_1_frozen.json")))
    H = {"resnet50": {a: sum(x["harm"].values()) for a, x in json.load(open(os.path.join(C.OUT, "harm_resnet50.json")))["placements"].items()}, "densenet121": F["densenet121"]["sum_h"]}
    H["resnet50"].update({a: v for a, v in F["resnet50"]["sum_h"].items() if a[:2] in ("hb", "hr")})
    acc = [r["acc"] for r in map(json.loads, open(os.path.join(C.ROOT, C.NEW["densenet121"]))) if r["kind"] == "eval" and r["alloc"] == "none" and r["t"] == 1]
    top = {"resnet50": C.L_RESNET, "densenet121": 100 * float(np.mean(acc)) - 0.1}
    cell = {k: [r for r in C.measured(k) if r["draw"] == "c" and r["loop"] == "closed"] for k in ("e32", "e40", "e40_1", "resnet50", "densenet121")}
    law = [r for r in cell["resnet50"] if r["alloc"][:2] in ("hb", "hr")]
    old, new, dn = cell["e32"] + cell["e40"], cell["e40_1"] + law, cell["densenet121"]
    rn = old + cell["e40_1"]
    D = lambda rs, n: np.array([C.strength(r["s"]) * H[n][r["alloc"]] for r in rs])
    Y = lambda rs: np.array([r["loss"] for r in rs])
    fit = lambda rs, n, err: float(np.exp(least_squares(lambda q: (C.curve(D(rs, n), np.exp(q[0]), 1.0, top[n]) - Y(rs)) / err(np.maximum(Y(rs), 0)), [np.log(1 / np.median(D(rs, n)))]).x[0]))

    def rms(rs, n, c):
        e, m = C.curve(D(rs, n), c, 1.0, top[n]) - Y(rs), Y(rs) < 10
        return float(np.sqrt((e[m] ** 2).mean()))

    out = {"resnet50_208": {}, "without_protection": {}}
    say("rms error of the losses below 10 points, in points; one constant; error with which a loss counts in the fit")
    low = [r for r in old if r["loss"] < 10]
    say(f"\nconstant from the {len(old)} cases of E32 and E40, {len(old) - len(low)} of them with losses of 10 to {Y(old).max():.0f} points")
    for tag, rs, err in [(t, old, e) for t, e in RULES] + [(f"all alike, the {len(low)} cases below 10 points alone", low, RULES[-1][1])]:
        c = fit(rs, "resnet50", err)
        out["resnet50_208"][tag] = {"c": c, "resnet50": rms(new, "resnet50", c), "densenet121": rms(dn, "densenet121", c)}
        say(f"  {tag:52s} c {c:.3f}   {len(new)} new cases of ResNet-50 {rms(new, 'resnet50', c):.2f}   {len(dn)} of DenseNet-121 {rms(dn, 'densenet121', c):.2f}")
    for n, rs in (("resnet50", rn), ("densenet121", dn)):
        bare, rest = [r for r in rs if r["alloc"] == "none"], [r for r in rs if r["alloc"] != "none"]
        say(f"\n{n}: constant from its {len(bare)} cases without protection, {sum(Y(bare) >= 10)} of them with losses above 10 points; tested on {len(rest)} cases with protection")
        for tag, err in RULES:
            c = fit(bare, n, err)
            out["without_protection"][f"{n}, {tag}"] = {"c": c, "rms": rms(rest, n, c)}
            say(f"  {tag:52s} c {c:.3f}   error {rms(rest, n, c):.2f}")

    say("\npredictions of the 72 new cases of ResNet-50 that I had fixed before I read the results, with the exponent p = 1.09")
    P = json.load(open(os.path.join(C.OUT, "prediction_e40_1.json")))["predicted_drift_loss_points"]
    name, e = {v: k for k, v in C.MODELS.items()}, {}
    for tag, rs, p in (("E40.1", cell["e40_1"], P), ("E42.1", law, F["resnet50"]["predicted_loss"])):
        e[tag] = [p[r["alloc"]][name[r["sd"], r["t"]]] - r["loss"] for r in rs if r["loss"] < 10]
    e["both"] = e["E40.1"] + e["E42.1"]
    out["fixed_before"] = {k: {"n": len(v), "rms": float(np.sqrt(np.mean(np.square(v))))} for k, v in e.items()}
    say("  " + "; ".join(f"{k}: {v['n']} cases below 10 points, error {v['rms']:.2f}" for k, v in out["fixed_before"].items()))
    d = os.path.join(C.OUT, "analysis")
    open(os.path.join(d, "fit_weights.txt"), "w").write("\n".join(LOG) + "\n")
    json.dump(out, open(os.path.join(d, "fit_weights.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
