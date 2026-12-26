"""Run plan of E42.1: the drift law on a second ImageNet network, and the placements that it gives for ResNet-50.

The law (notes/e42.md). A weight i of the array that drifts moves the output of the network by h_i = 1/2 F_i e_i per unit of
drift power: e_i = sum_j (4^j d_ij)^2 is the power of its cells, F_i the Fisher information of the output about the weight. With the
exponents spread by sigma, the array has drifted after t by D = (exp(s^2) - 1) times the sum of h_i over the weights that are not
protected, s = sigma ln(t / t0). The loss is L (1 - exp(-(c D)^p)), L the accuracy at 1 s above chance.

h_i was measured before this run on 1,000 images without labels, one of every class of ImageNet-V2; none of them is among the images
of the evaluation. e42_1_frozen.json holds, from that measurement, the number of protected weights of every layer for the placements
hb, hr and hl, the sum of h_i that every placement leaves, and the loss predicted for ResNet-50 with c and p from E32, E33 and E40.
Nothing in it was changed after the run began.

Networks
  resnet50      the network of E22 to E40
  densenet121   121 layers with weights, every layer fed by all layers before it in its block; 7.9 million weights in the arrays
Placements (b = 5, 10, 20 % of the weights; in every layer the largest weights)
  none, u10     nothing; a tenth of every layer
  gm<b>, la<b>  the largest weights of the network; the layer-aware allocation (ResNet-50 only)
  hb<b>         the weights of largest h_i, with F_i at its mean in the layer: the least drift for the weights it stores
  hr<b>         the same with a price per read, at most half of the reads of la<b> (ResNet-50) or of hb<b> (densenet121)
  hl10          whole layers, those of largest sum of h_i per weight, within 10 % (densenet121)
Parts
  resnet50      check (three cells of E32), law (hb and hr); bridge (la and gm again), only if the check cells differ from E40
  densenet121   bare (no protection, six drift models), place (the other placements)
Drift models of E40; the array without protection of densenet121 also at sigma 0.012 and 0.02. Seeds 100 to 104, 5,000 images.

Decisions, written before the run. "Equal": the interval of the difference in accuracy lies within one point; "ahead": a lead of one
point or more with the interval above zero; intervals as in E32.
  A  densenet121: c and p from the array without protection alone predict the other placements. The law holds there if over all their
     cases the rank correlation of predicted and measured loss is at least 0.95 and the rms error of the losses below 10 points at
     most 1 point.
  B  The same with c and p of ResNet-50, so with no accuracy of densenet121 at all beside that at 1 s. Reported by the same measure.
  C  resnet50: the frozen losses of hb and hr by the same measure.
  D  hr<b> against la<b>: equal under all four drift models at a budget: half of the reads are enough at the same weights.
  E  hb<b> against la<b> and gm<b>: reported as ahead, equal, behind or unresolved.
  Anything else is reported as it is.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in ("e40", "e35", "e32", os.path.join("e22", "e22e")):
    if os.path.isdir(os.path.join(_HERE, "..", _sub)) and os.path.join(_HERE, "..", _sub) not in sys.path:
        sys.path.insert(0, os.path.join(_HERE, "..", _sub))
import e32_core as E                         # noqa: E402
import e35_plan as P35                       # noqa: E402
import e40_plan as P40                       # noqa: E402

S5, M2, N_FULL = P35.S5, P35.M2, P35.N_FULL
CHECK_MAX_IMAGES, CHECK_MAX_POINTS = P35.CHECK_MAX_IMAGES, P35.CHECK_MAX_POINTS
key, adc_index = P35.key, P35.adc_index
MODELS = P40.MODELS
MORE = ((E.g_model(0.049, 0.012, "c", "closed"), 1e6), (E.g_model(0.049, 0.02, "c", "closed"), 1e6))
BUDGETS = (5, 10, 20)
FROZEN = json.load(open(os.path.join(_HERE, "e42_1_frozen.json")))
LAW = tuple(f"{k}{b}" for b in BUDGETS for k in ("hb", "hr"))
BRIDGE = tuple(f"{k}{b}" for b in BUDGETS for k in ("la", "gm"))
DENSE = ("gm10", "hb10", "u10", "hr10", "hl10", "gm5", "hb5", "gm20", "hb20")


def _part(name, allocs, models):
    out = []
    for s in S5:                             # seed by seed: a finished seed is complete in every placement
        for a in allocs:
            out.append(P35._cell(name, "ideal", a, None, s, 1.0))
            for m, t in models:
                out.append(P35._cell(name, "ideal", a, m, s, t))
    return out


PLAN = {"check": P35.PLAN["check"], "law": _part("law", LAW, MODELS), "bridge": _part("bridge", BRIDGE, MODELS),
        "bare": _part("bare", ("none",), tuple(MODELS) + MORE), "place": _part("place", DENSE, MODELS)}
ORDER = tuple(PLAN)
NETS = {"resnet50": ("check", "law", "bridge"), "densenet121": ("bare", "place")}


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
