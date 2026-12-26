#!/usr/bin/env python3
"""The harm of a layer as a laboratory would measure it: only this layer drifts, all others stay exact, and I take the KL divergence
between the outputs before and after. Then all layers drift together. Cells, programming noise and gain per layer as in E32.

usage: python3 scripts/e42/e42_layers.py --s 0.11 --draws 8 --images 32
"""
import argparse
import json
import os

import numpy as np
import torch

import e42_common as C

P4 = torch.tensor([1.0, 4.0, 16.0, 64.0])
NOISE = 0.0576                               # programming noise of a cell, in levels, as in E32


def drift(q, scale, s, g):
    """What drift adds to the weights of a layer after its gain"""
    d = torch.stack([((q.abs().int() >> (2 * j)) & 3).float() for j in range(4)], -1)
    g0 = torch.where(d > 0, d + NOISE * torch.randn(d.shape, generator=g), torch.zeros(()))
    gt = g0 * torch.exp(-s * torch.randn(d.shape, generator=g))
    gain = g0.sum() / gt.sum()               # summed current of all columns at t0 and t, as in E32
    return q.sign() * ((gt * gain - g0) * P4).sum(-1) * scale


@torch.no_grad()
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--s", type=float, required=True)
    ap.add_argument("--draws", type=int, default=8)
    ap.add_argument("--images", type=int, default=32)
    a = ap.parse_args()
    net = C.network("resnet50")
    image, _ = C.images()
    order = np.random.default_rng(4).permutation(1000)[:a.draws * a.images]
    par, names, q = dict(net.named_parameters()), C.layers(net), {}
    for k in names:
        w = par[k + ".weight"]
        scale = float(w.abs().max() / 127)
        q[k] = (torch.round(w / scale), scale)
        w.copy_(q[k][0] * scale)
    exact = {k: par[k + ".weight"].clone() for k in names}
    out = {"s": a.s, "images_per_draw": a.images, "layer": {k: [] for k in names}, "together": []}
    path = os.path.join(C.OUT, f"layers_s{a.s:g}.json")
    for n in range(a.draws):
        g = torch.Generator().manual_seed(100 + n)
        x = torch.stack([image(i) for i in order[n * a.images:(n + 1) * a.images]])
        lp = torch.log_softmax(net(x), 1)

        def kl():
            return float((lp.exp() * (lp - torch.log_softmax(net(x), 1))).sum(1).mean())
        for k in names:
            par[k + ".weight"].add_(drift(*q[k], a.s, g))
            out["layer"][k].append(kl())
            par[k + ".weight"].copy_(exact[k])
        for k in names:
            par[k + ".weight"].add_(drift(*q[k], a.s, g))
        out["together"].append(kl())
        for k in names:
            par[k + ".weight"].copy_(exact[k])
        os.makedirs(C.OUT, exist_ok=True)
        json.dump(out, open(path, "w"), indent=0)
        print(f"draw {n + 1} of {a.draws}: sum of the layers {sum(v[-1] for v in out['layer'].values()):.4f}, together {out['together'][-1]:.4f}", flush=True)


if __name__ == "__main__":
    main()
