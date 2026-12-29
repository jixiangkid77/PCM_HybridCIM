#!/usr/bin/env python3
"""E43: the law and its placements on the network of the accelerator, LeNet-5, with the arithmetic and the converter of the accelerator.

harm      h_i = 1/2 F_i e_i of both models from 20,000 training images without labels, and four
          placements with as many weights as the layer-aware allocation at 5 %:
            hb5  the weights of largest harm
            hr5  harm less a price per read, at most half of the reads of la5
            hm5  as hr5, with the Fisher information at its mean in the layer (the rule of E42.1)
            gm5  the largest weights of the network
          The Fisher information is the mean over the ten classes, each with the probability that the network gives it. One half of the
          images chooses, the other half gives the harm that is left.
          -> reports/e43/placements.json, the protected weights of each layer
measure   accuracy on the 10,000 test images for these four, la5, un5 and no protection. Integer activations, shifts and saturation of
          the accelerator; one exponent per cell with a spread of 0.016 or 0.03 after 10^6 s, or one per weight with 0.03;
          programming noise on programmed cells; one gain per layer from the summed current. Converters: none (ideal), 5 and 8 bits
          with the full scale of the accelerator, three levels in every row divided by the gain, and 5 bits with a full scale set after
          programming, for every layer and digit the largest partial sum of 512 training images.
          -> reports/e43/e43_accuracy.jsonl, one line per evaluation; a second call goes on where the first ended
          Questions, fixed before the runs: does hr5 keep the accuracy of la5 within 0.3 points with half of its reads, with the ideal
          converter and with that of the accelerator? With which converter does a placement lose no more than with the ideal one? Do
          the losses follow the harm?
check     the arrays against scripts/colab/lenet_pre_package, and the exact path against the golden outputs of the RTL

usage: python3 scripts/e43/e43_law.py harm|check|measure [--mnist DIR] [--models A B] [--seeds 0 1 ...] [--cases main|rest]
The record: measure --cases main --seeds 0 1 2 3 4 5 6 7 8 9, then measure --cases rest --seeds 0 1 2 3 4.
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [os.path.join(ROOT, "scripts", "colab", "lenet_pre_package"), os.path.join(ROOT, "scripts", "e37"), os.path.join(ROOT, "scripts", "e39")]
import e39_tools as E39  # noqa: E402
import imc_vec as V  # noqa: E402

OUT = os.path.join(ROOT, "reports", "e43")
WORK = os.environ.get("E43_WORK", os.path.join(ROOT, "work_e43"))
LAYERS, SHAPE = V.LAYERS, {"conv1": (6, 25), "conv2": (16, 150), "fc1": (120, 400), "fc2": (84, 120), "fc3": (10, 84)}
USES = {"conv1": 784, "conv2": 100, "fc1": 1, "fc2": 1, "fc3": 1}
SOURCE = {"A": "Model_Baseline.pth", "B": "Model_Baseline_B.pth"}
LAW = ("hb5", "hr5", "hm5", "gm5")
PLACES = ("none", "la5", "un5", "gm5", "hb5", "hr5", "hm5")
CASES = (("t0", 0.0), ("cell 0.016", 0.016), ("cell 0.03", 0.03), ("weight 0.03", 0.03))
READOUTS = {"ideal": None, "5": (5, "fixed"), "5 set": (5, "set"), "8": (8, "fixed")}
P4, NOISE, LN_T, SUB = 4.0 ** np.arange(4), 0.0576, float(np.log(1e6)), 64


def library():
    os.makedirs(WORK, exist_ok=True)
    so = os.path.join(WORK, "e43_array.so")
    subprocess.run(["gcc", "-O3", "-march=native", "-mprefer-vector-width=512", "-fno-math-errno", "-fno-trapping-math", "-shared", "-fPIC", "-o", so + f".{os.getpid()}", os.path.join(HERE, "e43_array.c"), "-lm"], check=True)
    os.replace(so + f".{os.getpid()}", so)
    lib, f, u, i = ctypes.CDLL(so), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int
    lib.layer.argtypes = [i, i, ctypes.c_long, u, f, u, f, ctypes.c_float, f, f]
    return lib


def ptr(a):
    return None if a is None else a.ctypes.data


# ------------------------------------------------------------------ data
def mnist(folder, train):
    from torchvision import datasets
    d = datasets.MNIST(folder, train=train, download=True)
    return d.data.numpy().astype(np.float32), d.targets.numpy()


def quantized(x):
    """8-bit activations; the scale is the largest input, white, over 127 (0.022216 in scales.txt)"""
    z = lambda v: (np.float32(v) / np.float32(255) - np.float32(0.1307)) / np.float32(0.3081)
    return np.round(z(x) / (z(255) / 127)).clip(-128, 127).astype(np.int8)


def placement(M, name):
    """Protected weights as a mask per layer"""
    if name in LAW:
        z = json.load(open(os.path.join(OUT, "placements.json")))[M][name]["places"]
        p = {k: set(z[k]) for k in LAYERS}
    else:
        p = E39.protected(ROOT, M, name)
    out = {}
    for k in LAYERS:
        m = np.zeros(SHAPE[k][0] * SHAPE[k][1], bool)
        m[sorted(p[k])] = True
        out[k] = m.reshape(SHAPE[k])
    return out


# ------------------------------------------------------------------ the accelerator
class Array:
    """LeNet-5 with integer activations; the unprotected weights in the arrays"""

    def __init__(self, M, lib):
        m = V.load_model(os.path.join(ROOT, "data", f"rtl_inputs_{M}"), os.path.join(ROOT, "data", f"rtl_inputs_{M}_v3"))
        self.lib, self.w, self.b, self.shift = lib, m["W"], m["bias"], m["rshift"]
        self.cells = {k: np.stack([(np.abs(self.w[k]) >> (2 * j)) & 3 for j in range(4)], -1).astype(np.float32) for k in LAYERS}

    def program(self, mask, seed):
        """Conductances at t0 and the normal draws of the exponents. Every cell has its own draw, whatever is protected."""
        rng, self.mask, self.g0, self.z = np.random.default_rng(seed), mask, {}, {}
        for k in LAYERS:
            c = self.cells[k]
            e, z, zw = rng.standard_normal(c.shape), rng.standard_normal(c.shape), rng.standard_normal(c.shape[:2])
            self.g0[k] = np.where((c > 0) & ~mask[k][..., None], c + NOISE * e, 0).astype(np.float64)
            self.z[k] = (z, zw)

    def drift(self, case, sigma):
        self.gt, self.gain = {}, {}
        for k in LAYERS:
            z = self.z[k][1][..., None] if case.startswith("weight") else self.z[k][0]
            self.gt[k] = self.g0[k] * np.exp(-sigma * LN_T * z)
            self.gain[k] = self.g0[k].sum() / self.gt[k].sum() if self.g0[k].any() else 1.0

    def set_readout(self, bits, scale=None):
        """scale: full scale of every layer and digit at t0; without it three levels in every row"""
        self.levels, self.fs = float(2 ** bits - 1) if bits else 0.0, {}
        for k in LAYERS:
            K = SHAPE[k][1]
            rows = np.array([min(SUB, K - a) for a in range(0, K, SUB)], np.float64)
            full = np.repeat(3 * rows[None], 4, 0)
            if scale is not None:
                full = np.minimum(full, scale[k][:, None])
            self.fs[k] = (full / self.gain[k]).astype(np.float32).copy()

    def mvm(self, k, v, top=None):
        """v (M, K) int8 -> accumulated sums (M, out)"""
        n, K = SHAPE[k]
        exact = v.astype(np.float32) @ np.where(self.mask[k], self.w[k], 0).astype(np.float32).T + self.b[k].astype(np.float32)
        if not self.g0[k].any():
            return exact
        pos = self.w[k] > 0
        if self.levels == 0 and top is None:
            eff = (self.gt[k] @ P4 * np.where(pos, 1, -1)).astype(np.float32)
            return exact + self.gain[k].astype(np.float32) * (v.astype(np.float32) @ eff.T)
        g = np.stack([np.where((pos if s == 0 else ~pos)[..., None], self.gt[k], 0) for s in range(2)])        # sign, out, K, digit
        g = np.ascontiguousarray(g.transpose(0, 3, 2, 1), np.float32)
        used = np.stack([(g[:, :, a:a + SUB] != 0).any(2) for a in range(0, K, SUB)], 2).astype(np.uint8).copy()
        out = np.empty((len(v), n), np.float32)
        self.lib.layer(K, n, len(v), ptr(np.ascontiguousarray(v)), ptr(g), ptr(used), ptr(self.fs[k]), self.levels, ptr(top), ptr(out))
        return exact + np.float32(self.gain[k]) * out

    def relu(self, k, a):
        return np.where(a <= 0, 0, np.minimum(np.floor(a / (1 << self.shift[k])), 127)).astype(np.int8)

    def __call__(self, x, top=None):
        t = (lambda k: None) if top is None else (lambda k: top[k])
        N = len(x)
        pad = np.zeros((N, 32, 32), np.int8)
        pad[:, 2:30, 2:30] = x.reshape(N, 28, 28)
        v = np.ascontiguousarray(np.lib.stride_tricks.sliding_window_view(pad, (5, 5), (1, 2)).reshape(-1, 25))
        v, at = np.unique(v.view("V25").ravel(), return_inverse=True)                        # every window once
        y = self.relu("conv1", self.mvm("conv1", v.view(np.int8).reshape(-1, 25), t("conv1")))[at].reshape(N, 28, 28, 6).reshape(N, 14, 2, 14, 2, 6).max((2, 4)).transpose(0, 3, 1, 2)
        v = np.lib.stride_tricks.sliding_window_view(y, (5, 5), (2, 3)).transpose(0, 2, 3, 1, 4, 5).reshape(-1, 150)
        y = self.relu("conv2", self.mvm("conv2", v, t("conv2"))).reshape(N, 10, 10, 16).reshape(N, 5, 2, 5, 2, 16).max((2, 4)).transpose(0, 3, 1, 2).reshape(N, 400)
        for k in ("fc1", "fc2"):
            y = self.relu(k, self.mvm(k, np.ascontiguousarray(y), t(k)))
        return self.mvm("fc3", y, t("fc3"))

    def classes(self, x, chunk=500):
        return np.concatenate([V.requant_fc3(self(x[i:i + chunk]).astype(np.float64), self.shift["fc3"]).argmax(1) for i in range(0, len(x), chunk)])

    def largest_sums(self, x):
        """largest partial sum at t0 on the columns in use, per layer and digit"""
        self.drift("cell", 0.0)
        self.set_readout(None)
        top = {k: np.zeros(4, np.float32) for k in LAYERS}
        for i in range(0, len(x), 256):
            self(x[i:i + 256], top)
        return {k: v.astype(np.float64) for k, v in top.items()}


# ------------------------------------------------------------------ steps
def harm(a):
    import torch
    import torch.nn.functional as F
    from torch.func import grad, vmap
    out, x = {}, mnist(a.mnist, True)[0][:20000]
    x = torch.from_numpy((x / 255 - 0.1307) / 0.3081)[:, None]
    cell = np.array([sum((4.0 ** j * ((v >> (2 * j)) & 3)) ** 2 for j in range(4)) for v in range(129)])
    for M in a.models:
        sd = torch.load(os.path.join(ROOT, "data", "source_models", SOURCE[M]), map_location="cpu", weights_only=True)
        sd = sd.get("state_dict", sd)
        scale = {k: float(sd[k + ".weight"].abs().max() / 127) for k in LAYERS}
        q = {k: torch.round(sd[k + ".weight"] / scale[k]) for k in LAYERS}
        w = {k: q[k] * scale[k] for k in LAYERS}

        def net(w, x):
            y = F.max_pool2d(F.relu(F.conv2d(x, w["conv1"], sd["conv1.bias"], padding=2)), 2)
            y = F.max_pool2d(F.relu(F.conv2d(y, w["conv2"], sd["conv2.bias"])), 2).flatten(1)
            for k in ("fc1", "fc2"):
                y = F.relu(F.linear(y, w[k], sd[k + ".bias"]))
            return F.linear(y, w["fc3"], sd["fc3.bias"])
        slope = vmap(grad(lambda w, x, c: torch.log_softmax(net(w, x[None])[0], 0)[c]), in_dims=(None, 0, None))
        half = [{k: torch.zeros_like(q[k]) for k in LAYERS} for _ in range(2)]
        for i in range(0, len(x), 250):
            p = torch.softmax(net(w, x[i:i + 250]), 1)
            for c in range(10):
                on = p[:, c] > 1e-7
                for k, d in slope(w, x[i:i + 250][on], c).items() if on.any() else ():
                    half[i // 250 % 2][k] += (d ** 2 * p[on, c].view(-1, *[1] * (d.dim() - 1))).sum(0) / (len(x) / 2)
        e = {k: 0.5 * cell[q[k].abs().int().numpy()].reshape(SHAPE[k]) * scale[k] ** 2 for k in LAYERS}
        F0, h = ({k: half[j][k].numpy().reshape(SHAPE[k]).astype(np.float64) for k in LAYERS} for j in range(2))
        h = {k: h[k] * e[k] for k in LAYERS}
        n, join = {k: h[k].size for k in LAYERS}, lambda v: np.concatenate([v[k].ravel() for k in LAYERS])
        flat, mean, uses = join({k: F0[k] * e[k] for k in LAYERS}), join({k: F0[k].mean() * e[k] for k in LAYERS}), join({k: np.full(n[k], USES[k], float) for k in LAYERS})
        size = np.concatenate([np.abs(q[k].numpy() * scale[k]).ravel() for k in LAYERS])
        la = placement(M, "la5")
        N, cap = int(sum(m.sum() for m in la.values())), sum(la[k].sum() * USES[k] for k in LAYERS) / 2

        def pick(v, price=0.0):
            i = np.sort(np.argsort(-(v - price * uses), kind="stable")[:N])
            return i, uses[i].sum()
        sel = {"hb5": pick(flat)[0], "gm5": pick(size)[0]}
        for p, v in (("hr5", flat), ("hm5", mean)):
            lo, hi = 1e-15, v.max()
            for _ in range(60):                            # the smallest price that keeps the reads below the cap
                mid = (lo * hi) ** 0.5
                lo, hi = (mid, hi) if pick(v, mid)[1] > cap else (lo, mid)
            sel[p] = pick(v, hi)[0]
        first = dict(zip(LAYERS, np.cumsum([0] + [n[k] for k in LAYERS])))
        left = lambda m: float(sum(h[k][~m[k]].sum() for k in LAYERS))
        os.makedirs(WORK, exist_ok=True)
        np.savez(os.path.join(WORK, f"harm_{M}.npz"), choose=flat, test=join(h), uses=uses)      # for e43_3_reads.py
        out[M] = {p: {"places": {k: [int(j - first[k]) for j in sel[p] if first[k] <= j < first[k] + n[k]] for k in LAYERS}} for p in LAW}
        os.makedirs(OUT, exist_ok=True)
        json.dump(out, open(os.path.join(OUT, "placements.json"), "w"))
        out[M]["harm_left"], out[M]["reads"], out[M]["share"] = {}, {}, {}
        for p in PLACES:
            m = placement(M, p)
            out[M]["harm_left"][p], out[M]["reads"][p] = left(m), int(sum(m[k].sum() * USES[k] for k in LAYERS))
            out[M]["share"][p] = {k: float(m[k].mean()) for k in LAYERS}
            print(f"model {M}, {p:4s} {sum(int(m[k].sum()) for k in LAYERS):5d} weights, {out[M]['reads'][p]:7d} reads, harm left {left(m):8.4f}; "
                  + ", ".join(f"{k} {int(m[k].sum())} ({100 * m[k].mean():.1f} %)" for k in LAYERS), flush=True)
        out[M]["harm_layers"] = {k: float(h[k].sum()) for k in LAYERS}
    json.dump(out, open(os.path.join(OUT, "placements.json"), "w"))


def check(a):
    import torch
    import imc_torch as T
    lib = library()
    x, y = mnist(a.mnist, False)
    for M in a.models:
        net, q = Array(M, lib), quantized(x)
        ref = [V.read_hex_bytes(os.path.join(ROOT, "data", f"rtl_inputs_{M}", "images", f"img_{i:03d}.hex")) for i in range(1, 101)]
        assert (q[:100].reshape(100, -1) == np.array(ref)).all(), "a test image differs from that of the RTL"
        model = V.load_model(os.path.join(ROOT, "data", f"rtl_inputs_{M}"), os.path.join(ROOT, "data", f"rtl_inputs_{M}_v3"))
        tm = T.to_torch_model(model, dtype=torch.float64)
        for p in ("la5", "un5"):
            m = placement(M, p)
            for k in LAYERS:
                tm["mask"][k] = torch.tensor(m[k])
            net.program(m, 0)
            net.g0 = {k: np.where(m[k][..., None], 0, net.cells[k]).astype(np.float64) for k in LAYERS}       # no noise
            net.drift("cell", 0.0)
            for bits in (None, 5, 6, 8):
                net.set_readout(bits)
                mine = V.requant_fc3(net(q[:64]).astype(np.float64), net.shift["fc3"])
                theirs = T.forward_batch_t(q[:64].reshape(64, -1).astype(np.int64), tm, dict(T.DEFAULT_CFG, adc_bits=bits))[0].numpy()
                print(f"model {M}, {p}, {bits or 'no'} bits: {int((mine != theirs).sum())} of {mine.size} outputs differ from the accuracy study, by {int(np.abs(mine - theirs).max())} at most")
        net.program({k: np.ones(SHAPE[k], bool) for k in LAYERS}, 0)
        net.drift("cell", 0.0)
        net.set_readout(None)
        print(f"model {M}: exact accuracy {100 * (net.classes(q) == y).mean():.2f} %", flush=True)


def measure(a):
    lib = library()
    x, y = mnist(a.mnist, False)
    held = mnist(a.mnist, True)[0][-512:]
    path = os.path.join(OUT, "e43_accuracy.jsonl") if not a.part else os.path.join(WORK, f"part_{a.part}.jsonl")
    done = {tuple(json.loads(t)[k] for k in ("model", "place", "case", "readout", "seed")) for t in open(path)} if os.path.exists(path) else set()
    for M in a.models:
        net, q, qh = Array(M, lib), quantized(x), quantized(held)
        for rest in {"main": (False,), "rest": (True,), "all": (False, True)}[a.cases]:      # rest: 8 bits, and one exponent per weight
            for seed in a.seeds:
                for p in PLACES:
                    todo = [(c, v, r) for c, v in CASES for r in READOUTS if (r == "8" or c.startswith("weight")) == rest and (M, p, c, r, seed) not in done]
                    if not todo:
                        continue
                    net.program(placement(M, p), 1000 + seed)
                    scale = net.largest_sums(qh)
                    for case, sigma, r in todo:
                        net.drift(case, sigma)
                        c = READOUTS[r]
                        net.set_readout(c and c[0], scale if c and c[1] == "set" else None)
                        hit = net.classes(q) == y
                        with open(path, "a") as f:
                            f.write(json.dumps({"model": M, "place": p, "case": case, "readout": r, "seed": seed, "right": int(hit.sum()),
                                                "wrong_images": np.flatnonzero(~hit).tolist()}) + "\n")
                    print(f"model {M}, draw {seed}, {p}{', rest' if rest else ''} done", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["harm", "check", "measure"])
    ap.add_argument("--mnist", default=os.path.join(WORK, "mnist"))
    ap.add_argument("--models", nargs="+", default=["A", "B"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2, 3, 4])
    ap.add_argument("--cases", choices=["main", "rest", "all"], default="all")
    ap.add_argument("--part", default="", help="write to a part file in the work folder, for calls side by side")
    a = ap.parse_args()
    {"harm": harm, "check": check, "measure": measure}[a.step](a)


if __name__ == "__main__":
    main()
