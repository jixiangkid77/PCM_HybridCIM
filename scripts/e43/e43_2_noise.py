#!/usr/bin/env python3
"""E43.2: E43.1 with converters that are not ideal. Noise at the input of every conversion, normal with an rms of half a step of the converter,
and a fixed offset of every column, normal with an rms of a quarter or half a step: what is left after its calibration, with one converter for
each column. "both" is noise of half a step and an offset of a quarter. 5 and 6 bits, full scales in steps of two, `la5`, `gm5` and `hr5`,
everything else and the draws as in E43.1.

usage: python3 scripts/e43/e43_2_noise.py measure [--models A B] [--seeds 0 1 ...] [--part NAME] [--mnist DIR]
       python3 scripts/e43/e43_2_noise.py summary        -> reports/e43/e43_2_summary.txt and .json, from the records of E43, E43.1 and E43.2
"""
import argparse
import ctypes
import json
import os
import subprocess

import numpy as np

import e43_1_steps as S
import e43_law as L

KINDS = {"noise 0.5": (0.5, 0.0), "offset 0.25": (0.0, 0.25), "offset 0.5": (0.0, 0.5), "both": (0.5, 0.25)}          # rms in steps of the converter
PLACES = ("la5", "gm5", "hr5")


def library():
    L.library()
    so = os.path.join(L.WORK, "e43_2_array.so")
    subprocess.run(["gcc", "-O3", "-march=native", "-mprefer-vector-width=512", "-fno-math-errno", "-fno-trapping-math", "-shared", "-fPIC", "-o", so + f".{os.getpid()}",
                    os.path.join(L.HERE, "e43_2_array.c"), "-lm"], check=True)
    os.replace(so + f".{os.getpid()}", so)
    lib, p, i, f = ctypes.CDLL(so), ctypes.c_void_p, ctypes.c_int, ctypes.c_float
    lib.layer_noisy.argtypes = [i, i, ctypes.c_long, p, p, p, p, f, f, p, ctypes.c_uint64, p, p]
    return lib


class Noisy(L.Array):
    """The arrays of E43 behind converters with noise and offset"""

    def __init__(self, M, lib, noisy):
        super().__init__(M, lib)
        self.noisy, self.table = noisy, np.random.default_rng(4320).standard_normal((1 << 20) + 4096).astype(np.float32)

    def imperfect(self, kind, seed):
        noise, offset = KINDS[kind]
        self.noise, self.pick, rng = noise, np.random.default_rng([432, seed]), np.random.default_rng([433, seed])
        self.offset = {k: (offset * rng.standard_normal((2, 4, -(-L.SHAPE[k][1] // L.SUB), L.SHAPE[k][0]))).astype(np.float32).copy() for k in L.LAYERS}

    def mvm(self, k, v, top=None):
        if top is not None or not self.g0[k].any() or getattr(self, "noise", None) is None:
            return super().mvm(k, v, top)
        n, K = L.SHAPE[k]
        exact = v.astype(np.float32) @ np.where(self.mask[k], self.w[k], 0).astype(np.float32).T + self.b[k].astype(np.float32)
        pos = self.w[k] > 0
        g = np.stack([np.where((pos if s == 0 else ~pos)[..., None], self.gt[k], 0) for s in range(2)])
        g = np.ascontiguousarray(g.transpose(0, 3, 2, 1), np.float32)
        used = np.stack([(g[:, :, a:a + L.SUB] != 0).any(2) for a in range(0, K, L.SUB)], 2).astype(np.uint8).copy()
        out = np.empty((len(v), n), np.float32)
        self.noisy.layer_noisy(K, n, len(v), L.ptr(np.ascontiguousarray(v)), L.ptr(g), L.ptr(used), L.ptr(self.fs[k]), self.levels, self.noise, L.ptr(self.offset[k]),
                               int(self.pick.integers(1, 1 << 62)), L.ptr(self.table), L.ptr(out))
        return exact + np.float32(self.gain[k]) * out


def measure(a):
    noisy = library()
    lib = L.library()
    x, y = L.mnist(a.mnist, False)
    held = L.mnist(a.mnist, True)[0][-512:]
    path = os.path.join(L.OUT, "e43_2_accuracy.jsonl") if not a.part else os.path.join(L.WORK, f"noise_{a.part}.jsonl")
    done = {tuple(json.loads(t)[k] for k in ("model", "place", "case", "readout", "kind", "seed")) for t in open(path)} if os.path.exists(path) else set()
    for M in a.models:
        net, q, qh = Noisy(M, lib, noisy), L.quantized(x), L.quantized(held)
        for seed in a.seeds:
            for p in PLACES:
                todo = [(c, v, r, k) for c, v in S.CASES for r in S.READOUTS for k in KINDS if (M, p, c, r, k, seed) not in done]
                if not todo:
                    continue
                net.program(L.placement(M, p), 1000 + seed)
                net.noise = None
                steps = S.step_of(net.largest_sums(qh))
                for case, sigma, r, kind in todo:
                    net.drift(case, sigma)
                    S.set_steps(net, S.READOUTS[r], steps)
                    net.imperfect(kind, seed)
                    hit = net.classes(q) == y
                    with open(path, "a") as f:
                        f.write(json.dumps({"model": M, "place": p, "case": case, "readout": r, "kind": kind, "seed": seed, "right": int(hit.sum()),
                                            "wrong_images": np.flatnonzero(~hit).tolist()}) + "\n")
                print(f"model {M}, draw {seed}, {p} done", flush=True)


def summary(a):
    R, res = S.records("e43_accuracy.jsonl", "e43_1_accuracy.jsonl", "e43_2_accuracy.jsonl"), {}
    text = ["E43.2: converters with noise and offset, LeNet-5, five draws, 10,000 images, full scales in steps of two; points, mean and 95 % interval", "",
            f"{'':10s}{'readout':22s}{'1 s (%)':>9s}{'10^6 s (%)':>11s}   cost before drift       drift loss less that of the ideal converter"]
    for M in "AB":
        for p in PLACES:
            i0, i1 = R[M, p, "t0", "ideal"], R[M, p, "cell 0.03", "ideal"]
            for r in S.READOUTS:
                for kind in ("", *KINDS):
                    k = r + (f", {kind}" if kind else "")
                    t0, t1 = ({s: v for s, v in R[M, p, c, k].items() if s < 5} for c in ("t0", "cell 0.03"))
                    c, d = S.points((1, i0), (-1, t0)), S.points((1, t0), (-1, t1), (-1, i0), (1, i1))
                    res[f"{M} {p} {k}"] = {"t0": S.A32.mean_of(t0), "drift": S.A32.mean_of(t1), "cost": c, "more_loss": d}
                    text.append(f"{M} {p:8s}{k:22s}{S.A32.mean_of(t0):9.2f}{S.A32.mean_of(t1):11.2f}   " + "{:+.2f} [{:+.2f}, {:+.2f}]    {:+.2f} [{:+.2f}, {:+.2f}]".format(*c, *d))
    text.append("")
    for M in "AB":
        for x, z in (("hr5", "la5"), ("hr5", "gm5")):
            for r in S.READOUTS:
                for kind in KINDS:
                    k = f"{r}, {kind}"
                    v = res[f"{M} {x} - {z} {k}"] = S.points((1, R[M, x, "cell 0.03", k]), (-1, R[M, z, "cell 0.03", k]))
                    text.append(f"{M} after drift, {x} less {z}, {k}: " + "{:+.2f} [{:+.2f}, {:+.2f}]".format(*v))
    print("\n".join(text))
    open(os.path.join(L.OUT, "e43_2_summary.txt"), "w").write("\n".join(text) + "\n")
    json.dump(res, open(os.path.join(L.OUT, "e43_2_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["measure", "summary"])
    ap.add_argument("--mnist", default=os.path.join(L.WORK, "mnist"))
    ap.add_argument("--models", nargs="+", default=["A", "B"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2, 3, 4])
    ap.add_argument("--part", default="")
    a = ap.parse_args()
    {"measure": measure, "summary": summary}[a.step](a)
