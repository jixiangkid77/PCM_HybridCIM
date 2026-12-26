"""Run plan of E40.1: placements chosen by what a weight contributes and by what its reads cost. ResNet-50, drift models,
images, seeds and readout of E40.

The exact path takes the same time for every placement and stores a protected weight once, but reads it once per output
position. So a placement can be chosen by its reads as well. E40 found that the largest weights of the network take fewer
reads than the layer-aware allocation. Here I ask how much of that depends on the scale of the weights, whether the measured
sensitivity of the layers improves the choice, and how far the reads can be lowered at the same number of weights.

Allocations (b = 5, 10, 20 % of the weights, single weights without a limit per layer)
  gn<b>   the weights of largest magnitude of the whole network after the scale of the batch normalization behind each
          output channel is folded into them; gm<b> of E40 takes the raw weights
  gs<b>   the weights of largest score s = S w^2 / (sum of w^2 in the layer), S the measured drift sensitivity of the layer
          (data/p1_resnet50): the share of the layer's accuracy drop that the weight carries if the drop follows the power
          of the drift error
  ge<b>   the same score less a price per read, s - mu u, u the output positions of the layer, with the smallest mu at
          which the placement takes at most the reads of gm<b>
  gh<b>   as ge<b>, with at most half of the reads of gm<b>
Parts
  check   the three check cells of E40
  reads   every allocation at 1 s and under the four drift models of E40, seeds 100-104
  bridge  la5, la10, la20, gm5, gm10 and gm20 again, only if the check cells differ from those of E40 in any image, so that every
          comparison comes from one environment

Decision, written before the run. Accuracy at the later time, paired over seeds and images, intervals as in E32; "ahead": a lead of one
point or more with the interval above zero; "equal": interval within one point.
  R1  ge<b> against gm<b>, equal weights and at most equal reads: ahead in a drift model and behind in none: the sensitivity
      of the layers improves the choice at equal cost.
  R2  gh<b> against gm<b>: equal under every drift model at a budget: half of the reads of gm are enough there.
  R3  gn<b> against gm<b>: equal everywhere: the result of E40 does not depend on the scale of the weights.
  R4  gh<b> and ge<b> against la<b>: the reads saved at equal accuracy are reported per budget.
  Anything else is reported as it is.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in ("e40", "e35", "e32", os.path.join("e22", "e22e")):
    if os.path.isdir(os.path.join(_HERE, "..", _sub)) and os.path.join(_HERE, "..", _sub) not in sys.path:
        sys.path.insert(0, os.path.join(_HERE, "..", _sub))
import e35_plan as P35                       # noqa: E402
import e40_plan as P40                       # noqa: E402

S5, M2, N_FULL = P35.S5, P35.M2, P35.N_FULL
CHECK_MAX_IMAGES, CHECK_MAX_POINTS = P35.CHECK_MAX_IMAGES, P35.CHECK_MAX_POINTS
key, adc_index = P35.key, P35.adc_index
BUDGETS = (5, 10, 20)
KINDS = ("gn", "gs", "ge", "gh")
ROWS, MODELS = P40.ROWS, P40.MODELS
ALLOCS = tuple(f"{k}{b}" for b in BUDGETS for k in KINDS)
BRIDGE = tuple(f"{k}{b}" for b in BUDGETS for k in ("la", "gm"))


def _part(name, allocs):
    out = []
    for s in S5:                             # seed by seed: a finished seed is complete in every allocation
        for a in allocs:
            out.append(P35._cell(name, "ideal", a, None, s, 1.0))
            for m, t in MODELS:
                out.append(P35._cell(name, "ideal", a, m, s, t))
    return out


PLAN = {"check": P35.PLAN["check"], "reads": _part("reads", ALLOCS), "bridge": _part("bridge", BRIDGE)}
ORDER = ("check", "reads", "bridge")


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
        print(f"{p:6s} {len(plan([p])):4d} evaluations")
