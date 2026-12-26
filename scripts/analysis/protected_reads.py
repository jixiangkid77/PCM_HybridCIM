#!/usr/bin/env python3
"""What the placements of E40 cost in reads. Protected weights are stored once and read once per output position, so the
energy of the exact path follows the reads and its SRAM the weights. The plan of E40 compares placements at the same share
of weights; this comparison was added after its results were seen.

  share of the weight reads that are protected, for every allocation (e40_stat.json: outputs, inputs and positions per layer)
  drift loss against that share; pairs of allocations in which one has fewer reads and the accuracy at t is compared
usage (repository root): python3 scripts/analysis/protected_reads.py --e40 reports/e40/e40_place.jsonl --stat reports/e40/e40_stat.json [--out reports/analysis/protected_reads]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in (("colab", "e22", "e22e"), ("colab", "e32"), ("colab", "e35"), ("colab", "e40")):
    sys.path.insert(0, os.path.join(HERE, "..", *sub))
import e22_io as IO            # noqa: E402
import e32_analyze as A        # noqa: E402
import e40_plan as PL          # noqa: E402
from e32_core import model_id  # noqa: E402

PAIRS = (("gm5", "la5"), ("gm10", "la5"), ("gm10", "la10"), ("gm20", "la10"), ("gm20", "la20"), ("gm10", "mx5"), ("gm20", "mx5"), ("la5", "mx5"))


def reads(st):
    out = {}
    for al, c in st["count"].items():
        n = u = w = v = 0
        for p, h in c["25"].items():
            L = st["layers"][p]
            k = sum(int(i) * x for i, x in h.items())
            n, u, w, v = n + k, u + k * L["uses"], w + L["outputs"] * L["fan_in"], v + L["outputs"] * L["fan_in"] * L["uses"]
        out[al] = (n / w, u / v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e40", required=True)
    ap.add_argument("--stat", required=True)
    ap.add_argument("--out", default="reports/analysis/protected_reads")
    a = ap.parse_args()
    D = A.Cells([r for r in IO.load_rows(a.e40) if r.get("kind") == "eval" and r["readout"] == "ideal"])
    R = reads(json.load(open(a.stat)))
    txt, out = [], {"share": {}, "loss": {}, "pairs": {}}
    say = lambda s="": (print(s), txt.append(s))
    head = "  ".join(f"{model_id(m)} t={t:g}".rjust(26) for m, t in PL.MODELS)
    f = lambda p: f"{p['mean']:+6.2f} [{p['ci'][0]:+.2f}, {p['ci'][1]:+.2f}]".rjust(26)
    say("protected share of the weights and of their reads in one inference of ResNet-50, and drift loss in points")
    say(f"{'':6s}{'weights':>9s}{'reads':>8s}  " + head)
    for al in PL.ALLOCS:
        L = [A.contrast([(1.0, D.get(al, "phys", "t0", 1.0)), (-1.0, D.get(al, "phys", model_id(m), t))]) for m, t in PL.MODELS]
        out["share"][al] = R[al]
        out["loss"][al] = [A.jsonable(x) for x in L]
        say(f"{al:6s}{100 * R[al][0]:8.2f}%{100 * R[al][1]:7.2f}%  " + "  ".join(f(x) for x in L))
    say("\naccuracy at t, first minus second (points)")
    for x, y in PAIRS:
        L = [A.contrast([(1.0, D.get(x, "phys", model_id(m), t)), (-1.0, D.get(y, "phys", model_id(m), t))]) for m, t in PL.MODELS]
        out["pairs"][f"{x} - {y}"] = [A.jsonable(p) for p in L]
        say(f"{x + ' - ' + y:14s} reads {100 * R[x][1]:5.2f} % and {100 * R[y][1]:5.2f} %  " + "  ".join(f(p) for p in L))
    open(a.out + ".txt", "w").write("\n".join(txt) + "\n")
    json.dump(out, open(a.out + ".json", "w"), indent=1)


if __name__ == "__main__":
    main()
