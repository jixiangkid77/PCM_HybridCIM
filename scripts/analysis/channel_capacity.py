#!/usr/bin/env python3
"""
channel_capacity.py   How well whole input channels hold the protection allocation of LeNet-5.

For each model, the protected weights are those with an SRAM slot in the flat tables
data/rtl_inputs_<M>_v3/addr_to_slot_<layer>_sram.hex (index a of a weight within its layer,
output-major as in the slot tables: a = o * fan_in + i, with i = c * 25 + r in the convolutions).
An input channel of a layer is the set of its weights that read one input feature map (conv1: 1,
conv2: 6) or one input (fc1: 400, fc2: 120, fc3: 84). The script reports
  - the weights in the input channels that contain a protected weight, per layer and in total;
  - the largest number of protected weights that whole input channels can hold within the budget
    (the number of protected weights, 3,074), an exact 0/1 knapsack over the channels that hold a
    protected weight (cost: the weights of the channel; value: its protected weights).
Usage (from the repository root):
  python3 scripts/analysis/channel_capacity.py --paper2 . --out reports/analysis/channel_capacity.json
"""
import argparse
import json
import os

LAYERS = ["conv1", "conv2", "fc1", "fc2", "fc3"]
FAN_IN = {"conv1": 25, "conv2": 150, "fc1": 400, "fc2": 120, "fc3": 84}
K = 25


def rd(path):
    return [x.strip().lower() for x in open(path) if x.strip() and not x.startswith("//") and not x.startswith("@")]


def in_channel(layer, a):
    i = a % FAN_IN[layer]
    return i // K if layer in ("conv1", "conv2") else i


def knapsack(items, cap):
    best = [0] * (cap + 1)
    for w, v in items:
        for c in range(cap, w - 1, -1):
            if best[c - w] + v > best[c]:
                best[c] = best[c - w] + v
    return best[cap]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper2", default=".")
    ap.add_argument("--models", default="A,B")
    ap.add_argument("--out", default="reports/analysis/channel_capacity.json")
    a = ap.parse_args()
    out = {}
    for M in a.models.split(","):
        d = os.path.join(a.paper2, "data", f"rtl_inputs_{M}_v3")
        items, layers = [], {}
        n_all = n_prot = n_in = 0
        for L in LAYERS:
            tab = rd(os.path.join(d, f"addr_to_slot_{L}_sram.hex"))
            size, prot = {}, {}
            for idx, v in enumerate(tab):
                c = in_channel(L, idx)
                size[c] = size.get(c, 0) + 1
                if v != "ffff":
                    prot[c] = prot.get(c, 0) + 1
            hit = sorted(prot)
            w_in = sum(size[c] for c in hit)
            layers[L] = {"weights": len(tab), "protected": sum(prot.values()), "input_channels": len(size),
                         "channels_with_protected": len(hit), "weights_in_those_channels": w_in}
            items += [(size[c], prot[c]) for c in hit]
            n_all += len(tab)
            n_prot += sum(prot.values())
            n_in += w_in
        held = knapsack(items, n_prot)
        out[M] = {"weights": n_all, "protected": n_prot, "weights_in_channels_with_protected": n_in,
                  "share": n_in / n_all, "layers": layers, "budget": n_prot,
                  "most_protected_held_by_whole_channels": held}
        print(f"model {M}: {n_all} weights, {n_prot} protected")
        for L in LAYERS:
            q = layers[L]
            print(f"   {L:5s} protected {q['protected']:5d}; input channels with a protected weight "
                  f"{q['channels_with_protected']:3d} of {q['input_channels']:3d}, holding {q['weights_in_those_channels']:6,} weights")
        print(f"   input channels with a protected weight hold {n_in:,} weights, {100 * n_in / n_all:.1f} % of the network")
        print(f"   within the budget of {n_prot:,} weights, whole input channels hold at most {held:,} protected weights")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
