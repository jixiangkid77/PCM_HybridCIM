"""Run plan of E32 (which part of the drift model sets the need for protection) and E33 (the budget the
layer-aware allocation needs). One evaluation = (allocation, write noise, drift model, seed, time); the part
is only a label, and an evaluation shared by two parts is run once. Accuracy at 1 s does not depend on the
drift model (no drift, gain 1); it is evaluated once per (allocation, write noise, seed) under the id "t0".

The mean of the drift exponent cancels: G = g0 t^-(mu + sd z), the open loop multiplies by t^mu and the
closed loop by sum(g0) / sum(G), which is t^mu times a term without mu. With the ideal converter and a
Gaussian exponent (not truncated at zero) the effective weights do not depend on mu up to float rounding, so
the plan keeps mu = 0.049 and checks the identity on four evaluations (part "mu"). P2's (4) is kept with
mu = 0.10 for the cells shared with E22.

Write noise (E22's models): "phys" = programming noise on the programmed cells only (R0 of P2's Section
VI-F, the model in which the unprotected network works before drift); "none"; "p2" = P2's (4) (only in the
cells shared with E22).
"""
from e32_core import g_model, ibm_model, model_id

MU0 = 0.049
SD = (0.004, 0.008, 0.012, 0.016, 0.02, 0.03, 0.045)
DRAWS = ("w", "c")
LOOPS = ("open", "closed")
IBM_W = (0.5, 0.25)                  # w = 1 gives mu 0.049, sd 0.008 at every digit: the model g0.049-0.008-c-cl
T_LONG = (1e6, 3e7)
S5 = (100, 101, 102, 103, 104)       # E22's seeds: the same draws

NEED = [g_model(MU0, sd, dr, lp) for sd in SD for dr in DRAWS for lp in LOOPS] + [ibm_model(w) for w in IBM_W]
P2_DRIFT = g_model(0.10, 0.03, "w", "open")        # P2's (4): E22's M1
M2_DRIFT = g_model(0.049, 0.008, "c", "closed")    # E22's M2 (Rasch et al. 2023 at the digit levels of P2)
CORNER = [g_model(MU0, sd, dr, lp) for sd in (0.008, 0.03) for dr in DRAWS for lp in LOOPS]
MU_CHECK = [g_model(mu, 0.016, dr, lp) for mu in (0.031, 0.10) for dr, lp in (("c", "closed"), ("w", "open"))]
P2_TWIN = g_model(MU0, 0.03, "w", "open")         # P2's (4) with the mean of the plan (identical up to rounding)
SPINE = [g_model(MU0, sd, "c", "closed") for sd in SD] + [ibm_model(w) for w in IBM_W] + [P2_TWIN]
SPINE_LONG = [g_model(MU0, sd, "c", "closed") for sd in (0.008, 0.016, 0.03)]
NOISE = [g_model(MU0, sd, "c", "closed") for sd in (0.004, 0.008, 0.016)] + [P2_TWIN]
BUDGETS = ("la5", "la10", "la20", "la30", "u5", "u10", "u20", "u30")
LONG_BUDGETS = ("la5", "la10", "la20", "u5", "u10", "u20", "la50", "u50")


def _cells(part, allocs, wn, models, seeds, times, t0=True):
    out = []
    for a in allocs:
        for s in seeds:
            if t0:
                out.append(dict(part=part, alloc=a, wn=wn, model="t0", spec=None, seed=s, t=1.0))
            for m in models:
                for t in times:
                    out.append(dict(part=part, alloc=a, wn=wn, model=model_id(m), spec=m, seed=s, t=float(t)))
    return out


PLAN = {
    # code check against E22 (the e22b_resnet cells RA1, RB1, RB2 without defects, seed 100)
    "check": (_cells("check", ["none"], "none", [M2_DRIFT], (100,), (1e6,))
              + _cells("check", ["la50"], "p2", [P2_DRIFT, M2_DRIFT], (100,), (1e6,))),
    # the mean cancels: four evaluations against their mu = 0.049 twins of part need
    "mu": _cells("mu", ["none"], "phys", MU_CHECK, (100,), (1e6,), t0=False),
    # E32a: the unprotected array under every drift model, programming noise on programmed cells
    "need": _cells("need", ["none"], "phys", NEED, S5, T_LONG),
    # E32c: protection at P2's budget, both allocations, 10^6 s
    "prot": _cells("prot", ["la50", "u50"], "phys", NEED, S5, (1e6,)),
    # E33: smaller budgets on the spine models; 3 x 10^7 s on three closed-loop per-cell models, also at 50 %
    "budget": (_cells("budget", list(BUDGETS), "phys", SPINE, S5, (1e6,))
               + _cells("budget", list(LONG_BUDGETS), "phys", SPINE_LONG, S5, (3e7,), t0=False)),
    # E32b: the unprotected array without programming noise
    "noise": _cells("noise", ["none"], "none", NOISE, S5, T_LONG),
}
ORDER = ("check", "mu", "need", "prot", "budget", "noise")


def key(c):
    return (c["alloc"], c["wn"], c["model"], int(c["seed"]), float(c["t"]))


def plan(parts):
    seen, out = set(), []
    for p in parts:
        for c in PLAN[p]:
            k = key(c)
            if k not in seen:
                seen.add(k)
                out.append(c)
    return out


if __name__ == "__main__":
    tot = 0
    seen = set()
    for p in ORDER:
        n = 0
        for c in PLAN[p]:
            if key(c) not in seen:
                seen.add(key(c))
                n += 1
        tot += n
        print(f"{p:7s} {n:5d} new evaluations")
    print(f"total   {tot:5d}")
