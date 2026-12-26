"""Analysis of E42.1: the decisions A to E of e42_1_plan.py, from whatever is finished.

  python e42_1_analyze.py --resnet RESNET.jsonl --densenet DENSENET.jsonl --e40 E40.jsonl --out DIR
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e42_1_plan as PL        # noqa: E402
import e22_io as IO            # noqa: E402
import e32_analyze as A32      # noqa: E402
from e32_core import model_id  # noqa: E402

WORD = {"equivalent": "equal", "superior": "ahead", "inferior": "behind"}
TEXT = []


def say(s=""):
    print(s)
    TEXT.append(s)


def cells(path, skip=("check",)):
    """the evaluations of a result file as in the analysis of E32, without the check cells"""
    rows = IO.load_rows(path) if path and os.path.exists(path) else []
    return A32.Cells([r for r in rows if r.get("kind") == "eval" and r["readout"] == "ideal" and r.get("part") not in skip])


def losses(tab, allocs, models):
    """drift loss in points: accuracy at 1 s less accuracy at t of the same placement and seeds"""
    out = []
    for a in allocs:
        ref = tab.base(a, "phys")
        for spec, t in models:
            d = tab.get(a, "phys", model_id(spec), t)
            k = sorted(set(ref) & set(d))
            if len(k) >= 2:
                v = np.array([ref[s][0] - d[s][0] for s in k])
                x = np.exp((spec["sd"] * np.log(t)) ** 2) - 1.0
                out.append(dict(a=a, sd=spec["sd"], t=t, v=x, loss=float(v.mean()), se=float(v.std(ddof=1) / len(k) ** 0.5), n=len(k)))
    return out


def curve(x, c, p, top):
    return top * (1.0 - np.exp(-(c * np.asarray(x)) ** p))


def fit(x, y, top):
    w = 1.0 / np.sqrt(0.3 ** 2 + (0.08 * np.maximum(y, 0)) ** 2)
    o = least_squares(lambda q: (curve(x, np.exp(q[0]), np.exp(q[1]), top) - y) * w, [np.log(1.0 / np.median(x)), 0.0])
    return [float(v) for v in np.exp(o.x)]


def judge(name, pred, y):
    pred, y = np.array(pred), np.array(y)
    lo = y < 10
    rank = float(spearmanr(pred, y)[0])
    rms = float(np.sqrt(((pred - y)[lo] ** 2).mean()))
    ok = rank >= 0.95 and rms <= 1.0
    say(f"{name}: {len(y)} cases, rank correlation {rank:.3f}, rms error {np.sqrt(((pred - y) ** 2).mean()):.2f} points; below 10 points {lo.sum()} cases, rms {rms:.2f}, "
        f"largest {np.abs(pred - y)[lo].max():.2f}: {'holds' if ok else 'does not hold'}")
    return dict(n=len(y), rank=rank, rms_below_10=rms, holds=bool(ok))


def compare(tab_a, a, tab_b, b, models):
    """accuracy of a less accuracy of b under every drift model, with the interval and the classes of E32"""
    out = []
    for spec, t in models:
        x, y = tab_a.get(a, "phys", model_id(spec), t), tab_b.get(b, "phys", model_id(spec), t)
        if len(set(x) & set(y)) < 2:
            return None
        c = A32.contrast([(1.0, x), (-1.0, y)])
        out.append((c["mean"], *c["ci"], WORD.get(A32.classify(c), A32.classify(c))))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resnet", default="")
    ap.add_argument("--densenet", default="")
    ap.add_argument("--e40", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    res, F = {}, PL.FROZEN
    say(f"E42.1: law and placements frozen {F['made']}, h measured on {F['images']} images without labels")
    dn = cells(args.densenet)
    if dn.by:
        bare = losses(dn, ("none",), tuple(PL.MODELS) + PL.MORE)
        rest = losses(dn, PL.DENSE, PL.MODELS)
        H = F["densenet121"]["sum_h"]
        top = A32.mean_of(dn.base("none", "phys")) - 0.1
        say(f"\nDenseNet-121: accuracy without protection at 1 s {top + 0.1:.2f} %")
        if len(bare) >= 3:
            q = fit(np.array([r["v"] * H["none"] for r in bare]), np.array([r["loss"] for r in bare]), top)
            say(f"curve from the array without protection: c = {q[0]:.4f}, p = {q[1]:.4f} (ResNet-50: {F['c']:.4f}, {F['p']:.4f})")
            if rest:
                y = [r["loss"] for r in rest]
                res["A"] = judge("A  curve from its own bare array", [curve(r["v"] * H[r["a"]], *q, top) for r in rest], y)
                res["B"] = judge("B  curve of ResNet-50", [curve(r["v"] * H[r["a"]], F["c"], F["p"], top) for r in rest], y)
            say("placement, weights, reads, sum of h; loss measured (standard error) / A / B at every drift model")
            for a in ("none",) + PL.DENSE:
                rr = [r for r in bare + rest if r["a"] == a]
                if rr:
                    say(f"  {a:5s} {100 * F['densenet121']['share'][a]:5.1f} % {100 * F['densenet121']['read_share'][a]:5.1f} % {H[a]:8.3f}  " + "  ".join(
                        f"{r['loss']:6.2f} ({r['se']:.2f}) /{curve(r['v'] * H[a], *q, top):6.2f} /{curve(r['v'] * H[a], F['c'], F['p'], top):6.2f}" for r in rr))
        for b in PL.BUDGETS:
            c = compare(dn, f"hb{b}", dn, f"gm{b}", PL.MODELS)
            if c:
                res[f"dense hb{b} - gm{b}"] = c
                say(f"hb{b} - gm{b}: " + ", ".join(f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] {w}" for m, lo, hi, w in c))
        c = compare(dn, "hr10", dn, "hb10", PL.MODELS)
        if c:
            res["dense hr10 - hb10"] = c
            say("hr10 - hb10: " + ", ".join(f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] {w}" for m, lo, hi, w in c))
    rn = cells(args.resnet)
    if rn.by:
        r5 = losses(rn, PL.LAW, PL.MODELS)
        o = F["resnet50"]
        say("\nResNet-50")
        names = list(next(iter(o["predicted_loss"].values())))
        at = {(m[0]["sd"], float(m[1])): n for m, n in zip(PL.MODELS, names)}
        if r5:
            res["C"] = judge("C  frozen losses of hb and hr", [o["predicted_loss"][r["a"]][at[(r["sd"], float(r["t"]))]] for r in r5], [r["loss"] for r in r5])
        for a in PL.LAW:
            rr = [r for r in r5 if r["a"] == a]
            if rr:
                say(f"  {a:5s} reads {100 * o['read_share'][a]:5.1f} %  " + "  ".join(f"{r['loss']:6.2f} ({r['se']:.2f}) /{o['predicted_loss'][a][at[(r['sd'], float(r['t']))]]:6.2f}" for r in rr))
        own = bool(rn.base("la5", "phys"))
        ref = rn if own else cells(args.e40)
        say(f"la and gm from {'this run' if own else 'E40'}")
        for b in PL.BUDGETS:
            for x, z in ((f"hr{b}", f"la{b}"), (f"hb{b}", f"la{b}"), (f"hb{b}", f"gm{b}")):
                c = compare(rn, x, ref, z, PL.MODELS)
                if c:
                    res[f"{x} - {z}"] = c
                    say(f"{x} - {z} (reads {100 * o['read_share'][x]:.1f} and {100 * o['read_share'][z]:.1f} %): " + ", ".join(f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] {w}" for m, lo, hi, w in c))
            c = res.get(f"hr{b} - la{b}")
            if c:
                say(f"D  {b} %: half of the reads are {'enough' if all(v[3] == 'equal' for v in c) else 'not shown to be enough'} at the same weights")
    with open(os.path.join(args.out, "e42_1_summary.txt"), "w") as f:
        f.write("\n".join(TEXT) + "\n")
    with open(os.path.join(args.out, "e42_1_summary.json"), "w") as f:
        json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
