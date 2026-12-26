#!/usr/bin/env python3
"""P2R-E41: steps for the activity of the netlists (rtl/e41/tb/tb_e41_gate.v).

Number of protected weights per step: from e40_stat.json for an allocation (all layers, by use), N steps at evenly
spaced quantiles in random order; "all" for steps with every lane protected; "lenet" for the mix of LeNet-5 Model A at 5 %, K = 25, as a check against E38; "full"
for all weights computed digitally, aligned. Lanes: random. Activations: those of consecutive steps of LeNet-5 (E37's record), joined to K lanes.
Weights: drawn from the protected weights of LeNet-5 Model A.
usage: e41_stim.py --k K --m M --dist la5|...|lenet|full --rec st_A_5_in.txt --out PREFIX [--stat F] [--steps N] [--early] [--gaps]
"""
import argparse, glob, json
import numpy as np

ap = argparse.ArgumentParser()
for a in ("--k", "--m"): ap.add_argument(a, type=int, required=True)
ap.add_argument("--dist", required=True); ap.add_argument("--rec", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--stat"); ap.add_argument("--steps", type=int, default=200); ap.add_argument("--T", type=int, default=9)
ap.add_argument("--early", action="store_true"); ap.add_argument("--gaps", action="store_true"); ap.add_argument("--weights", default="reports/e37/tables/bank8_A_5_*.hex")
a = ap.parse_args(); K, M, N, T, Q = a.k, a.m, a.steps, a.T, (a.T - 1) // 2
rng = np.random.default_rng(41)
q = (np.arange(N) + 0.5) / N
if a.dist in ("full", "all"): n = np.full(N, K)
elif a.dist == "lenet":                      # conv1 4704 steps with all, conv2 9600 with 61.71 %, the rest 2380 steps with about 1 %
    n = np.concatenate([np.full(round(N * 4704 / 16684), 25), rng.binomial(25, 0.6171, round(N * 9600 / 16684))]); n = np.concatenate([n, rng.binomial(25, 0.012, N - len(n))])
else:
    st = json.load(open(a.stat)); h = np.zeros(K + 1)
    for p, c in st["count"][a.dist][str(K)].items():
        for i, v in c.items(): h[int(i)] += v * st["layers"][p]["uses"]
    n = np.searchsorted(np.cumsum(h) / h.sum(), q)
n = rng.permutation(n)
rec = [l.split()[4] for l in open(a.rec) if len(l.split()) >= 5]
rec = np.array([np.frombuffer(bytes.fromhex(x)[::-1], np.int8) for x in rec if len(x) == 50])
W = np.concatenate([[int(x, 16) for x in open(f).read().split() if "@" not in x and "/" not in x] for f in sorted(glob.glob(a.weights))]).astype(np.uint8).view(np.int8)
W = W[W != 0]
SZ = 4096; mem = rng.choice(W, SZ)
open(a.out + "_mem.hex", "w").write("\n".join(f"{int(x) & 255:02x}" for x in mem) + "\n")
parts = -(-K // 25); place = 0; cyc = pad = 0
with open(a.out + "_steps.txt", "w") as f:
    for i, k in enumerate(n.tolist()):
        j = int(rng.integers(0, len(rec) - parts)); v = np.concatenate(rec[j:j + parts])[:K]
        lanes = np.sort(rng.permutation(K)[:k]); mask = np.zeros(K, int); mask[lanes] = 1
        if place + 2 * K + M > SZ: place = place % M
        o = place % M; rows = max(1, -(-(o + k) // M))
        if a.dist == "full": place += -place % M; o = 0; rows = -(-K // M)
        elif a.gaps and rows > Q and max(1, -(-k // M)) < rows: pad += M - o; place += M - o; rows = max(1, -(-k // M))
        s = int((v[lanes].astype(int) * mem[place:place + k].astype(int)).sum())
        gap = max(T + 1, 2 * rows + 2) if a.early else T + 1
        f.write(f"{place:x} {int(''.join(map(str, mask[::-1])), 2):x} {int.from_bytes(v.tobytes(), 'little'):x} {gap} {s}\n")
        place += k; cyc += gap
print(f"{a.dist} K = {K}, M = {M}: {N} steps, {n.sum()} protected weights ({n.mean():.2f} a step), {pad} words empty, {cyc} cycles")
