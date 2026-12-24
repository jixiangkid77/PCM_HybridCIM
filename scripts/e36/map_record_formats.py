#!/usr/bin/env python3
"""
map_record_formats.py   The address map of E9.1 against other records of the protected weights.

For the two LeNet-5 allocations I compare the bits per weight of
  map      one 37-bit word per entry of 25 weights (25 assignment bits and a 12-bit count), and the
           protected weights themselves at 8 bit each;
  entries  the index format of SEC-CiM+ (doi 10.1145/3812655): 10 bit (7-bit row, 3-bit signed
           value) for every nonzero 2-bit cell of a protected weight, and a 6-bit base row and a
           column bitmap for every unit of 8 x 8 or 16 x 16 cells (14 or 22 bit). An entry holds
           position and value. I count four cells per weight; a differential pair doubles the
           units, so the totals are lower bounds;
  bound    log2 of the number of assignments with the same protected count in every layer.
I also give the share of the cells of each layer that would need an entry, with both arrays of the
differential pair counted, against the 2.0 and 6.0 % of the cells that memories of 10 and 30 % of a
128 x 128 array of 2-bit cells can hold, and the protected fraction at which both records are equal.

For ResNet-50 I give the size of the map with one 22-bit count per entry and with the count kept
once per 16 entries and a 9-bit offset in each word, the bound at every budget, and the number of
layers that the layer-aware allocation protects in full and by more than a tenth.

Inputs: data/rtl_inputs_<M> (weights, protected indices), data/p1_resnet50 (layer sensitivities),
scripts/colab/e32/e32_core.py (the allocation).
Usage (from the repository root):
  python3 scripts/e36/map_record_formats.py --out reports/e36/map_record_formats.json
"""
import argparse
import csv
import json
import math
import os
import re

import numpy as np

LAYERS = [("conv1", 150, 25), ("conv2", 2400, 150), ("fc1", 48000, 400), ("fc2", 10080, 120),
          ("fc3", 840, 84)]                      # weights, fan-in
LANES = 25
WORD_BITS = 37
ENTRY_BITS = 10
UNITS = {"8x8": (14, 64), "16x16": (22, 256)}    # bits and cells per unit
CELLS = 4                                        # 2-bit cells per INT8 weight
BUDGETS = (0.05, 0.10, 0.20, 0.30, 0.50)


def read_hex(path):
    with open(path) as fh:
        return np.array([int(x, 16) for x in fh.read().split()])


def log2_binom(n, k):
    return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)) / math.log(2)


def lenet(root, model):
    base = os.path.join(root, "data", f"rtl_inputs_{model}")
    n_all = k_all = words = cells_all = 0
    bound = 0.0
    layers = {}
    for name, n, fan_in in LAYERS:
        w = read_hex(os.path.join(base, f"weights_{name}.hex"))
        w = np.where(w > 127, w - 256, w)
        idx = read_hex(os.path.join(base, f"idx_{name}_sram.hex"))
        assert len(w) == n and len(set(idx.tolist())) == len(idx)
        mag = np.abs(w[idx])
        nz = int(sum((((mag >> (2 * j)) & 3) > 0).sum() for j in range(CELLS)))
        k = len(idx)
        layers[name] = {"weights": n, "protected": k, "fraction": k / n, "nonzero_cells": nz,
                        "share_of_cells_of_the_pair": nz / (2 * CELLS * n)}
        n_all, k_all, cells_all = n_all + n, k_all + k, cells_all + nz
        words += n // fan_in * math.ceil(fan_in / LANES)
        bound += log2_binom(n, k)
    map_bpw = WORD_BITS * words / n_all
    per_protected = ENTRY_BITS * cells_all / k_all
    record = {}
    for name, (bits, cells) in UNITS.items():
        unit_bpw = bits * math.ceil(n_all * CELLS / cells) / n_all
        record[name] = {"bpw": per_protected * k_all / n_all + unit_bpw,
                        "equal_at_fraction": (map_bpw - unit_bpw) / (per_protected - 8)}
    return {
        "weights": n_all, "protected": k_all, "words": words, "layers": layers,
        "map_bpw": map_bpw, "map_and_weights_bpw": map_bpw + 8 * k_all / n_all,
        "entries": cells_all, "entries_per_protected_weight": cells_all / k_all,
        "entry_record": record, "bound_bpw": bound / n_all,
    }


def allocation(root):
    path = os.path.join(root, "scripts", "colab", "e32", "e32_core.py")
    src = open(path).read()
    body = re.search(r"def p1_layer_aware_ratios.*?(?=\ndef )", src, re.S).group(0)
    ns = {"np": np}
    exec(body, ns)
    return ns["p1_layer_aware_ratios"]


def resnet(root):
    rows = list(csv.DictReader(open(os.path.join(root, "data", "p1_resnet50",
                                                 "Data_StepB1_LayerSensitivity_AGG.csv"))))
    n = {r["layer"]: int(r["n_params"]) for r in rows}
    drop = {r["layer"]: float(r["mean_drop_top1"]) for r in rows}
    total = sum(n.values())
    ratios = allocation(root)
    out = {"weights": total, "layers": len(n),
           "map_mbit": total / LANES * (LANES + 22) / 1e6,
           "map_shared_count_mbit": total / LANES * (LANES + 9 + 22 / 16) / 1e6,
           "assignment_bits_mbit": total / 1e6, "budgets": {}}
    assert 15 * LANES < 2 ** 9 and max(n.values()) < 2 ** 22
    for b in BUDGETS:
        r = ratios(n, drop, b)
        k = {x: int(round(r[x] * n[x])) for x in n}
        out["budgets"][str(b)] = {
            "protected_fraction": sum(k.values()) / total,
            "layers_in_full": int(sum(k[x] == n[x] for x in n)),
            "layers_above_a_tenth": int(sum(r[x] > 0.10 for x in n)),
            "bound_mbit": sum(log2_binom(n[x], k[x]) for x in n) / 1e6}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="reports/e36/map_record_formats.json")
    a = ap.parse_args()
    array_bits = 128 * 128 * 2
    cap = {str(m): m * array_bits / ENTRY_BITS / 128 ** 2 for m in (0.10, 0.30)}
    out = {"entry_capacity_share_of_cells": cap, "lenet": {m: lenet(a.root, m) for m in "AB"},
           "resnet50": resnet(a.root)}
    print("entries fit for", ", ".join(f"{100 * v:.1f} %" for v in cap.values()), "of the cells")
    for m, r in out["lenet"].items():
        print(f"model {m}: map {r['map_bpw']:.3f}, with the weights {r['map_and_weights_bpw']:.3f}, bound "
              f"{r['bound_bpw']:.3f} bit per weight; {r['entries_per_protected_weight']:.2f} entries per protected weight")
        for x, q in r["entry_record"].items():
            print(f"   entries, {x} units: {q['bpw']:.3f} bit per weight, equal to the map and the weights at "
                  f"{100 * q['equal_at_fraction']:.1f} % protected")
        for x, q in r["layers"].items():
            print(f"   {x:5s} protected {100 * q['fraction']:6.2f} %, entries for "
                  f"{100 * q['share_of_cells_of_the_pair']:5.2f} % of the cells")
    q = out["resnet50"]
    print(f"ResNet-50: {q['weights']:,} weights; map {q['map_mbit']:.1f} Mbit, with a shared count "
          f"{q['map_shared_count_mbit']:.1f} Mbit, assignment bits {q['assignment_bits_mbit']:.1f} Mbit")
    for b, v in q["budgets"].items():
        print(f"   budget {b}: {v['layers_in_full']} of {q['layers']} layers in full, "
              f"{v['layers_above_a_tenth']} above a tenth, bound {v['bound_mbit']:.1f} Mbit")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
