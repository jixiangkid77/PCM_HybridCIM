#!/usr/bin/env python3
"""E43.3: the law against the largest weights at the same number of reads, LeNet-5. In E43 the priced placement hr5 reads more words than gm5
in model A and fewer in model B. Here the price per read is raised until the placement reads no more than gm5: `hg5`, as many weights as all
others. Harm from the half of the training images that chooses (e43_law.py harm keeps it in the work folder). Accuracy with the ideal converter
and with 5 bits and full scales in steps of two, ten draws, those of E43.

usage: python3 scripts/e43/e43_3_reads.py measure [--models A B] [--seeds 0 1 ...] [--mnist DIR]
       python3 scripts/e43/e43_3_reads.py summary        -> reports/e43/e43_3_summary.txt and .json
"""
import argparse
import json
import os

import numpy as np

import e43_1_steps as S
import e43_law as L

READOUTS = {"ideal": None, "5 step": 5}
PLACES = os.path.join(L.OUT, "e43_3_placements.json")


def choose(M):
    """the 3,074 weights of least harm left whose reads do not exceed those of gm5"""
    z, P = np.load(os.path.join(L.WORK, f"harm_{M}.npz")), json.load(open(os.path.join(L.OUT, "placements.json")))[M]
    v, uses, cap, N = z["choose"], z["uses"], P["reads"]["gm5"], int(sum(m.sum() for m in L.placement(M, "la5").values()))
    pick = lambda c: np.sort(np.argsort(-(v - c * uses), kind="stable")[:N])
    lo, hi = 1e-15, v.max()
    if uses[pick(0.0)].sum() <= cap:
        i = pick(0.0)
    else:
        for _ in range(60):
            mid = (lo * hi) ** 0.5
            lo, hi = (mid, hi) if uses[pick(mid)].sum() > cap else (lo, mid)
        i = pick(hi)
    keep = np.ones(len(v), bool)
    keep[i] = False
    out, a = {}, 0
    for k in L.LAYERS:
        n = L.SHAPE[k][0] * L.SHAPE[k][1]
        out[k] = [int(j - a) for j in i if a <= j < a + n]
        a += n
    return {"places": out, "reads": int(uses[i].sum()), "reads_gm5": cap, "harm_left": float(z["test"][keep].sum()), "harm_left_gm5": P["harm_left"]["gm5"], "weights": N}


def measure(a):
    lib = L.library()
    x, y = L.mnist(a.mnist, False)
    held, path = L.mnist(a.mnist, True)[0][-512:], os.path.join(L.OUT, "e43_3_accuracy.jsonl")
    Z = {M: choose(M) for M in "AB"}
    json.dump(Z, open(PLACES, "w"))
    done = {tuple(json.loads(t)[k] for k in ("model", "case", "readout", "seed")) for t in open(path)} if os.path.exists(path) else set()
    for M in a.models:
        print(M, {k: v for k, v in Z[M].items() if k != "places"}, {k: len(v) for k, v in Z[M]["places"].items()}, flush=True)
        net, q, qh, mask = L.Array(M, lib), L.quantized(x), L.quantized(held), {}
        for k in L.LAYERS:
            m = np.zeros(L.SHAPE[k][0] * L.SHAPE[k][1], bool)
            m[Z[M]["places"][k]] = True
            mask[k] = m.reshape(L.SHAPE[k])
        for seed in a.seeds:
            net.program(mask, 1000 + seed)
            steps = S.step_of(net.largest_sums(qh))
            for case, sigma in S.CASES:
                for r in READOUTS:
                    if (M, case, r, seed) in done:
                        continue
                    net.drift(case, sigma)
                    if r == "ideal":
                        net.set_readout(None)
                    else:
                        S.set_steps(net, READOUTS[r], steps)
                    hit = net.classes(q) == y
                    with open(path, "a") as f:
                        f.write(json.dumps({"model": M, "place": "hg5", "case": case, "readout": r, "seed": seed, "right": int(hit.sum()), "wrong_images": np.flatnonzero(~hit).tolist()}) + "\n")


def summary(a):
    R, Z, res = S.records("e43_accuracy.jsonl", "e43_1_accuracy.jsonl", "e43_3_accuracy.jsonl"), json.load(open(PLACES)), {}
    text = ["E43.3: the law against the largest weights at the same number of reads, LeNet-5, ten draws; points, mean and 95 % interval", ""]
    for M in "AB":
        z = Z[M]
        text.append(f"{M} hg5: {z['weights']} weights, {z['reads']} reads (gm5 {z['reads_gm5']}), harm left {z['harm_left']:.4f} (gm5 {z['harm_left_gm5']:.4f})")
        for r in READOUTS:
            t0, t1 = R[M, "hg5", "t0", r], R[M, "hg5", "cell 0.03", r]
            res[f"{M} {r}"] = {"t0": S.A32.mean_of(t0), "drift": S.A32.mean_of(t1)}
            for z2 in ("gm5", "la5", "hr5"):
                res[f"{M} hg5 - {z2} {r}"] = S.points((1, t1), (-1, R[M, z2, "cell 0.03", r]))
            text.append(f"  {r:7s} 1 s {S.A32.mean_of(t0):.2f} %, 10^6 s {S.A32.mean_of(t1):.2f} %; after drift less " + ", ".join("{} {:+.2f} [{:+.2f}, {:+.2f}]".format(z2, *res[f"{M} hg5 - {z2} {r}"]) for z2 in ("gm5", "la5", "hr5")))
    print("\n".join(text))
    open(os.path.join(L.OUT, "e43_3_summary.txt"), "w").write("\n".join(text) + "\n")
    json.dump(res, open(os.path.join(L.OUT, "e43_3_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["measure", "summary"])
    ap.add_argument("--mnist", default=os.path.join(L.WORK, "mnist"))
    ap.add_argument("--models", nargs="+", default=["A", "B"])
    ap.add_argument("--seeds", nargs="+", type=int, default=list(range(10)))
    a = ap.parse_args()
    {"measure": measure, "summary": summary}[a.step](a)
