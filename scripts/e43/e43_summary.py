#!/usr/bin/env python3
"""E43: one summary of the placements of the law on the accelerator.

Accuracy   reports/e43/e43_accuracy.jsonl (scripts/e43/e43_law.py measure); intervals over the draws and the images as in E32
Function   reports/e43/logs, power (scripts/e43/e43_run.sh); energy per inference summed as in scripts/e39/e39_summary.py
Law        loss = L (1 - exp(-c D)) with one constant for each model, from the array without protection
Output: reports/e43/e43_summary.txt, e43_summary.json
usage: python3 scripts/e43/e43_summary.py
"""
import json
import os
import re
import sys

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [os.path.join(ROOT, "scripts", "colab", *x) for x in (("e32",), ("e22", "e22e"))]
import e22_io as IO  # noqa: E402
import e32_analyze as A32  # noqa: E402

R = lambda *x: os.path.join(ROOT, "reports", *x)
PLACES, LN_T, MARGIN, T_US = ("none", "un5", "gm5", "la5", "hb5", "hm5", "hr5"), np.log(1e6), 0.3, 6.175745e3
CASES, READ = {"t0": 0.0, "cell 0.016": 0.016, "cell 0.03": 0.03, "weight 0.03": 0.03}, ("ideal", "5 set", "5", "8")
ARRAY_130 = 0.263 * 2.32708e6 / 131429      # uJ, arrays and converters for an inference: 0.263 at 22 nm (scripts/e8/cost/e8_6_constants.py), scaled as in e41_summary.py
log, res = [], {"accuracy": {}, "loss": {}, "against": {}, "law": {}, "energy_uJ": {}}


def say(x=""):
    print(x)
    log.append(x)


def pairs(terms):
    return A32.contrast(terms)


def word(d):
    lo, hi = d["ci"]
    return "equal" if -MARGIN < lo and hi < MARGIN else "better" if lo > 0 else "worse" if hi < 0 else "not resolved"


def main():
    P, tab = json.load(open(R("e43", "placements.json"))), {}
    for t in open(R("e43", "e43_accuracy.jsonl")):
        r = json.loads(t)
        h = np.ones(10000, bool)
        h[r["wrong_images"]] = False
        assert h.sum() == r["right"]
        tab.setdefault((r["model"], r["place"], r["case"], r["readout"]), {})[r["seed"]] = (h.mean() * 100, IO.pack_hits(h), 10000)
    get = lambda *k: tab.get(k, {})
    say("E43: the placements of the drift law on the accelerator, LeNet-5, 3,074 of 61,470 weights protected; 10,000 test images, " + f"{max(map(len, tab.values()))} draws")
    say("\nweights read in an inference, harm left (other half of the images), accuracy in % at 1 s and after 10^6 s at a spread of 0.03 per cell")
    say(f"{'':14s}{'reads':>9s}{'harm':>9s}   " + "".join(f"{r + ' bits' if r != 'ideal' else r:>18s}" for r in READ))
    for M in "AB":
        for p in PLACES:
            v = {r: [A32.mean_of(get(M, p, c, r)) for c in ("t0", "cell 0.03")] for r in READ}
            res["accuracy"][f"{M} {p}"] = {f"{c}/{r}": [A32.mean_of(get(M, p, c, r)), len(get(M, p, c, r))] for c in CASES for r in READ if get(M, p, c, r)}
            say(f"  {M} {p:10s}{P[M]['reads'][p]:9,d}{P[M]['harm_left'][p]:9.4f}   " + "".join(f"{a:9.2f}{b:9.2f}" for a, b in v.values()))
    say(f"\naccuracy lost to drift (points): spread 0.016, 0.03 per cell, 0.03 per weight")
    for M in "AB":
        for p in PLACES:
            row = []
            for r in READ:
                q = [pairs([(1, get(M, p, "t0", r)), (-1, get(M, p, c, r))]) if get(M, p, c, r) else None for c in list(CASES)[1:]]
                res["loss"].update({f"{M} {p} {c} {r}": [d["mean"], *d["ci"], d["n"]] for c, d in zip(list(CASES)[1:], q) if d and "ci" in d})
                row.append(f"{r:>6s} " + " ".join(f"{d['mean']:6.2f}" if d else "     -" for d in q))
            say(f"  {M} {p:5s}" + "   ".join(row))
    say(f"\naccuracy after drift against another placement (points, 95 % interval, margin {MARGIN})")
    for x, z in (("hr5", "la5"), ("hb5", "la5"), ("hm5", "la5"), ("hr5", "gm5"), ("hr5", "hm5")):
        for M in "AB":
            row = []
            for r in ("ideal", "5 set", "5"):
                for c in ("cell 0.016", "cell 0.03"):
                    a, b = get(M, x, c, r), get(M, z, c, r)
                    if len(set(a) & set(b)) > 1:
                        d = pairs([(1, a), (-1, b)])
                        res["against"][f"{M} {x} - {z} {c} {r}"] = [d["mean"], *d["ci"], word(d)]
                        row.append(f"{r} {c[5:]}: {A32.fmt(d).split(' (')[0]} {word(d)}")
            say(f"  {M} {x} - {z}  " + "; ".join(row))
    say("\nwhat the converter costs at 1 s (points): ideal less converter")
    for M in "AB":
        for r in ("5 set", "5", "8"):
            q = {p: pairs([(1, get(M, p, "t0", "ideal")), (-1, get(M, p, "t0", r))]) for p in PLACES if get(M, p, "t0", r)}
            say(f"  {M} {r:5s} " + ", ".join(f"{p} {d['mean']:+.2f}" for p, d in q.items()))
            res["accuracy"][f"{M} cost {r}"] = {p: d["mean"] for p, d in q.items()}
    say("\nthe law with one constant from the array without protection, spreads 0.016 and 0.03 per cell; in the fit a loss counts with an error of 0.1 points and 8 % of its value")
    for M in "AB":
        for r in ("ideal", "5 set"):
            L = A32.mean_of(get(M, "none", "t0", r)) - 10
            pts = [(p, np.expm1((CASES[c] * LN_T) ** 2) * P[M]["harm_left"][p], res["loss"].get(f"{M} {p} {c} {r}", [np.nan])[0]) for p in PLACES for c in ("cell 0.016", "cell 0.03")]
            pts = [q for q in pts if np.isfinite(q[2])]
            f = lambda c, d: L * (1 - np.exp(-c * d))
            own = [q for q in pts if q[0] == "none"]
            rest = [q for q in pts if q[0] != "none"]
            if len(own) < 2 or len(rest) < 3:
                continue
            best = lambda q, w: float(np.exp(minimize_scalar(lambda k: sum(((f(np.exp(k), d) - y) * w(y)) ** 2 for _, d, y in q), bounds=(-4, 4), method="bounded").x))
            rule = lambda y: 1 / np.hypot(0.1, 0.08 * max(y, 0))     # as in E42 for LeNet-5: a loss counts with an error of 0.1 points and 8 % of its value
            c, alike = best(own, rule), best(own, lambda y: 1.0)
            e = np.array([f(c, d) - y for _, d, y in rest])
            top = [q for q in rest if q[1] / np.expm1((0.03 * LN_T) ** 2) == P[M]["harm_left"][q[0]]]
            ea = np.array([f(alike, d) - y for _, d, y in rest])
            cp = best(rest, rule)
            rp = float(np.sqrt(np.mean([(f(cp, d) - y) ** 2 for _, d, y in rest])))
            res["law"][f"{M} {r}"] = {"c": c, "c_alike": alike, "rms_alike": float(np.sqrt((ea ** 2).mean())), "largest_alike": float(np.abs(ea).max()), "c_protected": cp, "rms_protected": rp, "rms": float(np.sqrt((e ** 2).mean())), "largest": float(np.abs(e).max()), "rank_at_0.03": float(spearmanr([q[1] for q in top], [q[2] for q in top])[0]), "n": len(rest)}
            say(f"  {M} {r:5s} c {c:.2f}; {len(rest)} other cases: rms error {np.sqrt((e ** 2).mean()):.2f} points, largest {np.abs(e).max():.2f}; rank correlation of harm and loss at 0.03 {res['law'][f'{M} {r}']['rank_at_0.03']:.2f}; fitted to these cases c {cp:.2f}, rms {rp:.2f}; both losses alike in the fit: c {alike:.2f}, rms {np.sqrt((ea ** 2).mean()):.2f}, largest {np.abs(ea).max():.2f}")
    e37, e38 = json.load(open(R("e37", "e37_summary.json"))), json.load(open(R("e38", "e38_summary.json")))
    bank = e37["banks"]["sky130_sram_400x8_wpr4"]["read"]["tt_25"]
    pj, static = bank["pJ"] * e37["read_scale"], 8 * bank["static_uW"] * T_US * 1e-6
    say("\naccelerator: the final circuit of E38 with other contents of its memories")
    good = [0, 0, 0, 0]
    for M in "AB":
        for p in ("la5", "hb5", "hr5", "gm5"):
            s, g = open(R("e43", "logs", f"path_{M}_{p}.log")).read(), open(R("e43", "logs", f"full_{M}_{p}.log")).read()
            w = int(re.search(r"(\d+) words read in the banks", s).group(1))
            logic = float([x for x in open(R("e43", "power", f"{M}_{p}_power.rpt")) if x.startswith("Total")][0].split()[4]) * T_US
            E = {"logic": logic, "reads": w * pj * 1e-6, "rom": e38["paths"]["8 banks, map, 5 %"]["energy_uJ"][M]["rom"], "static": static}
            E["total"] = sum(E.values())
            res["energy_uJ"][f"{M} {p}"] = E
            n = (s.count("RESULT: PASS"), len(re.findall(r":$", s, re.M)), g.count("ALL TESTS PASSED"), g.count("image "))
            good = [a + b for a, b in zip(good, n)]
            cyc = sorted({int(x) for x in re.findall(r"complete at cycle (\d+)", g)})
            la = res["energy_uJ"][f"{M} la5"]["total"]
            say(f"  {M} {p:5s} {n[0]} of {n[1]} runs of the path pass; {n[2]} of {n[3]} inferences equal the golden outputs, cycle {', '.join(f'{x:,d}' for x in cyc)}; {w:7,d} words read; "
                f"energy {E['total']:.2f} uJ (logic {E['logic']:.2f}, reads {E['reads']:.2f}), {100 * (E['total'] / la - 1):+.0f} % against la5; with arrays and converters at 130 nm ({ARRAY_130:.2f} uJ) {E['total'] + ARRAY_130:.2f} uJ, {100 * ((E['total'] + ARRAY_130) / (la + ARRAY_130) - 1):+.0f} %")
    res["runs"] = dict(zip(("path_passed", "path_runs", "inferences_equal", "inferences"), good))
    say(f"  in all {good[0]} of {good[1]} runs and {good[2]} of {good[3]} inferences")
    for x in open(R("e43", "rom_levels.txt")).read().strip().split("\n"):
        say("  " + x)
    open(R("e43", "e43_summary.txt"), "w").write("\n".join(log) + "\n")
    json.dump(res, open(R("e43", "e43_summary.json"), "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
