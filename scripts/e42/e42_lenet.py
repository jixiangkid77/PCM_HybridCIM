#!/usr/bin/env python3
"""The law on a second, small network: LeNet-5 on MNIST with the weights of data/source_models.

measure  accuracy on the 10,000 test images for 25 placements, eight values of s = sigma ln(t / t0) and five draws: 1,000 evaluations.
         One exponent per cell, programming noise, one gain per layer, ideal converter.
harm     h_i = 1/2 F_i e_i from 5,000 training images without labels, and what every placement leaves of it.

Placements: nothing; one layer alone in the array; the layer-aware allocation; the largest weights of the network; the same share of
every layer; whole layers; eight random shares per layer.

usage: python3 scripts/e42/e42_lenet.py [--mnist DIR]
"""
import argparse
import json
import os

import numpy as np
import torch
import torch.nn.functional as F
from torchvision import datasets

import e42_common as C

LAYERS = ("conv1", "conv2", "fc1", "fc2", "fc3")
S = (0.15, 0.25, 0.35, 0.5, 0.7, 1.0, 1.4)
P4, NOISE = torch.tensor([1.0, 4.0, 16.0, 64.0]), 0.0576
SRC = os.path.join(C.ROOT, "data", "source_models")


class Net:
    def __init__(self):
        sd = torch.load(os.path.join(SRC, "Model_Baseline.pth"), map_location="cpu", weights_only=True)
        self.sd = sd.get("state_dict", sd)
        self.w = {k: self.sd[k + ".weight"] for k in LAYERS}
        self.scale = {k: float(self.w[k].abs().max() / 127) for k in LAYERS}
        self.q = {k: torch.round(self.w[k] / self.scale[k]) for k in LAYERS}
        self.cells = {k: torch.stack([((self.q[k].abs().int() >> (2 * j)) & 3).float() for j in range(4)], -1) for k in LAYERS}
        self.n = {k: self.w[k].numel() for k in LAYERS}

    def __call__(self, w, x):
        b = {k: self.sd[k + ".bias"] for k in LAYERS}
        x = F.max_pool2d(F.relu(F.conv2d(x, w["conv1"], b["conv1"], padding=2)), 2)
        x = F.max_pool2d(F.relu(F.conv2d(x, w["conv2"], b["conv2"])), 2).flatten(1)
        x = F.relu(F.linear(x, w["fc1"], b["fc1"]))
        x = F.relu(F.linear(x, w["fc2"], b["fc2"]))
        return F.linear(x, w["fc3"], b["fc3"])

    def drifted(self, mask, s, seed):
        g, out = torch.Generator().manual_seed(seed), {}
        for k in LAYERS:
            d = self.cells[k]
            e, z = torch.randn(d.shape, generator=g), torch.randn(d.shape, generator=g)
            on = (d > 0) & ~mask[k][..., None]
            g0 = torch.where(on, d + NOISE * e, torch.zeros(()))
            gt = g0 * torch.exp(-s * z)
            gain = g0.sum() / gt.sum() if on.any() else 1.0      # summed current of all columns at t0 and t, as in E32
            out[k] = torch.where(mask[k], self.q[k], self.q[k].sign() * (gt * P4).sum(-1) * gain) * self.scale[k]
        return out


def placements(net):
    def share(fr):
        m = {}
        for k in LAYERS:
            n, sel = int(round(fr.get(k, 0.0) * net.n[k])), torch.zeros(net.n[k], dtype=torch.bool)
            if n:
                sel[net.w[k].abs().flatten().topk(n).indices] = True
            m[k] = sel.view(net.w[k].shape)
        return m

    def largest(b):
        n = int(round(b * sum(net.n.values())))
        th = torch.cat([net.w[k].abs().flatten() for k in LAYERS]).topk(n).values.min()
        return {k: net.w[k].abs() >= th for k in LAYERS}
    la, rng = json.load(open(os.path.join(SRC, "LayerAware_Ratios.json"))), np.random.default_rng(5)
    m = {f"only_{k}": share({j: 1.0 for j in LAYERS if j != k}) for k in LAYERS}
    m.update({"none": share({}), "la5": share({k: la[k + ".weight"] for k in LAYERS}), "gm5": largest(.05), "gm10": largest(.10), "gm20": largest(.20),
              "u5": share(dict.fromkeys(LAYERS, .05)), "u10": share(dict.fromkeys(LAYERS, .10)), "u20": share(dict.fromkeys(LAYERS, .20)),
              "conv": share({"conv1": 1, "conv2": 1}), "conv2": share({"conv2": 1}), "fc": share({"fc1": 1, "fc2": 1, "fc3": 1}), "fc3": share({"fc3": 1})})
    for i in range(8):
        m[f"rand{i}"] = share({k: float(rng.beta(.5, 1)) for k in LAYERS})
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mnist", default=os.path.join(C.WORK, "mnist"))
    a = ap.parse_args()
    norm = lambda d: ((d.data.float() / 255 - 0.1307) / 0.3081)[:, None]
    test, train = datasets.MNIST(a.mnist, train=False, download=True), datasets.MNIST(a.mnist, train=True, download=True)
    net = Net()
    masks = placements(net)
    # harm
    x, w = norm(train)[:5000], {k: (net.q[k] * net.scale[k]).requires_grad_(True) for k in LAYERS}
    fisher, g = {k: torch.zeros_like(net.w[k]) for k in LAYERS}, torch.Generator().manual_seed(1)
    for i in range(len(x)):
        lp = torch.log_softmax(net(w, x[i:i + 1]), 1)
        y = int(torch.multinomial(lp.detach().exp()[0], 1, generator=g))
        for k, d in zip(LAYERS, torch.autograd.grad(lp[0, y], [w[k] for k in LAYERS])):
            fisher[k].addcmul_(d, d, value=1 / len(x))
    h = {k: 0.5 * fisher[k] * (net.cells[k] * P4).pow(2).sum(-1) * net.scale[k] ** 2 for k in LAYERS}
    out = {"harm_left": {al: sum(float(h[k][~m[k]].sum()) for k in LAYERS) for al, m in masks.items()},
           "share": {al: sum(int(m[k].sum()) for k in LAYERS) / sum(net.n.values()) for al, m in masks.items()}, "accuracy": {al: {} for al in masks}}
    # measured accuracy
    xt, yt = norm(test), test.targets
    with torch.no_grad():
        for seed in range(5):
            for al, m in masks.items():
                for s in (0.0,) + S:
                    out["accuracy"][al].setdefault(str(s), []).append((net(net.drifted(m, s, seed), xt).argmax(1) == yt).float().mean().item() * 100)
            print("draw", seed + 1, "of 5", flush=True)
    os.makedirs(C.OUT, exist_ok=True)
    json.dump(out, open(os.path.join(C.OUT, "lenet5.json"), "w"), indent=0)


if __name__ == "__main__":
    main()
