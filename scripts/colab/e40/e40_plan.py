"""Run plan of E40: which placement does protection against drift need? Single weights, whole input channels, whole layers
and their combination on ResNet-50 at the same number of protected weights, under the drift models of E32.

Allocations (b = 5, 10, 20, 50 % of the weights)
  la<b>   single weights: the layer-aware allocation of E33, in every layer the weights of largest magnitude
  ci<b>   whole input channels: in every layer the channels of largest L1 norm that fit into its share of la<b>
  lw<b>   whole layers in the order of their measured drift sensitivity per weight, every layer that still fits
  ld<b>   whole layers in the order of their measured drift sensitivity, every layer that still fits
  mx<b>   whole layers and a tenth of the others: in every layer the weights of largest magnitude up to its share of la<b>
          and to a tenth; the rest of the budget buys whole layers in the order of their share of la<b>, every layer that
          still fits, and then fills layers up to a tenth
  gm<b>   single weights without the layer-aware allocation: the b % of largest magnitude of the whole network
  u10     the 10 % of largest magnitude in every layer, the most that a limit of a tenth per layer allows
The sensitivities are those that la<b> uses (data/p1_resnet50). "Coarse" is the best of ci, lw, ld and mx at a budget and
drift model, chosen on the same runs, which favours it. gm shows whether the result depends on the layer-aware allocation.

Parts
  check   three cells of E32 (seed 100) as a guard against a gross fault, as in E35
  place   every allocation at 1 s and under four drift models: spread 0.008 at 10^6 s and 3 x 10^7 s, 0.016 and 0.03 at
          10^6 s (mean 0.049, per cell, closed loop); programming noise on the programmed cells; ideal converter;
          5,000 images; seeds 100-104 (E32's draws)

Decision, written before the run. Accuracy at the later time, paired over seeds and images, intervals as in E32:
  at a budget and drift model, single weights without a limit per layer (la) are ahead if they lead the best coarse
  placement by one point or more with the interval above zero, and equal if the interval lies within one point.
  D1  ahead in at least one drift model at 5, 10 or 20 %: drift needs single weights without a limit per layer; the lead
      is reported per budget.
  D2  equal everywhere at 5, 10 and 20 %: coarse placements suffice for the accuracy.
  D3  otherwise: reported as it is, budget by budget.
  The same comparison with gm in place of la shows whether the need holds without the layer-aware allocation.

Besides the evaluations, e40_resnet.py --stat counts the protected weights per conversion: for arrays of 25, 64, 128 and 256
rows, how many of the weights that one output sums in one array are protected, for every allocation and layer.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in (os.path.join(_HERE, "..", "e35"), os.path.join(_HERE, "..", "e32"), os.path.join(_HERE, "..", "e22", "e22e")):
    if os.path.isdir(_sub) and _sub not in sys.path:
        sys.path.insert(0, _sub)
import e35_plan as P35                       # noqa: E402

S5, M2, N_FULL = P35.S5, P35.M2, P35.N_FULL
CHECK_MAX_IMAGES, CHECK_MAX_POINTS = P35.CHECK_MAX_IMAGES, P35.CHECK_MAX_POINTS
key, adc_index = P35.key, P35.adc_index
BUDGETS = (5, 10, 20, 50)
KINDS = ("la", "gm", "ci", "lw", "ld", "mx")
COARSE = ("ci", "lw", "ld", "mx")
ROWS = (25, 64, 128, 256)
ALLOCS = tuple(f"{k}{b}" for b in BUDGETS for k in KINDS) + ("u10",)
MODELS = [(P35.gc(0.008), 1e6), (P35.gc(0.008), 3e7), (P35.gc(0.016), 1e6), (P35.gc(0.03), 1e6)]


def _place():
    out = []
    for s in S5:                             # seed by seed: a finished seed is complete in every allocation
        for a in ALLOCS:
            out.append(P35._cell("place", "ideal", a, None, s, 1.0))
            for m, t in MODELS:
                out.append(P35._cell("place", "ideal", a, m, s, t))
    return out


PLAN = {"check": P35.PLAN["check"], "place": _place()}
ORDER = ("check", "place")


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
    print(f"total  {len(plan(list(ORDER))):4d}")
