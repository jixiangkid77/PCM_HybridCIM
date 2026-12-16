#!/usr/bin/env python3
"""Analysis of the v8.4 runs (protocol v2.1): every rule of the joint decision table (section 6) with its inputs,
its interval and the branch it takes. Runs on whatever is finished; a rule whose inputs are missing says so.

usage: python3 p2v84_analyze.py --repo <PCM_HybridCIM> --r50_run1 <jsonl> [--r50_run2 <jsonl>] [--lenet <jsonl>]
                                [--json <summary.json>]
"""
import argparse
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p2v84_common as C  # noqa: E402

T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 19: 2.093, 29: 2.045}
CHANCE = {"r50": 1.1, "lenet": 11.0}
MARGIN = {"r50": 1.0, "lenet": 0.3}
FLOOR = {"r50": 6.1, "lenet": 16.0}          # chance + 5 points: both sides at or below it say nothing about protection
DECIDE = ("N0", "N1", "Rhc")                 # noise models whose comparisons are decisions (R1/2 symmetric: a bound)
SUMMARY = {}
IDEAL = ("noadc", "noadcc")


def t975(df):
    if df in T975:
        return T975[df]
    return T975[max(k for k in T975 if k <= df)] if df > 1 else T975[1]


# ----------------------------------------------------------------------------------------------- data
class Cells:
    """Evaluation records by (mask, noise, readout, bits, t, adabs, rule, res, images) and seed. The exp label is
    ignored, so that anchors and new cells with the same settings pool; the GPU-change anchors (A0g), the stack
    diagnostic (CLEAN) and the readout checks (EQ, seed 0 only) are left out."""

    def __init__(self, recs, n_images):
        self.n = n_images
        self.by = defaultdict(dict)
        for r in recs:
            if r.get("kind") != "eval" or r.get("exp") in ("A0g", "CLEAN", "EQ"):
                continue
            ni = int(r.get("n_img", n_images))
            k = (r["mask"], r["noise"], r["readout"], int(r.get("bits", 5)), float(r["t"]), bool(r.get("adabs", False)),
                 r.get("rule") or "", bool(r.get("res")), ni)
            self.by[k][int(r["seed"])] = (100.0 * r["top1"], r.get("hits1"), ni)

    def get(self, mask, noise, readout, t, bits=5, adabs=False, rule="", res=False, seeds=None, nimg=None):
        d = self.by.get((mask, noise, readout, bits, float(t), adabs, rule, res, nimg or self.n), {})
        if seeds is not None:
            d = {s: v for s, v in d.items() if s in seeds}
        return d


def p2_table1(repo):
    """Per-seed Table I values of ResNet-50 (no per-image record)."""
    d = json.load(open(os.path.join(repo, "reports", "accuracy", "final_imc_results.json")))
    out = defaultdict(dict)
    for r in d["rows"]:
        out[(r["arm"], r["readout"], float(r["drift_t"]))][int(r["seed"])] = (100.0 * r["top1"], None, 2000)
    return out


# ----------------------------------------------------------------------------------------------- statistics
def mean_of(d):
    return sum(v[0] for v in d.values()) / len(d) if d else float("nan")


def pdiff(A, B, n_images=None, reps=2000, seed=0):
    """Paired difference A - B over common seeds: mean, t interval, two-level bootstrap (seeds and one shared
    image resample per replicate) when both sides have per-image records of the same images; the decision
    interval is the wider of the two."""
    S = sorted(set(A) & set(B))
    if not S:
        return None
    d = np.array([A[s][0] - B[s][0] for s in S])
    m = float(d.mean())
    out = {"mean": m, "n": len(S), "seeds": S}
    if len(S) > 1:
        half = t975(len(S) - 1) * float(d.std(ddof=1)) / math.sqrt(len(S))
        out["t"] = (m - half, m + half)
    nis = {A[s][2] for s in S} | {B[s][2] for s in S}
    if all(A[s][1] and B[s][1] for s in S) and len(nis) == 1:
        ni = nis.pop()
        H = np.stack([C.unpack(A[s][1], ni).astype(np.int8) - C.unpack(B[s][1], ni).astype(np.int8)
                      for s in S]).astype(np.float64)
        rng = np.random.default_rng(seed)
        bs = np.empty(reps)
        for r in range(reps):
            idx = rng.integers(0, ni, ni)
            per = H[:, idx].mean(axis=1)
            bs[r] = 100.0 * per[rng.integers(0, len(S), len(S))].mean()
        out["boot"] = (float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5)))
    iv = [x for x in (out.get("t"), out.get("boot")) if x]
    out["ci"] = (min(x[0] for x in iv), max(x[1] for x in iv)) if iv else (float("nan"), float("nan"))
    return out


def classify(p, margin, floor=None, means=None):
    """Five outcomes (protocol B0.7), and the floor guard: when both sides are at or below the floor the
    comparison says nothing about the allocation."""
    if p is None or math.isnan(p["ci"][0]):
        return "missing"
    if floor is not None and means is not None and all(m <= floor for m in means):
        return "both at floor: not informative"
    lo, hi = p["ci"]
    if p["mean"] >= margin and lo > 0:
        return "superior"
    if p["mean"] <= -margin and hi < 0:
        return "inferior"
    if lo > -margin and hi < margin:
        return "equivalent"
    if lo > 0 or hi < 0:
        return "nonzero, below or near the margin"
    return "unresolved"


def klass(p, A, B, net, min_n=3):
    if p is not None and p["n"] < min_n:
        return f"too few seeds (n={p['n']}): not a decision"
    return classify(p, MARGIN[net], FLOOR[net], (mean_of(A), mean_of(B)) if A and B else None)


def fmt(p):
    if p is None:
        return "n/a (missing input)"
    s = f"{p['mean']:+.2f} [{p['ci'][0]:+.2f}, {p['ci'][1]:+.2f}] (half-width {(p['ci'][1] - p['ci'][0]) / 2:.2f}, n={p['n']}"
    s += ", t" if "t" in p else ""
    s += ", bootstrap" if "boot" in p else ", no image bootstrap"
    return s + ")"


def rule(name, text, branch, data=None):
    print(f"  RULE {name}: {text}\n    -> {branch}")
    SUMMARY.setdefault(name, []).append({"text": text, "branch": branch, "data": data})


# ----------------------------------------------------------------------------------------------- ResNet-50
def resnet(args):
    recs1 = C.read_jsonl(args.r50_run1)
    recs2 = C.read_jsonl(args.r50_run2) if args.r50_run2 else []
    info = [r for r in recs1 if r.get("kind") == "info"]
    n = info[0]["n_eval"] if info else 2000
    X = Cells(recs1 + recs2, n)
    T1 = p2_table1(args.repo)
    mg, ch = MARGIN["r50"], CHANCE["r50"]
    big = 10000
    print("=" * 100 + "\nResNet-50 (2,000 ImageNet validation images; E31L: 10,000)")
    for r in recs1:
        if r.get("kind") == "eval" and r.get("exp") == "CLEAN":
            print(f"  stack check: noise-free INT8 {100*r['top1']:.2f}% against P2's {100*r['p2_ref']:.2f}%")
    if info:
        i0 = info[0]
        print(f"  protected fraction {i0['protected_fraction']}")
        print(f"  mean write-noise sigma per unprotected nonzero weight (INT8 units): {i0.get('sigma_per_weight')}")
    print("\n  Ideal converter, top-1 % (mean over seeds, number of seeds):")
    models = ("N0", "Nh", "N1", "Rh", "Rhc", "Rhp", "Rh2", "N1x2", "N1x4", "N1x8")
    for nz in models:
        row = []
        for t in (1.0, 1e2, 1e4, 1e6):
            for mk in ("none", "uniform", "layer_aware"):
                d = X.get(mk, nz, "noadc", t)
                row.append(f"{mean_of(d):6.2f}({len(d)})" if d else "   -   ")
        print(f"   {nz:5s} " + " ".join(row))
    print("   columns: t = 1, 1e2, 1e4, 1e6 s, each none / uniform / layer-aware")

    # D1
    print("\nD1  Table I and the noise on digits of zero (ideal converter, N1 - N0; seeds 0-2 as in Table I, and 0-9)")
    big1 = []
    for t in (1.0, 1e6):
        for mk in ("none", "uniform", "layer_aware"):
            p3 = pdiff(X.get(mk, "N1", "noadc", t, seeds={0, 1, 2}), X.get(mk, "N0", "noadc", t, seeds={0, 1, 2}))
            p10 = pdiff(X.get(mk, "N1", "noadc", t), X.get(mk, "N0", "noadc", t))
            print(f"    {mk:11s} t={t:.0e}: N1 - N0 seeds 0-2 {fmt(p3)} | seeds 0-9 {fmt(p10)}")
            if p10 and t == 1.0 and abs(p10["mean"]) > 5.0:
                big1.append(mk)
    for nz in ("Nh", "Rh", "Rhc", "Rhp", "Rh2"):
        for t in (1.0, 1e6):
            for mk in ("none", "uniform", "layer_aware"):
                p = pdiff(X.get(mk, nz, "noadc", t), X.get(mk, "N0", "noadc", t))
                if p:
                    print(f"    {mk:11s} t={t:.0e}: {nz} - N0 {fmt(p)}")
    xmax = max([abs(pdiff(X.get(mk, "N1", "noadc", t), X.get(mk, "N0", "noadc", t))["mean"])
                for t in (1.0, 1e6) for mk in ("none", "uniform", "layer_aware")
                if pdiff(X.get(mk, "N1", "noadc", t), X.get(mk, "N0", "noadc", t))] or [float("nan")])
    rule("D1", "any allocation at 1 s with |N1 - N0| > 5 points",
         "HOLDS: VI-F gets the noise-model subsection and table; proposals for IV-A/IV-B in section 7" if big1
         else f"does not hold: one sentence in VI-F (largest change over 1 s and 10^6 s: {xmax:.2f} points)",
         {"allocations": big1, "max_change": xmax})

    # D2
    print("\nD2  Value of the layer-aware distribution: W - U (and W - none); the 10,000-image cells (E31L) decide")
    for ro, lab in (("noadc", "ideal"), ("fixed", "5-bit"), ("adc_pre", "5-bit P2")):
        for nz in models:
            for t in (1.0, 1e6):
                W = X.get("layer_aware", nz, ro, t)
                U = X.get("uniform", nz, ro, t)
                if ro == "adc_pre" and nz == "N0":
                    W = {**T1[("layer_aware", "adc_pre", t)], **W}
                    U = {**T1[("uniform", "adc_pre", t)], **U}
                if not W or not U:
                    continue
                p = pdiff(W, U)
                Wb, Ub = X.get("layer_aware", nz, ro, t, nimg=big), X.get("uniform", nz, ro, t, nimg=big)
                pb = pdiff(Wb, Ub) if Wb and Ub else None
                dec, dA, dB = (pb, Wb, Ub) if pb else (p, W, U)
                txt = (f"W - U, {lab}, {nz}, t={t:.0e}: 2,000 images {fmt(p)}"
                       + (f" | 10,000 images {fmt(pb)}" if pb else ""))
                if nz in DECIDE:
                    rule("D2", txt, klass(dec, dA, dB, "r50"), {"readout": ro, "noise": nz, "t": t, "p": p, "p10k": pb})
                else:
                    print(f"    descriptive ({nz} is not a decision model): {txt} -> {klass(dec, dA, dB, 'r50')}")
                N_ = X.get("none", nz, ro, t)
                if ro == "adc_pre" and nz == "N0":
                    N_ = {**T1[("none", "adc_pre", t)], **N_}
                if N_:
                    print(f"      W - none, {lab}, {nz}, t={t:.0e}: {fmt(pdiff(W, N_))}")
    # D3, D4
    print("\nD3  Drift without protection at 10^6 s (ideal converter)")
    for nz in ("N0", "N1", "Nh", "Rh", "Rhc", "Rhp"):
        d = X.get("none", nz, "noadc", 1e6)
        if nz == "N0":
            d = {**T1[("none", "noadc", 1e6)], **d}
        if d:
            m = mean_of(d)
            hi = max(v[0] for v in d.values())
            d1 = X.get("none", nz, "noadc", 1.0) or (T1[("none", "noadc", 1.0)] if nz == "N0" else {})
            txt = (f"none, {nz}, 10^6 s: mean {m:.2f}%, highest seed {hi:.2f}% (chance level <= {ch}%); "
                   f"at 1 s {mean_of(d1):.2f}%")
            works = bool(d1) and mean_of(d1) > FLOOR["r50"]
            if nz in ("N1", "Rhc") and works:   # the unprotected array works at 1 s: a drift statement
                rule("D3", txt, "at chance" if m <= ch else "above chance: give the number",
                     {"noise": nz, "mean": m, "max": hi, "at1s": mean_of(d1)})
            elif nz in ("N1", "Rhc"):
                rule("D3", txt, "not a drift statement: the unprotected array is at the floor already at 1 s",
                     {"noise": nz, "mean": m, "at1s": mean_of(d1)})
            else:
                print(f"    descriptive: {txt}")
    print("\nD4  Cells at chance level (the only ones that may be called unusable)")
    for k, d in sorted(X.by.items(), key=lambda kv: str(kv[0])):
        if d and mean_of(d) <= ch:
            print(f"    {k}: {mean_of(d):.2f}%")

    # D5
    print("\nD5  The 5-bit collapse without protection at 1 s (N1)")
    Xi = X.get("none", "N1", "noadc", 1.0, seeds={0, 1, 2})
    Y = X.get("none", "N1", "fixed", 1.0)
    Z5 = X.get("none", "N1", "cal", 1.0, rule="shared")
    Z5b = X.get("none", "N1", "cal", 1.0, rule="perbit")
    if Y and (Z5 or Z5b):
        Z, zl = max(((Z5, "cal5"), (Z5b, "cal5b")), key=lambda z: mean_of(z[0]) if z[0] else -1)
        pzy = pdiff(Z, Y)
        pxz = pdiff(Xi, Z)
        print(f"    ideal X {mean_of(Xi):.2f}% | fixed Y {mean_of(Y):.2f}% | cal5 {mean_of(Z5):.2f}% | cal5b {mean_of(Z5b):.2f}%")
        print(f"    Z ({zl}) - Y {fmt(pzy)} | X - Z {fmt(pxz)}")
        if pzy and pzy["mean"] >= 10 and pzy["ci"][0] > 0:
            part = "mostly" if pxz and pxz["mean"] <= 10 else "partly"
            pe = " (point estimate)" if pxz and pxz["ci"][0] <= 10 <= pxz["ci"][1] else ""
            br = f"attributed to the fixed full scale of (6), {part}{pe}"
        elif pzy and pzy["mean"] >= 10:
            br = "large but unresolved gain: report X, Y, Z and the interval, no attribution"
        else:
            br = "not attributed to the full scale"
        rule("D5", "Z - Y >= 10 points with lower bound > 0 -> attributed; >= 10 with lower bound <= 0 -> numbers only; "
             "< 10 -> not attributed; X - Z <= 10 -> mostly", br,
             {"X": mean_of(Xi), "Y": mean_of(Y), "cal5": mean_of(Z5), "cal5b": mean_of(Z5b)})
        z0 = X.get("none", "N0", "cal", 1.0, rule="shared")
        if z0:
            print(f"    N0 with cal5: {mean_of(z0):.2f}% (Table I fixed: {mean_of(T1[('none', 'adc_pre', 1.0)]):.2f}%)")
    else:
        rule("D5", "needs Run 2 (B1, B4, B7)", "missing")

    # D6
    print("\nD6  Mechanism of IV-B: the 5-bit converter against the ideal one, uniform allocation at 1 s (W, none shown)")
    clip_rows = [r for r in recs2 if r.get("kind") == "eval" and r.get("exp") == "B12"]
    for mk in ("uniform", "layer_aware", "none"):
        f0 = X.get(mk, "N0", "fixed", 1.0) or T1[(mk, "adc_pre", 1.0)]
        f1 = X.get(mk, "N1", "fixed", 1.0)
        i1 = pdiff(X.get(mk, "N1", "noadc", 1.0), X.get(mk, "N0", "noadc", 1.0))
        p5 = pdiff(f1, f0) if f1 else None
        print(f"    {mk:11s} 5-bit N1 - N0 {fmt(p5)} | ideal N1 - N0 {fmt(i1)}")
        if mk == "uniform":
            top = [r.get("clip_rate") for r in clip_rows if r["t"] == 1.0 and r.get("clip_rate") is not None]
            flo = [r.get("floor_rate") for r in clip_rows if r["t"] == 1.0 and r.get("floor_rate") is not None]
            top6 = [r.get("clip_rate") for r in clip_rows if r["t"] == 1e6 and r.get("clip_rate") is not None]
            leak = [r.get("empty_leak") for r in clip_rows if r["t"] == 1.0 and r.get("empty_leak") is not None]
            nconv = [r.get("conversions") for r in clip_rows if r["t"] == 1.0]
            print(f"    top saturation at 1 s {top} | codes floored at zero {flo} | top saturation at 10^6 s {top6}")
            print(f"    columns without a programmed cell: share converting to a nonzero code F = {leak} "
                  f"(N = {nconv} conversions counted on the first batch)")
            if p5 is None or i1 is None or not top:
                rule("D6", "needs Run 2 (B1 uniform 1 s, B12)", "missing", {"top": top})
                continue
            cond = (abs(p5["mean"]) <= 2.0 and i1["mean"] >= 5.0 and max(top) == 0
                    and bool(leak) and max(leak) <= 0.05)
            rule("D6", "uniform, 1 s: |5-bit N1 - N0| <= 2, ideal N1 - N0 >= 5, no code above full scale, at most 5% "
                 "of the conversions of columns without a programmed cell give a nonzero code",
                 "HOLDS: the converter removes the zero-digit noise by rounding (and flooring), not by clipping"
                 if cond else "does not hold: report the numbers",
                 {"p5": p5, "ideal": i1, "top": top, "floor": flo, "F": leak, "N": nconv})

    # D7
    print("\nD7  Whole channels against individual weights at the same per-layer budgets (10^6 s)")
    for nz in ("N0", "N1", "Rhc"):
        ro = "noadcc" if nz in C.CLAMP else "noadc"
        cis = {ci: X.get(ci, nz, ro, 1e6) for ci in ("CI-L1", "CI-W", "CO-L1")}
        if not all(cis.values()):
            continue
        best = max(("CI-L1", "CI-W", "CO-L1"), key=lambda ci: (mean_of(cis[ci]), ci == "CI-W"))
        W = X.get("layer_aware", nz, ro, 1e6, seeds=set(cis[best]))      # the same layout as the channel masks
        p = pdiff(W, cis[best])
        print(f"    {nz} ({ro} for the channel masks): CI-L1 {mean_of(cis['CI-L1']):.2f} | CI-W {mean_of(cis['CI-W']):.2f}"
              f" | CO-L1 {mean_of(cis['CO-L1']):.2f} | W {mean_of(W):.2f}")
        rule("D7", f"ideal, {nz}: W - {best} {fmt(p)}", klass(p, W, cis[best], "r50"), {"noise": nz, "best": best, "p": p})
        bc = X.get(best, nz, "fixedc", 1e6)
        if bc:
            Wf = X.get("layer_aware", nz, "fixed", 1e6) if nz != "N0" else X.get("layer_aware", "N0", "adc_pre", 1e6)
            p = pdiff(Wf, bc)
            rule("D7", f"5-bit compact, {nz}: W - {best} {fmt(p)} (the channel mask was chosen on the same seeds)",
                 klass(p, Wf, bc, "r50"), {"noise": nz, "p": p})

    # D8
    print("\nD8  AdaBS (ideal converter)")
    for nz in ("N0", "N1", "Rhc"):
        for t in (1.0, 1e6):
            W = X.get("layer_aware", nz, "noadc", t, seeds={0, 1, 2})
            for mk, lab in (("none", "(a) none+AdaBS - W"), ("layer_aware", "(b) W+AdaBS - W"),
                            ("uniform", "(c) U+AdaBS - W")):
                A = X.get(mk, nz, "noadc", t, adabs=True)
                if A and W:
                    p = pdiff(A, W)
                    rule("D8", f"{lab}, {nz}, t={t:.0e}: {fmt(p)}", klass(p, A, W, "r50"), {"noise": nz, "t": t, "p": p})
    for nz in ("N0", "N1"):
        Wf = X.get("layer_aware", nz, "fixed", 1e6) if nz != "N0" else X.get("layer_aware", "N0", "adc_pre", 1e6)
        for mk in ("layer_aware", "uniform"):
            A = X.get(mk, nz, "fixed", 1e6, adabs=True)
            if A and Wf:
                p = pdiff(A, Wf)
                rule("D8", f"5-bit, {mk}+AdaBS - W, {nz}, 10^6 s: {fmt(p)}", klass(p, A, Wf, "r50"), {"noise": nz, "p": p})
    A = X.get("none", "N1", "cal", 1.0, adabs=True, rule="shared")
    if A:
        Wc = X.get("layer_aware", "N1", "cal", 1.0, rule="shared")
        Nc = X.get("none", "N1", "cal", 1.0, rule="shared")
        if Wc:
            p = pdiff(A, Wc)
            rule("D8", f"cal5, (a) none+AdaBS - W, N1, t=1e+00: {fmt(p)}", klass(p, A, Wc, "r50"),
                 {"noise": "N1", "readout": "cal5", "t": 1.0, "p": p})
        if Nc:
            print(f"      cal5, none+AdaBS - none, N1, t=1e+00 (effect of AdaBS): {fmt(pdiff(A, Nc))}")
    else:
        print("    cal5: B10 not run (the unprotected array is at chance with cal5, or Run 2 is not finished)")

    # D9
    if info:
        cv = info[0]["conversions_per_image"]
        fn = cv["none"]["full"]
        print("\nD9  Conversions per image")
        for mk in ("none", "uniform", "layer_aware"):
            q = cv[mk]
            print(f"    {mk:11s} full {q['full']:.3e} (fully protected layers read {q.get('full_all', float('nan')):.3e}) "
                  f"gated {q['gated']:.3e} gated in pairs {q.get('gated_pair', float('nan')):.3e}")
        gp = "gated_pair" if "gated_pair" in cv["layer_aware"] else "gated"
        for base in ("full", "full_all"):
            if base not in cv["none"]:
                continue
            fnb = cv["none"][base]
            A_ = 1 - cv["none"][gp] / fnb
            B_ = 1 - cv["layer_aware"][gp] / fnb
            rule("D9", f"conversions against {base}(none), columns of a digit gated in pairs",
                 f"A = {100 * A_:.1f}% removed by gating without protection, B = {100 * B_:.1f}% with the layer-aware "
                 f"allocation, C = B - A = {100 * (B_ - A_):.1f}% by protection itself",
                 {"base": base, "A": A_, "B": B_, "C": B_ - A_})

    # D10
    print("\nD10 Calibrated full scale with the layer-aware allocation (10^6 s)")
    for nz in ("N1", "Rhc"):
        Wf = X.get("layer_aware", nz, "fixed", 1e6)
        W5 = X.get("layer_aware", nz, "cal", 1e6, bits=5, rule="shared")
        for bits, rl, lab in ((5, "shared", "cal5"), (5, "perbit", "cal5b"), (4, "shared", "cal4")):
            Wc = X.get("layer_aware", nz, "cal", 1e6, bits=bits, rule=rl)
            base, bl = (W5, "cal5") if lab == "cal4" else (Wf, "fixed")
            if Wc and base:
                p = pdiff(Wc, base)
                note = " (cal does not convert planes without a programmed cell; fixed converts and rounds them)" \
                    if nz in C.CLAMP else ""
                rule("D10", f"{lab} - {bl}, {nz}: {fmt(p)}{note}", klass(p, Wc, base, "r50"),
                     {"noise": nz, "readout": lab, "p": p})
            if lab == "cal4" and Wc and Wf:
                print(f"      cal4 - fixed, {nz}: {fmt(pdiff(Wc, Wf))}")

    # D12
    print("\nD12 Digit planes left empty by protection, and the layout that drops them (ideal converter)")
    pl = info[0].get("planes") if info else None
    if pl:
        for mk in ("none", "uniform", "layer_aware"):
            q = pl[mk]
            print(f"    {mk:11s} layers with an analog part {q['analog_layers']} | empty planes x1/x4/x16/x64 "
                  f"{q['empty_planes']} | cells kept {q['cells_kept']:.3f}")
    for t in (1.0, 1e6):
        for mk in ("none", "uniform", "layer_aware"):
            a, b = X.get(mk, "Rhp", "noadc", t), X.get(mk, "Rhc", "noadc", t)
            if a and b:
                p = pdiff(a, b)
                rule("D12", f"{mk}, t={t:.0e}: without empty planes {mean_of(a):.2f}% - with them {mean_of(b):.2f}% "
                     f"(both with clipped conductance): {fmt(p)}", klass(p, a, b, "r50"),
                     {"mask": mk, "t": t, "p": p, "planes": pl.get(mk) if pl else None})
    print("\n  Converter counters (first batch of every evaluation): conversions; codes above full scale and floored"
          " codes among converted slots; slots with FS = 0 and of these nonzero sums; share of converted slots in"
          " columns without a programmed cell, and the share of those that do not convert to code 0")
    for r in recs1 + recs2:
        if r.get("kind") == "eval" and "conversions" in r:
            g_ = lambda k: r.get(k, float("nan"))
            print(f"    {r['key']}: N {r['conversions']:.3e} top {g_('clip_rate'):.2e} floor {g_('floor_rate'):.2e} "
                  f"FS0 {g_('skipped'):.2e} FS0-nonzero {g_('skipped_nonzero'):.2e} empty {g_('empty_share'):.3f} "
                  f"empty-nonzero {g_('empty_leak'):.2e}")
    a0t = [r["elapsed"] for r in recs1 if r.get("kind") == "eval" and r.get("exp") == "A0" and r["readout"] == "adc_pre"
           and r["mask"] == "layer_aware" and r["t"] == 1.0]
    eqt = [r["elapsed"] for r in recs1 if r.get("kind") == "eval" and r.get("exp") == "EQ" and r["t"] == 1.0]
    if a0t and eqt:
        print(f"\n  Run time: the new readout (EQ, W, 1 s) {eqt[0]:.0f} s against P2's code (A0) {a0t[0]:.0f} s, "
              f"ratio {eqt[0] / a0t[0]:.2f}; Run 2 is planned at a ratio of 1 (about 7.5 h on an RTX PRO 6000)")


# ----------------------------------------------------------------------------------------------- LeNet-5
def lenet(args):
    recs = C.read_jsonl(args.lenet)
    info = [r for r in recs if r.get("kind") == "info"]
    n = info[0]["n_eval"] if info else 10000
    X = Cells(recs, n)
    mg, ch = MARGIN["lenet"], CHANCE["lenet"]
    print("=" * 100 + "\nLeNet-5 Model A (MNIST, 10,000 images, five seeds)")
    for r in recs:
        if r.get("kind") == "eval" and r.get("exp") == "CLEAN":
            print(f"  stack check: noise-free {100*r['top1']:.2f}% against P2's {100*r['p2_ref']:.2f}%")
    masks = ("algo_only", "uniform", "layer_aware")
    models = ("N0", "Nh", "N1", "Rh", "Rhc", "Rhp")
    for ro in ("noadc", "adc_pre"):
        print(f"\n  {ro}, top-1 %:")
        for nz in models:
            row = []
            for t in (1.0, 1e2, 1e4, 1e6):
                for mk in masks:
                    d = X.get(mk, nz, ro, t)
                    row.append(f"{mean_of(d):6.2f}" if d else "   -  ")
            print(f"   {nz:4s} " + " ".join(row))
    print("\nD1 (LeNet-5): N1 - N0 at 1 s (ideal decides; the 5-bit rows are descriptive)")
    for ro in ("noadc", "adc_pre"):
        for mk in masks:
            p = pdiff(X.get(mk, "N1", ro, 1.0), X.get(mk, "N0", ro, 1.0))
            if ro == "noadc":
                rule("D1-L", f"{ro} {mk} 1 s: N1 - N0 {fmt(p)}", "HOLDS (> 1 point)" if p and abs(p["mean"]) > 1.0
                     else "does not hold", {"readout": ro, "mask": mk, "p": p})
            else:
                print(f"    descriptive, {ro} {mk} 1 s: N1 - N0 {fmt(p)}")
    print("\nD2 (LeNet-5): W - U")
    for ro in ("noadc", "adc_pre"):
        for nz in models:
            for t in (1.0, 1e6):
                Wl, Ul = X.get("layer_aware", nz, ro, t), X.get("uniform", nz, ro, t)
                p = pdiff(Wl, Ul)
                if p and nz in DECIDE:
                    rule("D2-L", f"{ro} {nz} t={t:.0e}: {fmt(p)}", klass(p, Wl, Ul, "lenet"), {"p": p})
                elif p:
                    print(f"    descriptive ({nz}): {ro} t={t:.0e}: {fmt(p)} -> {klass(p, Wl, Ul, 'lenet')}")
    print("\nD3 (LeNet-5): no protection at 10^6 s (ideal)")
    for nz in ("N0", "N1", "Rhc"):
        d = X.get("algo_only", nz, "noadc", 1e6)
        if d:
            print(f"    {nz}: {mean_of(d):.2f}% (chance <= {ch}%)")
    print("\nD5 (LeNet-5): the 5-bit result without protection at 1 s (N1)")
    Xi, Y = X.get("algo_only", "N1", "noadc", 1.0), X.get("algo_only", "N1", "adc_pre", 1.0)
    Z5, Z5b = X.get("algo_only", "N1", "cal", 1.0, rule="shared"), X.get("algo_only", "N1", "cal", 1.0, rule="perbit")
    if Y and (Z5 or Z5b):
        Z, zl = max(((Z5, "cal5"), (Z5b, "cal5b")), key=lambda z: mean_of(z[0]) if z[0] else -1)
        pzy, pxz = pdiff(Z, Y), pdiff(Xi, Z)
        th = 10 * mg                                       # 3 points for LeNet-5 (10 x its margin), as 10 for ResNet-50
        if pzy and pzy["mean"] >= th and pzy["ci"][0] > 0:
            br = "attributed to the fixed full scale, " + ("mostly" if pxz and pxz["mean"] <= th else "partly")
        elif pzy and pzy["mean"] >= th:
            br = "large but unresolved gain: numbers only"
        else:
            br = "not attributed to the full scale"
        rule("D5-L", f"ideal {mean_of(Xi):.2f}% | fixed {mean_of(Y):.2f}% | {zl} {mean_of(Z):.2f}%: Z - Y {fmt(pzy)}", br,
             {"p": pzy})
    print("\nD7 (LeNet-5): granularity at equal count, and the budget (channel masks in the compact layout)")
    for five in (False, True):
        for nz in ("N0", "N1", "Rhc"):
            for t in (1.0, 1e6):
                rc = "fixedc" if five else ("noadcc" if nz in C.CLAMP else "noadc")
                rw = rc if nz in C.CLAMP else ("adc_pre" if five else "noadc")   # same layout under Rhc
                g = {mk: X.get(mk, nz, rc, t) for mk in ("CI-L1", "CI-W", "CO-L1", "CI-L1c", "CI-Wc", "CO-L1c")}
                g.update({mk: X.get(mk, nz, rw, t) for mk in ("W-kCI", "W-kCO", "layer_aware")})
                if not all(g.values()):
                    continue
                lab = "5-bit" if five else "ideal"
                best = max(("CI-L1", "CI-W"), key=lambda ci: (mean_of(g[ci]), ci == "CI-W"))   # W-kCI matches CI
                p1 = pdiff(g["W-kCI"], g[best])
                p2 = pdiff(g["W-kCO"], g["CO-L1"])
                bestc = max(("CI-L1c", "CI-Wc"), key=lambda ci: (mean_of(g[ci]), ci == "CI-Wc"))
                p3 = pdiff(g["layer_aware"], g[bestc])
                rule("D7-L", f"{lab} {nz} t={t:.0e}: W-kCI - {best} {fmt(p1)}", klass(p1, g["W-kCI"], g[best], "lenet"),
                     {"p": p1})
                rule("D7-L", f"{lab} {nz} t={t:.0e}: W-kCO - CO-L1 {fmt(p2)}", klass(p2, g["W-kCO"], g["CO-L1"], "lenet"),
                     {"p": p2})
                rule("D7-L", f"{lab} {nz} t={t:.0e}: W - {bestc} (ceil) {fmt(p3)}",
                     klass(p3, g["layer_aware"], g[bestc], "lenet"), {"p": p3})
    print("\nD10 (LeNet-5): calibrated full scale against P2's fixed full scale (cal4 against cal5)")
    for nz in ("N1", "Rhc"):
        for t in (1.0, 1e6):
            for mk in masks:
                fx = X.get(mk, nz, "adc_pre", t)
                c5 = X.get(mk, nz, "cal", t, bits=5, rule="shared")
                for bits, rl, lab in ((5, "shared", "cal5"), (5, "perbit", "cal5b"), (4, "shared", "cal4")):
                    cl = X.get(mk, nz, "cal", t, bits=bits, rule=rl)
                    base, bl = (c5, "cal5") if lab == "cal4" else (fx, "fixed")
                    if cl and base:
                        p = pdiff(cl, base)
                        rule("D10-L", f"{mk} {nz} t={t:.0e} {lab} - {bl}: {fmt(p)}", klass(p, cl, base, "lenet"),
                             {"p": p})
    for t in (1.0, 1e6):
        for mk in ("algo_only", "layer_aware"):
            a = X.get(mk, "N1", "cal", t, rule="shared", res=True)
            b = X.get(mk, "N1", "cal", t, rule="shared")
            if a and b:
                p = pdiff(a, b)
                rule("D10-L", f"{mk} t={t:.0e}: residual r = 100 on every RESET cell, effect on cal5 {fmt(p)}",
                     klass(p, a, b, "lenet"), {"p": p})
    if info:
        cv = info[0]["conversions_per_image"]
        gp = "gated_pair" if "gated_pair" in cv["layer_aware"] else "gated"
        fn = cv["algo_only"]["full"]
        A_ = 1 - cv["algo_only"][gp] / fn
        B_ = 1 - cv["layer_aware"][gp] / fn
        rule("D9-L", "conversions against full(none), columns of a digit gated in pairs",
             f"A = {100 * A_:.1f}%, B = {100 * B_:.1f}%, C = B - A = {100 * (B_ - A_):.1f}%", {"A": A_, "B": B_})
    print("\nD12 (LeNet-5): digit planes and the layout without empty planes")
    pl = info[0].get("planes") if info else None
    if pl:
        for mk in masks:
            print(f"    {mk:11s} planes present per layer {pl[mk]['present']} | cells kept {pl[mk]['cells_kept']:.3f}")
    for ro in ("noadc", "adc_pre"):
        for t in (1.0, 1e6):
            for mk in masks:
                a, b = X.get(mk, "Rhp", ro, t), X.get(mk, "Rhc", ro, t)
                if a and b:
                    p = pdiff(a, b)
                    rule("D12-L", f"{ro} {mk} t={t:.0e}: Rhp {mean_of(a):.2f}% - Rhc {mean_of(b):.2f}%: {fmt(p)}",
                         klass(p, a, b, "lenet"), {"p": p})
    print("\n  Cells at chance level:")
    for k, d in X.by.items():
        if d and mean_of(d) <= ch:
            print(f"    {k}: {mean_of(d):.2f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--r50_run1", default="")
    ap.add_argument("--r50_run2", default="")
    ap.add_argument("--lenet", default="")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    if args.r50_run1 and os.path.exists(args.r50_run1):
        resnet(args)
    else:
        print("ResNet-50 Run 1 file not found; ResNet-50 rules skipped")
    if args.lenet and os.path.exists(args.lenet):
        lenet(args)
    else:
        print("LeNet-5 file not found; LeNet-5 rules skipped")
    if args.json:
        json.dump(SUMMARY, open(args.json, "w"), indent=1, default=str)
        print("summary written to", args.json)


if __name__ == "__main__":
    main()
