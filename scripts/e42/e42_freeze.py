#!/usr/bin/env python3
"""The placements of E42.1 and what the law predicts for them, written before that run (scripts/colab/e42_1/e42_1_frozen.json).

For every layer of ResNet-50 and DenseNet-121 the number of protected weights of
  hb<b>  the least harm at b % of the weights: the largest h_i, with the Fisher information at its mean in the layer
  hr<b>  the same less a price per read, at most half of the reads of la<b> (ResNet-50) or of hb<b> (DenseNet-121, b = 10)
  hl10   whole layers of largest harm per weight within 10 % (DenseNet-121)
and the harm that these and la, gm, u10 and the bare array leave. In every layer the largest weights are protected. The predicted
losses of ResNet-50 use c and p from E32 and E40.

usage: python3 scripts/e42/e42_freeze.py [--check]
"""
import argparse
import json
import os

import numpy as np
import torch

import e42_common as C

BUDGETS = (5, 10, 20)
FILE = os.path.join(C.COLAB, "e42_1", "e42_1_frozen.json")


def counts(names, value, uses, k, cap=None):
    """Weights per layer among the k largest of value less a price per read, the smallest price that keeps the cap on the reads"""
    flat = np.concatenate([value[p] for p in names])
    u = np.concatenate([np.full(value[p].size, uses[p], np.float32) for p in names])
    edges = np.cumsum([0] + [value[p].size for p in names])
    reads = lambda c: sum(c[p] * uses[p] for p in names)

    def pick(price):
        x = flat - price * u
        i = np.argpartition(x, x.size - k)[x.size - k:]
        return dict(zip(names, map(int, np.histogram(i, bins=edges)[0])))
    c = pick(0.0)
    if cap is None or reads(c) <= cap:
        return c
    lo, hi = 1e-14, float(flat.max())
    for _ in range(40):
        mid = (lo * hi) ** 0.5
        c = pick(mid)
        lo, hi = (mid, hi) if reads(c) > cap else (lo, mid)
    return pick(hi)


def work(name):
    net = C.network(name)
    imc, uses = C.arrays(net)
    names = list(imc)
    f = torch.load(os.path.join(C.WORK, f"fisher_{name}.pt"), weights_only=True)
    fi = {p: (0.5 * (f["a"][p] + f["b"][p])).numpy() for p in names}
    e = {p: C.CELL[C.codes(imc, p)].astype(np.float32) * np.float32(imc[p].w_scale ** 2) for p in names}
    h = {p: 0.5 * fi[p] * e[p] for p in names}
    size = {p: imc[p].w_orig.abs().reshape(imc[p].shape[0], -1).numpy() for p in names}
    n = {p: e[p].size for p in names}
    total, reads = sum(n.values()), sum(n[p] * uses[p] for p in names)
    # harm left in a layer after its k largest weights are protected
    left = {p: h[p].sum(dtype=np.float64) - np.concatenate([[0], np.cumsum(h[p].ravel()[np.argsort(-size[p].ravel(), kind="stable")], dtype=np.float64)]) for p in names}
    value = {p: np.sort(e[p].ravel())[::-1] * float(fi[p].mean()) for p in names}
    rd, c = (lambda x: sum(x[p] * uses[p] for p in names)), {}
    if name == "resnet50":
        import e40_1_resnet as R

        class Blank:
            def batch(self, i, j):
                return torch.zeros(1, 3, 224, 224)
        with torch.no_grad():
            R.look(net, imc, Blank())
        for a in ("la", "gm"):
            for b in BUDGETS:
                m = R.make_masks(imc, f"{a}{b}", C.SENS)
                c[f"{a}{b}"] = {p: int(m[p].sum()) for p in names}
    else:
        flat, edges = np.concatenate([size[p].ravel() for p in names]), np.cumsum([0] + [n[p] for p in names])
        for b in BUDGETS:
            k = int(round(b / 100 * total))
            c[f"gm{b}"] = dict(zip(names, map(int, np.histogram(np.argpartition(flat, total - k)[total - k:], bins=edges)[0])))
        c["u10"], c["hl10"], free = {p: round(.1 * n[p]) for p in names}, dict.fromkeys(names, 0), .1 * total
        for p in sorted(names, key=lambda p: -h[p].sum(dtype=np.float64) / n[p]):
            if n[p] <= free:
                c["hl10"][p] = n[p]
                free -= n[p]
    for b in BUDGETS:
        k = int(round(b / 100 * total))
        c[f"hb{b}"] = counts(names, value, uses, k)
        if name == "resnet50" or b == 10:
            c[f"hr{b}"] = counts(names, value, uses, k, 0.5 * rd(c[f"la{b}" if name == "resnet50" else f"hb{b}"]))
    c["none"] = dict.fromkeys(names, 0)
    return {"weights": total, "reads": reads, "counts": {a: x for a, x in c.items() if a[0] == "h"}, "sum_h": {a: float(sum(left[p][x[p]] for p in names)) for a, x in c.items()},
            "share": {a: sum(x.values()) / total for a, x in c.items()}, "read_share": {a: rd(x) / reads for a, x in c.items()},
            "full": {a: sum(x[p] == n[p] for p in names) for a, x in c.items()}, "above_tenth": {a: sum(x[p] > .1 * n[p] + 1 for p in names) for a, x in c.items()}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="compare with the file of the run instead of writing it")
    a = ap.parse_args()
    H = json.load(open(os.path.join(C.OUT, "harm_resnet50.json")))
    left = {k: sum(x["harm"].values()) for k, x in H["placements"].items()}
    rows = [r for k in ("e32", "e40") for r in C.measured(k, check=False) if r["draw"] == "c" and r["loop"] == "closed"]
    q = C.fit(np.array([C.strength(r["s"]) * left[r["alloc"]] for r in rows]), np.array([r["loss"] for r in rows]))
    out = {"images": H["images"], "c": q[0], "p": q[1], "resnet50": work("resnet50"), "densenet121": work("densenet121")}
    out["resnet50"]["predicted_loss"] = {k: {m: round(float(C.curve(C.strength(s * np.log(t)) * d, *q)), 2) for m, (s, t) in C.MODELS.items()}
                                         for k, d in out["resnet50"]["sum_h"].items() if k != "none"}
    if a.check:
        old = json.load(open(FILE))
        for net in ("resnet50", "densenet121"):
            same = all(old[net][k] == out[net][k] for k in ("weights", "reads", "counts", "share", "read_share", "full", "above_tenth"))
            print(net, "weights per layer of every placement identical:", same, "| largest relative difference of the harm left:",
                  f"{max(abs(old[net]['sum_h'][k] / v - 1) for k, v in out[net]['sum_h'].items()):.1e}")
        print("predicted losses identical:", old["resnet50"]["predicted_loss"] == out["resnet50"]["predicted_loss"], "| c, p", [round(x, 5) for x in q], [round(old[k], 5) for k in "cp"])
    else:
        open(FILE, "w").write(json.dumps(out, indent=0) + "\n")


if __name__ == "__main__":
    main()
