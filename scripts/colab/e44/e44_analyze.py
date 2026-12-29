"""Analysis of E44: the decisions J to M of e44_plan.py, from whatever is finished.

  python e44_analyze.py --e44 RESULT.jsonl [--adc E35_ADC.jsonl] --out DIR
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e44_plan as PL          # noqa: E402
import e22_io as IO            # noqa: E402
import e32_analyze as A32      # noqa: E402

WORD = {"equivalent": "equal", "superior": "ahead", "inferior": "behind"}
TEXT = []


def say(s=""):
    print(s)
    TEXT.append(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e44", required=True)
    ap.add_argument("--adc", default="", help="record of E35b, for its cell la10 at 1 s")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rows = [r for r in IO.load_rows(a.e44) if r.get("kind") == "eval"]
    tab, res = {}, {"cost": {}, "drift": {}, "decisions": {}}
    for r in rows:
        tab.setdefault((r["alloc"], r["conv"], r["case"]), {})[r["seed"]] = (100 * r["acc"], r["hits"], r["n"])
    get = lambda *k: tab.get(k, {})
    full = lambda c, seeds: all(set(seeds) <= set(get(al, x, m)) for al in PL.ALLOCS for x in ("ideal", c) for m in PL.SPEC)
    say(f"E44: ResNet-50 behind its converters, 10 % of the weights protected; {len(rows)} of {len(PL.plan(PL.PLAN))} evaluations, {rows[0]['n'] if rows else 0} images")
    say("\naccuracy (%), mean of the seeds")
    say(f"{'':6s}{'':20s}" + "".join(f"{c:>12s}" for c in ("ideal", *PL.CONV)))
    for al in PL.ALLOCS:
        for case in PL.SPEC:
            v = [get(al, c, case) for c in ("ideal", *PL.CONV)]
            if any(v):
                say(f"{al:6s}{case:20s}" + "".join(f"{A32.mean_of(x):8.2f} ({len(x)})" if x else f"{'':>12s}" for x in v))
    if a.adc and get("la10", "f5", "t0"):
        old = [r for r in IO.load_rows(a.adc) if r.get("kind") == "eval" and (r["readout"], r["alloc"], r["model"], r["seed"]) == ("adc", "la10", "t0", 100)]
        n = get("la10", "f5", "t0")[100][2]
        if old and n == PL.N_IMAGES:
            use, was = PL.images(5000, n)[0], PL.images(5000, 1000)[0]
            assert (use[use.searchsorted(was)] == was).all()
            d = int((IO.unpack_hits(get("la10", "f5", "t0")[100][1], n)[use.searchsorted(was)] != IO.unpack_hits(old[0]["hits"], old[0]["n"])).sum())
            res["against_e35"] = {"images_differ": d, "images": len(was)}
            say(f"\nla10 behind f5 at 1 s, seed 100, against E35b: {d} of {len(was)} images differ")
    say("\nL  what a converter costs at 1 s, before drift (points)")
    for al in PL.ALLOCS:
        for c in PL.CONV:
            d = A32.contrast([(1, get(al, "ideal", "t0")), (-1, get(al, c, "t0"))]) if get(al, c, "t0") else None
            if d:
                res["cost"][f"{al} {c}"] = {k: d[k] for k in ("mean", "n", *(["ci"] if "ci" in d else []))}
                say(f"   {al} {c}: " + (A32.fmt(d) if d["n"] > 1 else f"{d['mean']:+.2f} (one seed)"))
    word = lambda d: WORD.get(A32.classify(d), A32.classify(d))
    say("\nJ, K  what drift costs behind a converter (points)")
    for c in ("s6", "s5", "ideal"):
        for al in PL.ALLOCS:
            t0, t1 = get(al, c, "t0"), get(al, c, PL.DRIFT)
            if len(t1) < 2:
                continue
            d, law = A32.contrast([(1, t0), (-1, t1)]), PL.law(al, A32.mean_of({s: t0[s] for s in t1}) - 0.1)
            q = res["drift"][f"{al} {c}"] = {"loss": d["mean"], "ci": d["ci"], "n": d["n"], "law": law}
            line = f"   {al} {c:5s} {A32.fmt(d)}; law {law:.2f}, {law / d['mean']:.2f} times the measured"
            if c != "ideal":
                e = A32.contrast([(1, t0), (-1, t1), (-1, get(al, "ideal", "t0")), (1, get(al, "ideal", PL.DRIFT))])
                q.update(more_than_ideal=e["mean"], more_ci=e["ci"], word=word(e))
                line += f"; more than with the ideal converter {A32.fmt(e)} {word(e)}"
            say(line)
    say("\nM  half of the reads: accuracy of hr10 less that of la10 after drift")
    for c in ("s6", "s5", "ideal"):
        x, z = get("hr10", c, PL.DRIFT), get("la10", c, PL.DRIFT)
        if len(set(x) & set(z)) > 1:
            d = A32.contrast([(1, x), (-1, z)])
            q = res["decisions"][f"hr10 - la10 {c}"] = {"mean": d["mean"], "ci": d["ci"], "word": word(d)}
            line = f"   behind {c:5s} {A32.fmt(d)} {word(d)}"
            if c != "ideal":
                e = A32.contrast([(1, x), (-1, z), (-1, get("hr10", "ideal", PL.DRIFT)), (1, get("la10", "ideal", PL.DRIFT))])
                q.update(more_than_ideal=e["mean"], more_ci=e["ci"], more_word=word(e))
                line += f"; less that with the ideal converter {A32.fmt(e)} {word(e)}"
            say(line)
    say()
    if full("s6", PL.SEEDS["s6"]):
        D, cost = res["drift"], [res["cost"][f"{al} s6"]["mean"] for al in PL.ALLOCS]
        j = [D[f"{al} s6"]["word"] == "equal" for al in PL.ALLOCS]
        k = max(abs(D[f"{al} s6"]["loss"] - D[f"{al} s6"]["law"]) for al in PL.ALLOCS)
        m = res["decisions"]["hr10 - la10 s6"]["more_word"]
        say(f"J  the drift loss behind 6 bits {'equals' if all(j) else 'is not shown to equal'} that with the ideal converter")
        say(f"K  largest error of the law behind 6 bits {k:.2f} points: {'holds' if k < 1 else 'does not hold'}")
        say(f"L  6 bits cost {cost[0]:.2f} and {cost[1]:.2f} points before drift: {'at most' if max(cost) <= 1 else 'more than'} one point")
        say(f"M  the converter {'does not change' if m == 'equal' else 'is not shown to leave unchanged'} what half of the reads cost")
        res["decisions"].update(J=all(j), K=k, L=max(cost), M=m)
    else:
        say("the ten seeds behind 6 bits are not all finished, no decision yet")
    open(os.path.join(a.out, "e44_summary.txt"), "w").write("\n".join(TEXT) + "\n")
    json.dump(res, open(os.path.join(a.out, "e44_summary.json"), "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
