"""Run plan of E42.2: ten further seeds for the comparisons that E42.1 left open or that I added after that run.

E42.1 (notes/e42_1.md) compared placements with five seeds. At 5 % of the weights of ResNet-50 and the largest spread, the placement
with half of the reads (hr5) differed from the layer-aware allocation (la5) by -0.01 points with an interval of [-1.01, +1.00], just
wider than the margin of one point. The comparisons of the priced placements with the largest weights of the network (hr against gm, at
the same weights and nearly the same reads) were added after the run. The largest weights of the network need no harm, so this
comparison says what the law adds to the simplest rule. At 10 % on ResNet-50 it was +0.64 points [-0.02, +1.31]. Here all of them are
decided by seeds that had no part in E42.1: 105 to 114.

Placements, images, noise, gain and readout of E42.1; drift model with a spread of 0.03, at 1 s and 10^6 s.
  resnet50      check (three cells of E32), more: la5, hr5, gm5, hr10, gm10     100 evaluations and the check cells
  densenet121   more: hr10, gm10                                                40 evaluations

Decisions, written before the run, from the ten new seeds alone; intervals as in E32:
  F  hr5 against la5, ResNet-50. Equal (the interval of the difference in accuracy lies within one point): with the three other drift
     models of E42.1, half of the reads are enough at 5 % too.
  G  hr5 against gm5 and hr10 against gm10, ResNet-50: better if the interval lies above zero.
  H  hr10 against gm10, DenseNet-121: better if the interval lies above zero.
  I  the law with the one constant of ResNet-50 (C_ONE) predicts the five losses of ResNet-50 within one point each. The losses of
     DenseNet-121 are near or above 10 points, where the law only gives the size; they are reported beside their prediction.
  The fifteen seeds together are reported beside them.
"""
import json
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in ("e42_1", "e40", "e35", "e32", os.path.join("e22", "e22e")):
    if os.path.isdir(os.path.join(_HERE, "..", _sub)) and os.path.join(_HERE, "..", _sub) not in sys.path:
        sys.path.insert(0, os.path.join(_HERE, "..", _sub))
import e35_plan as P35                       # noqa: E402
import e42_1_plan as P421                    # noqa: E402

N_FULL, CHECK_MAX_IMAGES, CHECK_MAX_POINTS = P421.N_FULL, P421.CHECK_MAX_IMAGES, P421.CHECK_MAX_POINTS
key, adc_index, FROZEN = P421.key, P421.adc_index, P421.FROZEN
SEEDS = tuple(range(105, 115))
MODEL = P421.MODELS[-1]                      # spread 0.03, 10^6 s
C_ONE = 0.24263641                           # reports/e42/prediction_e42_1_one_constant.json
TOP = {"resnet50": 75.4, "densenet121": 73.63}
LAW, DENSE = ("hr5", "hr10"), ("hr10", "gm10")
MORE = {"resnet50": ("la5", "hr5", "gm5", "hr10", "gm10"), "densenet121": ("hr10", "gm10")}


def predicted(net, alloc):
    d = (math.exp((MODEL[0]["sd"] * math.log(MODEL[1])) ** 2) - 1) * FROZEN[net]["sum_h"][alloc]
    return TOP[net] * (1 - math.exp(-C_ONE * d))


def _part(name, allocs):
    return [P35._cell(name, "ideal", a, m, s, t) for s in SEEDS for a in allocs for m, t in ((None, 1.0), MODEL)]


PLAN = {"check": P35.PLAN["check"], "more": _part("more", MORE["resnet50"]), "more_dense": _part("more_dense", MORE["densenet121"])}
ORDER = tuple(PLAN)
NETS = {"resnet50": ("check", "more"), "densenet121": ("more_dense",)}


def plan(parts, gate=None):
    seen, out = set(), []
    for p in parts:
        for c in PLAN[p]:
            if key(c) not in seen:
                seen.add(key(c))
                out.append(c)
    return out


if __name__ == "__main__":
    for p in ORDER:
        print(f"{p:10s} {len(plan([p])):3d} evaluations")
    for n, al in MORE.items():
        print(n, ", ".join(f"{a} predicted {predicted(n, a):.2f} points" for a in al))
