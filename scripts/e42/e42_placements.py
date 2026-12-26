#!/usr/bin/env python3
"""Placements made with the law, for ResNet-50. I choose the weights with one half of the images and take the harm that they leave from
the other half, so that the choice cannot profit from its own noise.

  least harm   the weights of largest h_i, with the Fisher information of the single weight or its mean in the layer
  with price   the same less a price per read, at most the reads of gm<b> or half of them

usage: python3 scripts/e42/e42_placements.py        (writes reports/e42/placements.json)
"""
import json
import os

import numpy as np
import torch

import e42_common as C


def choose(value, uses, k, cap=None):
    """The k weights of largest value; with a cap on the reads, value less the smallest price per read that keeps the cap"""
    names = list(value)
    flat = np.concatenate([value[p].ravel() for p in names]).astype(np.float32)
    u = np.concatenate([np.full(value[p].size, uses[p], np.float32) for p in names])

    def pick(price):
        x = flat - price * u
        i = np.argpartition(x, x.size - k)[x.size - k:]
        return i, u[i].sum(dtype=np.float64)
    i, reads = pick(0.0)
    if cap is not None and reads > cap:
        lo, hi = 1e-12, float(flat.max())
        for _ in range(26):
            mid = (lo * hi) ** 0.5
            lo, hi = (mid, hi) if pick(mid)[1] > cap else (lo, mid)
        i, reads = pick(hi)
    sel, out, o = np.zeros(flat.size, bool), {}, 0
    sel[i] = True
    for p in names:
        out[p] = sel[o:o + value[p].size].reshape(value[p].shape)
        o += value[p].size
    return out, reads


def main():
    import e40_1_resnet as R
    net = C.network("resnet50")
    imc, uses = C.arrays(net)

    class Blank:
        def batch(self, i, j):
            return torch.zeros(1, 3, 224, 224)
    with torch.no_grad():
        R.look(net, imc, Blank())
    f = torch.load(os.path.join(C.WORK, "fisher_resnet50.pt"), weights_only=True)
    e = {p: (C.CELL[C.codes(imc, p)] * imc[p].w_scale ** 2).astype(np.float32) for p in imc}
    total, reads = sum(x.size for x in e.values()), sum(e[p].size * uses[p] for p in imc)
    other = {p: 0.5 * f["b"][p].numpy() * e[p] for p in imc}
    harm = lambda m: float(sum(other[p][~m[p]].sum(dtype=np.float64) for p in imc))
    values = {"single weight": {p: f["a"][p].numpy() * e[p] for p in imc}, "mean of the layer": {p: float(f["a"][p].numpy().mean()) * e[p] for p in imc}}
    out = {}
    for b in (5, 10, 20):
        k, cap = int(round(b / 100 * total)), {}
        for a in ("la", "gm"):
            m = R.make_masks(imc, f"{a}{b}", C.SENS)
            cap[a] = float(sum(m[p].sum() * uses[p] for p in imc))
            out[f"{a}{b}"] = {"reads": cap[a] / reads, "harm_other_half": harm(m)}
        for how, v in values.items():
            for tag, c in (("least harm", None), ("reads of gm", cap["gm"]), ("half of the reads of gm", cap["gm"] / 2)):
                m, r = choose(v, uses, k, c)
                out[f"{b} %, {how}, {tag}"] = {"reads": r / reads, "harm_other_half": harm(m)}
    for k, v in out.items():
        print(f"{k:52s} reads {100 * v['reads']:5.1f} %  harm left, other half of the images {v['harm_other_half']:.3f}")
    json.dump(out, open(os.path.join(C.OUT, "placements.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
