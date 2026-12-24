"""Run plan of E35: the two open points of E33 (scripts/colab/e32).

  check  three cells of E32 recomputed by this driver (seed 100), compared with E32's stored cells image by image.
         The first session (2026-12-19, same GPU type, torch, CUDA driver and Python as E32) did not reproduce them
         exactly (34-54 of 5,000 images differ, accuracy within 0.16 point), while different seeds differ in 74-630
         images: the draws are the same and the software environment of the runtime rounds differently. The check is
         therefore a guard against a gross fault (at most CHECK_MAX_IMAGES images and CHECK_MAX_POINTS points), and the
         pooled cells are all recomputed in one environment (bridge).
  seeds  five more seeds (105-109) on the cells of E33 whose budget decision turned on a few hundredths of a point,
         with the rungs next to them, the passing rungs close to the margin, and (4)'s statistics at 50 %; and the
         30 % rungs that the 3 x 10^7 s ladders of E33 lack (seeds 100-104, as the rest of those ladders). Ideal
         readout, 5,000 images, as E32, on E32's GPU type (T4).
  bridge seeds 100-104 of every extended cell of the seeds part and of its accuracy at 1 s, recomputed in the
         environment of the seeds part: the ten-seed values of the extended cells come from one environment, and the
         same seeds against E32's stored cells measure the effect of the environment on the drift loss.
  adcA   the operating point of the 5-bit converter: E22c's bit-serial readout (e22b_resnet.IMCLayer, mode "adc": one
         5-bit conversion per input bit, plane, polarity and 64-row tile, full scale 3 x rows / gain) at 1 s, seed 100,
         on 1,000 images spread over the 5,000, for no protection and the layer-aware and uniform budgets 5, 10, 20,
         30 and 50 %, each with the ideal readout of the same images in the same session ("ideal_sub"). No protection
         and 50 % are anchors (P2's Table of the noise models: 0.07, 72.88 and 72.33 % with this converter).
  adcC   (E35c) five more seeds (105-109) of adcB for the budgets that E35b's gate chose (C_BUDGETS), in a new result
         file. adcC_check recomputes adcB's seed 100 in the same file: if its eight cells equal E35b's on every image,
         the environment is E35b's and the seeds are pooled with E35b's 100-104; otherwise adcC_bridge recomputes seeds
         101-104 too, and the ten seeds come from the new file alone. adcC_quick (seed 100: layer-aware 50 % at 1 s
         with both readouts, and the ideal readout of both budgets at 1 s and 10^6 s) is recomputed in a scratch file
         in every session and compared with the stored cells.
  adcB   drift with the 5-bit converter under M2 (mu 0.049, sd 0.008, per cell, closed loop) at 1 s and 10^6 s, seeds
         100-104, 2,000 images (the 1,000 of adcA among them), with the in-session ideal readout of the same images,
         for the smallest layer-aware and the smallest uniform budget whose 5-bit accuracy at 1 s in adcA is at most
         GATE points below the ideal one (50 % if none is). The cells follow from adcA by this rule (gate_from_rows).

One evaluation = (readout, allocation, write noise, drift model, seed, time, images). Accuracy at 1 s does not depend
on the drift model (no drift, gain 1); it is evaluated once per (readout, allocation, seed, images) under the id "t0".
Write noise "phys" (programming noise on the programmed cells, the noise model R0 of `notes/e22_v84.md`) throughout, as in E33.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in (os.path.join(_HERE, "..", "e32"), os.path.join(_HERE, "e32"), os.path.join(_HERE, "..", "e22", "e22e"),
             os.path.join(_HERE, "e22e")):
    if os.path.isdir(_sub) and _sub not in sys.path:
        sys.path.insert(0, _sub)
import e32_plan as P32                       # noqa: E402
from e32_core import g_model, ibm_model, model_id  # noqa: E402

S5 = P32.S5                                  # 100-104, E22's and E32's seeds
S_NEW = (105, 106, 107, 108, 109)
M2 = P32.M2_DRIFT
TWIN = P32.P2_TWIN
N_FULL = 5000
CHECK_MAX_IMAGES, CHECK_MAX_POINTS = 100, 0.5   # gross-fault guard of the check cells against E32's (seed 100); other
                                               # seeds differ from seed 100 in 74-630 images
N_A, N_B = 1000, 2000                        # images of adcA and adcB
RUNGS = (5, 10, 20, 30, 50)
A_ALLOCS = ("none",) + tuple(f"la{b}" for b in RUNGS) + tuple(f"u{b}" for b in RUNGS)
GATE = 5.0                                   # points: largest cost of the converter at 1 s for a budget of adcB
C_BUDGETS = ("la50", "u50")                  # E35b's gate (2026-12-19): layer-aware la50 (fallback), uniform u50


def gc(sd):
    return g_model(P32.MU0, sd, "c", "closed")


def adc_index(n_total, n):
    """n images spread evenly over the class-ordered subset (every fifth for 1,000 of 5,000; the 1,000 are among the
    2,000)."""
    import numpy as np
    return np.floor(np.arange(n) * (n_total / n)).astype(np.int64)


# the cells of E33 whose decision is knife-edge (interval rule, and the mean rule of M2 and of spread 0.03 at 50 %),
# with the rungs next to them, the passing rungs close to the margin, and (4)'s statistics at 50 % (10^6 s, seeds
# 105-109)
KNIFE = [(gc(0.008), ("u10", "u20", "u30")), (gc(0.012), ("la5", "la10", "u30")),
         (gc(0.016), ("la10", "la20", "la30")), (gc(0.02), ("la20", "la30")), (gc(0.03), ("la50", "u50")),
         (ibm_model(0.5), ("la5", "la10", "u30")), (ibm_model(0.25), ("la20", "la30", "la50", "u50")),
         (TWIN, ("la50", "u50"))]
# 3 x 10^7 s, seeds 105-109: layer-aware 5 % of M2, and the two 30 % rungs of LONG30 that the decision turns on
KNIFE_LONG = [(gc(0.008), ("la5", "u30")), (gc(0.016), ("la30",))]
# the 30 % rungs of the 3 x 10^7 s ladders (seeds 100-104)
LONG30 = [(gc(0.008), ("la30", "u30")), (gc(0.016), ("la30", "u30")), (gc(0.03), ("la30", "u30"))]


def _cell(part, readout, alloc, m, seed, t, n=N_FULL):
    return dict(part=part, readout=readout, alloc=alloc, wn="phys", model="t0" if m is None else model_id(m),
                spec=m, seed=seed, t=float(t), n=int(n))


def _order(allocs):
    return sorted(allocs, key=lambda a: (a[0] != "l", int(a.lstrip("lau"))))


def _seeds():
    out = []
    t0 = _order({a for _, al in KNIFE + KNIFE_LONG for a in al})
    for s in S_NEW:
        for a in t0:
            out.append(_cell("seeds", "ideal", a, None, s, 1.0))
        for m, al in KNIFE:
            for a in al:
                out.append(_cell("seeds", "ideal", a, m, s, 1e6))
        for m, al in KNIFE_LONG:
            for a in al:
                out.append(_cell("seeds", "ideal", a, m, s, 3e7))
    for s in S5:                             # their accuracy at 1 s (seeds 100-104) is in the bridge part
        for m, al in LONG30:
            for a in al:
                out.append(_cell("seeds", "ideal", a, m, s, 3e7))
    return out


def _bridge():
    """Seeds 100-104 of the extended cells (and their accuracy at 1 s) in the environment of the seeds part."""
    out = []
    t0 = _order({a for _, al in KNIFE + KNIFE_LONG for a in al})
    for s in S5:
        for a in t0:
            out.append(_cell("bridge", "ideal", a, None, s, 1.0))
        for m, al in KNIFE:
            for a in al:
                out.append(_cell("bridge", "ideal", a, m, s, 1e6))
        for m, al in KNIFE_LONG:
            for a in al:
                out.append(_cell("bridge", "ideal", a, m, s, 3e7))
    return out


def _adc_a():
    out = []
    for a in A_ALLOCS:
        out.append(_cell("adcA", "adc", a, None, 100, 1.0, N_A))
        out.append(_cell("adcA", "ideal_sub", a, None, 100, 1.0, N_A))
    return out


def adc_b_cells(la, u, seeds=S5, part="adcB"):
    """adcB for the budgets la (layer-aware) and u (uniform) chosen from adcA."""
    out = []
    for s in seeds:                          # seed by seed: a finished seed is complete in both allocations
        for a in (la, u):
            for r in ("adc", "ideal_sub"):
                out.append(_cell(part, r, a, None, s, 1.0, N_B))
                out.append(_cell(part, r, a, M2, s, 1e6, N_B))
    return out


def gate_from_rows(rows):
    """The budgets of adcB from the adcA cells of a result file: for each family the smallest rung whose 5-bit
    accuracy at 1 s is at most GATE points below the in-session ideal one; 50 % if none is. None if adcA is
    incomplete."""
    acc = {}
    for r in rows:
        if r.get("kind") == "eval" and r.get("part") == "adcA":
            acc[(r["readout"], r["alloc"])] = 100.0 * r["acc"]
    if any((rd, a) not in acc for a in A_ALLOCS for rd in ("adc", "ideal_sub")):
        return None
    table = {a: {"adc": acc[("adc", a)], "ideal": acc[("ideal_sub", a)],
                 "cost": acc[("ideal_sub", a)] - acc[("adc", a)]}
             for a in A_ALLOCS}
    pick = {}
    for fam in ("la", "u"):
        ok = [b for b in RUNGS if table[f"{fam}{b}"]["cost"] <= GATE]
        pick[fam] = f"{fam}{ok[0] if ok else 50}"
        pick[fam + "_passed"] = bool(ok)
    return {"la": pick["la"], "u": pick["u"], "la_passed": pick["la_passed"], "u_passed": pick["u_passed"],
            "gate_points": GATE, "table": table}


PLAN = {
    "check": [_cell("check", "ideal", "none", M2, 100, 1e6), _cell("check", "ideal", "la5", None, 100, 1.0),
              _cell("check", "ideal", "la5", M2, 100, 1e6)],
    "seeds": _seeds(),
    "bridge": _bridge(),
    "adcC_quick": [_cell("adcC_quick", r, C_BUDGETS[0], None, 100, 1.0, N_B) for r in ("adc", "ideal_sub")]
    + [_cell("adcC_quick", "ideal_sub", C_BUDGETS[0], M2, 100, 1e6, N_B),
       _cell("adcC_quick", "ideal_sub", C_BUDGETS[1], None, 100, 1.0, N_B),
       _cell("adcC_quick", "ideal_sub", C_BUDGETS[1], M2, 100, 1e6, N_B)],
    "adcC_check": adc_b_cells(*C_BUDGETS, seeds=(100,), part="adcC_check"),
    "adcC": adc_b_cells(*C_BUDGETS, seeds=S_NEW, part="adcC"),
    "adcC_bridge": adc_b_cells(*C_BUDGETS, seeds=(101, 102, 103, 104), part="adcC_bridge"),
    "adcA": _adc_a(),
}
ORDER = ("check", "seeds", "bridge", "adcA", "adcB", "adcC_quick", "adcC_check", "adcC", "adcC_bridge")


def key(c):
    return (c["readout"], c["alloc"], c["wn"], c["model"], int(c["seed"]), float(c["t"]), int(c["n"]))


def plan(parts, gate=None):
    seen, out = set(), []
    for p in parts:
        cells = adc_b_cells(gate["la"], gate["u"]) if p == "adcB" else PLAN[p]
        for c in cells:
            k = key(c)
            if k not in seen:
                seen.add(k)
                out.append(c)
    return out


if __name__ == "__main__":
    for p in ORDER[:4] + ORDER[5:]:
        print(f"{p:6s} {len(PLAN[p]):4d} evaluations")
    print(f"check,seeds,bridge {len(plan(['check', 'seeds', 'bridge'])):4d} evaluations without repeats")
    print(f"adcB   {len(adc_b_cells('la50', 'u50')):4d} evaluations (two budgets chosen by adcA)")
