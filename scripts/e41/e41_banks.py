#!/usr/bin/env python3
"""P2R-E41: how many banks the exact path needs with the placements of E40.

A step with n protected weights, the first in bank f, takes r = max(1, ceil((f + n) / M)) rows and holds the path
for 2 r + 1 cycles (rtl/e41/e41_exact.v, EARLY = 1). The conversion takes T cycles, the next step starts one
cycle later; a step that needs longer makes the converter wait 2 r + 1 - T cycles. Every first bank is equally
likely. n comes from E40: for every allocation, layer and array height K the number of (output, array) pairs with
n protected weights, each used once per output position.

  dense      M of the rule for a store without gaps: no step waits at any placement (scripts/analysis/bank_rule.py)
  gaps       M = ceil(K / Q), Q = floor((T - 1) / 2) rows: a step that would take more than Q rows starts at bank 0
             of the next row instead. Off + n > Q M needs n > (Q - 1) M, so fewer than n / (Q - 1) words stay empty.
             The map gives the first place of every step, so the circuit is the same.
  digital    banks for all K weights at the same pace, aligned: ceil(K / floor((T - 1) / 2))
  at 1 %     smallest power of two with a mean wait of at most 1 % of the time, over the inference and in the
             layer that waits most, with gaps before the steps that would wait and take fewer rows from bank 0
  empty      words left empty, in % of the stored ones, for M of "gaps" as a power of two; the steps of a layer in
             random order, those of a fully protected layer as they are

usage: e41_banks.py --stat e40_stat.json [--out e41_banks]   writes .txt and .json
"""
import argparse, json
import numpy as np

def fixed(K, T):
    return -(-(K - 1) // ((T - 1) // 2 - 1))

def digital(K, T):
    return -(-K // ((T - 1) // 2))

def p2(m):
    return 1 << (int(m) - 1).bit_length() if m > 1 else 1

def wait(K, M, T, gaps=True):
    """mean wait in cycles for n = 0 .. K"""
    n = np.arange(K + 1)[:, None]; f = np.arange(M)[None, :]
    r = np.maximum(1, -(-((0 if gaps else 1) * f + n) // M))
    return np.maximum(0, 2 * r + 1 - T).mean(axis=1)

def empty(K, M, T, lay, L, rng):
    """words left empty and words stored, the steps of every layer in the order in which they are stored"""
    Q = (T - 1) // 2; lost = held = 0
    for p, h in lay.items():
        fan, out = L[p]["fan_in"], L[p]["outputs"]
        w = np.array([min(K, fan - i) for i in range(0, fan, K)])
        if (h * np.arange(K + 1)).sum() == fan * out: seq = np.tile(w, out)
        else: seq = rng.permutation(np.repeat(np.arange(K + 1), h.astype(int)))
        f = 0
        for n in seq.tolist():
            if -(-(f + n) // M) > Q and -(-n // M) < -(-(f + n) // M): lost += M - f; f = 0
            f = (f + n) % M
        held += int(seq.sum())
    return lost, held

def check(kmax=64, tmax=40):
    """the rule with gaps by enumeration: enough banks, one fewer is not enough, and the bound of the empty words"""
    pairs = 0
    for K in range(2, kmax + 1):
        for T in range(5, tmax + 1):
            Q = (T - 1) // 2; M = digital(K, T); pairs += 1
            for f in range(M):
                for n in range(1, K + 1):
                    g = M - f if -(-(f + n) // M) > Q else 0
                    assert -(-((0 if g else f) + n) // M) <= Q and g * (Q - 1) < n
            assert M == 1 or -(-K // (M - 1)) > Q      # K products in Q turns need K / Q multipliers, however they are stored
    return pairs

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stat", required=True); ap.add_argument("--out", default="reports/e41/e41_banks"); a = ap.parse_args()
    st = json.load(open(a.stat)); L = st["layers"]; rng = np.random.default_rng(41); res = {"dense": {}, "digital": {}, "alloc": {}}; txt = []
    say = lambda s="": (print(s), txt.append(s))
    say("P2R-E41: banks of the exact path, ResNet-50, protected weights of E40; T: cycles of a conversion")
    say(f"rule with gaps: {check():,} pairs of K = 2 to 64 and T = 5 to 40, every first bank and number of protected weights: "
        "all fit, none with one bank fewer, empty words always fewer than n / (Q - 1)")
    for T in (9, 18, 36):
        say(f"\nT = {T}\n                                          " + "".join(f"{'K = ' + str(K):>34s}" for K in st["rows"]))
        for nm, fn in (("dense", fixed), ("digital", digital)):
            res[nm][str(T)] = {str(K): [fn(K, T), p2(fn(K, T))] for K in st["rows"]}
        say("any placement, no gaps                    " + "".join(f"{fixed(K, T):>26d} -> {p2(fixed(K, T)):4d}" for K in st["rows"]))
        say("any placement, gaps; all weights digital  " + "".join(f"{digital(K, T):>26d} -> {p2(digital(K, T)):4d}" for K in st["rows"]))
        say("allocation   share of weights  of reads   " + "".join(f"{'mean  p99 M(all) M(layer) empty':>34s}" for K in st["rows"]))
        for al, c in st["count"].items():
            e = res["alloc"].setdefault(al, {}); row = []
            for K in st["rows"]:
                lay = {p: np.array([h.get(str(i), 0) for i in range(K + 1)], float) for p, h in c[str(K)].items()}
                tot = sum(h * L[p]["uses"] for p, h in lay.items()); n = np.arange(K + 1)
                if K == st["rows"][0]:
                    e["weights"] = float(sum((h * n).sum() for h in lay.values()) / sum(L[p]["outputs"] * L[p]["fan_in"] for p in lay))
                    e["reads"] = float(sum((h * n).sum() * L[p]["uses"] for p, h in lay.items()) / sum(L[p]["outputs"] * L[p]["fan_in"] * L[p]["uses"] for p in lay))
                q = {"mean": float((tot * n).sum() / tot.sum()), "p99": int(np.searchsorted(np.cumsum(tot) / tot.sum(), 0.99)), "max": int(np.flatnonzero(tot).max())}
                w = {}
                M = 1
                while M <= 2 * K:
                    x = wait(K, M, T); al_ = float((tot * x).sum() / tot.sum() / (T + 1)); wl = max(float((h * x).sum() / h.sum() / (T + 1)) for h in lay.values() if h.sum())
                    w[M] = (al_, wl); M *= 2
                q["wait"] = {str(m): v for m, v in w.items()}
                q["m_all"] = next(m for m, v in w.items() if v[0] <= 0.01); q["m_layer"] = next(m for m, v in w.items() if v[1] <= 0.01)
                q["m_all_dense"] = next(m for m in w if float((tot * wait(K, m, T, False)).sum() / tot.sum() / (T + 1)) <= 0.01)
                if T == 9: q["empty"] = empty(K, p2(digital(K, T)), T, lay, L, rng)
                e.setdefault("T" + str(T), {})[str(K)] = q
                row.append(f"{q['mean']:>9.2f} {q['p99']:4d} {q['m_all']:6d} {q['m_layer']:7d} " + (f"{100 * q['empty'][0] / q['empty'][1]:5.2f}" if T == 9 else "     "))
            say(f"{al:10s} {100 * e['weights']:14.2f} % {100 * e['reads']:7.2f} %  " + "".join(row))
    json.dump(res, open(a.out + ".json", "w"), indent=1); open(a.out + ".txt", "w").write("\n".join(txt) + "\n")

if __name__ == "__main__":
    main()
