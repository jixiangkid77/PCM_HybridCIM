#!/usr/bin/env python3
"""Analysis of E40 (placement of the protected weights of ResNet-50 under drift). Runs on whatever is finished and says
what is missing.

  check   three cells of E32 recomputed in this environment, against E32's stored cells
  table   accuracy at 1 s and drift loss acc(1 s) - acc(t) of every allocation under every drift model
  ahead   accuracy at t of single weights without a limit per layer (la, and gm without the layer-aware allocation) minus
          that of the coarse placements at the same budget: whole channels (ci), the better whole-layer order (lw or ld),
          whole layers with a tenth of the others (mx), and the best of these four; and of la5 and la10 minus u10
  budget  the smallest budget whose drift loss is within one point (interval inside -1 to 1), per kind of placement
  D       the decision written in e40_plan.py
Every interval is that of scripts/colab/e32/e32_analyze.py: the union of a seed-paired t interval and a two-level bootstrap
over seeds and images.

usage: python3 e40_analyze.py --e40 PLACE.jsonl [--e32 E32.jsonl] [--out DIR]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for sub in (os.path.join(HERE, "..", "e35"), os.path.join(HERE, "..", "e32"), os.path.join(HERE, "..", "e22", "e22e")):
    if os.path.isdir(sub):
        sys.path.insert(1, sub)
import e22_io as IO            # noqa: E402
import e32_analyze as A        # noqa: E402
import e40_plan as PL          # noqa: E402
from e32_core import model_id  # noqa: E402

LOG = []


def say(x=""):
    LOG.append(x)
    print(x)


def f(p):
    return "      -      " if p is None else f"{p['mean']:+6.2f} [{p['ci'][0]:+.2f}, {p['ci'][1]:+.2f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e40", required=True)
    ap.add_argument("--e32")
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = [r for r in IO.load_rows(a.e40) if r.get("kind") == "eval" and r["readout"] == "ideal"]
    D = A.Cells(rows)
    share = {r["alloc"]: r["share"] for r in IO.load_rows(a.e40) if r.get("kind") == "info"}
    out = {"table": {}, "ahead": {}, "budget": {}, "check": {}}
    acc = lambda al, m, t: D.get(al, "phys", m, t)
    if a.e32:
        E = A.Cells([r for r in IO.load_rows(a.e32) if r.get("kind") == "eval"])
        for c in PL.PLAN["check"]:
            x, y = acc(c["alloc"], c["model"], c["t"]).get(100), E.get(c["alloc"], "phys", c["model"], c["t"]).get(100)
            if x and y:
                n = int((IO.unpack_hits(x[1], x[2]) != IO.unpack_hits(y[1], y[2])).sum()) if x[2] == y[2] else -1
                out["check"][f"{c['alloc']}/{c['model']}/{c['t']:g}"] = {"images_differ": n, "points": x[0] - y[0]}
                say(f"check {c['alloc']:5s} {c['model']:20s} t={c['t']:<7g} {x[0]:.2f} %, E32 {y[0]:.2f} %, images that differ {n}")
    say(f"\n{'':6s} {'share':>7s} {'1 s':>7s}   drift loss in points " + "  ".join(f"{model_id(m)} t={t:g}".rjust(26) for m, t in PL.MODELS))
    for al in PL.ALLOCS:
        b = acc(al, "t0", 1.0)
        if not b:
            continue
        L = [A.contrast([(1.0, b), (-1.0, acc(al, model_id(m), t))]) if acc(al, model_id(m), t) else None for m, t in PL.MODELS]
        out["table"][al] = {"share": share.get(al), "acc_1s": A.mean_of(b), "loss": [A.jsonable(x) if x else None for x in L]}
        say(f"{al:6s} {100 * share.get(al, 0):6.2f}% {A.mean_of(b):7.2f}   " + " " * 21 + "  ".join(f(x).rjust(26) for x in L))
    best = lambda names, mid, t: max(((x, acc(x, mid, t)) for x in names), key=lambda q: A.mean_of(q[1]) if q[1] else -1.0)
    res = {"la": [[], 0, 0], "gm": [[], 0, 0]}                       # budgets won, equal, compared
    say("\naccuracy at t: single weights minus the other placement (points)")
    for w in ("la", "gm"):
        for b in PL.BUDGETS:
            for m, t in [(None, 1.0)] + PL.MODELS:
                mid = "t0" if m is None else model_id(m)
                x = acc(f"{w}{b}", mid, t)
                if not x:
                    continue
                other = {"channels": best([f"ci{b}"], mid, t), "layers": best([f"lw{b}", f"ld{b}"], mid, t), "layers + tenth": best([f"mx{b}"], mid, t),
                         "best coarse": best([f"{k}{b}" for k in PL.COARSE], mid, t)}
                r = {k: A.contrast([(1.0, x), (-1.0, d)]) if d else None for k, (_, d) in other.items()}
                out["ahead"][f"{w}{b}/{mid}/{t:g}"] = {k: dict(A.jsonable(v), against=other[k][0]) if v else None for k, v in r.items()}
                c = A.classify(r["best coarse"])
                say(f"  {w}{b:<3d} {mid:20s} t={t:<7g} " + "  ".join(f"{k} {f(v)}" for k, v in r.items()) + f"  ({other['best coarse'][0]}) {c}")
                if m is not None and b <= 20 and all(acc(f"{k}{b}", mid, t) for k in PL.COARSE):
                    res[w][2] += 1
                    res[w][1] += c == "equivalent"
                    if c == "superior":
                        res[w][0].append(f"{b} % {mid} t={t:g}")
    for al in ("la5", "la10"):
        for m, t in PL.MODELS:
            x, y = acc(al, model_id(m), t), acc("u10", model_id(m), t)
            if x and y:
                p = A.contrast([(1.0, x), (-1.0, y)])
                out["ahead"][f"{al} - u10/{model_id(m)}/{t:g}"] = A.jsonable(p)
                say(f"  {al:4s} minus u10  {model_id(m):20s} t={t:<7g} {f(p)} {A.classify(p)}")
    say("\nsmallest budget (%) whose drift loss is within one point")
    for i, (m, t) in enumerate(PL.MODELS):
        got = {}
        for k in PL.KINDS:
            ok = [b for b in PL.BUDGETS if f"{k}{b}" in out["table"] and out["table"][f"{k}{b}"]["loss"][i]
                  and -1.0 < out["table"][f"{k}{b}"]["loss"][i]["ci"][0] and out["table"][f"{k}{b}"]["loss"][i]["ci"][1] < 1.0]
            got[k] = min(ok) if ok else None
        out["budget"][f"{model_id(m)}/{t:g}"] = got
        say(f"  {model_id(m):20s} t={t:<7g} " + ", ".join(f"{k} {v if v else 'above 50'}" for k, v in got.items()))
    out["decision"] = {}
    say("")
    for w, (won, equal, n) in res.items():
        dec = "incomplete" if n < 12 else "D1: ahead of every coarse placement: " + "; ".join(won) if won else "D2: equal everywhere at 5, 10 and 20 %" if equal == n else "D3"
        out["decision"][w] = dec
        say(f"decision for {w} ({n} of 12 comparisons at 5, 10 and 20 %): {dec}")
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        open(os.path.join(a.out, "e40_summary.txt"), "w").write("\n".join(LOG) + "\n")
        json.dump(out, open(os.path.join(a.out, "e40_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
