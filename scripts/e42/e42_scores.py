#!/usr/bin/env python3
"""E42.3: which part of the harm the law needs.

The harm of a weight is h_i = 1/2 F_i e_i. F_i alone is a known score for weights: summed over the weights that are not protected it is
the shift of the output if every weight has the same noise. I put this sum, with the same noise in units of the weights or in steps of
the weights of each layer, in the place of the harm. Everything else stays: one constant from the 208 cases of ResNet-50 (E32, E40),
tested on the 12 placements of E40.1, on the 6 placements of the law and on DenseNet-121.

usage: python3 scripts/e42/e42_scores.py        (needs the Fisher information that e42_harm.py stores; writes reports/e42/scores.txt and .json)
"""
import json
import os

import numpy as np
import torch
from scipy.stats import spearmanr

import e42_common as C
import e40_1_resnet as R

LOG, KEYS = [], ("harm", "fisher", "fisher_step", "weight_power")
TAG = {"harm": "harm, 1/2 F_i e_i", "fisher": "F_i alone, equal noise in units of the weights", "fisher_step": "F_i alone, equal noise in steps of each layer", "weight_power": "e_i alone, the drift power"}


def say(x=""):
    LOG.append(x)
    print(x, flush=True)


class Blank:
    def batch(self, i, j):
        return torch.zeros(1, 3, 224, 224)


def parts(name):
    net = C.network(name)
    imc, _ = C.arrays(net)
    z, out = torch.load(os.path.join(C.WORK, f"fisher_{name}.pt")), {}
    for p in imc:
        code, s2 = C.codes(imc, p), imc[p].w_scale ** 2
        f = 0.5 * (z["a"][p] + z["b"][p]).double().numpy()
        out[p] = {"harm": 0.5 * f * C.CELL[code] * s2, "fisher": f, "fisher_step": f * s2, "weight_power": C.CELL[code] * s2}
    return net, imc, out


def resnet(frozen):
    net, imc, X = parts("resnet50")
    names = sorted({r["alloc"] for k in ("e32", "e40", "e40_1") for r in C.measured(k)})
    left = {k: {} for k in KEYS}
    with torch.no_grad():
        R.look(net, imc, Blank())
    for al in names:
        m = None if al == "none" else R.make_masks(imc, al, C.SENS)
        for k in KEYS:
            left[k][al] = float(sum(X[p][k].sum() if m is None else X[p][k][~m[p]].sum() for p in imc))
    counts(imc, X, frozen["counts"], left)
    return left


def counts(imc, X, cnt, left):
    """placements that take the largest weights of every layer, given by their number in the layer"""
    for p in imc:
        o = np.argsort(-imc[p].w_orig.abs().reshape(imc[p].shape[0], -1).numpy().ravel(), kind="stable")
        for k in KEYS:
            c = np.concatenate([[0], np.cumsum(X[p][k].ravel()[o])])
            for al, n in cnt.items():
                if al == "none" or al[0] in "hgu":
                    left[k][al] = (left[k].get(al, 0.0) if p != next(iter(imc)) else 0.0) + float(c[-1] - c[n[p]])


def dense(frozen):
    net, imc, X = parts("densenet121")
    size = {p: imc[p].w_orig.abs().reshape(imc[p].shape[0], -1).numpy().ravel() for p in imc}
    n, total = {p: size[p].size for p in imc}, sum(x.size for x in size.values())
    cnt = dict(frozen["counts"], none=dict.fromkeys(imc, 0), u10={p: round(.1 * n[p]) for p in imc})
    flat, edges = np.concatenate([size[p] for p in imc]), np.cumsum([0] + [n[p] for p in imc])
    for b in (5, 10, 20):
        k = int(round(b / 100 * total))
        cnt[f"gm{b}"] = dict(zip(imc, map(int, np.histogram(np.argpartition(flat, total - k)[total - k:], bins=edges)[0])))
    left = {k: {} for k in KEYS}
    counts(imc, X, cnt, left)
    return left


def main():
    F = json.load(open(os.path.join(C.COLAB, "e42_1", "e42_1_frozen.json")))
    top = json.load(open(os.path.join(C.ROOT, "reports", "e42_1", "analysis", "e42_1_law.json")))["densenet121"]["top"]
    A, B = resnet(F["resnet50"]), dense(F["densenet121"])
    H = json.load(open(os.path.join(C.OUT, "harm_resnet50.json")))["placements"]
    a = max(abs(A["harm"][al] / sum(x["harm"].values()) - 1) for al, x in H.items())
    b = max(abs(A["harm"][al] / v - 1) for al, v in F["resnet50"]["sum_h"].items() if al in A["harm"])
    c = max(abs(B["harm"][al] / v - 1) for al, v in F["densenet121"]["sum_h"].items() if al in B["harm"])
    say(f"the harm of the placements against the stored values: largest relative difference {a:.1e}, {b:.1e} (ResNet-50), {c:.1e} (DenseNet-121)")
    cell = lambda k: [r for r in C.measured(k) if r["draw"] == "c" and r["loop"] == "closed"]
    old, new, dn = cell("e32") + cell("e40"), cell("e40_1"), C.measured("densenet121")
    law = [r for r in C.measured("resnet50") if r["alloc"][0] == "h"]
    Y = lambda rs: np.array([r["loss"] for r in rs])
    D = lambda rs, h: np.array([C.strength(r["s"]) * h[r["alloc"]] for r in rs])
    out = {}
    for k in KEYS:
        q = C.fit(D(old, A[k]), Y(old), one=True)
        say(f"\n{TAG[k]}: constant {q[0]:.4g} from the {len(old)} cases of ResNet-50")
        out[k] = {"c": q[0]}
        for tag, rs, h, L in (("ResNet-50, 12 placements of E40.1", new, A[k], C.L_RESNET), ("ResNet-50, 6 placements of the law", law, A[k], C.L_RESNET), ("DenseNet-121", dn, B[k], top)):
            for how in ("constant of ResNet-50", "constant that suits these cases best"):
                g = q if how[12:14] == "Re" or "ResNet" in how else C.fit(D(rs, h), Y(rs), L, one=True)
                r = C.score(C.curve(D(rs, h), *g, L), Y(rs), [x["se"] for x in rs])
                w = [float(spearmanr(*zip(*[(h[x["alloc"]], x["loss"]) for x in rs if (x["sd"], x["t"]) == m]))[0]) for m in C.MODELS.values()]
                out[k][f"{tag}, {how}"] = {**r, "within": w}
                say(f"  {tag:36s} {how:38s} rank {r['rank']:.3f} | below 10 points: n {r['n10']:3d} rms {r['rms10']:.2f} bias {r['bias10']:+.2f} | inside {r['inside']}/{r['n']} | rank within the drift models " + ", ".join(f"{x:.2f}" for x in w))
    out["left"] = {"resnet50": A, "densenet121": B}
    json.dump(out, open(os.path.join(C.OUT, "scores.json"), "w"), indent=0)
    open(os.path.join(C.OUT, "scores.txt"), "w").write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
