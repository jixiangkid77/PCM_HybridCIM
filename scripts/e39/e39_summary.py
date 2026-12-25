#!/usr/bin/env python3
"""P2R-E39 summary: the final protection path with other allocations of the protected weights.

Inputs (below the repository root)
  reports/e39/alloc.txt, steps.txt, logs, power       scripts/e39/e39_run.sh
  reports/e39/rom                                     scripts/e39/e39_rom.sh
  reports/e37/e37_summary.json                        size, read energy and static power of the banks
  reports/e38/e38_summary.json                        the path with the allocation of E38, for comparison
Energy per inference as in scripts/e38/e38_summary.py before placement: the logic at gate level without delays, clock tree
and wires; every word read in a bank at its energy after layout. The energy of the ROM macros is taken from E38 for every
allocation (0.1 uJ); it is an assumption for the others, whose words have other contents.
Output: reports/e39/e39_summary.txt, e39_summary.json
"""
import argparse
import json
import os
import re

T_US = 6.175745e3            # time of one inference in uJ per W
NAMES = {"none": "no weight", "la5": "layer-aware, 5 %", "un5": "5 % of every layer", "rnd5": "5 % at random places", "chan": "whole input channels", "conv": "both conv. layers in full",
         "each": "one weight of every entry", "eight": "eight neurons of fc1",
         "la20": "layer-aware, 20 %", "un20": "20 % of every layer", "la50": "layer-aware, 50 %", "un50": "50 % of every layer", "all": "every weight"}
FINAL = ["none", "la5", "un5", "rnd5", "chan", "conv", "each", "eight"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    root = ap.parse_args().root
    R = lambda *x: os.path.join(root, "reports", *x)
    e37, e38 = json.load(open(R("e37", "e37_summary.json"))), json.load(open(R("e38", "e38_summary.json")))
    bank = e37["banks"]["sky130_sram_400x8_wpr4"]["read"]["tt_25"]
    pj, static = bank["pJ"] * e37["read_scale"], 8 * bank["static_uW"] * T_US * 1e-6
    ref = {m: e38["paths"]["8 banks, map, 5 %"]["energy_uJ"][m] for m in "AB"}
    log, res = [], {"read_pJ": pj, "allocations": {}}

    def say(x=""):
        log.append(x)
        print(x)

    steps = {(m, a): [int(x) for x in t.split()] for m, a, t in re.findall(r"^model (\w), (\w+): steps by rows ([\d ]+);", open(R("e39", "steps.txt")).read(), re.M)}
    share = {(m, a): [float(x) for x in re.findall(r"\(([\d.]+) %\)", t)] for m, a, t in re.findall(r"^model (\w), (\w+) +(.*)$", open(R("e39", "alloc.txt")).read(), re.M)}
    say("P2R-E39: one circuit, other allocations of the protected weights (LeNet-5, 61,470 weights, 16,684 steps per inference)")
    say("\n                                       protected  share of a layer   steps by rows of the banks read           words     path alone: wrong   accelerator")
    say("  allocation                 model       weights  least    most          0       1       2       3       4        read    results, held starts  images equal, last cycle")
    for a in NAMES:
        for m in "AB":
            f = R("e39", "logs", f"path_{m}_{a}.log")
            if not os.path.exists(f):
                continue
            s = open(f).read()
            q = {"weights": int(re.search(rf"^model {m}, {a} +(\d+) of", open(R("e39", "alloc.txt")).read(), re.M).group(1)), "share": [min(share[m, a]), max(share[m, a])],
                 "runs": len(re.findall(r":$", s, re.M)), "passed": s.count("RESULT: PASS"),
                 "results": sum(int(x) for x in re.findall(r"(\d+) results checked", s)), "wrong": sum(int(x) for x in re.findall(r"(\d+) wrong", s)),
                 "held": sum(int(x) for x in re.findall(r"(\d+) stalls", s)), "other_cycle": sum(int(x) for x in re.findall(r"\((\d+) cycles with a different start", s)),
                 "any_order_held": [int(x) for x in re.findall(r"(\d+) steps held for", s)], "any_order_steps": sum(int(x) for x in re.findall(r"(\d+) steps in any order", s)), "words": int(re.search(r"(\d+) words read in the banks", s).group(1)),
                 "rows": steps[m, a], "rom_reads": [int(x) for x in re.search(r"(\d+) lookup and (\d+) parking", s).groups()]}
            g = open(R("e39", "logs", f"full_{m}_{a}.log")).read()
            q["images"] = [g.count("ALL TESTS PASSED"), g.count("image ")]
            q["last_cycle"] = sorted({int(x) for x in re.findall(r"complete at cycle (\d+)", g)})
            q["layers_written"] = sorted(set(re.findall(r"layers written ([\d -]+)", g)))
            if a in FINAL:
                p = float([x for x in open(R("e39", "power", f"{m}_{a}_power.rpt")) if x.startswith("Total")][0].split()[4]) * T_US
                q["energy_uJ"] = {"logic": p, "reads": q["words"] * pj * 1e-6, "rom": ref[m]["rom"], "static": static}
                q["energy_uJ"]["total"] = sum(q["energy_uJ"].values())
            res["allocations"].setdefault(a, {})[m] = q
            say(f"  {NAMES[a]:27s} {m}  {q['weights']:12,d} {q['share'][0]:6.1f} {q['share'][1]:7.1f} %   " + " ".join(f"{x:7,d}" for x in q["rows"])
                + f"  {q['words']:10,d}    {q['wrong']} of {q['results']:,d}, {q['held']}".ljust(40) + f"  {q['images'][0]} of {q['images'][1]}, {'/'.join(f'{x:,d}' for x in q['last_cycle'])}")
    A = [q for x in res["allocations"].values() for q in x.values()]
    res["all"] = {"allocations": len(res["allocations"]), "runs": sum(q["runs"] for q in A), "passed": sum(q["passed"] for q in A), "results": sum(q["results"] for q in A),
                  "any_order_held": [f(x for q in A for x in q["any_order_held"]) for f in (min, max)], "any_order_steps": sum(q["any_order_steps"] for q in A), "wrong": sum(q["wrong"] for q in A), "held": sum(q["held"] for q in A), "other_cycle": sum(q["other_cycle"] for q in A),
                  "images": [sum(q["images"][i] for q in A) for i in (0, 1)], "last_cycle": sorted({x for q in A for x in q["last_cycle"]}), "layers_written": sorted({x.strip() for q in A for x in q["layers_written"]})}
    t = res["all"]
    say(f"\n{t['allocations']} allocations, two models: {t['passed']} of {t['runs']} runs of the path pass; {t['results']:,d} results of steps of an inference and {t['any_order_steps']:,d} of steps in any order, "
        f"{t['wrong']} wrong; {t['held']} held starts and {t['other_cycle']} starts in another cycle in the inferences")
    p = [q["rom_reads"][1] for q in A]
    say(f"the contents reach the controller of the map through one signal, the parking reads of the ROM: {min(p)} to {max(p)} in an inference; in any order {t['any_order_held'][0]:,d} to {t['any_order_held'][1]:,d} of 60,000 steps are held")
    say(f"accelerator: {t['images'][0]} of {t['images'][1]} inferences equal the golden outputs of every layer, all in cycle {', '.join(f'{x:,d}' for x in t['last_cycle'])}")
    say(f"first and last cycle in which conv1, pool1, conv2, pool2, fc1, fc2 and fc3 are written: {' or '.join(t['layers_written'])} in every inference")
    say("\nenergy per inference in the final circuit (uJ), models A / B")
    for a in FINAL:
        q = res["allocations"][a]
        say(f"  {NAMES[a]:27s} " + "   ".join(f"{k} " + " / ".join(f"{q[m]['energy_uJ'][k]:.2f}" for m in "AB") for k in ("logic", "reads", "total")))
    say("  E38, layer-aware, 5 %       " + "   ".join(f"{k} " + " / ".join(f"{ref[m][k]:.2f}" for m in "AB") for k in ("logic", "reads", "total")))
    s = open(R("e39", "logs", "controls.txt")).read()
    res["controls"] = [{"contents": n, "wrong": int(w), "result": r} for n, w, r in re.findall(r"^(.*):\n.*checked, (\d+) wrong.*\nRESULT: (\w+)", s, re.M)]
    say("\ncontents that do not belong together (model A), path alone, wrong results of 16,684: " + "; ".join(f"{c['contents']} {c['wrong']}" for c in res["controls"]))
    s = open(R("e39", "logs", "controls_accelerator.txt")).read()
    res["controls_accelerator"] = [{"contents": n, "lanes_reported": int(w), "result": r} for n, w, r in re.findall(r"^accelerator, (.*):\n(\d+) lanes.*\nRESULT: (.*)$", s, re.M)]
    say("accelerator, one image: " + "; ".join(f"{c['contents']}: {'passes' if 'PASSED' in c['result'] else 'fails'}" for c in res["controls_accelerator"]))
    say("\nROM macros with other contents, after layout")
    for f in ("rank.txt", "reads.txt"):
        for x in open(R("e39", "rom", f)).read().strip().split("\n"):
            say("  " + x)
    d = open(R("e39", "wide.diff")).read()
    n = {f: sum(x.startswith("+") and not x.startswith("+++") for x in q.split("\n")) for f, q in re.findall(r"^--- (\S+)\n(.*?)(?=^--- |\Z)", d, re.M | re.S)}
    res["wide_lines"] = n
    say("lines that differ in the sources with wider fields: " + ", ".join(f"{os.path.basename(f)} {k}" for f, k in n.items()))
    open(R("e39", "e39_summary.txt"), "w").write("\n".join(log) + "\n")
    json.dump(res, open(R("e39", "e39_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
