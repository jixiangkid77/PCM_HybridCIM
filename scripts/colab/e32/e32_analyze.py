#!/usr/bin/env python3
"""Analysis of E32 and E33 (ResNet-50, ideal readout, 5,000 images). Runs on whatever is finished and says what
is missing.

  check   E32 against E22's own driver in the same session (images that differ) and against the stored E22 cells
  mu      the mean of the exponent cancels: the four mu-check evaluations against their mu = 0.049 twins
  need    drift loss of the unprotected array, L = acc(1 s) - acc(t), for every drift model
  gain    the open loop's gain bias: t^mu over the closed-loop gain (median over layers) against
          exp(sd^2 ln^2 t / 2)
  factor  which part of the drift model sets the loss: the 2^3 corner factorial (spread 0.008 / 0.03, and also
          0.008 / 0.02 and 0.008 / 0.016 to stay off the floor; per cell / per weight; closed / open loop; the mean
          cancels) without protection (10^6 s, 3 x 10^7 s) and at 50 % (layer-aware and uniform, 10^6 s); main
          effects, two-factor interactions, and the share of each factor in the difference between the high corner
          and the corner of E22's M2 (average over the 6 orders in which the three factors can be switched); a
          corner at chance level is flagged
  critical the smallest spread whose loss is one point or more (resolved), and the smallest at chance, per draw
          and loop
  ibm     loss of the IBM state-dependent models minus that of M2
  noise   L without programming noise minus L with it
  prot    layer-aware 50 % minus none and minus uniform 50 % at 10^6 s; accuracy against INT8 without noise
  budget  drift loss of every allocation; the smallest budget whose loss is within one point (decision interval
          inside (-1, +1)) and the smallest whose mean loss is at most one point (only when every rung is present)

Every interval is the union of a seed-paired t interval and a two-level bootstrap (seeds, and one image resample
shared by all cells of a replicate), as in P2's Section VI.

usage: python3 e32_analyze.py --e32 E32.jsonl [--e22check CHECK.jsonl] [--e22stored e22b_primary.jsonl]
                              [--out DIR]
"""
import argparse
import csv
import itertools
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in (os.path.join(HERE, "..", "e22", "e22e"), os.path.join(HERE, "e22e")):
    if os.path.isdir(sub):
        sys.path.insert(0, sub)
sys.path.insert(0, HERE)
import e22_io as IO          # noqa: E402
import e32_plan as PL        # noqa: E402
from e32_core import model_id, ibm_model as E_ibm  # noqa: E402

T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}
CHANCE = 1.1                   # percent: 0.1 % + one point
MARGIN = 1.0                   # points
REPS = 2000
OUT = {}


# --------------------------------------------------------------------------------------------- data
class Cells:
    def __init__(self, rows):
        self.by = defaultdict(dict)
        self.n = None
        for r in rows:
            if r.get("kind") != "eval":
                continue
            k = (r["alloc"], r["wn"], r["model"], float(r["t"]))
            self.by[k][int(r["seed"])] = (100.0 * r["acc"], r["hits"], int(r["n"]))
            self.n = int(r["n"])

    def get(self, alloc, wn, model, t):
        return self.by.get((alloc, wn, model, float(t)), {})

    def base(self, alloc, wn):
        return self.get(alloc, wn, "t0", 1.0)


def mean_of(d):
    return sum(v[0] for v in d.values()) / len(d) if d else float("nan")


def contrast(terms, reps=REPS, seed=0):
    """sum_i w_i acc(cell_i) over the seeds that every cell has: mean, t interval, two-level bootstrap.
    terms = [(weight, {seed: (acc, hits, n)}), ...]"""
    S = sorted(set.intersection(*[set(d) for _, d in terms])) if terms else []
    if not S:
        return None
    per = np.array([sum(w * d[s][0] for w, d in terms) for s in S])
    out = {"mean": float(per.mean()), "n": len(S), "seeds": S}
    if len(S) > 1:
        half = T975.get(len(S) - 1, 2.0) * float(per.std(ddof=1)) / math.sqrt(len(S))
        out["t"] = (out["mean"] - half, out["mean"] + half)
    ns = {d[s][2] for _, d in terms for s in S}
    if len(ns) == 1 and all(d[s][1] for _, d in terms for s in S):
        ni = ns.pop()
        H = np.zeros((len(S), ni))
        for w, d in terms:
            for i, s in enumerate(S):
                H[i] += w * IO.unpack_hits(d[s][1], ni)
        rng = np.random.default_rng(seed)
        bs = np.empty(reps)
        for r in range(reps):
            idx = rng.integers(0, ni, ni)
            ps = H[:, idx].mean(axis=1)
            bs[r] = 100.0 * ps[rng.integers(0, len(S), len(S))].mean()
        out["boot"] = (float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5)))
    iv = [x for x in (out.get("t"), out.get("boot")) if x]
    out["ci"] = (min(x[0] for x in iv), max(x[1] for x in iv)) if iv else (float("nan"), float("nan"))
    return out


def fmt(p):
    if p is None:
        return "n/a"
    return f"{p['mean']:+.2f} [{p['ci'][0]:+.2f}, {p['ci'][1]:+.2f}] (n={p['n']})"


def verdict_loss(p, acc_t):
    """Need for protection from a drift loss: collapse / large / moderate / small / within one point / unresolved."""
    if p is None:
        return "missing"
    lo, hi = p["ci"]
    if acc_t <= CHANCE:
        return "collapse to chance"
    if p["mean"] <= -MARGIN and hi < 0:
        return "gain (accuracy rises)"
    if hi < 0:
        return "nonzero gain, below one point"
    if lo > -MARGIN and hi < MARGIN:
        return "within one point"
    if p["mean"] >= 5.0 and lo > 0:
        return "large (>= 5 points)"
    if p["mean"] >= MARGIN and lo > 0:
        return "moderate (1-5 points)"
    if lo > 0:
        return "nonzero, below or near one point"
    return "unresolved"


def classify(p):
    """Five outcomes of P2's Section VI for a difference A - B with margin one point."""
    if p is None:
        return "missing"
    lo, hi = p["ci"]
    if p["mean"] >= MARGIN and lo > 0:
        return "superior"
    if p["mean"] <= -MARGIN and hi < 0:
        return "inferior"
    if lo > -MARGIN and hi < MARGIN:
        return "equivalent"
    if lo > 0 or hi < 0:
        return "nonzero, below or near the margin"
    return "unresolved"


def effect_label(p):
    """Size of a factor effect in points of loss."""
    if p is None:
        return "missing"
    lo, hi = p["ci"]
    if lo > -MARGIN and hi < MARGIN:
        return "within one point"
    if abs(p["mean"]) >= MARGIN and (lo > 0 or hi < 0):
        return "resolved, one point or more"
    if lo > 0 or hi < 0:
        return "resolved, below or near one point"
    return "unresolved"


def say(line=""):
    print(line)
    OUT.setdefault("_text", []).append(line)


# --------------------------------------------------------------------------------------------- parts
def part_need(D, rows_csv):
    say("== need: drift loss of the unprotected array (programming noise on programmed cells) ==")
    base = D.base("none", "phys")
    say(f"accuracy at 1 s: {mean_of(base):.2f} % (seeds {sorted(base)})")
    res = {}
    for m in PL.NEED:
        mid = model_id(m)
        for t in PL.T_LONG:
            c = D.get("none", "phys", mid, t)
            if not c:
                continue
            p = contrast([(1.0, base), (-1.0, c)])
            v = verdict_loss(p, mean_of(c))
            res[(mid, t)] = (p, mean_of(c), v)
            rows_csv.append(dict(part="need", model=mid, t=t, acc_1s=round(mean_of(base), 3), acc_t=round(mean_of(c), 3),
                                 loss=round(p["mean"], 3), lo=round(p["ci"][0], 3), hi=round(p["ci"][1], 3), n=p["n"],
                                 verdict=v))
    for t in PL.T_LONG:
        say(f"-- t = {t:g} s --")
        for (mid, tt), (p, acc, v) in sorted(res.items()):
            if tt == t:
                say(f"  {mid:22s} acc {acc:6.2f} %  loss {fmt(p)}  {v}")
    OUT["need"] = {f"{k[0]}@{k[1]:g}": {"loss": v[0], "acc_t": v[1], "verdict": v[2]} for k, v in res.items()}


FACT = ("sd", "draw", "loop")
LOW = {"sd": 0.008, "draw": "c", "loop": "closed"}      # E22's M2 corner
HIGH = {"sd": 0.03, "draw": "w", "loop": "open"}        # the corner of P2's (4) (its mean cancels)


def corner_id(levels):
    return model_id({"fam": "g", "mu": PL.MU0, "sd": levels["sd"], "draw": levels["draw"], "loop": levels["loop"]})


def part_factor(D, alloc="none", wn="phys", times=PL.T_LONG, tag="factor", sd_hi=0.03):
    """2^3 factorial with the spread at 0.008 and sd_hi (0.03 = P2's (4)); a smaller sd_hi keeps the corners off
    the floor when 0.03 is at chance."""
    hi = dict(HIGH, sd=sd_hi)
    say(f"== {tag}: 2^3 corner factorial ({alloc}, write noise {wn}, spread 0.008 / {sd_hi:g}) ==")
    for t in times:
        cells = {}
        for bits in itertools.product((0, 1), repeat=3):
            lv = {f: (hi[f] if b else LOW[f]) for f, b in zip(FACT, bits)}
            cells[bits] = D.get(alloc, wn, corner_id(lv), t)
        if not all(cells.values()):
            say(f"  t = {t:g} s: {sum(1 for v in cells.values() if v)} of 8 corners present, skipped")
            continue
        say(f"-- t = {t:g} s: corner accuracies (%), level of (4) = 1 --")
        floor = []
        for b, d in sorted(cells.items()):
            m = mean_of(d)
            if m <= CHANCE:
                floor.append(b)
            say(f"  sd {sd_hi if b[0] else 0.008:<5g} draw {'w' if b[1] else 'c'} loop {'open  ' if b[2] else 'closed'}: "
                f"{m:6.2f}" + ("  (at chance)" if m <= CHANCE else ""))
        if floor:
            say(f"  {len(floor)} of 8 corners at chance: effects involving them are bounded by the floor")
        say("  loss in points (positive = the factor at the level of (4) loses more):")
        effects = {}
        for i, f in enumerate(FACT):        # main effect: mean loss at HIGH minus at LOW = mean acc LOW - HIGH
            terms = [((1.0 if b[i] == 0 else -1.0) / 4.0, d) for b, d in cells.items()]
            effects[f] = contrast(terms)
            say(f"  main effect of {f:4s}: {fmt(effects[f])}  {effect_label(effects[f])}")
        inter = {}
        for i, j in itertools.combinations(range(3), 2):
            terms = [((1.0 if (b[i] == b[j]) else -1.0) * -1.0 / 4.0, d) for b, d in cells.items()]
            inter[f"{FACT[i]}x{FACT[j]}"] = contrast(terms)
        for k, p in inter.items():
            say(f"  interaction {k:10s}: {fmt(p)}")
        shap = {}
        orders = list(itertools.permutations(range(3)))
        for i, f in enumerate(FACT):
            w = defaultdict(float)
            for order in orders:
                pos = order.index(i)
                before = set(order[:pos])
                lo_b = tuple(1 if k in before else 0 for k in range(3))
                hi_b = tuple(1 if (k in before or k == i) else 0 for k in range(3))
                w[lo_b] += 1.0 / len(orders)        # loss(hi) - loss(lo) = acc(lo) - acc(hi)
                w[hi_b] -= 1.0 / len(orders)
            shap[f] = contrast([(v, cells[b]) for b, v in w.items() if abs(v) > 1e-12])
        total = contrast([(1.0, cells[(0, 0, 0)]), (-1.0, cells[(1, 1, 1)])])
        say(f"  loss difference (spread {sd_hi:g}, per weight, open) minus M2-corner: {fmt(total)}")
        for f, p in shap.items():
            say(f"    share of {f:4s}: {fmt(p)}")
        OUT.setdefault(tag, {})[f"{t:g}"] = {"main": effects, "interaction": inter, "share": shap, "total": total,
                                             "corners_at_chance": [list(b) for b in floor]}


def part_critical(D, alloc="none", wn="phys", times=PL.T_LONG):
    """Smallest spread whose loss is resolved at one point or more, and smallest at chance, per draw and loop."""
    say(f"== critical spread ({alloc}): smallest spread with a loss of one point or more (resolved) / at chance ==")
    base = D.base(alloc, wn)
    res = {}
    for t in times:
        for dr in PL.DRAWS:
            for lp in PL.LOOPS:
                crit = chance = None
                for sd in PL.SD:
                    c = D.get(alloc, wn, model_id({"fam": "g", "mu": PL.MU0, "sd": sd, "draw": dr, "loop": lp}), t)
                    if not (c and base):
                        continue
                    p = contrast([(1.0, base), (-1.0, c)])
                    if crit is None and p["mean"] >= MARGIN and p["ci"][0] > 0:
                        crit = sd
                    if chance is None and mean_of(c) <= CHANCE:
                        chance = sd
                res[f"{dr}-{lp}@{t:g}"] = (crit, chance)
                say(f"  t={t:<6g} draw {dr} loop {lp:6s}: loss >= 1 point from spread {crit}, at chance from {chance}")
    OUT.setdefault("critical", {})[alloc] = res


def part_mu(D):
    say("== mu: the mean of the exponent cancels (seed 100, 10^6 s, no protection) ==")
    res = {}
    for m in PL.MU_CHECK:
        twin = dict(m, mu=PL.MU0)
        a, b = D.get("none", "phys", model_id(m), 1e6).get(100), D.get("none", "phys", model_id(twin), 1e6).get(100)
        if not (a and b):
            continue
        d = int((IO.unpack_hits(a[1], a[2]) != IO.unpack_hits(b[1], b[2])).sum())
        res[model_id(m)] = d
        say(f"  {model_id(m):22s} against {model_id(twin):22s}: {a[0]:.2f} % / {b[0]:.2f} %, images that differ {d}")
    OUT["mu"] = res


def part_gain(rows):
    say("== gain: open-loop gain bias, t^mu over the closed-loop gain (median over layers, seed 100) ==")
    res = {}
    for r in rows:
        if r.get("kind") != "eval" or int(r["seed"]) != 100 or r["alloc"] != "none" or r["wn"] != "phys":
            continue
        m = r.get("spec")
        if not m or m.get("fam") != "g" or m.get("loop") != "closed":
            continue
        t = float(r["t"])
        g = [v for p, v in r["gain"].items() if p not in r.get("filled", [])]
        ratio = float(np.median([t ** m["mu"] / v for v in g]))
        bias = math.exp(m["sd"] ** 2 * math.log(t) ** 2 / 2.0)
        res[f"{r['model']}@{t:g}"] = (ratio, bias)
    for k, (ratio, bias) in sorted(res.items()):
        say(f"  {k:30s} t^mu / closed-loop gain {ratio:.4f}, exp(sd^2 ln^2 t / 2) {bias:.4f}")
    OUT["gain"] = res


def part_ibm(D):
    say("== ibm: loss of the IBM state-dependent models minus that of M2 (no protection) ==")
    base = D.base("none", "phys")
    m2 = model_id(PL.M2_DRIFT)
    res = {}
    for w in PL.IBM_W:
        mid = model_id(E_ibm(w))
        for t in PL.T_LONG:
            a, b = D.get("none", "phys", mid, t), D.get("none", "phys", m2, t)
            if a and b and base:
                p = contrast([(1.0, b), (-1.0, a)])
                res[f"{mid}@{t:g}"] = p
                say(f"  {mid:16s} t={t:<6g} loss minus M2's: {fmt(p)}  {effect_label(p)}")
    OUT["ibm"] = res


def part_noise(D):
    say("== noise: loss without programming noise minus loss with it (no protection) ==")
    bp, bn = D.base("none", "phys"), D.base("none", "none")
    say(f"accuracy at 1 s: with noise {mean_of(bp):.2f} %, without {mean_of(bn):.2f} % (INT8 without noise or drift)")
    res = {}
    for m in PL.NOISE:
        mid, mid_p = model_id(m), model_id(dict(m, mu=PL.MU0))      # the mean cancels: the mu = 0.049 twin
        for t in PL.T_LONG:
            cn, cp = D.get("none", "none", mid, t), D.get("none", "phys", mid_p, t)
            if not (cn and cp):
                continue
            ln = contrast([(1.0, bn), (-1.0, cn)])
            p = contrast([(1.0, bn), (-1.0, cn), (-1.0, bp), (1.0, cp)])
            res[f"{mid}@{t:g}"] = p
            say(f"  {mid:22s} t={t:<6g} loss without noise {fmt(ln)}; minus loss with noise: {fmt(p)}  "
                f"{effect_label(p)}")
    OUT["noise"] = res


def part_prot(D, rows_csv):
    say("== prot: protection at 50 % (programming noise on programmed cells), 10^6 s ==")
    clean = mean_of(D.base("none", "none"))
    say(f"  INT8 without noise or drift: {clean:.2f} %")
    for a in ("la50", "u50", "none"):
        say(f"  accuracy at 1 s, {a}: {mean_of(D.base(a, 'phys')):.2f} %")
    res = {}
    for m in PL.NEED:
        mid = model_id(m)
        la, u, no = (D.get(a, "phys", mid, 1e6) for a in ("la50", "u50", "none"))
        if not la:
            continue
        p_n = contrast([(1.0, la), (-1.0, no)]) if no else None
        p_u = contrast([(1.0, la), (-1.0, u)]) if u else None
        p_l = contrast([(1.0, D.base("la50", "phys")), (-1.0, la)])
        res[mid] = {"la_minus_none": p_n, "la_minus_u": p_u, "la_loss": p_l}
        say(f"  {mid:22s} LA {mean_of(la):6.2f} ({mean_of(la) - clean:+.2f} against INT8)  LA-none {fmt(p_n)}  "
            f"LA-U {fmt(p_u)} [{classify(p_u)}]  LA loss {fmt(p_l)}")
        rows_csv.append(dict(part="prot", model=mid, t=1e6, acc_la=round(mean_of(la), 3),
                             acc_u=round(mean_of(u), 3) if u else "", acc_none=round(mean_of(no), 3) if no else "",
                             la_minus_none=round(p_n["mean"], 3) if p_n else "",
                             la_minus_u=round(p_u["mean"], 3) if p_u else "", la_loss=round(p_l["mean"], 3)))
    OUT["prot"] = res


def part_budget(D, rows_csv):
    say("== budget: drift loss of each allocation; smallest budget within one point ==")
    allocs = ["none", "la5", "la10", "la20", "la30", "la50", "u5", "u10", "u20", "u30", "u50"]
    for a in allocs:
        b = D.base(a, "phys")
        if b:
            say(f"  accuracy at 1 s, {a:5s}: {mean_of(b):.2f} %")
    res = {}
    mids = []
    for m in PL.SPINE + PL.SPINE_LONG:
        if model_id(m) not in mids:
            mids.append(model_id(m))
    for mid in mids:
        for t in (1e6, 3e7):
            row = {}
            for a in allocs:
                c, b = D.get(a, "phys", mid, t), D.base(a, "phys")
                if c and b:
                    p = contrast([(1.0, b), (-1.0, c)])
                    row[a] = (p, mean_of(c))
            if len(row) < 2:
                continue
            need = {}
            rungs = (5, 10, 20, 30, 50) if t == 1e6 else (5, 10, 20, 50)
            for fam in ("la", "u"):
                ladder = [("none", 0)] + [(f"{fam}{b}", b) for b in rungs]
                if not all(a in row for a, _ in ladder):
                    need[fam] = ("incomplete", "incomplete")
                    continue
                within = next((b for a, b in ladder if row[a][0]["ci"][1] < MARGIN and row[a][0]["ci"][0] > -MARGIN),
                              "above 50")
                mean1 = next((b for a, b in ladder if row[a][0]["mean"] <= MARGIN), "above 50")
                need[fam] = (within, mean1)
            res[f"{mid}@{t:g}"] = {"loss": {a: v[0] for a, v in row.items()}, "acc": {a: v[1] for a, v in row.items()},
                                   "required": need}
            say(f"  {mid:22s} t={t:<6g} " + "  ".join(f"{a}:{v[0]['mean']:+.1f}" for a, v in row.items()))
            say(f"      smallest budget, decision interval within one point: layer-aware {need['la'][0]}, "
                f"uniform {need['u'][0]}; mean loss <= 1 point: layer-aware {need['la'][1]}, uniform {need['u'][1]}")
            lu = {}
            for b in rungs:
                A, U = D.get(f"la{b}", "phys", mid, t), D.get(f"u{b}", "phys", mid, t)
                if A and U:
                    lu[b] = contrast([(1.0, A), (-1.0, U)])
            if lu:
                say("      layer-aware minus uniform: " + "; ".join(f"{b} %: {fmt(p)} {classify(p)}" for b, p in lu.items()))
            res[f"{mid}@{t:g}"]["la_minus_u"] = lu
            for a, (p, acc) in row.items():
                rows_csv.append(dict(part="budget", model=mid, t=t, alloc=a, acc_t=round(acc, 3), loss=round(p["mean"], 3),
                                     lo=round(p["ci"][0], 3), hi=round(p["ci"][1], 3), n=p["n"]))
    OUT["budget"] = res


def part_check(rows, e22check, e22stored):
    say("== check: E32 against E22's driver (same session) and the stored E22 cells ==")
    mine = {(r["alloc"], r["wn"], r["model"], float(r["t"]), int(r["seed"])): r
            for r in rows if r.get("kind") == "eval" and r["part"] == "check"}
    pairs = {("RA1", 1.0): ("none", "none", "t0", 1.0), ("RA1", 1e6): ("none", "none", model_id(PL.M2_DRIFT), 1e6),
             ("RB1", 1.0): ("la50", "p2", "t0", 1.0), ("RB1", 1e6): ("la50", "p2", model_id(PL.P2_DRIFT), 1e6),
             ("RB2", 1.0): ("la50", "p2", "t0", 1.0), ("RB2", 1e6): ("la50", "p2", model_id(PL.M2_DRIFT), 1e6)}
    res = {}
    for label, path in (("same session", e22check), ("stored E22", e22stored)):
        if not path or not os.path.exists(path):
            say(f"  {label}: no file")
            continue
        other = {(r["cond"], float(r["t"]), int(r["seed"])): r for r in IO.load_rows(path)
                 if r.get("kind") == "eval" and r["arm"] == "nofault"}
        for (cond, t), (a, w, m, tt) in pairs.items():
            o, me = other.get((cond, t, 100)), mine.get((a, w, m, tt, 100))
            if not (o and me):
                continue
            d = int((IO.unpack_hits(o["hits"], o["n"]) != IO.unpack_hits(me["hits"], me["n"])).sum())
            res[f"{label}:{cond}@{t:g}"] = d
            say(f"  {label:12s} {cond}@{t:<6g} E22 {100 * o['acc']:.2f} %, E32 {100 * me['acc']:.2f} %, images that differ {d}")
    OUT["check"] = res


def jsonable(o):
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e32", required=True)
    ap.add_argument("--e22check", default="")
    ap.add_argument("--e22stored", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    rows = IO.load_rows(args.e32)
    say(f"E32/E33 analysis of {args.e32}: {sum(1 for r in rows if r.get('kind') == 'eval')} evaluations")
    D = Cells(rows)
    rows_csv = []
    part_check(rows, args.e22check, args.e22stored)
    part_mu(D)
    part_need(D, rows_csv)
    part_gain(rows)
    for hi in (0.03, 0.02, 0.016):
        part_factor(D, tag=f"factor_none_sd{hi:g}", sd_hi=hi)
        part_factor(D, alloc="la50", times=(1e6,), tag=f"factor_la50_sd{hi:g}", sd_hi=hi)
        part_factor(D, alloc="u50", times=(1e6,), tag=f"factor_u50_sd{hi:g}", sd_hi=hi)
    part_critical(D)
    part_critical(D, alloc="la50", times=(1e6,))
    part_critical(D, alloc="u50", times=(1e6,))
    part_ibm(D)
    part_noise(D)
    part_prot(D, rows_csv)
    part_budget(D, rows_csv)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "e32_summary.txt"), "w") as f:
            f.write("\n".join(OUT.get("_text", [])) + "\n")
        with open(os.path.join(args.out, "e32_summary.json"), "w") as f:
            json.dump(jsonable({k: v for k, v in OUT.items() if k != "_text"}), f, indent=1)
        keys = sorted({k for r in rows_csv for k in r})
        with open(os.path.join(args.out, "e32_tables.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows_csv)
        print("wrote", os.path.join(args.out, "e32_summary.txt"), "e32_summary.json", "e32_tables.csv")


if __name__ == "__main__":
    main()
