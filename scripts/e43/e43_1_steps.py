#!/usr/bin/env python3
"""E43.1: the full scale of the converters in steps of two. The full scale of "5 set" in E43 is any value; the codes of different digits
would then need a multiplication before they are added. Here the full scale of a layer and digit is 3 x 64 levels divided by a power of two,
the smallest that holds the largest partial sum of 512 training images at 1 s. All subarrays of a layer and digit share it. The codes are
then added with shifts, as with the fixed full scale. Everything else is that of E43, with the same draws.

usage: python3 scripts/e43/e43_1_steps.py measure [--models A B] [--seeds 0 1 ...] [--part NAME] [--mnist DIR]
       python3 scripts/e43/e43_1_steps.py summary        -> reports/e43/e43_1_summary.txt and .json, from the records of E43 and E43.1
"""
import argparse
import json
import os
import sys

import numpy as np

import e43_law as L

sys.path[:0] = [os.path.join(L.ROOT, "scripts", "colab", *x) for x in (("e32",), ("e22", "e22e"))]
import e22_io as IO  # noqa: E402
import e32_analyze as A32  # noqa: E402

PLACES, CASES = ("none", "la5", "gm5", "hr5"), (("t0", 0.0), ("cell 0.03", 0.03))
READOUTS = {"5 step": 5, "6 step": 6}
FULL = 3.0 * L.SUB


def step_of(scale):
    """number of halvings of the largest full scale, per layer and digit"""
    return {k: [int(np.floor(np.log2(FULL / v))) if v > 0 else 0 for v in scale[k]] for k in L.LAYERS}


def set_steps(net, bits, steps):
    net.levels, net.fs = float(2 ** bits - 1), {}
    for k in L.LAYERS:
        tiles = -(-L.SHAPE[k][1] // L.SUB)
        net.fs[k] = np.repeat((FULL / 2.0 ** np.array(steps[k]))[:, None] / net.gain[k], tiles, 1).astype(np.float32).copy()


def measure(a):
    lib = L.library()
    x, y = L.mnist(a.mnist, False)
    held = L.mnist(a.mnist, True)[0][-512:]
    path = os.path.join(L.OUT, "e43_1_accuracy.jsonl") if not a.part else os.path.join(L.WORK, f"steps_{a.part}.jsonl")
    done = {tuple(json.loads(t)[k] for k in ("model", "place", "case", "readout", "seed")) for t in open(path)} if os.path.exists(path) else set()
    for M in a.models:
        net, q, qh = L.Array(M, lib), L.quantized(x), L.quantized(held)
        for seed in a.seeds:
            for p in PLACES:
                todo = [(c, v, r) for c, v in CASES for r in READOUTS if (M, p, c, r, seed) not in done]
                if not todo:
                    continue
                net.program(L.placement(M, p), 1000 + seed)
                steps = step_of(net.largest_sums(qh))
                for case, sigma, r in todo:
                    net.drift(case, sigma)
                    set_steps(net, READOUTS[r], steps)
                    hit = net.classes(q) == y
                    with open(path, "a") as f:
                        f.write(json.dumps({"model": M, "place": p, "case": case, "readout": r, "seed": seed, "right": int(hit.sum()), "halvings": steps,
                                            "wrong_images": np.flatnonzero(~hit).tolist()}) + "\n")
                print(f"model {M}, draw {seed}, {p} done", flush=True)


def records(*files):
    """{(model, place, case, readout or readout and kind): {draw: (accuracy in %, packed hits, images)}}, the form of e32_analyze.contrast"""
    out = {}
    for f in files:
        for t in open(os.path.join(L.OUT, f)):
            r = json.loads(t)
            if r["case"] in dict(CASES):
                h = np.ones(10000, bool)
                h[r["wrong_images"]] = False
                k = (r["model"], r["place"], r["case"], r["readout"] + (f", {r['kind']}" if "kind" in r else ""))
                out.setdefault(k, {})[r["seed"]] = (100 * float(h.mean()), IO.pack_hits(h), 10000)
    return out


def points(*terms):
    """mean and 95 % interval, the union of a paired t interval and a bootstrap over draws and images, as in E43"""
    d = A32.contrast(list(terms), reps=1000)
    return [d["mean"], *d["ci"]]


def summary(a):
    R, res = records("e43_accuracy.jsonl", "e43_1_accuracy.jsonl"), {}
    halve = {M: [v for t in open(os.path.join(L.OUT, "e43_1_accuracy.jsonl")) for r in [json.loads(t)] if r["model"] == M for k in L.LAYERS for v in r["halvings"][k]] for M in "AB"}
    text = ["E43.1: full scale in steps of two, LeNet-5, ten draws, 10,000 images; points, mean and 95 % interval (union of a paired t interval and a two-level bootstrap)", "",
            f"{'':12s}{'readout':10s}{'1 s (%)':>10s}{'10^6 s (%)':>12s}   cost before drift       drift loss less that of the ideal converter"]
    for M in "AB":
        for p in PLACES:
            i0, i1 = R[M, p, "t0", "ideal"], R[M, p, "cell 0.03", "ideal"]
            for r in ("ideal", "5 set", *READOUTS):
                t0, t1 = R[M, p, "t0", r], R[M, p, "cell 0.03", r]
                c, d = points((1, i0), (-1, t0)), points((1, t0), (-1, t1), (-1, i0), (1, i1))
                res[f"{M} {p} {r}"] = {"t0": A32.mean_of(t0), "drift": A32.mean_of(t1), "cost": c, "more_loss": d}
                text.append(f"{M} {p:10s}{r:10s}{A32.mean_of(t0):10.2f}{A32.mean_of(t1):12.2f}" + ("" if r == "ideal" else "   {:+.2f} [{:+.2f}, {:+.2f}]    {:+.2f} [{:+.2f}, {:+.2f}]".format(*c, *d)))
    text.append("")
    for M in "AB":
        for x, z in (("hr5", "la5"), ("hr5", "gm5")):
            for r in READOUTS:
                v = res[f"{M} {x} - {z} {r}"] = points((1, R[M, x, "cell 0.03", r]), (-1, R[M, z, "cell 0.03", r]))
                text.append(f"{M} after drift, {x} less {z}, {r}: " + "{:+.2f} [{:+.2f}, {:+.2f}]".format(*v))
    for M in "AB":
        v = [x for x in halve[M] if x]
        res[f"{M} halvings"] = [min(v), max(v)]
        text.append(f"{M} full scales in use: 192 levels halved {min(v)} to {max(v)} times")
    print("\n".join(text))
    open(os.path.join(L.OUT, "e43_1_summary.txt"), "w").write("\n".join(text) + "\n")
    json.dump(res, open(os.path.join(L.OUT, "e43_1_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["measure", "summary"])
    ap.add_argument("--mnist", default=os.path.join(L.WORK, "mnist"))
    ap.add_argument("--models", nargs="+", default=["A", "B"])
    ap.add_argument("--seeds", nargs="+", type=int, default=list(range(10)))
    ap.add_argument("--part", default="")
    a = ap.parse_args()
    {"measure": measure, "summary": summary}[a.step](a)
