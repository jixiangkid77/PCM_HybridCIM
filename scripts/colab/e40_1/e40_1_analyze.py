#!/usr/bin/env python3
"""Analysis of E40.1 (placements by score and by reads) together with the cells of E40. Runs on whatever is finished.

  check   the three check cells against those of E40: if every image agrees, la and gm of E40 are used, otherwise the bridge
          cells of this run
  table   accuracy at 1 s and drift loss acc(1 s) - acc(t) of every allocation, with its share of the weights and of the reads
  pairs   accuracy at t: ge, gh, gn and gs minus gm, and ge and gh minus la, at the same number of weights
  R1-R4   the decision written in e40_1_plan.py
Intervals as in scripts/colab/e32/e32_analyze.py: the union of a seed-paired t interval and a two-level bootstrap over seeds and
images.

usage: python3 e40_1_analyze.py --e401 READS.jsonl --e40 PLACE.jsonl --stat401 STAT.json --stat40 STAT40.json [--out DIR]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in (("..", "e22", "e22e"), ("..", "e32"), ("..", "e35"), ("..", "e40")):
    if os.path.isdir(os.path.join(HERE, *sub)):
        sys.path.insert(0, os.path.join(HERE, *sub))
sys.path.insert(0, HERE)
import e22_io as IO            # noqa: E402
import e32_analyze as A        # noqa: E402
import e40_1_plan as PL        # noqa: E402
from e32_core import model_id  # noqa: E402

LOG = []


def say(x=""):
    LOG.append(x)
    print(x)


def f(p):
    return "      -      " if p is None else f"{p['mean']:+6.2f} [{p['ci'][0]:+.2f}, {p['ci'][1]:+.2f}]"


def reads(path):
    st, out = json.load(open(path)), {}
    for al, c in st["count"].items():
        u = v = 0
        for p, h in c["25"].items():
            L = st["layers"][p]
            u, v = u + sum(int(i) * x for i, x in h.items()) * L["uses"], v + L["outputs"] * L["fan_in"] * L["uses"]
        out[al] = u / v
    return out


def main():
    ap = argparse.ArgumentParser()
    for x in ("--e401", "--e40", "--stat401", "--stat40"):
        ap.add_argument(x, required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    ev = lambda p: [r for r in IO.load_rows(p) if r.get("kind") == "eval" and r["readout"] == "ideal"]
    new, old = ev(a.e401), ev(a.e40)
    N, O = A.Cells(new), A.Cells(old)
    diff = {}
    for c in PL.PLAN["check"]:
        x, y = (Q.get(c["alloc"], "phys", c["model"] if isinstance(c["model"], str) else "t0", c["t"]).get(100) for Q in (N, O))
        if x and y:
            diff[f"{c['alloc']}/{c['model']}/{c['t']:g}"] = int((IO.unpack_hits(x[1], x[2]) != IO.unpack_hits(y[1], y[2])).sum()) if x[2] == y[2] else -1
    same = len(diff) == 3 and not any(diff.values())
    say(f"check cells against E40, images that differ: {diff}; la and gm from {'E40' if same else 'the bridge of this run'}")
    src = O if same else A.Cells([r for r in new if r.get("part") != "check" or r["alloc"][:2] in ("la", "gm")])
    acc = lambda al, m, t: (N if al[:2] in PL.KINDS else src).get(al, "phys", m, t)
    R = {**reads(a.stat40), **reads(a.stat401)}
    out = {"check": diff, "same": same, "table": {}, "pairs": {}, "decision": {}}
    say(f"\n{'':6s}{'reads':>8s}{'1 s':>8s}   drift loss in points" + "".join(f"{model_id(m)} t={t:g}".rjust(28) for m, t in PL.MODELS))
    for b in PL.BUDGETS:
        for k in ("la", "gm") + PL.KINDS:
            al = f"{k}{b}"
            base = acc(al, "t0", 1.0)
            if not base:
                continue
            L = [A.contrast([(1.0, base), (-1.0, acc(al, model_id(m), t))]) if acc(al, model_id(m), t) else None for m, t in PL.MODELS]
            out["table"][al] = {"reads": R.get(al), "acc_1s": A.mean_of(base), "loss": [A.jsonable(x) if x else None for x in L]}
            say(f"{al:6s}{100 * R.get(al, 0):7.2f}%{A.mean_of(base):8.2f}   " + " " * 20 + "".join(f(x).rjust(28) for x in L))
    say("\naccuracy at t, first minus second (points)")
    cls = {}
    for x, y in [(k, "gm") for k in ("ge", "gh", "gn", "gs")] + [("ge", "la"), ("gh", "la")]:
        for b in PL.BUDGETS:
            row = []
            for m, t in PL.MODELS:
                p, q = acc(f"{x}{b}", model_id(m), t), acc(f"{y}{b}", model_id(m), t)
                row.append(A.contrast([(1.0, p), (-1.0, q)]) if p and q else None)
            cls[x, y, b] = [A.classify(r) if r else None for r in row]
            out["pairs"][f"{x}{b} - {y}{b}"] = [A.jsonable(r) if r else None for r in row]
            say(f"{x}{b} - {y}{b}".ljust(14) + f"reads {100 * R.get(f'{x}{b}', 0):5.2f} and {100 * R.get(f'{y}{b}', 0):5.2f} %" + "".join(f(r).rjust(28) for r in row) + "   " + ", ".join(str(c) for c in cls[x, y, b]))
    say()
    full = lambda x, y: all(c is not None for b in PL.BUDGETS for c in cls[x, y, b])
    lead = {b: [out["pairs"][f"ge{b} - gm{b}"][i] for i in range(4)] for b in PL.BUDGETS}
    behind = lambda r: r and r["mean"] <= -1.0 and r["ci"][1] < 0
    out["decision"]["R1"] = "incomplete" if not full("ge", "gm") else "; ".join(
        f"{b} %: " + ("ahead" if "superior" in cls["ge", "gm", b] and not any(behind(r) for r in lead[b]) else "behind" if any(behind(r) for r in lead[b]) else "neither") for b in PL.BUDGETS)
    out["decision"]["R2"] = "incomplete" if not full("gh", "gm") else "half of the reads of gm are enough at: " + (", ".join(f"{b} %" for b in PL.BUDGETS if set(cls["gh", "gm", b]) == {"equivalent"}) or "no budget")
    out["decision"]["R3"] = "incomplete" if not full("gn", "gm") else "equal everywhere" if all(set(cls["gn", "gm", b]) == {"equivalent"} for b in PL.BUDGETS) else "not equal everywhere"
    eq = [(k, b) for b in PL.BUDGETS for k in ("ge", "gh") if set(cls[k, "la", b]) == {"equivalent"}]
    out["decision"]["R4"] = "incomplete" if not (full("ge", "la") and full("gh", "la")) else "equal to la in every drift model: " + (", ".join(f"{k}{b} with {100 * (1 - R[f'{k}{b}'] / R[f'la{b}']):.0f} % fewer reads" for k, b in eq) or "none")
    for k, v in out["decision"].items():
        say(f"{k}: {v}")
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        open(os.path.join(a.out, "e40_1_summary.txt"), "w").write("\n".join(LOG) + "\n")
        json.dump(out, open(os.path.join(a.out, "e40_1_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
