#!/usr/bin/env python3
"""The harm of every weight: how far the output of the network moves per unit of drift, without labels and without a drift simulation.

Small independent errors dw_i of the weights move the output distribution by KL = 1/2 sum_i F_i Var(dw_i). F_i is the diagonal of the
Fisher information, the mean square of d log p(y | x) / d w_i with y drawn from the output of the network itself: one backward pass
per image. Drift leaves Var(dw_i) = (exp(s^2) - 1) e_i after the gain of the layer, with e_i the sum of the squares of the cells of
the weight (one exponent per cell) or the square of the weight (one exponent per weight). The harm is h_i = 1/2 F_i e_i.

Output: reports/e42/harm_<net>.json with, for every layer, the number of weights, the output positions and the sums of h_i, also from
each half of the images; and, for ResNet-50, what every placement of E32 to E40.1 leaves in the array: weights, power of the cells and
harm. The Fisher information of the two halves goes to work_e42 for e42_placements.py and e42_freeze.py.

usage: python3 scripts/e42/e42_harm.py --net resnet50|densenet121 [--images 1000]
"""
import argparse
import json
import os

import numpy as np
import torch

import e42_common as C

PLACEMENTS = (["none"] + [f"{k}{b}" for k in ("la", "u") for b in (5, 10, 20, 30, 50)]
              + [f"{k}{b}" for b in (5, 10, 20, 50) for k in ("gm", "ci", "lw", "ld", "mx")]
              + [f"{k}{b}" for b in (5, 10, 20) for k in ("gn", "gs", "ge", "gh")])


def fisher(net, n):
    """Mean square of the gradient of log p(y | x), y drawn from the output, over the two halves of n images"""
    image, label = C.images()
    par, names = dict(net.named_parameters()), C.layers(net)
    for p in net.parameters():
        p.requires_grad_(False)
    w = [par[k + ".weight"].requires_grad_(True) for k in names]
    total, half = [torch.zeros_like(x) for x in w], None
    g, order, right = torch.Generator().manual_seed(1), np.random.default_rng(3).permutation(1000)[:n], 0
    for i, c in enumerate(order):
        lp = torch.log_softmax(net(image(c)[None]), 1)
        right += int(lp.argmax()) == int(label[c])
        y = int(torch.multinomial(lp.detach().exp()[0], 1, generator=g))
        for f, d in zip(total, torch.autograd.grad(lp[0, y], w)):
            f.addcmul_(d, d)
        if i + 1 == n // 2:
            half = [f.clone() for f in total]
    m = n // 2
    a = {k: (x / m).reshape(x.shape[0], -1) for k, x in zip(names, half)}
    b = {k: ((t - x) / (n - m)).reshape(x.shape[0], -1) for k, t, x in zip(names, total, half)}
    f = {k: (t / n).reshape(t.shape[0], -1) for k, t in zip(names, total)}
    return f, a, b, right / n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", choices=tuple(C.WEIGHTS), required=True)
    ap.add_argument("--images", type=int, default=1000)
    a = ap.parse_args()
    net = C.network(a.net)
    f, fa, fb, top1 = fisher(net, a.images)
    torch.save({"a": fa, "b": fb}, os.path.join(C.WORK, f"fisher_{a.net}.pt"))
    for p in net.parameters():
        p.requires_grad_(False)
    imc, uses = C.arrays(net)
    out = {"network": a.net, "images": a.images, "top1_on_these_images": top1, "layers": {}, "placements": {}}
    parts = {}
    for p in imc:
        code, s2 = C.codes(imc, p), imc[p].w_scale ** 2
        cell, fp = C.CELL[code], f[p].double().numpy()
        h = 0.5 * fp * cell * s2
        parts[p] = {"cell_power": cell, "weight_power": cell * s2, "harm": h, "harm_layer_mean": 0.5 * fp.mean() * cell * s2,
                    "harm_per_weight_draw": 0.5 * fp * code.astype(float) ** 2 * s2}
        halves = [float((0.5 * x[p].double().numpy() * cell * s2).sum()) for x in (fa, fb)]
        out["layers"][p] = {"weights": int(code.size), "uses": uses[p], "halves": halves, **{k: float(v.sum()) for k, v in parts[p].items()}}
    if a.net == "resnet50":
        import e40_1_resnet as R

        class Blank:
            def batch(self, i, j):
                return torch.zeros(1, 3, 224, 224)
        with torch.no_grad():
            R.look(net, imc, Blank())
        for al in PLACEMENTS:
            mask = None if al == "none" else R.make_masks(imc, al, C.SENS)
            left = {p: np.ones_like(parts[p]["harm"], bool) if mask is None else ~mask[p] for p in imc}
            out["placements"][al] = {"weights": {p: int(left[p].sum()) for p in imc},
                                     **{k: {p: float(parts[p][k][left[p]].sum()) for p in imc} for k in parts[p]}}
            print(al, "harm left", round(sum(out["placements"][al]["harm"].values()), 3), flush=True)
    os.makedirs(C.OUT, exist_ok=True)
    json.dump(out, open(os.path.join(C.OUT, f"harm_{a.net}.json"), "w"), indent=0)
    L = out["layers"]
    print(f"{a.net}: {len(L)} layers, {sum(x['weights'] for x in L.values())} weights, {a.images} images, top-1 on them {100 * top1:.1f} %")
    print("harm of the whole network per unit of drift:", round(sum(x["harm"] for x in L.values()), 3), "| from each half of the images:",
          [round(sum(x["halves"][i] for x in L.values()), 3) for i in (0, 1)])


if __name__ == "__main__":
    main()
