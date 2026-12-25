#!/usr/bin/env python3
"""layer_limit.py   What a limit per layer costs under drift, from the evaluations of E32 and E33.

A unit that corrects at most a tenth of the weights of a layer and takes them by magnitude protects a part of allocation
u10, the 10 % of largest magnitude in every layer. I compare the drift loss of u10, acc(1 s) - acc(t), with that of the
layer-aware allocations without such a limit, at half the weights (la5) and at the same number (la10). ResNet-50, 5,000 validation images, ideal converter, programming noise on programmed cells, five seeds;
intervals as in scripts/colab/e32/e32_analyze.py.

It also writes the share of every layer that the layer-aware allocations protect, and how much of each allocation a memory
for a tenth of every layer could hold.

Usage (from the repository root): python3 scripts/analysis/layer_limit.py
Output: reports/analysis/layer_limit.txt and .json
"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "colab", "e32"))
import e32_analyze as A  # noqa: E402
import e32_core as E  # noqa: E402

MODELS = [("g0.049-0.004-c-cl", 1e6), ("g0.049-0.008-c-cl", 1e6), ("g0.049-0.008-c-cl", 3e7), ("g0.049-0.012-c-cl", 1e6), ("g0.049-0.016-c-cl", 1e6), ("g0.049-0.016-c-cl", 3e7),
          ("g0.049-0.02-c-cl", 1e6), ("g0.049-0.03-c-cl", 1e6), ("g0.049-0.03-c-cl", 3e7), ("g0.049-0.045-c-cl", 1e6), ("ibm0.5-c-cl", 1e6), ("ibm0.25-c-cl", 1e6), ("g0.049-0.03-w-op", 1e6)]


def main():
    rows = [json.loads(x) for x in open(os.path.join(ROOT, "reports", "e32", "set_a", "e32.jsonl"))]
    D = A.Cells(rows)
    log, out = [], []

    def say(x):
        log.append(x)
        print(x)
    say("drift loss in points (95 % interval); u10: 10 % of every layer, la5 and la10: layer-aware, 5 % and 10 % of the network")
    say(f"{'drift model':20s} {'t (s)':>7s}   {'u10':^22s} {'la5':^22s} {'u10 - la5':^22s} {'u10 - la10':^22s}")
    for m, t in MODELS:
        c = {a: (D.base(a, "phys"), D.get(a, "phys", m, t)) for a in ("u10", "la5", "la10")}
        L = {a: [(1.0, c[a][0]), (-1.0, c[a][1])] for a in c}
        neg = lambda x: [(-w, d) for w, d in x]
        r = {"u10": A.contrast(L["u10"]), "la5": A.contrast(L["la5"]), "la10": A.contrast(L["la10"]), "u10 - la5": A.contrast(L["u10"] + neg(L["la5"])),
             "u10 - la10": A.contrast(L["u10"] + neg(L["la10"]))}
        out.append({"model": m, "t": t, "contrasts": {k: A.jsonable(v) for k, v in r.items()}})
        f = lambda p: f"{p['mean']:.2f} ({p['ci'][0]:.2f} to {p['ci'][1]:.2f})"
        say(f"{m:20s} {t:7.0e}   " + " ".join(f"{f(r[k]):>22s}" for k in ("u10", "la5", "u10 - la5", "u10 - la10")))
    sens, size = E.load_sensitivity(os.path.join(ROOT, "data", "p1_resnet50", "Data_StepB1_LayerSensitivity_AGG.csv"))
    total, shares = sum(size.values()), {}
    say(f"\nlayers of ResNet-50 ({len(size)}, {total:,d} weights) under the layer-aware allocation")
    for b in (5, 10, 20, 50):
        r = E.p1_layer_aware_ratios(size, sens, b / 100)
        shares[f"la{b}"] = {k: float(v) for k, v in r.items()}
        used, v = sum(r[k] * size[k] for k in size), sorted(r.values())
        say(f"la{b:<3d} {100 * v[0]:6.2f} to {100 * v[-1]:.0f} % of a layer, median {100 * (v[26] + v[27]) / 2:.1f} %; above a tenth {sum(x > 0.1 for x in v)}, in full {sum(x > 0.9999 for x in v)}; "
            f"a memory for a tenth of every layer holds {100 * sum(min(r[k], 0.1) * size[k] for k in size) / used:.1f} % of the protected weights")
    os.makedirs(os.path.join(ROOT, "reports", "analysis"), exist_ok=True)
    open(os.path.join(ROOT, "reports", "analysis", "layer_limit.txt"), "w").write("\n".join(log) + "\n")
    json.dump({"drift_loss": out, "shares": shares}, open(os.path.join(ROOT, "reports", "analysis", "layer_limit.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
