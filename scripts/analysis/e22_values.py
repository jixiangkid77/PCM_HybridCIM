#!/usr/bin/env python3
"""
e22_values.py   E22, E22d and E22e: cells stuck in the SET state under drift compensation. The change of
top-1 accuracy at 1e6 s against the defect-free array for every condition and repair, the gains, alphas and
residuals of the compensation, the paired comparisons, and the points of the residual plot
(figures/v2/fig12_stuck_set, drawn by scripts/figures_v2/fig12_stuck_set.py).

Inputs (from the repository root):
  reports/e22/e22b_primary.jsonl       ResNet-50, E22b: RA1, RA2 (no protection or programming noise),
                                       RB1, RB2, RB3 (layer-aware 50 %, fully protected layers not read)
  reports/e22/e22d/e22d_resnet.jsonl   ResNet-50, E22d: the same with nu_x of mean 0.028 (RA1x, RA2x, RB2x, RB3x)
  reports/e22/e22e/e22e_resnet.jsonl   ResNet-50, E22e: the layer-aware cells with every layer read
                                       (RB1e, RB2e, RB2xe, RB3e, RB3xe)
  reports/e22/e22a_primary.jsonl       LeNet-5 Model A with its 5-bit converter, E22a: L1, L2, L3
Arms: nofault (defect-free), none (no repair), reenc:x (re-encoding), reda_w:x (drift-aware
re-encoding), pair_r:x (SET pairing). Drift models: M1 = the drift model of the accuracy study
(nu ~ N(0.10, 0.03)) with its open-loop compensation t^0.10; M2 = programmed cells with nu ~ N(0.049, 0.008)
and a closed-loop compensation (the measured gain of each layer); s = 0.1 or 0.5 of the defects
(p = 1e-3) stuck SET.

Every change is "arm - nofault" of the same seed and time, in points, averaged over the five (LeNet-5:
ten) seeds; the intervals are seed-paired 95 % t intervals. Means are rounded from the exact
fractions of the stored accuracies (half away from zero).
Residual of a cancelled x64 cell: 192 (alpha(t) - 1), alpha(t) = gamma(t) (t / 1 s)^(-nu_x), with
gamma(t) the gain of the compensation: t^0.10 for M1, and for M2 the measured gain (median over the
layers of the defect-free arm, mean over the seeds).

Usage:
  python3 scripts/analysis/e22_values.py --reports reports --out reports/analysis/e22_values.json
"""
import argparse
import json
import math
import os
import statistics
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 9: 2.262}
TIMES = [1.0, 1e3, 1e5, 1e6, 3e7]
NU_PROG = {"M1": (0.10, 0.03), "M2": (0.049, 0.008)}      # exponent of the programmed cells (mean, sd)
COMP_M1 = 0.10                                               # open-loop compensation of M1
X64 = 192                                                    # 3 level spacings x 64

# conditions: (label, drift model, nu_x, every layer read, the fully protected layers not read)
TABLE = [("M1, open loop; layer-aware 50 %; 1e-4", "M1", 0.005, "RB1e", "RB1"),
         ("Closed loop; no protection or noise; 1e-4", "M2", 0.005, "RA1", None),
         ("Closed loop; no protection or noise; 1e-4", "M2", 0.028, "RA1x", None),
         ("Closed loop; no protection or noise; 5e-4", "M2", 0.005, "RA2", None),
         ("Closed loop; no protection or noise; 5e-4", "M2", 0.028, "RA2x", None),
         ("Closed loop; layer-aware 50 %; 1e-4", "M2", 0.005, "RB2e", "RB2"),
         ("Closed loop; layer-aware 50 %; 1e-4", "M2", 0.028, "RB2xe", "RB2x"),
         ("Closed loop; layer-aware 50 %; 5e-4", "M2", 0.005, "RB3e", "RB3"),
         ("Closed loop; layer-aware 50 %; 5e-4", "M2", 0.028, "RB3xe", "RB3x")]
ARMS = [("none", "no repair"), ("reenc:x", "re-encoding"), ("reda_w:x", "drift-aware"), ("pair_r:x", "pairing")]


def r1(x, nd=1):
    """round an exact fraction to nd decimals, half away from zero"""
    q = Decimal(1).scaleb(-nd)
    return float((Decimal(x.numerator) / Decimal(x.denominator)).quantize(q, rounding=ROUND_HALF_UP))


def load(paths):
    acc, gain, info = {}, {}, {}
    for p in paths:
        for line in open(p):
            r = json.loads(line)
            if r.get("kind") == "eval":
                k = (r["cond"], int(r["seed"]), float(r["t"]), r["arm"])
                acc[k] = Fraction(str(r["acc"])) * 100
                if r["arm"] == "nofault":
                    g = [v[0] for n, v in r["gain"].items() if n != "_filled" and v]
                    gain[k[:3]] = statistics.median(g)
            elif r.get("kind") == "info":
                info[(r["cond"], int(r["seed"]))] = r
    return acc, gain, info


class E22:
    def __init__(self, acc, gain, info):
        self.acc, self.gain, self.info = acc, gain, info

    def seeds(self, cond):
        return sorted({k[1] for k in self.acc if k[0] == cond})

    def has(self, cond, t):
        return any(k[0] == cond and k[2] == t for k in self.acc)

    def change(self, cond, t, arm, seeds=None):
        """per-seed change arm - nofault (exact fractions)"""
        S = seeds or self.seeds(cond)
        return {s: self.acc[(cond, s, t, arm)] - self.acc[(cond, s, t, "nofault")] for s in S
                if (cond, s, t, arm) in self.acc and (cond, s, t, "nofault") in self.acc}

    def mean(self, d):
        return sum(d.values(), Fraction(0)) / len(d)

    def gamma(self, cond, model, t):
        if model == "M1":
            return t ** COMP_M1
        g = [self.gain[(cond, s, t)] for s in self.seeds(cond) if (cond, s, t) in self.gain]
        return sum(g) / len(g)

    def residual(self, cond, model, nux, t):
        return X64 * (self.gamma(cond, model, t) * t ** (-nux) - 1.0)


def tint(d):
    """seed-paired t interval of a dict of per-seed values (floats)"""
    v = [float(x) for x in d.values()]
    n = len(v)
    m = sum(v) / n
    h = T975[n - 1] * statistics.stdev(v) / math.sqrt(n)
    return m, m - h, m + h


def up2(x):
    """an upper bound to two decimals (a "within" or "at most" figure)"""
    return math.ceil(x * 100 - 1e-9) / 100


def paired(a, b):
    S = sorted(set(a) & set(b))
    return tint({s: a[s] - b[s] for s in S})


def fmt_iv(m, lo, hi):
    return f"{m:.2f} (t interval {lo:.2f} to {hi:.2f})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", default="reports")
    ap.add_argument("--out", default="reports/analysis/e22_values.json")
    a = ap.parse_args()
    R = os.path.join(a.reports, "e22")
    X = E22(*load([os.path.join(R, "e22b_primary.jsonl"), os.path.join(R, "e22d", "e22d_resnet.jsonl"),
                   os.path.join(R, "e22e", "e22e_resnet.jsonl")]))
    L = E22(*load([os.path.join(R, "e22a_primary.jsonl")]))
    out = {"settings": [], "note": [], "text": {}, "fig12": []}
    T6 = 1e6

    print("ResNet-50: change against the defect-free array at 1e6 s (points, mean of five seeds)")
    print(f"  {'setting':52s} {'nu_x':>6s} " + " ".join(f"{lab:>12s}" for _, lab in ARMS))
    for lab, model, nux, cond, skip in TABLE:
        vals = [r1(X.mean(X.change(cond, T6, arm))) for arm, _ in ARMS]
        out["settings"].append({"setting": lab, "cond": cond, "nu_x": nux, "values": vals})
        print(f"  {lab:52s} {nux:6.3f} " + " ".join(f"{v:+12.1f}" for v in vals))
    print("  note, fully protected layers not read:")
    for lab, model, nux, cond, skip in TABLE:
        if skip:
            vals = [r1(X.mean(X.change(skip, T6, arm))) for arm, _ in ARMS]
            out["note"].append({"setting": lab, "cond": skip, "nu_x": nux, "values": vals})
            print(f"  {lab:52s} {nux:6.3f} " + " ".join(f"{v:+12.1f}" for v in vals))
    for cond, lab in (("RB1e", "M1, layer-aware"), ("RA1", "closed loop, no protection"),
                      ("RB2e", "closed loop, layer-aware")):
        nf = {s: X.acc[(cond, s, T6, "nofault")] for s in X.seeds(cond)}
        print(f"  defect-free accuracy at 1e6 s, {lab}: {r1(X.mean(nf)):.1f} %")
        out["text"][f"defect_free_{cond}"] = r1(X.mean(nf))

    print("\nGains and residuals")
    g6 = X.gamma("RA1", "M2", T6)
    print(f"  closed loop: measured gain at 1e6 s {g6:.3f} (RA1; RB2e {X.gamma('RB2e', 'M2', T6):.3f}); alpha(1e6 s) "
          f"{g6 * T6 ** -0.005:.2f} for nu_x 0.005, {g6 * T6 ** -0.028:.2f} for 0.028")
    print(f"  open loop of M1: alpha(1e6 s) = {T6 ** COMP_M1 * T6 ** -0.005:.2f} for nu_x 0.005")
    for model, cond in (("M1", "RB1e"), ("M2", "RA1")):
        for nux in (0.005, 0.028):
            pred = [t ** (NU_PROG[model][0] if model == "M2" else COMP_M1) * t ** (-nux) for t in (1e3, 1e6)]
            print(f"  drift-aware factor, {model}, nu_x {nux}: mean of alpha(1e3 s) and alpha(1e6 s) from the mean "
                  f"exponents = {sum(pred) / 2:.2f} (x64 cell: 192 x {sum(pred) / 2:.1f} against 255 units held by "
                  f"the other sign)")
    mu, sd = NU_PROG["M1"]
    lt = math.log(T6)
    g_cl4 = 1.0 / (T6 ** -mu * math.exp(sd * sd * lt * lt / 2))
    print(f"  a closed loop on the drift of M1 (nu ~ N({mu}, {sd})): gain {g_cl4:.3f}, alpha(1e6 s) "
          f"{g_cl4 * T6 ** -0.005:.2f}")
    g_06 = g6 * T6 ** (0.06 - NU_PROG["M2"][0])
    print(f"  programmed exponent of mean 0.06: residual at 1e6 s for nu_x 0.028 "
          f"{X.residual('RA1', 'M2', 0.028, T6):.0f} -> {X64 * (g_06 * T6 ** -0.028 - 1):.0f} units")
    for sig in (0.002, 0.008):
        al = g6 * T6 ** -0.028
        print(f"  pair spread sigma {sig}: rms residual 192 alpha sqrt(2) sigma ln(t) = "
              f"{X64 * al * math.sqrt(2) * sig * lt:.0f} units at 1e6 s (nu_x 0.028)")
    f28 = sum(t ** (NU_PROG["M2"][0] - 0.028) for t in (1e3, 1e6)) / 2
    print(f"  drift-aware re-encoding, closed loop, nu_x 0.028: a x64 cell cancelled as 192 x {f28:.3f} leaves "
          f"{X64 * (1 - f28):.0f} units at t0 and {X64 * (g6 * T6 ** -0.028 - f28):+.0f} at 1e6 s")
    out["text"]["gain_1e6"] = g6

    print("\nResNet-50: comparisons")
    conds_all = [c for _, _, _, c, _ in TABLE] + [s for *_, s in TABLE if s]
    m = max(abs(float(X.mean(X.change(c, 1.0, "reenc:x")))) for c in conds_all)
    print(f"  re-encoding at 1 s: largest |change| over all settings {m:.2f} points")
    for (rb, ra) in (("RB2e", "RA1"), ("RB2xe", "RA1x"), ("RB3e", "RA2"), ("RB3xe", "RA2x")):
        mm, lo, hi = paired(X.change(ra, T6, "reenc:x"), X.change(rb, T6, "reenc:x"))
        print(f"  re-encoding, extra loss of the protected setting {rb} against {ra}: {fmt_iv(mm, lo, hi)}")
    mm, lo, hi = paired(X.change("RB2", T6, "reenc:x"), X.change("RB2e", T6, "reenc:x"))
    print(f"  re-encoding, RB2 (not read) less loss than RB2e (read): {fmt_iv(mm, lo, hi)}")
    out["text"]["skip_gain_RB2"] = (mm, lo, hi)
    for grp, conds in (("M1", ["RB1e", "RB1"]), ("closed loop, 1e-4", ["RA1", "RA1x", "RB2e", "RB2xe"]),
                       ("closed loop, 5e-4", ["RA2", "RA2x", "RB3e", "RB3xe"])):
        v = {c: float(X.mean(X.change(c, 1.0, "reda_w:x"))) for c in conds}
        print(f"  drift-aware at 1 s, {grp}: " + ", ".join(f"{c} {x:+.1f}" for c, x in v.items())
              + f"; largest loss {-min(v.values()):.3f}")
    cl = ["RA1", "RA1x", "RA2", "RA2x", "RB2e", "RB2xe", "RB3e", "RB3xe"]
    v6 = {c: float(X.mean(X.change(c, T6, "pair_r:x"))) for c in cl}
    print("  pairing at 1e6 s, closed loop: " + ", ".join(f"{c} {x:+.2f}" for c, x in v6.items())
          + f"; largest loss {-min(v6.values()):.3f}, a bound of {up2(-min(v6.values())):.2f}")
    v7 = {c: float(X.mean(X.change(c, 3e7, "pair_r:x"))) for c in cl if X.has(c, 3e7)}
    print("  pairing at 3e7 s, closed loop: " + ", ".join(f"{c} {x:+.2f}" for c, x in v7.items())
          + f"; largest loss {-min(v7.values()):.3f}, a bound of {up2(-min(v7.values())):.2f}")
    for c in ("RB1e", "RB1"):
        print(f"  pairing, M1, {c}: 1e6 s {float(X.mean(X.change(c, T6, 'pair_r:x'))):+.2f}, "
              f"3e7 s {float(X.mean(X.change(c, 3e7, 'pair_r:x'))):+.2f}")
    mm, lo, hi = paired(X.change("RB1", T6, "pair_r:x"), X.change("RB1e", T6, "pair_r:x"))
    print(f"  pairing, M1, RB1 (not read) against RB1e (read) at 1e6 s: {fmt_iv(mm, lo, hi)}")
    v1 = {c: float(X.mean(X.change(c, 1.0, "pair_r:x"))) for c in conds_all}
    print(f"  pairing at 1 s: largest loss over all settings {-min(v1.values()):.2f} points")
    for c in ("RB2e", "RB2"):
        print(f"  no repair at 1 s, {c}: {float(X.mean(X.change(c, 1.0, 'none'))):+.2f}")
    mm, lo, hi = paired(X.change("RB2", 1.0, "none"), X.change("RB2e", 1.0, "none"))
    print(f"  no repair at 1 s, RB2 against RB2e: {fmt_iv(mm, lo, hi)}")
    inf = X.info[("RB2e", X.seeds("RB2e")[0])]["layers"]
    full = [n for n, q in inf.items() if q["n_prot"] == q["n_w"]]
    nd = sum(q["n_def"] for q in inf.values())
    ns = sum(q["n_set"] for q in inf.values())
    print(f"  layer-aware allocation: {len(full)} of {len(inf)} layers fully protected, "
          f"{100 * sum(inf[n]['n_w'] for n in full) / sum(q['n_w'] for q in inf.values()):.1f} % of the weights; "
          f"they hold {100 * sum(inf[n]['n_def'] for n in full) / nd:.1f} % of the defective cells and "
          f"{100 * sum(inf[n]['n_set'] for n in full) / ns:.1f} % of the stuck-SET cells (RB2e, seed {X.seeds('RB2e')[0]})")
    sh = []
    for s in X.seeds("RB2e"):
        d = X.info[("RB2e", s)]["layers"]
        sh.append(sum(q["n_set"] for q in d.values() if q["n_prot"] == q["n_w"]) / sum(q["n_set"] for q in d.values()))
    pw = sum(q["n_prot"] for q in inf.values()) / sum(q["n_w"] for q in inf.values())
    print(f"  stuck-SET cells in the fully protected layers, seeds {X.seeds('RB2e')[0]}-{X.seeds('RB2e')[-1]}: "
          f"{100 * min(sh):.1f} to {100 * max(sh):.1f} %; protected weights {100 * pw:.1f} % (the defects are drawn "
          f"uniformly over the cells, so about as large a share of the stuck-SET cells lies under protected weights)")

    print("\nLoss of re-encoding against the residual (t = 1e3, 1e5, 1e6, 3e7 s; figures/v2/fig12_stuck_set)")
    for panel, model, nux, cond, read in (("a", "M2", 0.005, "RA1", True), ("a", "M2", 0.028, "RA1x", True),
                                          ("b", "M2", 0.005, "RB2e", True), ("b", "M2", 0.028, "RB2xe", True),
                                          ("b", "M1", 0.005, "RB1e", True), ("b", "M2", 0.005, "RB2", False),
                                          ("b", "M2", 0.028, "RB2x", False), ("b", "M1", 0.005, "RB1", False)):
        for t in TIMES[1:]:
            if not X.has(cond, t):
                continue
            d = X.change(cond, t, "reenc:x")
            mm, lo, hi = tint({s: -v for s, v in d.items()})
            res = X.residual(cond, model, nux, t)
            out["fig12"].append({"panel": panel, "model": model, "nu_x": nux, "cond": cond, "read": read, "t": t,
                                 "residual": res, "loss": mm, "lo": lo, "hi": hi})
            print(f"  ({panel}) {cond:5s} {model} nu_x {nux:.3f} t {t:7.0e}: residual {res:6.1f} units, loss "
                  f"{mm:6.2f} [{lo:6.2f}, {hi:6.2f}]")

    print("\nLeNet-5 (E22a, Model A, 5-bit converter, ten seeds, conv1 not read, nu_x 0.005)")
    for c, lab in (("L1", "M1, 1e-4"), ("L2", "closed loop, 1e-4"), ("L3", "closed loop, 5e-4")):
        for t in (1.0, 1e3, T6):
            s = " ".join(f"{arm} {r1(L.mean(L.change(c, t, arm)), 2):+.2f}" for arm in ("none", "reenc:x", "pair_r:x", "pair"))
            print(f"  {c} {lab:20s} t {t:5.0e}: {s}")
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1, default=float)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
