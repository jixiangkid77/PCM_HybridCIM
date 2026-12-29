"""Run plan of E44: does the drift law hold behind a real converter?

Every loss that the law was fitted to and tested on (E32, E40, E40.1, E42.1, E42.2) was measured with the ideal converter. The
accelerator reads its arrays through a 5-bit converter. E35 has shown what that converter costs ResNet-50 before any drift: 29, 16 and
9 points with 5, 10 and 20 % of the weights protected (layer-aware), since its full scale is that of a column in which every cell holds
its highest level. In the v8.4 runs (scripts/colab/v84) a full scale set after programming took most of this cost away. E44 measures
what drift costs behind such converters, for placements of 10 % of the weights of ResNet-50.

Placements   la10 the layer-aware allocation, hr10 the least harm with a price per read (half of the reads of la10, E42.1)
Converters   f5   5 bits, full scale 3 x rows (the accelerator, E35)
             f8   8 bits, the same full scale
             s5   5 bits, full scale set after programming: for every layer and digit the largest partial sum of 128 other images at 1 s
             s6   6 bits, set in the same way
             ideal   no conversion, on the same images and arrays in the same session
             The compensation divides the full scale and multiplies the output, as in E35.
Drift        spread 0.03 per cell, 10^6 s, closed loop; and 1 s. At smaller spreads 10 % of the weights lose about one point, too little to test
             a prediction with.
Images       3,000 of the 5,000; the 128 for the full scale are among the others.

Parts
  first   seed 100 at 1 s: both placements behind f5 and f8; la10 behind f5 is a cell of E35b, compared with it
  six     both placements behind s6, seeds 105 to 114 (those of E42.2), 1 s and after drift
  five    both placements behind s5, seeds 105 to 109

Decisions, written before the run, from s6 and its ten seeds. Intervals as in E32 (seed-paired t and two-level bootstrap). "Equal": the
interval lies within one point.
  J  What drift costs behind the converter (accuracy at 1 s less accuracy after drift) against what it costs with the ideal converter:
     equal for both placements: the converter does not change the drift loss.
  K  The law, with the constant of E32 and E40 and the accuracy at 1 s measured behind the converter, predicts both losses within one point.
  L  What the converter costs before drift: at most one point for both placements: 6 bits suffice at 10 % of the weights.
  M  hr10 against la10 behind the converter less the same with the ideal converter: equal: the converter does not change what half of the
     reads cost. The difference behind the converter is reported beside it.
  s5, f5 and f8 are reported by the same measures.
"""
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in ("e42_1", "e40_1", "e40", "e35", "e32", os.path.join("e22", "e22e")):
    if os.path.isdir(os.path.join(_HERE, "..", _sub)) and os.path.join(_HERE, "..", _sub) not in sys.path:
        sys.path.insert(1, os.path.join(_HERE, "..", _sub))
import e32_core as E                         # noqa: E402
import e35_plan as P35                       # noqa: E402

SEEDS = {"s6": tuple(range(105, 115)), "s5": tuple(range(105, 110))}
ALLOCS = ("la10", "hr10")
CONV = {"f5": (5, False), "f8": (8, False), "s5": (5, True), "s6": (6, True)}         # bits, full scale set after programming
T, SD = 1e6, 0.03
HIGH = E.g_model(0.049, SD, "c", "closed")
DRIFT = E.model_id(HIGH)
SPEC = {"t0": None, DRIFT: HIGH}
N_IMAGES, N_SET = 3000, 128
C_LAW, HARM = 0.24263641, {"la10": 0.9978526334996161, "hr10": 1.0435804027821067}       # reports/e42, e42_1_frozen.json


def law(alloc, top):
    """predicted loss in points; top: accuracy at 1 s above chance"""
    return top * (1 - math.exp(-C_LAW * (math.exp((SD * math.log(T)) ** 2) - 1) * HARM[alloc]))


def _cells(part, allocs, convs, cases, seeds):
    return [{"part": part, "alloc": a, "conv": c, "case": m, "seed": s} for s in seeds for a in allocs for m in cases for c in convs]


PLAN = {"first": _cells("first", ALLOCS, ("ideal", "f5", "f8"), ("t0",), P35.S5[:1]),
        "six": _cells("six", ALLOCS, ("ideal", "s6"), tuple(SPEC), SEEDS["s6"]),
        "five": _cells("five", ALLOCS, ("ideal", "s5"), tuple(SPEC), SEEDS["s5"])}
key = lambda c: (c["alloc"], c["conv"], c["case"], int(c["seed"]))


def plan(parts):
    seen, out = set(), []
    for p in parts:
        for c in PLAN[p]:
            if key(c) not in seen:
                seen.add(key(c))
                out.append(c)
    return out


def images(n_all, n):
    """n images spread evenly over the subset, as in E35, and N_SET others for the full scale"""
    use = P35.adc_index(n_all, min(n, n_all))
    rest = sorted(set(range(n_all)) - set(int(i) for i in use)) or list(range(n_all))
    step = max(1, len(rest) // N_SET)
    return use, rest[::step][:N_SET]


if __name__ == "__main__":
    for p in PLAN:
        c = plan([p])
        print(f"{p:6s} {len(c):3d} evaluations, {sum(x['conv'] != 'ideal' for x in c)} of them behind a converter")
    c = plan(PLAN)
    print(f"all    {len(c):3d} evaluations, {sum(x['conv'] != 'ideal' for x in c)} behind a converter")
