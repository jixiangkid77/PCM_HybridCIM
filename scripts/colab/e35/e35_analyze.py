#!/usr/bin/env python3
"""Analysis of E35 with the cells of E32 that it extends. Runs on whatever is finished and says what is missing.

  check  the three check cells of the seeds file against E32's stored cells (images that differ, accuracy), a guard
         against a gross fault (e35_plan.CHECK_MAX_IMAGES and CHECK_MAX_POINTS)
  seeds  every extended cell with ten seeds, all from the environment of the seeds file (100-104 from the bridge part,
         105-109 from the seeds part): drift loss L = acc(1 s) - acc(t) with its interval, the worst seed, E33's value
         (E32, seeds 100-104), the same seeds here, the five new seeds alone (a replication), and the effect of the
         environment on L (here minus E32 on seeds 100-104, paired by seed and image); per model and family the
         smallest rung within one point (decision interval inside (-1, +1); and mean loss at most one point) over the
         ladder of E33, with the ten-seed values on the extended rungs and E32's five seeds on the others (the
         ten-seed value replaces the five-seed one whichever way it moves)
  long   the 3 x 10^7 s ladders of E33 completed by the 30 % rung (seeds 100-104 here, ten where extended):
         smallest budget within one point
  adcA   the operating point of the 5-bit converter at 1 s (seed 100, 1,000 images): accuracy of the 5-bit and of the
         in-session ideal readout, and the cost of the converter (ideal minus 5-bit) per budget, with a bootstrap
         interval over the images; the anchors (no protection at or near chance; at 50 % the 5-bit accuracy within
         68-77 % and the converter cost within 0.5-8 points); the ideal readout of this GPU against E32's (T4) on the
         same images; and the budgets that the gate of e35_plan passes to adcB
  adcB   drift with the 5-bit converter under M2 (seeds complete in both budgets; read with all five): the 5-bit drift
         loss and its decision (within one point; read only where the ideal readout passes on the same images), the
         paired 5-bit minus ideal drift loss on the same images (equivalent within 0.5 point / within one point /
         nonzero / unresolved) with the share of the converter's errors at 1 s that persist at 10^6 s, the cost of the
         converter at 1 s, and layer-aware minus uniform at 10^6 s for both readouts; a budget whose converter cost at
         1 s is 3 points or more is marked conditional
  adcC   (E35c, with --adc-c) adcB's seed 100 recomputed in E35c's file against E35b's, image by image: if all eight
         cells agree, seeds 105-109 are pooled with E35b's 100-104; otherwise the ten seeds come from E35c's file alone
         (with adcC_bridge) and the environment's effect on the drift loss is given; then the quantities of adcB over
         the ten seeds, and over seeds 105-109 alone (a replication), with layer-aware minus uniform at 1 s and 10^6 s
         and its drift part

Intervals: the union of a seed-paired t interval and a two-level bootstrap, as in E32 (e32_analyze.contrast).

usage: python3 e35_analyze.py --e32 E32.jsonl [--seeds SEEDS.jsonl] [--adc ADC.jsonl [--adc-c ADC_C.jsonl]] [--out DIR]
"""
import argparse
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for sub in (os.path.join(HERE, "..", "e32"), os.path.join(HERE, "..", "e22", "e22e"), os.path.join(HERE, "e22e")):
    if os.path.isdir(sub):
        sys.path.insert(1, sub)
import e22_io as IO              # noqa: E402
import e32_analyze as A32        # noqa: E402
import e35_plan as PL            # noqa: E402
from e32_core import model_id    # noqa: E402

MARGIN = A32.MARGIN
DELTA = 0.5                      # points: equivalence margin of the paired 5-bit minus ideal drift loss
COND = 3.0                       # points: converter cost at 1 s from which a drift result is conditional
ANCHOR = (68.0, 77.0)            # percent: 5-bit accuracy at 50 % that a working converter gives (1,000 images
                                 # have a sampling sd of about 1.4 points; the ideal readout is about 76 % there)
ANCHOR_COST = (0.5, 8.0)         # points: ideal minus 5-bit at 50 % on the same images (P2: 3.5 and 4.3); a converter
                                 # that is not applied, or one with a gross full-scale error, falls outside
P2_TABLE = {"none": 0.07, "la50": 72.88, "u50": 72.33}
REPLICATION = 0.8                # points: E35c's seeds 105-109 against E35b's 100-104 (mean 5-bit loss and ΔL; seed sd
                                 # of the 5-bit loss about 0.6, so the difference of two five-seed means has sd 0.38)
OUT = {}


def say(line=""):
    print(line)
    OUT.setdefault("_text", []).append(line)


def cells(rows, readout="ideal", part=None):
    """{(alloc, wn, model, t): {seed: (acc %, packed hits, n)}} of one readout (E32's rows are ideal)."""
    by = defaultdict(dict)
    for r in rows:
        if r.get("kind") != "eval" or r.get("readout", "ideal") != readout:
            continue
        if part is not None and r.get("part") != part:
            continue
        k = (r["alloc"], r["wn"], r["model"], float(r["t"]))
        by[k][int(r["seed"])] = (100.0 * r["acc"], r["hits"], int(r["n"]))
    return by


def within(p):
    return p is not None and p["ci"][0] > -MARGIN and p["ci"][1] < MARGIN


def equiv(p, d):
    return p is not None and p["ci"][0] > -d and p["ci"][1] < d


def loss(base, cur, seeds=None):
    if seeds is not None:
        base = {s: v for s, v in base.items() if s in seeds}
        cur = {s: v for s, v in cur.items() if s in seeds}
    if not base or not cur or not set(base) & set(cur):
        return None
    return A32.contrast([(1.0, base), (-1.0, cur)])


def part_check(r35, r32):
    say("== check: the check cells of the seeds file against E32's stored cells (gross-fault guard) ==")
    a = {(r["alloc"], r["model"], float(r["t"]), int(r["seed"])): r for r in r35
         if r.get("kind") == "eval" and r["part"] == "check"}
    b = {(r["alloc"], r["model"], float(r["t"]), int(r["seed"])): r for r in r32
         if r.get("kind") == "eval" and r["wn"] == "phys"}
    res, ok = {}, True
    for k, r in sorted(a.items()):
        if k not in b:
            say(f"  {k}: not in E32's file")
            ok = False
            continue
        d = int((IO.unpack_hits(r["hits"], r["n"]) != IO.unpack_hits(b[k]["hits"], b[k]["n"])).sum())
        dacc = 100.0 * (r["acc"] - b[k]["acc"])
        good = d <= PL.CHECK_MAX_IMAGES and abs(dacc) <= PL.CHECK_MAX_POINTS
        ok &= good
        res["/".join(map(str, k))] = {"images_differ": d, "acc_minus_e32": dacc, "pass": good}
        say(f"  {k[0]:5s} {k[1]:20s} t={k[2]:<7g} seed {k[3]}: E35 {100 * r['acc']:.2f} %, E32 "
            f"{100 * b[k]['acc']:.2f} %, images that differ {d} {'PASS' if good else 'FAIL'}")
    say(f"  guard (at most {PL.CHECK_MAX_IMAGES} images and {PL.CHECK_MAX_POINTS:g} points): "
        f"{'PASS' if ok and res else 'FAIL'}")
    OUT["check"] = {"cells": res, "pass": bool(ok and res)}


def current_rungs():
    """(model id, t, alloc) of the cells whose ten (or five) seeds come from the environment of the seeds file:
    the extended rungs (seeds part with the bridge) and the 30 % rungs of the 3 x 10^7 s ladders."""
    cur = set()
    for m, al in PL.KNIFE:
        cur |= {(model_id(m), 1e6, a) for a in al}
    for m, al in PL.KNIFE_LONG + PL.LONG30:
        cur |= {(model_id(m), 3e7, a) for a in al}
    return cur


def ladder_cell(Dc, De, cur, a, mid, t):
    """(base, drift cells, environment) of one rung: the seeds file's environment for the rungs in cur, E32's
    otherwise."""
    if (mid, t, a) in cur:
        return Dc.get((a, "phys", "t0", 1.0), {}), Dc.get((a, "phys", mid, t), {}), "E35"
    return De.get((a, "phys", "t0", 1.0), {}), De.get((a, "phys", mid, t), {}), "E32"


def env_effect(Dc, De, a, mid, t):
    """Drift loss in the seeds file's environment minus E32's, seeds 100-104, paired by seed and image."""
    arms = [Dc.get((a, "phys", "t0", 1.0), {}), Dc.get((a, "phys", mid, t), {}),
            De.get((a, "phys", "t0", 1.0), {}), De.get((a, "phys", mid, t), {})]
    seeds = set(PL.S5)
    for d in arms:
        seeds &= set(d)
    if len(seeds) < 2:
        return None
    arms = [{s: v for s, v in d.items() if s in seeds} for d in arms]
    return A32.contrast([(1.0, arms[0]), (-1.0, arms[1]), (-1.0, arms[2]), (1.0, arms[3])])


def part_seeds(r35, r32):
    say("== seeds: the extended cells with ten seeds (100-104 from the bridge, 105-109), all in the environment of "
        "the seeds file ==")
    say("  (the mean rule is re-tested only where its knife-edge rungs were extended: M2 u10/u20/u30 and spread 0.03 "
        "u50; elsewhere it reads E32's five seeds)")
    Dc = cells([r for r in r35 if r.get("kind") == "eval"])
    De = cells(r32)
    cur = current_rungs()
    res, envs, flips = {}, [], []
    for m, extended, t in [(m, e, 1e6) for m, e in PL.KNIFE] + [(m, e, 3e7) for m, e in PL.KNIFE_LONG]:
        mid = model_id(m)
        key = f"{mid}@{t:g}"
        rows = {}
        for a in ["none"] + [f"{f}{b}" for f in ("la", "u") for b in PL.RUNGS]:
            b, c, env = ladder_cell(Dc, De, cur, a, mid, t)
            p = loss(b, c)
            if p is None:
                continue
            common = sorted(set(b) & set(c))
            ext = a in extended
            row = {"loss": p, "worst_seed": max(b[s][0] - c[s][0] for s in common), "within": within(p),
                   "mean_within": p["mean"] <= MARGIN, "extended": ext, "n_seeds": p["n"], "environment": env}
            if ext:
                row["e33_e32_5_seeds"] = loss(De.get((a, "phys", "t0", 1.0), {}), De.get((a, "phys", mid, t), {}))
                row["seeds_100_104"] = loss(b, c, PL.S5)
                row["new_5_seeds"] = loss(b, c, PL.S_NEW)
                row["environment_effect"] = env_effect(Dc, De, a, mid, t)
                row["incomplete"] = p["n"] < 10
                if row["environment_effect"] is not None:
                    envs.append((key, a, row["environment_effect"]))
                for kk in ((a, "phys", mid, t), (a, "phys", "t0", 1.0)):
                    for sd in PL.S5:
                        x, y = Dc.get(kk, {}).get(sd), De.get(kk, {}).get(sd)
                        if x is not None and y is not None:
                            flips.append(int((IO.unpack_hits(x[1], x[2]) != IO.unpack_hits(y[1], y[2])).sum()))
                say(f"  {key:24s} {a:5s} ten seeds {A32.fmt(p)} {'within one point' if row['within'] else ''}"
                    f"{'  INCOMPLETE' if row['incomplete'] else ''}")
                say(f"  {'':24s} {'':5s} E33 (E32, 100-104) {A32.fmt(row['e33_e32_5_seeds'])}; here 100-104 "
                    f"{A32.fmt(row['seeds_100_104'])}; 105-109 {A32.fmt(row['new_5_seeds'])}; worst seed "
                    f"{row['worst_seed']:+.2f}")
                if row["environment_effect"] is not None:
                    say(f"  {'':24s} {'':5s} environment effect on the loss (here minus E32, seeds 100-104) "
                        f"{A32.fmt(row['environment_effect'])}")
            rows[a] = row
        dec = {}
        for fam in sorted({a.rstrip('0123456789') for a in extended}):
            ladder = ["none"] + [f"{fam}{b}" for b in PL.RUNGS]
            have = [a for a in ladder if a in rows]
            missing = [a for a in ladder if a not in rows]
            iv = next((a for a in have if rows[a]["within"]), None)
            mn = next((a for a in have if rows[a]["mean_within"]), None)
            short = [a for a in ladder if a in extended and (a not in rows or rows[a]["n_seeds"] < 10)]
            dec[fam] = {"interval": iv or "above 50", "mean": mn or "above 50", "missing_rungs": missing,
                        "ten_seed_rungs": [a for a in have if rows[a]["n_seeds"] >= 10], "provisional": bool(short),
                        "e32_rungs": [a for a in have if rows[a]["environment"] == "E32"],
                        "here_fewer_than_ten": [a for a in have if rows[a]["environment"] == "E35"
                                                and rows[a]["n_seeds"] < 10]}
            here = dec[fam]["here_fewer_than_ten"]
            say(f"      {fam}: smallest budget within one point: interval rule {dec[fam]['interval']}, mean rule "
                f"{dec[fam]['mean']} (rungs with ten seeds {dec[fam]['ten_seed_rungs']}; five seeds of E32 "
                f"{dec[fam]['e32_rungs']}{'; fewer than ten seeds here ' + str(here) if here else ''}"
                f"{'; missing ' + str(missing) if missing else ''})"
                + (f"  PROVISIONAL: extended rungs with fewer than ten seeds {short}" if short else ""))
        res[key] = {"rows": rows, "decision": dec}
    if envs:
        means = [p["mean"] for _, _, p in envs]
        off = [(k, a, round(p["mean"], 2)) for k, a, p in envs if p["ci"][0] > 0 or p["ci"][1] < 0]
        say(f"  environment effect over {len(envs)} cells: mean {sum(means) / len(means):+.3f}, range "
            f"{min(means):+.2f} to {max(means):+.2f}; intervals that exclude 0: {len(off)} {off}")
        res["environment_summary"] = {"n": len(envs), "mean": sum(means) / len(means), "min": min(means),
                                      "max": max(means), "excluding_zero": off}
    if flips:
        say(f"  bridge cells against E32 at the same seed (seeds 100-104, drift cells and their 1 s references, "
            f"repeats included): images that differ {min(flips)}-{max(flips)}, median {sorted(flips)[len(flips) // 2]} "
            f"over {len(flips)} cells")
        res["bridge_images_differ"] = {"n": len(flips), "min": min(flips), "max": max(flips)}
    OUT["seeds"] = res


def part_long(r35, r32):
    say("== long: the 3 x 10^7 s ladders with the 30 % rung (30 % in the environment of the seeds file, the other "
        "rungs E32's) ==")
    Dc = cells([r for r in r35 if r.get("kind") == "eval"])
    De = cells(r32)
    cur = current_rungs()
    res = {}
    for m, _ in PL.LONG30:
        mid = model_id(m)
        row = {}
        for a in ["none"] + [f"{f}{b}" for f in ("la", "u") for b in PL.RUNGS]:
            b, c, env = ladder_cell(Dc, De, cur, a, mid, 3e7)
            p = loss(b, c)
            if p is not None:
                row[a] = p
        ext = {a for mm, al in PL.KNIFE_LONG if model_id(mm) == mid for a in al}
        short = [a for a, p in row.items() if p["n"] < (10 if a in ext else 5)]
        need = {}
        for fam in ("la", "u"):
            ladder = ["none"] + [f"{fam}{b}" for b in PL.RUNGS]
            if not all(a in row for a in ladder):
                need[fam] = ("incomplete", "incomplete")
                continue
            need[fam] = (next((a for a in ladder if within(row[a])), "above 50"),
                         next((a for a in ladder if row[a]["mean"] <= MARGIN), "above 50"))
        res[mid] = {"loss": row, "required": need, "provisional_rungs": short}
        say(f"  {mid:20s} " + "  ".join(f"{a}:{p['mean']:+.2f}" + ("" if p["n"] == 5 else f"(n={p['n']})")
                                          for a, p in row.items()))
        for fam in ("la", "u"):
            say(f"      {fam}: smallest budget within one point: interval rule {need[fam][0]}, "
                f"mean rule {need[fam][1]}" + (f"  PROVISIONAL: rungs with fewer seeds than planned {short}"
                                               if short else ""))
        for a in ("la30", "u30"):
            if a in row:
                say(f"      {a}: {A32.fmt(row[a])}")
    OUT["long"] = res


def part_adc_a(ra, r32):
    say("== adcA: the operating point of the 5-bit converter at 1 s (seed 100) ==")
    A = cells(ra, "adc", "adcA")
    I = cells(ra, "ideal_sub", "adcA")
    E = cells([r for r in r32 if r.get("kind") == "eval" and r["wn"] == "phys"])
    res = {}
    for a in PL.A_ALLOCS:
        x, y = A.get((a, "phys", "t0", 1.0), {}), I.get((a, "phys", "t0", 1.0), {})
        if not x or not y:
            say(f"  {a:5s} missing")
            continue
        cost = A32.contrast([(1.0, y), (-1.0, x)])
        n = next(iter(x.values()))[2]
        res[a] = {"adc": A32.mean_of(x), "ideal": A32.mean_of(y), "cost": cost, "n_images": n}
        line = (f"  {a:5s} 5-bit {A32.mean_of(x):6.2f} %, ideal {A32.mean_of(y):6.2f} %, cost of the converter "
                f"{A32.fmt(cost)}")
        e = E.get((a, "phys", "t0", 1.0), {})
        if 100 in e and 100 in y and e[100][2] == PL.N_FULL:      # this GPU's ideal readout against E32's (T4)
            h32 = IO.unpack_hits(e[100][1], e[100][2])[PL.adc_index(PL.N_FULL, n)]
            hs = IO.unpack_hits(y[100][1], n)
            d, dacc = int((h32 != hs).sum()), 100.0 * (float(hs.mean()) - float(h32.mean()))
            res[a]["ideal_vs_e32"] = {"images_differ": d, "acc_minus_e32": dacc}
            line += f"; ideal minus E32 on these images {dacc:+.2f} ({d} images differ)"
        say(line)
    anchors = {"none_at_floor": "none" in res and res["none"]["adc"] <= A32.CHANCE}
    for a in ("la50", "u50"):
        anchors[f"{a}_in_{ANCHOR[0]:g}_{ANCHOR[1]:g}"] = a in res and ANCHOR[0] <= res[a]["adc"] <= ANCHOR[1]
        anchors[f"{a}_cost_in_{ANCHOR_COST[0]:g}_{ANCHOR_COST[1]:g}"] = (
            a in res and ANCHOR_COST[0] <= res[a]["cost"]["mean"] <= ANCHOR_COST[1])
    res["anchors"] = anchors
    gaps = {a: round(res[a]["adc"] - v, 2) for a, v in P2_TABLE.items() if a in res}
    res["minus_p2_table"] = gaps
    say(f"  anchors (P2's table: none 0.07 %, la50 72.88 %, u50 72.33 %; 5-bit here minus P2 {gaps}):")
    say("    " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in anchors.items()))
    gate = PL.gate_from_rows(ra)
    stored = next((r for r in ra if r.get("kind") == "gate"), None)
    if gate:
        same = stored is None or (stored["la"], stored["u"]) == (gate["la"], gate["u"])
        say(f"  gate ({PL.GATE:g} points): layer-aware {gate['la']} (passed {gate['la_passed']}), uniform {gate['u']} "
            f"(passed {gate['u_passed']})" + ("" if same else f"; STORED GATE DIFFERS: {stored['la']}, {stored['u']}"))
        for fam in ("la", "u"):
            for g in (1.0, 3.0, 5.0):
                ok = [b for b in PL.RUNGS if res.get(f"{fam}{b}") and res[f"{fam}{b}"]["cost"]["mean"] <= g]
                say(f"      {fam}: smallest budget whose converter cost at 1 s is at most {g:g} points: "
                    f"{(fam + str(ok[0])) if ok else 'above 50'}")
        say("      (the gate is a design rule on 1,000 images; the converter cost to report is adcB's)")
    res["gate"] = gate
    OUT["adcA"] = res


def delta_label(p):
    """The paired 5-bit minus ideal drift loss: equivalent within 0.5 / within one point / nonzero / unresolved."""
    lo, hi = p["ci"]
    if lo > -DELTA and hi < DELTA:
        return "equivalent within 0.5"
    if lo > 0 or hi < 0:
        return "nonzero" + (", within one point" if lo > -MARGIN and hi < MARGIN else "")
    if lo > -MARGIN and hi < MARGIN:
        return "within one point, not within 0.5"
    return "unresolved"


def persistence(a0, a1, i0, i1):
    """Of the images where the 5-bit and the ideal readout disagree at 1 s, the share that still disagree at 10^6 s
    (pooled over the seeds)."""
    tot = kept = 0
    for s in a0:
        n = a0[s][2]
        h = [IO.unpack_hits(d[s][1], n) for d in (a0, a1, i0, i1)]
        d0, d1 = h[0] != h[2], h[1] != h[3]
        tot += int(d0.sum())
        kept += int((d0 & d1).sum())
    return kept / tot if tot else float("nan")


def part_adc_b(ra):
    say("== adcB: drift with the 5-bit converter under M2 ==")
    gate = next((r for r in ra if r.get("kind") == "gate"), None)
    if gate is None:
        say("  no gate in the file: adcB has not started")
        return
    A = cells(ra, "adc", "adcB")
    I = cells(ra, "ideal_sub", "adcB")
    mid = model_id(PL.M2)
    budgets = [gate["la"], gate["u"]]
    seeds = None
    for a in budgets:
        for D in (A, I):
            s = set(D.get((a, "phys", "t0", 1.0), {})) & set(D.get((a, "phys", mid, 1e6), {}))
            seeds = s if seeds is None else seeds & s
    seeds = sorted(seeds or [])
    say(f"  budgets {budgets}; seeds complete in both budgets and readouts: {seeds}")
    if len(seeds) < 5:
        say("  fewer than five complete seeds: read only with all five")
    if len(seeds) < 2:
        OUT["adcB"] = {"seeds": seeds}
        return
    keep = lambda d: {s: v for s, v in d.items() if s in seeds}
    res = {"seeds": seeds, "budgets": budgets}
    for a in budgets:
        a0, a1 = keep(A[(a, "phys", "t0", 1.0)]), keep(A[(a, "phys", mid, 1e6)])
        i0, i1 = keep(I[(a, "phys", "t0", 1.0)]), keep(I[(a, "phys", mid, 1e6)])
        la, li = A32.contrast([(1.0, a0), (-1.0, a1)]), A32.contrast([(1.0, i0), (-1.0, i1)])
        dl = A32.contrast([(1.0, a0), (-1.0, a1), (-1.0, i0), (1.0, i1)])
        c0 = A32.contrast([(1.0, i0), (-1.0, a0)])
        cond = c0["mean"] >= COND
        if within(li):
            dec = "within one point" if within(la) else "not within one point"
        else:
            dec = "not interpretable (the ideal readout fails the rule on these images)"
        rho = persistence(a0, a1, i0, i1)
        res[a] = {"acc_adc_1s": A32.mean_of(a0), "acc_adc_1e6": A32.mean_of(a1), "acc_ideal_1s": A32.mean_of(i0),
                  "acc_ideal_1e6": A32.mean_of(i1), "loss_adc": la, "loss_ideal": li, "adc_minus_ideal_loss": dl,
                  "converter_cost_1s": c0, "within_one_point_ideal": within(li), "decision_5bit": dec,
                  "delta_label": delta_label(dl), "persistence": rho, "conditional": cond}
        say(f"  {a:5s} 5-bit {A32.mean_of(a0):.2f} % -> {A32.mean_of(a1):.2f} %, loss {A32.fmt(la)}: {dec}"
            + (f"  (CONDITIONAL: the converter costs {c0['mean']:.1f} points at 1 s)" if cond else ""))
        say(f"        ideal {A32.mean_of(i0):.2f} % -> {A32.mean_of(i1):.2f} %, loss {A32.fmt(li)}"
            f"{' within one point' if within(li) else ' not within one point'}")
        say(f"        5-bit minus ideal drift loss {A32.fmt(dl)}: {delta_label(dl)}; converter cost at 1 s "
            f"{A32.fmt(c0)}; converter errors at 1 s still present at 10^6 s {100 * rho:.0f} %")
    same_rung = gate["la"][2:] == gate["u"][1:]
    for name, D in (("5-bit", A), ("ideal", I)):
        p = A32.contrast([(1.0, keep(D[(gate["la"], "phys", mid, 1e6)])),
                          (-1.0, keep(D[(gate["u"], "phys", mid, 1e6)]))])
        res[f"la_minus_u_{name}"] = p
        say(f"  {gate['la']} minus {gate['u']}, {name}, 10^6 s: {A32.fmt(p)} "
            + (A32.classify(p) if same_rung else "(different budgets)"))
    OUT["adcB"] = res


def drift_block(A, I, seeds, budgets, mid, tag):
    """5-bit and ideal drift loss, their difference, the converter cost and the persistence of the converter's errors
    for each budget over the given seeds; and layer-aware minus uniform at 1 s and 10^6 s and its drift part."""
    keep = lambda d: {s: v for s, v in d.items() if s in seeds}
    res = {"seeds": sorted(seeds), "budgets": list(budgets)}
    for a in budgets:
        a0, a1 = keep(A[(a, "phys", "t0", 1.0)]), keep(A[(a, "phys", mid, 1e6)])
        i0, i1 = keep(I[(a, "phys", "t0", 1.0)]), keep(I[(a, "phys", mid, 1e6)])
        la, li = A32.contrast([(1.0, a0), (-1.0, a1)]), A32.contrast([(1.0, i0), (-1.0, i1)])
        dl = A32.contrast([(1.0, a0), (-1.0, a1), (-1.0, i0), (1.0, i1)])
        c0 = A32.contrast([(1.0, i0), (-1.0, a0)])
        c1 = A32.contrast([(1.0, i1), (-1.0, a1)])
        if within(li):
            dec = "within one point" if within(la) else "not within one point"
        else:
            dec = "not interpretable (the ideal readout fails the rule on these images)"
        rho = persistence(a0, a1, i0, i1)
        res[a] = {"acc_adc_1s": A32.mean_of(a0), "acc_adc_1e6": A32.mean_of(a1), "acc_ideal_1s": A32.mean_of(i0),
                  "acc_ideal_1e6": A32.mean_of(i1), "loss_adc": la, "loss_ideal": li, "adc_minus_ideal_loss": dl,
                  "converter_cost_1s": c0, "converter_cost_1e6": c1, "decision_5bit": dec,
                  "delta_label": delta_label(dl), "persistence": rho, "conditional": c0["mean"] >= COND}
        say(f"  [{tag}] {a:5s} 5-bit {A32.mean_of(a0):.2f} % -> {A32.mean_of(a1):.2f} %, loss {A32.fmt(la)}: {dec}"
            + (f"  (CONDITIONAL: the converter costs {c0['mean']:.1f} points at 1 s)" if c0["mean"] >= COND else ""))
        say(f"        ideal {A32.mean_of(i0):.2f} % -> {A32.mean_of(i1):.2f} %, loss {A32.fmt(li)}"
            f"{' within one point' if within(li) else ' not within one point'}")
        say(f"        5-bit minus ideal drift loss {A32.fmt(dl)}: {delta_label(dl)}; converter cost at 1 s "
            f"{A32.fmt(c0)}, at 10^6 s {A32.fmt(c1)}; converter errors at 1 s still present at 10^6 s "
            f"{100 * rho:.0f} %")
    la_, u_ = budgets
    for name, D in (("5-bit", A), ("ideal", I)):
        g = {k: keep(D[(a, "phys", k2, tt)]) for k, (a, k2, tt) in
             {"l0": (la_, "t0", 1.0), "l1": (la_, mid, 1e6), "u0": (u_, "t0", 1.0), "u1": (u_, mid, 1e6)}.items()}
        p0 = A32.contrast([(1.0, g["l0"]), (-1.0, g["u0"])])
        p1 = A32.contrast([(1.0, g["l1"]), (-1.0, g["u1"])])
        pd = A32.contrast([(1.0, g["l1"]), (-1.0, g["u1"]), (-1.0, g["l0"]), (1.0, g["u0"])])
        res[f"la_minus_u_{name}"] = {"1s": p0, "1e6": p1, "drift_part": pd}
        say(f"  [{tag}] {la_} minus {u_}, {name}: 1 s {A32.fmt(p0)}; 10^6 s {A32.fmt(p1)}; drift part "
            f"(uniform's drift loss minus layer-aware's) {A32.fmt(pd)}")
    return res


def part_adc_c(rb, rc):
    say("== adcC (E35c): seeds 105-109 of adcB, with seed 100 recomputed as the environment check ==")
    mid = model_id(PL.M2)
    budgets = PL.C_BUDGETS
    rcc = [r for r in rc if r.get("kind") == "eval" and str(r.get("part", "")).startswith("adcC")]
    B = {ro: cells(rb, ro, "adcB") for ro in ("adc", "ideal_sub")}
    C = {ro: cells(rcc, ro) for ro in ("adc", "ideal_sub")}
    diffs, missing = {}, []
    for ro in ("adc", "ideal_sub"):
        for a in budgets:
            for k in ((a, "phys", "t0", 1.0), (a, "phys", mid, 1e6)):
                x, y = C[ro].get(k, {}).get(100), B[ro].get(k, {}).get(100)
                name = f"{ro}/{a}/{k[2]}"
                if x is None or y is None:
                    missing.append(name)
                    continue
                diffs[name] = int((IO.unpack_hits(x[1], x[2]) != IO.unpack_hits(y[1], y[2])).sum())
    res = {"seed100_images_differ": diffs, "missing": missing}
    if missing:
        say(f"  the environment check is not finished (missing {missing})")
        OUT["adcC"] = res
        return
    same = all(v == 0 for v in diffs.values())
    res["same_environment_as_e35b"] = same
    say(f"  seed 100 against E35b, images that differ: {diffs} -> "
        + ("the environment is E35b's: seeds 105-109 are pooled with E35b's 100-104" if same else
           "another environment: the ten seeds come from this file alone (adcC_bridge recomputes 101-104)"))
    if same:
        P = {}
        for ro in ("adc", "ideal_sub"):
            P[ro] = {}
            for k in set(B[ro]) | set(C[ro]):
                d = {s: v for s, v in B[ro].get(k, {}).items() if s in PL.S5}
                d.update({s: v for s, v in C[ro].get(k, {}).items() if s in PL.S_NEW})
                P[ro][k] = d
    else:
        P = C
    seeds = None
    for ro in ("adc", "ideal_sub"):
        for a in budgets:
            for k in ((a, "phys", "t0", 1.0), (a, "phys", mid, 1e6)):
                seeds = set(P[ro].get(k, {})) if seeds is None else seeds & set(P[ro].get(k, {}))
    full = set(PL.S5) | set(PL.S_NEW)
    res["seeds"] = sorted(seeds)
    say(f"  seeds complete in both budgets and readouts: {sorted(seeds)}"
        + ("" if seeds >= full else f"  PROVISIONAL: missing {sorted(full - seeds)}"))
    if len(seeds) < 2:
        OUT["adcC"] = res
        return
    res["ten"] = drift_block(P["adc"], P["ideal_sub"], seeds, budgets, mid,
                             "ten seeds" if seeds >= full else "so far, PROVISIONAL")
    new = seeds & set(PL.S_NEW)
    if len(new) >= 2:
        say("  -- seeds 105-109 alone (replication of E35b's five) --")
        res["new_five"] = drift_block(P["adc"], P["ideal_sub"], new, budgets, mid, "105-109")
        old = drift_block(B["adc"], B["ideal_sub"], set(PL.S5), budgets, mid, "E35b 100-104") \
            if all(set(PL.S5) <= set(B[ro].get((a, "phys", k2, tt), {})) for ro in ("adc", "ideal_sub")
                   for a in budgets for k2, tt in (("t0", 1.0), (mid, 1e6))) else None
        if old is not None:
            rep = {}
            for a in budgets:
                for q in ("loss_adc", "adc_minus_ideal_loss"):
                    d = res["new_five"][a][q]["mean"] - old[a][q]["mean"]
                    rep[f"{a}/{q}"] = d
                    say(f"  replication {a} {q}: 105-109 minus E35b's 100-104 {d:+.2f} "
                        f"({'within' if abs(d) <= REPLICATION else 'outside'} +-{REPLICATION:g})")
            res["replication"] = rep
    if not same:
        old = set(PL.S5)
        env = {}
        for ro in ("adc", "ideal_sub"):
            for a in budgets:
                arms = [C[ro].get((a, "phys", "t0", 1.0), {}), C[ro].get((a, "phys", mid, 1e6), {}),
                        B[ro].get((a, "phys", "t0", 1.0), {}), B[ro].get((a, "phys", mid, 1e6), {})]
                ss = old.copy()
                for d in arms:
                    ss &= set(d)
                if len(ss) >= 2:
                    arms = [{s: v for s, v in d.items() if s in ss} for d in arms]
                    p = A32.contrast([(1.0, arms[0]), (-1.0, arms[1]), (-1.0, arms[2]), (1.0, arms[3])])
                    env[f"{ro}/{a}"] = p
                    say(f"  environment effect on the drift loss ({ro}, {a}; this file minus E35b, seeds "
                        f"{sorted(ss)}): {A32.fmt(p)}")
        res["environment_effect"] = env
    OUT["adcC"] = res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e32", required=True)
    ap.add_argument("--seeds", default="")
    ap.add_argument("--adc", default="")
    ap.add_argument("--adc-c", default="", help="E35c's result file (needs --adc, E35b's)")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    r32 = IO.load_rows(a.e32)
    rs = IO.load_rows(a.seeds) if a.seeds else []
    ra = IO.load_rows(a.adc) if a.adc else []
    rc = IO.load_rows(a.adc_c) if a.adc_c else []
    for name, rr in (("seeds", rs), ("adc", ra), ("adc-c", rc)):
        if rr:
            say(f"E35 {name} file: {sum(1 for r in rr if r.get('kind') == 'eval')} evaluations")
    say(f"E32 file: {sum(1 for r in r32 if r.get('kind') == 'eval')} evaluations")
    if rs:
        part_check(rs, r32)
        part_seeds(rs, r32)
        part_long(rs, r32)
    if ra and not rc:
        part_adc_a(ra, r32)
        part_adc_b(ra)
    if ra and rc:
        part_adc_c(ra, rc)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "e35_summary.txt"), "w") as f:
            f.write("\n".join(OUT.get("_text", [])) + "\n")
        with open(os.path.join(a.out, "e35_summary.json"), "w") as f:
            json.dump(A32.jsonable({k: v for k, v in OUT.items() if k != "_text"}), f, indent=1)
        print("wrote", os.path.join(a.out, "e35_summary.txt"), "e35_summary.json")


if __name__ == "__main__":
    main()
