#!/usr/bin/env python3
"""
v84_values.py   The v8.4 runs (ResNet-50 Run 1 and Run 2, LeNet-5): accuracy under every noise model, readout
and allocation, with recalibration (AdaBS) and calibrated converter full scales, the whole-channel
comparisons, the digit planes and conversion counts, and the paired differences between them.

Every number is computed from the stored evaluation records with the functions of the frozen analysis
(scripts/colab/v84/v84/p2v84_analyze.py: records by setting, paired differences with the interval that
joins a t interval and a two-level bootstrap over seeds and images, the five outcomes). Two conventions
differ from the printout of that analysis:
  - means are rounded from the exact fractions of the stored accuracies (half away from zero), not from
    binary floating point;
  - the comparisons with the results of the accuracy study (reports/accuracy/final_imc_results.json, seeds
    0-2, no per-image records) are given with their t interval.
Noise models: N0 = the write-noise model of the accuracy study (noise on every cell of an unprotected nonzero
weight, including its digits of zero); Nh = 0.55 sigma_p on the digits of zero only; N1 = no noise on any
RESET cell; Rh = 0.55 sigma_p on every RESET cell, symmetric (a bound); Rhc = the same with every conductance
clipped at zero; Rhp = Rhc without the empty digit planes and without arrays for the fully protected layers;
N1xk = N1 with k sigma_p; Rh2 = Rhc with 2 sigma_p. Readouts: noadc = ideal converter, noadcc = ideal
converter without the rows and columns that protection covers entirely, adc_pre = 5-bit converter of the
accuracy study, fixed = 5-bit converter with its fixed full scale, fixedc = the same in the compact layout,
cal = 5-bit converter with a full scale calibrated per layer and digit (rule shared) or per layer, digit and
input bit (rule perbit); bits = 4 for the 4-bit converter. Masks: none, uniform, layer_aware; CI-L1, CI-W,
CO-L1 = whole input channels by L1 norm, by protected fraction, output channels by L1 norm (LeNet-5:
algo_only = no protection; W-kCI, W-kCO = individual weights at the count of the channel choice; CI-L1c,
CI-Wc = input channels rounded up to cover the budget). W, U = layer-aware and uniform allocation.

Usage (from the repository root):
  python3 scripts/analysis/v84_values.py --repo . --out reports/analysis/v84_values.json
"""
import argparse
import json
import os
import sys
import types
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "colab", "v84", "v84"))
try:
    import torch  # noqa: F401
except ImportError:          # the common module imports torch at its top; the functions used here do not need it
    sys.modules["torch"] = types.ModuleType("torch")
import p2v84_analyze as A  # noqa: E402
import p2v84_common as C  # noqa: E402

OUT = []


def say(key, text, value=None):
    OUT.append({"key": key, "text": text, "value": value})
    print(f"  [{key}] {text}")


def exact(d):
    """exact mean over seeds of a dict seed -> (top-1 %, hits, images)"""
    return sum((Fraction(round(v[0] * 100), 100) for v in d.values()), Fraction(0)) / len(d)


def rnd(x, nd=2):
    q = Decimal(1).scaleb(-nd)
    v = (Decimal(x.numerator) / Decimal(x.denominator)).quantize(q, rounding=ROUND_HALF_UP)
    return f"{v:.{nd}f}"


def up2(x):
    """an upper bound to two decimals of an exact fraction (a "within" or "at most" figure)"""
    return f"{-((-x * 100).__floor__()) / 100:.2f}"


def m(d, nd=2):
    return rnd(exact(d), nd) if d else "n/a"


def diff(a, b, kind="ci"):
    """paired difference a - b: exact mean, interval (ci = joined; t = t interval only)"""
    p = A.pdiff(a, b)
    if p is None:
        return None
    S = p["seeds"]
    em = sum((Fraction(round(a[s][0] * 100), 100) - Fraction(round(b[s][0] * 100), 100) for s in S),
             Fraction(0)) / len(S)
    lo, hi = p[kind] if kind in p else p["ci"]
    return {"mean": rnd(em), "lo": f"{lo:.2f}", "hi": f"{hi:.2f}", "n": len(S), "p": p}


def dtxt(q, net="r50", a=None, b=None):
    if q is None:
        return "n/a"
    cls = A.klass(q["p"], a, b, net) if a is not None else ""
    return f"{q['mean']} ({q['lo']} to {q['hi']}; {q['n']} seeds{'; ' + cls if cls else ''})"


def resnet(X, T1, info, b12, clean):
    S3 = {0, 1, 2}
    g = X.get
    print("\nResNet-50, top-1 % (2,000 images; ideal converter ten seeds, others seeds 0-2); columns: 1 s none / U / W, "
          "1e6 s none / U / W")
    cols = [(1.0, "none"), (1.0, "uniform"), (1.0, "layer_aware"), (1e6, "none"), (1e6, "uniform"), (1e6, "layer_aware")]

    def row(lab, fn):
        vals = [fn(t, mk) for t, mk in cols]
        say(f"R50 {lab}", " | ".join(vals))
        return vals
    for nz in ("N0", "Nh", "N1", "Rh", "Rhc", "Rhp"):
        row(f"ideal {nz}", lambda t, mk: f"{m(g(mk, nz, 'noadc', t))} ({len(g(mk, nz, 'noadc', t))})")
    for nz in ("N0", "N1", "Rhc"):
        row(f"ideal + AdaBS {nz}", lambda t, mk: m(g(mk, nz, "noadc", t, adabs=True)) if g(mk, nz, "noadc", t, adabs=True) else "-")
    row("5-bit fixed N0 (accuracy study)", lambda t, mk: m(T1[(mk, "adc_pre", t)]))
    for nz in ("N1", "Rhc"):
        row(f"5-bit fixed {nz}", lambda t, mk: m(g(mk, nz, "fixed", t)) if g(mk, nz, "fixed", t) else "-")
    row("5-bit fixed N1, AdaBS", lambda t, mk: m(g(mk, "N1", "fixed", t, adabs=True)) if g(mk, "N1", "fixed", t, adabs=True) else "-")
    for nz in ("N0", "N1", "Rhc"):
        row(f"5-bit calibrated {nz}", lambda t, mk: m(g(mk, nz, "cal", t, rule="shared")) if g(mk, nz, "cal", t, rule="shared") else "-")
    say("R50 accuracy study", f"seeds 0-2, N0, ideal: " + ", ".join(m(g(mk, "N0", "noadc", t, seeds=S3)) for t, mk in cols)
        + "; accuracy study: " + ", ".join(m(T1[(mk, "noadc", t)]) for t, mk in cols))
    dev = max(abs(exact(g(mk, "N0", "noadc", t, seeds=S3)) - exact(T1[(mk, "noadc", t)])) for t, mk in cols)
    say("R50 accuracy study", f"largest difference of seeds 0-2 from the accuracy study: {rnd(dev)} points")
    say("R50 5-bit N0 re-evaluated", f"5-bit N0 at 1e6 s re-evaluated: uniform {m(g('uniform', 'N0', 'adc_pre', 1e6))}, "
        f"layer-aware {m(g('layer_aware', 'N0', 'adc_pre', 1e6))}")
    for nz in ("N0", "N1", "Rhc"):
        say("R50 10,000 images", f"{nz}: " + "; ".join(
            f"t={t:g} U {m(g('uniform', nz, 'noadc', t, nimg=10000))} W {m(g('layer_aware', nz, 'noadc', t, nimg=10000))}"
            for t in (1.0, 1e6) if g("uniform", nz, "noadc", t, nimg=10000)))
    say("R50 calibrated", f"5-bit calibrated per input bit, none, N1, 1 s: {m(g('none', 'N1', 'cal', 1.0, rule='perbit'))}; "
        f"4-bit calibrated, layer-aware, N1, 1e6 s: {m(g('layer_aware', 'N1', 'cal', 1e6, bits=4, rule='shared'))}")
    say("R50 noise-free", f"noise-free INT8: {100 * clean['top1']:.2f} %")

    print("\nResNet-50: noise on digits of zero and on RESET cells")
    say("N1 1 s", "ideal, seeds 0-2: " + ", ".join(m(g(mk, "N1", "noadc", 1.0, seeds=S3)) for mk in ("none", "uniform", "layer_aware"))
        + "; N0, accuracy study: " + ", ".join(m(T1[(mk, "noadc", 1.0)]) for mk in ("none", "uniform", "layer_aware")))
    sg = info["sigma_per_weight"]
    say("sigma", f"noise per unprotected nonzero weight (INT8 units): N0 {sg['none']['N0']:.2f}; N1 none "
        f"{sg['none']['N1']:.2f}, uniform {sg['uniform']['N1']:.2f}, layer-aware {sg['layer_aware']['N1']:.2f}")
    for nz in ("N1", "Rhc"):
        a, b = g("layer_aware", nz, "noadc", 1.0), g("none", nz, "noadc", 1.0)
        say(f"W - none 1 s {nz}", dtxt(diff(a, b), "r50", a, b))
    for nz in ("N0", "N1", "Rhc"):
        for t in (1e6, 1.0):
            a, b = g("layer_aware", nz, "noadc", t, nimg=10000), g("uniform", nz, "noadc", t, nimg=10000)
            if a and b:
                say(f"W - U ideal {nz} t={t:g} (10,000 images)", dtxt(diff(a, b), "r50", a, b))
    for nz in ("N0", "Rhc", "N1"):
        for t in (1e6, 1.0):
            if nz == "N0":
                # re-evaluated cells (per-image records) only where both allocations have them for every seed of
                # the accuracy study; otherwise the comparison is that of the accuracy study itself (below)
                a, b = g("layer_aware", "N0", "adc_pre", t), g("uniform", "N0", "adc_pre", t)
                if not (set(a) == set(b) == set(T1[("uniform", "adc_pre", t)])):
                    continue
            else:
                a, b = g("layer_aware", nz, "fixed", t), g("uniform", nz, "fixed", t)
            if a and b:
                say(f"W - U 5-bit {nz} t={t:g}", dtxt(diff(a, b), "r50", a, b))
    a, b = T1[("layer_aware", "adc_pre", 1.0)], T1[("uniform", "adc_pre", 1.0)]
    q = diff(a, b, "t")
    say("W - U 5-bit N0 1 s, accuracy study", f"{q['mean']} (t interval {q['lo']} to {q['hi']}); between the "
        f"rounded entries {float(rnd(exact(a))) - float(rnd(exact(b))):.2f}")

    print("\nResNet-50: drift without protection, and AdaBS")
    for nz in ("Nh", "N1", "Rhc", "Rhp"):    # the noise models in which the unprotected array works at 1 s
        d, d1 = g("none", nz, "noadc", 1e6), g("none", nz, "noadc", 1.0)
        say(f"none 1e6 {nz}", f"{m(d)} % (highest seed {max(v[0] for v in d.values()):.2f} %; {len(d)} seeds); "
            f"at 1 s {m(d1)} %")
    for nz in ("N0", "N1", "Rhc"):
        for t in (1.0, 1e6):
            a, b = g("none", nz, "noadc", t, adabs=True), g("layer_aware", nz, "noadc", t, seeds=S3)
            say(f"none+AdaBS - W {nz} t={t:g}", f"none+AdaBS {m(a)} %: " + dtxt(diff(a, b), "r50", a, b))
    for t in (1e6, 1.0):
        for nz in ("N0", "N1", "Rhc"):
            a, b = g("layer_aware", nz, "noadc", t, adabs=True), g("none", nz, "noadc", t, adabs=True)
            say(f"W+AdaBS - none+AdaBS {nz} t={t:g}", dtxt(diff(a, b), "r50", a, b))

    print("\nResNet-50: AdaBS and the two allocations")
    for nz in ("N0", "N1", "Rhc"):
        for t in (1.0, 1e6):
            a, b = g("layer_aware", nz, "noadc", t, adabs=True), g("uniform", nz, "noadc", t, adabs=True)
            c, d = g("layer_aware", nz, "noadc", t, seeds=S3), g("uniform", nz, "noadc", t, seeds=S3)
            say(f"W+AdaBS - U+AdaBS {nz} t={t:g}", dtxt(diff(a, b), "r50", a, b)
                + f"; without AdaBS, same seeds {diff(c, d)['mean']}")
    for nz in ("N0", "N1", "Rhc"):
        for t in (1.0, 1e6):
            a, b = g("uniform", nz, "noadc", t, adabs=True), g("layer_aware", nz, "noadc", t, seeds=S3)
            say(f"U+AdaBS - W {nz} t={t:g}", dtxt(diff(a, b), "r50", a, b))
    for nz in ("N0", "N1", "Rhc"):
        for t in (1.0, 1e6):
            a, b = g("layer_aware", nz, "noadc", t, adabs=True), g("layer_aware", nz, "noadc", t, seeds=S3)
            say(f"W+AdaBS - W {nz} t={t:g}", dtxt(diff(a, b), "r50", a, b))
    wf = g("layer_aware", "N1", "fixed", 1e6)
    for mk in ("uniform", "layer_aware"):
        a = g(mk, "N1", "fixed", 1e6, adabs=True)
        say(f"5-bit fixed {mk}+AdaBS N1 1e6", f"{m(a)} %; against W without AdaBS: " + dtxt(diff(a, wf), "r50", a, wf))
    a, b = g("none", "N1", "cal", 1.0, adabs=True, rule="shared"), g("layer_aware", "N1", "cal", 1.0, rule="shared")
    say("calibrated none+AdaBS N1 1 s", f"{m(a)} %; against W calibrated: " + dtxt(diff(a, b), "r50", a, b))

    print("\nResNet-50: the 5-bit converter and its full scale")
    say("none 1 s", f"N0 ideal, accuracy study {m(T1[('none', 'noadc', 1.0)])}; N1: ideal seeds 0-2 "
        f"{m(g('none', 'N1', 'noadc', 1.0, seeds=S3))}, 5-bit fixed {m(g('none', 'N1', 'fixed', 1.0))}, calibrated "
        f"{m(g('none', 'N1', 'cal', 1.0, rule='shared'))}, per input bit {m(g('none', 'N1', 'cal', 1.0, rule='perbit'))}; "
        f"N0 calibrated {m(g('none', 'N0', 'cal', 1.0, rule='shared'))}")
    a, b = g("none", "N1", "noadc", 1.0, seeds=S3), g("none", "N1", "cal", 1.0, rule="perbit")
    say("ideal - calibrated per input bit, none, N1, 1 s", dtxt(diff(a, b), "r50", a, b))
    r = [x for x in b12 if x["t"] == 1.0]
    say("converter counters", f"uniform, N0, 5-bit fixed, 1 s, first 64 images: {r[0]['conversions']:.3e} "
        f"conversions, codes above full scale {r[0]['clip_rate']}, floored {r[0]['floor_rate']}; columns without a "
        f"programmed cell {100 * r[0]['empty_share']:.1f} % of the conversions, of these nonzero {r[0]['empty_leak']}")
    say("uniform 1 s", f"5-bit {m(T1[('uniform', 'adc_pre', 1.0)])} against ideal {m(T1[('uniform', 'noadc', 1.0)])} (N0, accuracy study)")
    a, b = g("uniform", "N1", "fixed", 1.0), g("uniform", "N0", "fixed", 1.0)
    say("5-bit fixed uniform N1 - N0, 1 s (seeds 0-2 re-evaluated with the converter counters)", dtxt(diff(a, b)))
    a, b = g("uniform", "N1", "noadc", 1.0), g("uniform", "N0", "noadc", 1.0)
    say("ideal uniform N1 - N0, 1 s", dtxt(diff(a, b)))
    a, b = g("layer_aware", "N1", "fixed", 1.0), T1[("layer_aware", "adc_pre", 1.0)]
    q = diff(a, b, "t")
    say("5-bit layer-aware N1 - N0, 1 s (against the accuracy study)", f"{q['mean']} (t interval {q['lo']} to {q['hi']})")
    say("5-bit none 1 s", f"N1 {m(g('none', 'N1', 'fixed', 1.0))} against N0 of the accuracy study {m(T1[('none', 'adc_pre', 1.0)])}")

    print("\nResNet-50: noise on every RESET cell, the layout without empty planes, larger noise")
    say("Rh 1 s", "ideal: " + ", ".join(m(g(mk, "Rh", "noadc", 1.0)) for mk in ("none", "uniform", "layer_aware")))
    for t in (1.0, 1e6):
        say(f"Rhp and Rhc t={t:g}", "Rhp " + ", ".join(m(g(mk, "Rhp", "noadc", t)) for mk in ("none", "uniform", "layer_aware"))
            + "; Rhc " + ", ".join(m(g(mk, "Rhc", "noadc", t)) for mk in ("none", "uniform", "layer_aware")))
        for mk in ("uniform", "layer_aware"):
            a, b = g(mk, "Rhp", "noadc", t), g(mk, "Rhc", "noadc", t)
            say(f"Rhp - Rhc {mk} t={t:g}", dtxt(diff(a, b)))
    say("layer-aware, Rhc, rows and columns removed", f"1 s {m(g('layer_aware', 'Rhc', 'noadcc', 1.0))}, "
        f"1e6 s {m(g('layer_aware', 'Rhc', 'noadcc', 1e6))} (seeds {sorted(g('layer_aware', 'Rhc', 'noadcc', 1.0))})")
    for k in ("N1x2", "N1x4", "N1x8"):
        gap = max(abs(exact(g("layer_aware", k, "noadc", t)) - exact(g("uniform", k, "noadc", t))) for t in (1.0, 1e6))
        say(f"{k}", f"none 1 s {m(g('none', k, 'noadc', 1.0))}; largest |W - U| over 1 s and 1e6 s {float(gap):.4f} "
            f"(bound {up2(gap)})")
    for mk in ("uniform", "layer_aware", "none"):
        for t in (1.0, 1e6):
            a, b = g(mk, "Rh2", "noadc", t), g(mk, "Rhc", "noadc", t, seeds=S3)
            say(f"Rh2 - Rhc {mk} t={t:g}", dtxt(diff(a, b)))

    print("\nResNet-50: digit planes, conversions and the calibrated full scale")
    pl = info["planes"]
    say("planes", f"layer-aware: {pl['layer_aware']['analog_layers']} layers with an analog part, empty planes "
        f"x1/x4/x16/x64 {pl['layer_aware']['empty_planes']}; uniform: {pl['uniform']['analog_layers']} layers, "
        f"{pl['uniform']['empty_planes']}")
    cv = info["conversions_per_image"]
    fn = cv["none"]["full"]
    A_, B_ = 1 - cv["none"]["gated_pair"] / fn, 1 - cv["layer_aware"]["gated_pair"] / fn
    say("gating", f"removed without protection {100 * A_:.1f} %, with the layer-aware allocation {100 * B_:.1f} %, "
        f"by protection {100 * (B_ - A_):.1f} %")
    say("cells kept", f"layer-aware {100 * pl['layer_aware']['cells_kept']:.1f} %, uniform "
        f"{100 * pl['uniform']['cells_kept']:.1f} %, none {100 * pl['none']['cells_kept']:.0f} %")
    for nz in ("N1", "Rhc"):
        a, b = g("layer_aware", nz, "cal", 1e6, rule="shared"), g("layer_aware", nz, "fixed", 1e6)
        say(f"calibrated - fixed, layer-aware {nz} 1e6", f"{m(b)} -> {m(a)}: " + dtxt(diff(a, b), "r50", a, b))
    a, b = g("layer_aware", "N1", "cal", 1e6, rule="perbit"), g("layer_aware", "N1", "fixed", 1e6)
    say("calibrated per input bit - fixed, layer-aware N1 1e6", dtxt(diff(a, b), "r50", a, b))
    a, b = g("layer_aware", "N1", "cal", 1e6, bits=4, rule="shared"), g("layer_aware", "N1", "cal", 1e6, rule="shared")
    say("4-bit - 5-bit calibrated, layer-aware N1 1e6", dtxt(diff(a, b), "r50", a, b))

    print("\nResNet-50: whole channels at the per-layer budgets of the layer-aware allocation (seeds 0-2)")
    say("protected fraction of the channel masks", f"{info['protected_fraction']}")
    for nz, ro in (("N1", "noadc"), ("Rhc", "noadcc"), ("N0", "noadc")):
        cis = {ci: g(ci, nz, ro, 1e6) for ci in ("CI-L1", "CI-W", "CO-L1")}
        best = max(cis, key=lambda ci: (exact(cis[ci]), ci == "CI-W"))
        w = g("layer_aware", nz, ro, 1e6, seeds=set(cis[best]))
        say(f"channels ideal {nz} 1e6", f"W {m(w)} against " + ", ".join(f"{ci} {m(v)}" for ci, v in cis.items())
            + f"; W - {best}: " + dtxt(diff(w, cis[best]), "r50", w, cis[best]))
    for nz, best in (("N1", "CI-L1"), ("N0", "CI-W")):
        bc = g(best, nz, "fixedc", 1e6)
        wf = g("layer_aware", nz, "fixed", 1e6) if nz != "N0" else g("layer_aware", "N0", "adc_pre", 1e6)
        say(f"channels 5-bit compact {nz} 1e6", f"W {m(wf)} against {best} {m(bc)}: " + dtxt(diff(wf, bc), "r50", wf, bc))


def lenet(XL, info):
    g = XL.get
    print("\nLeNet-5 Model A (10,000 images, five seeds)")
    ch, ce = [], []
    for mk in ("algo_only", "uniform", "layer_aware"):
        for t in (1.0, 1e6):                # the times of the accuracy-study table
            ch.append(abs(exact(g(mk, "N1", "noadc", t)) - exact(g(mk, "N0", "noadc", t))))
            ce.append(abs(float(m(g(mk, "N1", "noadc", t))) - float(m(g(mk, "N0", "noadc", t)))))
    say("LeNet N1 - N0 ideal", f"largest change of the ideal-converter entries at 1 s and 1e6 s {float(max(ch)):.4f} "
        f"(bound {up2(max(ch))}; between rounded entries {max(ce):.2f})")
    say("LeNet none 1e6", f"N1 {m(g('algo_only', 'N1', 'noadc', 1e6))}, Rhc {m(g('algo_only', 'Rhc', 'noadc', 1e6))}, "
        f"N0 {m(g('algo_only', 'N0', 'noadc', 1e6))}")
    for ro in ("noadc", "adc_pre"):
        for t in (1.0, 1e6):
            for nz in ("N0", "N1", "Rhc"):
                a, b = g("layer_aware", nz, ro, t), g("uniform", nz, ro, t)
                say(f"LeNet W - U {ro} {nz} t={t:g}", dtxt(diff(a, b), "lenet", a, b))
    say("LeNet none N1 1 s", f"ideal {m(g('algo_only', 'N1', 'noadc', 1.0))}, 5-bit fixed {m(g('algo_only', 'N1', 'adc_pre', 1.0))}, "
        f"calibrated {m(g('algo_only', 'N1', 'cal', 1.0, rule='shared'))}, per input bit "
        f"{m(g('algo_only', 'N1', 'cal', 1.0, rule='perbit'))}; N0 5-bit {m(g('algo_only', 'N0', 'adc_pre', 1.0))}")
    ch = []
    for ro in ("noadc", "adc_pre"):
        for t in (1.0, 1e6):
            for mk in ("algo_only", "uniform", "layer_aware"):
                ch.append(abs(exact(g(mk, "Rhp", ro, t)) - exact(g(mk, "Rhc", ro, t))))
    say("LeNet Rhp - Rhc", f"largest |change| {float(max(ch)):.4f} (bound {up2(max(ch))})")
    for t in (1.0, 1e6):
        for mk in ("algo_only", "layer_aware"):
            a, b = g(mk, "N1", "cal", t, rule="shared", res=True), g(mk, "N1", "cal", t, rule="shared")
            say(f"LeNet residual r=100 on every RESET cell, {mk} t={t:g}", dtxt(diff(a, b), "lenet", a, b))
    print("\nLeNet-5: conversions, calibrated full scale, whole channels")
    cv = info["conversions_per_image"]
    fn = cv["algo_only"]["full"]
    A_, B_ = 1 - cv["algo_only"]["gated_pair"] / fn, 1 - cv["layer_aware"]["gated_pair"] / fn
    say("LeNet gating", f"{100 * A_:.1f} %, {100 * B_:.1f} %, by protection {100 * (B_ - A_):.1f} %")
    for t in (1.0, 1e6):
        a, b = g("layer_aware", "N1", "cal", t, rule="shared"), g("layer_aware", "N1", "adc_pre", t)
        say(f"LeNet calibrated - fixed, layer-aware N1 t={t:g}", dtxt(diff(a, b), "lenet", a, b))
        for mk in ("algo_only", "uniform", "layer_aware"):
            for nz in ("N1", "Rhc"):
                a, b = g(mk, nz, "cal", t, bits=4, rule="shared"), g(mk, nz, "cal", t, rule="shared")
                say(f"LeNet 4-bit - 5-bit calibrated {mk} {nz} t={t:g}", dtxt(diff(a, b), "lenet", a, b))
    for five in (False, True):
        for nz in ("N0", "N1", "Rhc"):
            for t in (1.0, 1e6):
                rc = "fixedc" if five else ("noadcc" if nz in C.CLAMP else "noadc")
                rw = rc if nz in C.CLAMP else ("adc_pre" if five else "noadc")
                gg = {mk: g(mk, nz, rc, t) for mk in ("CI-L1", "CI-W", "CO-L1", "CI-L1c", "CI-Wc")}
                gg.update({mk: g(mk, nz, rw, t) for mk in ("W-kCI", "W-kCO", "layer_aware")})
                best = max(("CI-L1", "CI-W"), key=lambda ci: (exact(gg[ci]), ci == "CI-W"))
                bestc = max(("CI-L1c", "CI-Wc"), key=lambda ci: (exact(gg[ci]), ci == "CI-Wc"))
                lab = "5-bit" if five else "ideal"
                say(f"LeNet channels {lab} {nz} t={t:g} W-kCI - {best}", dtxt(diff(gg["W-kCI"], gg[best]), "lenet", gg["W-kCI"], gg[best]))
                say(f"LeNet channels {lab} {nz} t={t:g} W-kCO - CO-L1", dtxt(diff(gg["W-kCO"], gg["CO-L1"]), "lenet", gg["W-kCO"], gg["CO-L1"]))
                if five:
                    say(f"LeNet channels {lab} {nz} t={t:g} W - {bestc} (rounded up)",
                        dtxt(diff(gg["layer_aware"], gg[bestc]), "lenet", gg["layer_aware"], gg[bestc]))
    pc = info.get("per_layer", {})
    for k in ("CI-L1c", "CI-Wc"):
        if k in pc:
            say(f"LeNet {k} weights", f"{sum(pc[k].values()):,}")
    print("\nLeNet-5: 5-bit converter, layer-aware allocation at 1e6 s")
    say("LeNet 5-bit layer-aware 1e6", ", ".join(f"{nz} {m(g('layer_aware', nz, 'adc_pre', 1e6))}" for nz in ("N0", "N1", "Rhc")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--out", default="reports/analysis/v84_values.json")
    a = ap.parse_args()
    d = os.path.join(a.repo, "reports", "v84")
    recs1 = C.read_jsonl(os.path.join(d, "v84_r50_run1.jsonl"))
    recs2 = C.read_jsonl(os.path.join(d, "v84_r50_run2.jsonl"))
    X = A.Cells(recs1 + recs2, 2000)
    T1 = A.p2_table1(a.repo)
    info = [r for r in recs1 if r.get("kind") == "info"][0]
    b12 = [r for r in recs2 if r.get("kind") == "eval" and r.get("exp") == "B12"]
    clean = [r for r in recs1 if r.get("kind") == "eval" and r.get("exp") == "CLEAN"][0]
    resnet(X, T1, info, b12, clean)
    rl = C.read_jsonl(os.path.join(d, "v84_lenet.jsonl"))
    XL = A.Cells(rl, 10000)
    lenet(XL, [r for r in rl if r.get("kind") == "info"][0])
    print("\nResNet-50: 5-bit converter, layer-aware allocation at 1e6 s, and the ideal-converter margin of the accuracy study")
    say("R50 5-bit layer-aware 1e6", f"N0 {m(T1[('layer_aware', 'adc_pre', 1e6)])} (accuracy study), N1 "
        f"{m(X.get('layer_aware', 'N1', 'fixed', 1e6))}, Rhc {m(X.get('layer_aware', 'Rhc', 'fixed', 1e6))}")
    say("R50 ideal W - U, N0 (accuracy study)", ", ".join(f"t={t:g} {rnd(exact(T1[('layer_aware', 'noadc', t)]) - exact(T1[('uniform', 'noadc', t)]), 1)}"
                                            for t in (1.0, 1e6)))
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as fh:
        json.dump([{k: v for k, v in o.items() if k != "p"} for o in OUT], fh, indent=1, default=str)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
