"""Statistics and gate verdicts of E22 (protocol v2, section 8).

Usage: python e22_analyze.py OUT_PREFIX RESULT.jsonl [RESULT.jsonl ...]
Writes OUT_PREFIX.txt (tables and verdicts) and OUT_PREFIX.json.

Unit of every comparison: the per-seed difference of top-1 accuracy (percentage points) between
two arms on the same images and draws. Main statistic: mean over seeds with a t-based 95 % CI.
Reported alongside: a two-level bootstrap (seeds, and one image resample shared by all seeds) and
the per-seed exact McNemar test. A verdict needs every planned seed.
"""
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e22_io as IO           # noqa: E402
from e22_plan import LENET, RESNET   # noqa: E402

PLAN = {c["id"]: c for parts in (LENET, RESNET) for plan in parts.values() for c in plan}
WINDOW = [1e3, 1e5, 1e6]                     # worst-time window of O1-b and H
NZH = ["reenc:x", "reda:x", "reda_w:x", "reda_fa:x", "pair", "pair_r:x", "pair_rf:x", "pair_ufa", "pair_gdc",
       "pair_gfa", "pair_tot", "pair_tfa", "pair_pp", "pair_med", "pair_rc"]
PRIMARY = {"O1": "RA1", "O2": "RA2", "H": "RB2"}
SUPPORT = {"O1": ["RB1", "RB2", "L1", "L2"], "O2": ["RB3", "L3"], "H": ["RA1"]}
BOOT = 2000
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}


def ci_t(x):
    x = np.asarray(x, float)
    n, m = x.size, float(np.mean(x))
    if n < 2:
        return m, float("nan"), float("nan")
    h = T975.get(n - 1, 1.96) * float(x.std(ddof=1)) / math.sqrt(n)
    return m, m - h, m + h


def mcnemar_p(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    lp = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) - n * math.log(2) for i in range(k + 1)]
    mx = max(lp)
    return min(1.0, 2.0 * math.exp(mx) * sum(math.exp(v - mx) for v in lp))


class Data:
    def __init__(self, paths):
        self.acc, self.hits, self.rows = {}, {}, {}
        self.info = defaultdict(dict)
        self.anchor = []
        for p in paths:
            for r in IO.load_rows(p):
                if r.get("kind") == "eval":
                    key = (r["cond"], r["seed"], float(r["t"]), r["arm"])
                    self.acc[key] = 100.0 * r["acc"]
                    self.hits[key] = IO.unpack_hits(r["hits"], r["n"])
                    self.rows[key] = r
                elif r.get("kind") == "info":
                    self.info[r["cond"]][r["seed"]] = r["layers"]
                elif r.get("kind") == "anchor":
                    self.anchor.append(r)
        self.conds = sorted({k[0] for k in self.acc})

    def arms(self, c):
        return sorted({k[3] for k in self.acc if k[0] == c})

    def times(self, c):
        return sorted({k[2] for k in self.acc if k[0] == c})

    def seeds(self, c, arms, times):
        s = sorted({k[1] for k in self.acc if k[0] == c})
        return [x for x in s if all((c, x, t, a) in self.acc for a in arms for t in times)]

    def complete(self, c, arms, times):
        planned = PLAN.get(c, {}).get("seeds")
        got = self.seeds(c, arms, times)
        return planned is not None and sorted(planned) == got


def stat_linear(D, c, terms, rng):
    """sum_i w_i acc(arm_i, t_i) per seed; terms = [(arm, t, w), ...]."""
    arms = sorted({a for a, _, _ in terms})
    times = sorted({t for _, t, _ in terms})
    seeds = D.seeds(c, arms, times)
    if not seeds:
        return None
    x = [sum(w * D.acc[(c, s, t, a)] for a, t, w in terms) for s in seeds]
    m, lo, hi = ci_t(x)
    V = np.stack([sum(w * D.hits[(c, s, t, a)].astype(np.float64) for a, t, w in terms) for s in seeds])
    n = V.shape[1]
    b = []
    for _ in range(BOOT):
        wts = rng.multinomial(n, np.full(n, 1.0 / n))           # one image resample for all seeds
        si = rng.integers(0, len(seeds), len(seeds))
        b.append(100.0 * float((V[si] @ wts).mean()) / n)
    out = dict(mean=m, lo=lo, hi=hi, boot_lo=float(np.percentile(b, 2.5)), boot_hi=float(np.percentile(b, 97.5)),
               n_seeds=len(seeds), complete=D.complete(c, arms, times), per_seed=x)
    if len(terms) == 2 and terms[0][1] == terms[1][1]:
        (a1, t1, _), (a2, _, _) = terms
        ps = []
        for s in seeds:
            h1, h2 = D.hits[(c, s, t1, a1)], D.hits[(c, s, t1, a2)]
            ps.append(mcnemar_p(int((h1 & ~h2).sum()), int((~h1 & h2).sum())))
        out["mcnemar_sig"] = int(sum(p < 0.05 for p in ps))
    return out


def stat_worst(D, c, a1, a2, rng):
    """Worst read time in the window of arm a1 minus that of arm a2, per seed."""
    times = [t for t in WINDOW if t in D.times(c)]
    seeds = D.seeds(c, [a1, a2], times)
    if not seeds or not times:
        return None
    x = np.array([min(D.acc[(c, s, t, a1)] for t in times) - min(D.acc[(c, s, t, a2)] for t in times) for s in seeds])
    m, lo, hi = ci_t(x)
    b = [float(x[rng.integers(0, x.size, x.size)].mean()) for _ in range(BOOT)]
    return dict(mean=m, lo=lo, hi=hi, boot_lo=float(np.percentile(b, 2.5)), boot_hi=float(np.percentile(b, 97.5)),
                n_seeds=len(seeds), complete=D.complete(c, [a1, a2], times), per_seed=x.tolist(), window=times)


def fmt(s):
    if s is None:
        return "n/a"
    t = (f"{s['mean']:+.2f} [{s['lo']:+.2f}, {s['hi']:+.2f}] (bootstrap {s['boot_lo']:+.2f}, {s['boot_hi']:+.2f}; "
         f"{s['n_seeds']} seeds{'' if s['complete'] else ', INCOMPLETE'})")
    if "mcnemar_sig" in s:
        t += f"; McNemar p < 0.05 in {s['mcnemar_sig']}/{s['n_seeds']}"
    return t


def model_of(c):
    return PLAN.get(c, {}).get("model", "M2")


def o1(D, c, rng):
    arms = D.arms(c)
    if not {"reenc:x", "nofault", "reda_w:x", "pair_r:x"} <= set(arms):
        return None
    pre = stat_linear(D, c, [("reenc:x", 1.0, 1), ("nofault", 1.0, -1)], rng)
    a = stat_linear(D, c, [("reenc:x", 1e6, 1), ("nofault", 1e6, -1), ("reenc:x", 1.0, -1), ("nofault", 1.0, 1)], rng) \
        if 1e6 in D.times(c) else None
    b1 = stat_worst(D, c, "reda_w:x", "nofault", rng)
    b2 = stat_worst(D, c, "pair_r:x", "reda_w:x", rng)
    per_t = {t: (stat_linear(D, c, [("reda_w:x", t, 1), ("nofault", t, -1)], rng),
                 stat_linear(D, c, [("pair_r:x", t, 1), ("reda_w:x", t, -1)], rng)) for t in D.times(c)}
    if None in (pre, a, b1, b2):
        return None
    ok_pre = pre["mean"] >= -1.0
    ok_a = a["mean"] <= -5.0 and a["hi"] < -2.5
    ok_b = b1["mean"] <= -3.0 and b1["hi"] < -1.0 and b2["mean"] >= 3.0 and b2["lo"] > 1.0
    complete = all(x["complete"] for x in (pre, a, b1, b2))
    verdict = ("pass" if ok_pre and ok_a and ok_b else ("partial" if ok_pre and ok_a else "fail"))
    return dict(pre=pre, o1a=a, o1b_reda_vs_nofault=b1, o1b_pair_vs_reda=b2, per_t=per_t,
                verdict=verdict if complete else "incomplete (" + verdict + " so far)")


def o2(D, c, rng):
    if model_of(c) == "M1":
        return None
    arms = set(D.arms(c))
    pairs = {"O2-a unw": ("pair_ufa", "pair"), "O2-g gdc": ("pair_gfa", "pair_gdc"), "O2-w tot": ("pair_tfa", "pair_tot"),
             "no pairing: reda_fa - reda": ("reda_fa:x", "reda:x")}
    out = {}
    for name, (a1, a2) in pairs.items():
        out[name] = stat_linear(D, c, [(a1, 1e6, 1), (a2, 1e6, -1)], rng) if {a1, a2} <= arms and 1e6 in D.times(c) else None
    if out["O2-a unw"] is None:
        return None
    met = {k_: bool(v and v["mean"] >= 3.0 and v["lo"] > 1.0) for k_, v in out.items() if k_.startswith("O2")}
    verdict = "pass" if (met["O2-a unw"] or met["O2-g gdc"]) else ("partial" if met["O2-w tot"] else "fail")
    complete = all(v["complete"] for k_, v in out.items() if k_.startswith("O2") and v)
    vs = {}
    for other in ("pair_med", "pair_rc"):
        if other in arms:
            vs[other] = stat_linear(D, c, [("pair_ufa", 1e6, 1), (other, 1e6, -1)], rng)
    map_needed = bool(vs) and all(v["mean"] >= 1.0 and v["lo"] > 0.0 for v in vs.values())
    return dict(tests=out, met=met, vs_mapfree=vs, map_needed=map_needed,
                verdict=verdict if complete else "incomplete (" + verdict + " so far)")


def h(D, c, rng, best=None):
    """G-H: scheme:b6 against the best near-zero-hardware arm B at 1e6 s. With best given (the B of
    the ideal-readout cell, for the E22c direction check) that arm is used when the cell has it."""
    arms = D.arms(c)
    if "scheme:b6" not in arms or 1e6 not in D.times(c):
        return None
    cand = [a for a in NZH if a in arms]
    seeds = D.seeds(c, cand + ["scheme:b6"], [1e6])
    if not seeds or not cand:
        return None
    if best not in cand:
        best = max(cand, key=lambda a: np.mean([D.acc[(c, s, 1e6, a)] for s in seeds]))
    Hs = stat_linear(D, c, [("scheme:b6", 1e6, 1), (best, 1e6, -1)], rng)
    Hw = stat_worst(D, c, "scheme:b6", best, rng)
    out = dict(best=best, H=Hs, H_worst=Hw)
    for other in ("pair_rf:x", "fball:b6", "fb16:b6", "pair_eb", "scheme_std:b6", "scheme:x"):
        if other in arms and other != best:
            out[f"scheme_vs_{other}"] = stat_linear(D, c, [("scheme:b6", 1e6, 1), (other, 1e6, -1)], rng)
    out["fallback_needed"] = bool(Hs and Hs["mean"] >= 1.0 and Hs["lo"] > 0.0 and (Hw is None or Hw["mean"] >= 0.0))
    f = out.get("scheme_vs_fball:b6")
    out["pairing_worth_it"] = None if f is None else bool(f["mean"] >= -0.5 and f["lo"] > -1.0)
    v = "fallback needed" if out["fallback_needed"] else "fallback not needed"
    out["verdict"] = v if (Hs and Hs["complete"]) else f"incomplete ({v} so far)"
    return out


def slots(D, c):
    inf = D.info.get(c, {})
    if not inf:
        return None
    sl, unp, tot, per_layer = [], [], [], defaultdict(list)
    for _, layers in inf.items():
        sl.append(sum(v.get("n_slot", v.get("n_fb", 0)) for v in layers.values()))
        unp.append(sum(v["n_w"] - v["n_prot"] for v in layers.values()))
        tot.append(sum(v["n_w"] for v in layers.values()))
        for L, v in layers.items():
            per_layer[L].append(v.get("n_slot", v.get("n_fb", 0)))
    top = sorted(((float(np.mean(v)), L) for L, v in per_layer.items()), reverse=True)[:5]
    return dict(slots=float(np.mean(sl)), share_all=float(np.mean(sl) / np.mean(tot)),
                share_unprotected=float(np.mean(sl) / max(np.mean(unp), 1)), top_layers=top)


def gain_error(D, c):
    """Mean over seeds and layers of (measured gain / gain of the defect-free cells - 1) at the
    longest read time, per arm (closed loop only)."""
    if model_of(c) == "M1":
        return None
    t = max(D.times(c))
    out = {}
    for a in D.arms(c):
        e = []
        for (cc, s, tt, aa), r in D.rows.items():
            if cc != c or tt != t or aa != a:
                continue
            filled = set(r["gain"].get("_filled", []))
            for L, g in r["gain"].items():
                if L == "_filled" or L in filled:
                    continue
                gt = r["g_true"].get(L)
                if gt and len(g) == 1:
                    e.append(g[0] / gt - 1.0)
        if e:
            out[a] = 100.0 * float(np.mean(e))
    return dict(t=t, err_pct=out)


def clip_table(D, c):
    t = max(D.times(c))
    out = {}
    for a in D.arms(c):
        v = [r["clip"] for (cc, s, tt, aa), r in D.rows.items() if cc == c and tt == t and aa == a and "clip" in r]
        if v:
            out[a] = [float(np.mean([np.mean([cl[L][j] for L in cl]) for cl in v])) for j in range(4)]
    return out or None


def consistent(ideal, adc):
    if ideal is None or adc is None:
        return None
    if abs(ideal["mean"]) < 1.0:
        return True
    return bool(np.sign(adc["mean"]) == np.sign(ideal["mean"]) or (adc["lo"] <= 0.0 <= adc["hi"]))


def main():
    out_prefix, paths = sys.argv[1], sys.argv[2:]
    D = Data(paths)
    rng = np.random.default_rng(20261123)
    L, res = [], {"conds": {}, "gates": {}}
    for r in D.anchor:
        L.append(f"anchor {r['what']}: {100 * r['acc']:.2f} % (P2 {100 * r['p2']:.2f} %)")
    for c in D.conds:
        times, arms = D.times(c), D.arms(c)
        L += ["", f"=== {c} ({model_of(c)}): top-1 %, mean over seeds (sd) ==="]
        L.append("arm".ljust(15) + "".join(f"{t:>16g}" for t in times))
        for a in arms:
            row = a.ljust(15)
            for t in times:
                v = [D.acc[k] for k in D.acc if k[0] == c and k[2] == t and k[3] == a]
                row += (f"{np.mean(v):9.2f} ({np.std(v, ddof=1) if len(v) > 1 else 0:4.2f})" if v else " " * 16)
            L.append(row)
        rc = {"o1": o1(D, c, rng), "o2": o2(D, c, rng), "h": h(D, c, rng), "slots": slots(D, c),
              "gain_error": gain_error(D, c), "clip": clip_table(D, c)}
        res["conds"][c] = rc
        if rc["o1"]:
            x = rc["o1"]
            L.append(f"O1: {x['verdict']}")
            L.append(f"  precondition d(reenc:x - nofault, 1 s)            {fmt(x['pre'])}")
            L.append(f"  O1-a drift loss of reenc:x (1e6 s against 1 s)     {fmt(x['o1a'])}")
            L.append(f"  O1-b worst(reda_w:x) - worst(nofault)              {fmt(x['o1b_reda_vs_nofault'])}")
            L.append(f"  O1-b worst(pair_r:x) - worst(reda_w:x)             {fmt(x['o1b_pair_vs_reda'])}")
            for t, (s1, s2) in x["per_t"].items():
                L.append(f"     t = {t:<8g} reda_w:x - nofault {s1['mean']:+6.2f}   pair_r:x - reda_w:x {s2['mean']:+6.2f}"
                         if s1 and s2 else f"     t = {t:<8g} n/a")
        if rc["o2"]:
            x = rc["o2"]
            L.append(f"O2: {x['verdict']}; the reference needs the defect map: {x['map_needed']}")
            for name, v in x["tests"].items():
                L.append(f"  {name:28s} d at 1e6 s                {fmt(v)}")
            for other, v in x["vs_mapfree"].items():
                L.append(f"  d(pair_ufa - {other}, 1e6 s)".ljust(55) + fmt(v))
        if rc["h"]:
            x = rc["h"]
            L.append(f"H: best near-zero-hardware arm {x['best']}; fallback needed: {x['fallback_needed']}; "
                     f"pairing worth it against fball: {x['pairing_worth_it']}")
            L.append(f"  d(scheme:b6 - {x['best']}, 1e6 s)".ljust(55) + fmt(x["H"]))
            L.append(f"  worst(scheme:b6) - worst({x['best']})".ljust(55) + fmt(x["H_worst"]))
            for k_, v in x.items():
                if k_.startswith("scheme_vs_"):
                    L.append(f"  d(scheme:b6 - {k_[10:]}, 1e6 s)".ljust(55) + fmt(v))
        if rc["slots"]:
            x = rc["slots"]
            L.append(f"slots: scheme moves {x['slots']:.0f} weights to the exact path ({100 * x['share_all']:.4f} % "
                     f"of all, {100 * x['share_unprotected']:.4f} % of the unprotected); most in "
                     + ", ".join(f"{n} ({v:.0f})" for v, n in x["top_layers"]))
        if rc["gain_error"]:
            x = rc["gain_error"]
            L.append(f"gain error at t = {x['t']:g} s (measured / defect-free - 1, %): "
                     + ", ".join(f"{a} {v:+.2f}" for a, v in sorted(x["err_pct"].items())))
        if rc["clip"]:
            L.append("ADC clipping at the longest time (fraction per plane x1, x4, x16, x64): "
                     + "; ".join(f"{a} " + "/".join(f"{v:.1e}" for v in vv) for a, vv in sorted(rc["clip"].items())))
    # gates on the primary cells, and the E22c directions
    for gate, c in PRIMARY.items():
        x = res["conds"].get(c, {}).get({"O1": "o1", "O2": "o2", "H": "h"}[gate])
        v = None if not x else x["verdict"]
        res["gates"][gate] = {"cell": c, "verdict": v,
                              "support": {s: (res["conds"].get(s, {}).get({"O1": "o1", "O2": "o2", "H": "h"}[gate]) or {}).get(
                                  "verdict", None) for s in SUPPORT[gate]}}
    L += ["", "=== gates (primary cells) ==="]
    for gate, g in res["gates"].items():
        L.append(f"{gate} in {g['cell']}: {g['verdict']}; supporting cells: {g['support']}")
    for ideal, adcc in (("RB1", "RB1-adc"), ("RB3", "RB3-adc")):
        ri, ra = res["conds"].get(ideal), res["conds"].get(adcc)
        if not ri or not ra:
            continue
        line = []
        if ri.get("o1") and ra.get("o1"):
            line.append(f"O1-a {consistent(ri['o1']['o1a'], ra['o1']['o1a'])}")
        if ri.get("o2") and ra.get("o2"):
            line.append(f"O2-a {consistent(ri['o2']['tests']['O2-a unw'], ra['o2']['tests']['O2-a unw'])}")
        if ri.get("h") and ra.get("h"):
            # the same pair of arms in both readouts: B of the ideal readout when E22c has that arm
            ha = h(D, adcc, rng, best=ri["h"]["best"])
            hi = ri["h"] if ha["best"] == ri["h"]["best"] else h(D, ideal, rng, best=ha["best"])
            line.append(f"H (scheme:b6 - {ha['best']}) {consistent(hi['H'], ha['H'])}")
        L.append(f"E22c {adcc} against {ideal}: direction consistent: " + ", ".join(line))
    txt = "\n".join(L)
    open(out_prefix + ".txt", "w").write(txt + "\n")
    json.dump(res, open(out_prefix + ".json", "w"), indent=1, default=lambda o: o if not isinstance(o, np.generic) else o.item())
    print(txt)


if __name__ == "__main__":
    main()
