#!/usr/bin/env python3
"""P2R-E38 summary: timing, area and energy of the protection path with two cycles for every bank read and every sum, for the
map and the list at 5 % and 20 % of the LeNet-5 weights and for 25 banks with the same control; the final path after placement
and routing; the accelerator with it.

Inputs (all below the repository root)
  reports/e38/syn, power, logs, timing_netlist.txt           scripts/e38/e38_run.sh
  reports/e38/bank, rom                                      scripts/e38/e38_bank_corner.sh, e38_rom_corner.sh
  reports/e38/layout                                         scripts/e38/e38_layout.sh
  reports/e37/e37_summary.json                               the banks (size, read energy, leakage) and the path as built
  reports/e36, reports/e9/e9_5                               ROM energy, multipliers and combiner; the accelerator as built
The method is that of scripts/e37/e37_summary.py. Output: reports/e38/e38_summary.txt, e38_summary.json
"""
import argparse
import glob
import json
import os
import re

T_US = 6.175745e3            # time of one inference in uJ per W
WORDS = {5: 400, 20: 1600}
MACROS = {"map": 7, "list": 2, "par": 7}
CROSSBAR_MM2 = {"compact": 0.68, "baseline": 2.27}
CORNER = {"tt_025C_1v80": "tt 25 C 1.80 V", "ss_100C_1v60": "ss 100 C 1.60 V", "ff_n40C_1v95": "ff -40 C 1.95 V", "ss_n40C_1v60": "ss -40 C 1.60 V"}


def area_of(path):
    return float(re.findall(r"Chip area for (?:top )?module '\\\w+': ([\d.]+)", open(path).read())[-1])


def total(path):
    return float([x for x in open(path) if x.startswith("Total")][0].split()[4])


def block_energy(f):
    return {t.split()[4]: float(t.split()[3]) * T_US for t in open(f) if re.search(r" U_[A-Z0-9]+$", t.rstrip())}


def paths_of(text):          # the lines of e38_timing.tcl: name -> slack
    return {m[0].strip(): None if m[1] is None else float(m[1]) for m in
            ((q.group(1), q.group(2)) for q in re.finditer(r"^path (.{52}) +(?:(-?[\d.]+) ns|none)", text, re.M))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    root = ap.parse_args().root
    R = lambda *x: os.path.join(root, "reports", *x)
    J = lambda *x: json.load(open(R(*x)))
    e36, ex, e37, e95 = J("e36", "e36_summary.json"), J("e36", "exact_path.json"), J("e37", "e37_summary.json"), J("e9", "e9_5", "e9_5_summary.json")
    e101 = J("e10", "e10_1s", "e10_1_summary.json")["system_read_pJ"]["r10"]["mean"]
    k, banks = e37["read_scale"], e37["banks"]
    log, res = [], {"paths": {}, "accelerator": {}}

    def say(x=""):
        log.append(x)
        print(x)
    say("P2R-E38: the protection path with two cycles for every bank read and every sum, 130 nm, LeNet-5")

    # ------------------------------------------------------------------ the bank
    say("\n400 x 8 bit bank after layout, read with the clock high for 5 ns, or for the times after _clock, and then stopped")
    res["bank"] = {}
    for f in sorted(glob.glob(R("e38", "bank", "result_*.json"))) + sorted(glob.glob(R("e38", "bank", "short_clock", "result_*.json"))):
        t = ("short_clock/" if "short_clock" in f else "") + os.path.basename(f)[7:-5]
        s = json.load(open(f))
        q = s["summary"]
        r = {"t_acc_ns": q["t_acc_gated_ns_max"], "move_ns": q.get("t_move_ns"), "ok": f"{q['reads_ok_after_stop']}/{q['reads_gated']}"}
        res["bank"][t] = r
        if "_stop" in t:                 # coarse time steps: only whether the word stands
            say(f"  {t:36s} correct {r['ok']} after 4 us without a clock")
        else:
            say(f"  {t:36s} access {r['t_acc_ns']:.2f} ns, correct {r['ok']}, outputs hold for {r['move_ns']:.2f} ns after the next edge" if r["move_ns"] is not None else
                f"  {t:36s} access {r['t_acc_ns']:.2f} ns, correct {r['ok']}")
    say("\nROM macros after layout, the word taken 50 ns after the clock edge, when the clock falls")
    res["rom"] = {}
    for f in sorted(glob.glob(R("e38", "rom", "e9rom_*.json"))):
        s, t = json.load(open(f)), os.path.basename(f)[:-5]
        res["rom"][t] = {"t_access_ns": s["t_access_max_ns"], "move_ns": s["t_move_ns"], "ok": f"{s['correct']}/{len(s['reads'])}", "fall_ns": s["t_slew_ns"]["fall"]}
        say(f"  {t:48s} access {s['t_access_max_ns']:.2f} ns, correct {res['rom'][t]['ok']}, outputs hold for {s['t_move_ns']:.2f} ns after the fall")
    say("\nGates behind the ROM outputs: how much later they switch with the simulated edge than with one of 1.5 ns, the end of their tables")
    res["rom_edges"] = json.load(open(R("e38", "rom", "rom_edges.json")))["conditions"]
    for t, x in sorted(res["rom_edges"].items()):
        say(f"  {t:48s} {x['later_ns']:.2f} ns")

    # ------------------------------------------------------------------ checks at RTL and gate level
    say("\nsteps of a full inference (16,684 per model)")
    res["checks"], reads = {}, {}
    for f in sorted(glob.glob(R("e38", "logs", "*_[AB]_*.log"))):
        n, s = os.path.basename(f)[:-4], open(f).read()
        m = re.findall(r"(\d+) stalls, (\d+) results checked, (\d+) wrong, (\d+) extra", s)
        g = re.search(r"(\d+) words read in the banks", s)
        res["checks"][n] = {"runs": len(m), "pass": s.count("RESULT: PASS"), "stalls": [int(x[0]) for x in m], "results": [int(x[1]) for x in m], "wrong": [int(x[2]) for x in m]}
        if g:
            reads[n] = int(g.group(1))
    bad = [n for n, x in res["checks"].items() if x["pass"] != x["runs"] or not x["runs"] or any(x["wrong"]) or set(x["results"]) != {16684}]
    stalled = {n: x["stalls"] for n, x in res["checks"].items() if any(x["stalls"])}
    say(f"  {len(res['checks'])} logs, {sum(x['runs'] for x in res['checks'].values())} runs; not passed: {', '.join(bad) if bad else 'none'}; with stalls: {stalled if stalled else 'none'}")
    for f in ("entry.txt", "order.txt", "order_netlist.txt", "order_routed.txt"):       # RTL, netlist of the synthesis, routed netlist
        if f == "order_routed.txt" and not os.path.exists(R("e38", "logs", f)):
            continue
        s = open(R("e38", "logs", f)).read()
        res["checks"][f] = {"runs": s.count("RESULT:"), "pass": s.count("RESULT: PASS"), "steps": sum(int(x) for x in re.findall(r"(\d+) steps in any order", s))}
        say(f"  {f}: {res['checks'][f]['pass']} of {res['checks'][f]['runs']} benches pass" + (f", {res['checks'][f]['steps']} steps with addresses in any order" if res["checks"][f]["steps"] else ""))
    for f in ("full_inference.txt", "images.txt"):
        if os.path.exists(R("e38", "logs", f)):
            s = open(R("e38", "logs", f)).read()
            res["checks"][f] = {"passed": s.count("ALL TESTS PASSED"), "runs": len(re.findall(r"^model", s, re.M)), "cycles": sorted({int(c) for c in re.findall(r"cycle (\d{6})", s)})}
            say(f"  {f}: {res['checks'][f]['passed']} of {res['checks'][f]['runs']} inferences of the accelerator equal the golden outputs of every layer")
    s = open(R("e38", "logs", "two_inferences.txt")).read()
    q = re.findall(r"(\d+) of the second inference different, (\d+) in another cycle, (\d+) cycles with a held start", s)
    res["checks"]["two_inferences.txt"] = {"runs": len(q), "pass": s.count("E38 twice: PASS"), "different": [int(x[0]) for x in q], "other_cycle": [int(x[1]) for x in q], "held": [int(x[2]) for x in q]}
    say(f"  two_inferences.txt: {s.count('E38 twice: PASS')} of {len(q)} models give the same results in the same cycles in a second inference without a reset")
    s = open(R("e38", "logs", "transit.txt")).read()
    res["checks"]["transit.txt"] = {"runs": s.count("RESULT:"), "pass": s.count("RESULT: PASS")}
    say(f"  transit.txt: {res['checks']['transit.txt']['pass']} of {res['checks']['transit.txt']['runs']} inferences pass on the netlist whose paths of several cycles are unknown until their last cycle")

    # ------------------------------------------------------------------ timing before layout
    say("\nleast slack in ns before placement (no wires, ideal clock, inputs 2 ns after the edge)")
    res["timing_netlist"] = {}
    for q in open(R("e38", "timing_netlist.txt")).read().split("---- ")[1:]:
        n, c = q.split("\n")[0].split(", ")
        res["timing_netlist"].setdefault(n, {})[c] = paths_of(q)
    for n, x in res["timing_netlist"].items():
        say(f"  {n:8s} " + "; ".join(f"{CORNER[c]} {p['all, setup']:+.2f}" for c, p in x.items()))

    # ------------------------------------------------------------------ paths, the same flow for all
    say("\nprotection paths              banks   ROM     logic   area (mm2)  |  energy per inference (uJ), models A / B")

    def line(name, q):
        res["paths"][name] = q
        a = q["area_mm2"]
        say(f"  {name:26s} {a['sram']:.4f}  {a['rom']:.4f}  {a['logic']:.4f}  {a['total']:.4f}      |  "
            + " / ".join(f"{q['energy_uJ'][m]['total']:.2f}" for m in "AB") + "   (logic " + " / ".join(f"{q['energy_uJ'][m]['logic']:.2f}" for m in "AB")
            + ", reads " + " / ".join(f"{q['energy_uJ'][m]['reads']:.2f}" for m in "AB") + ")")

    line("25 banks, as built", e37["paths"]["25 banks, as built"])
    add = area_of(R("e38", "syn", "e38_add.stat"))
    names = {"par": "25 banks, new control", "map": "8 banks, map, %d %%", "list": "8 banks, list, %d %%"}
    for d, b in (("par", 5), ("map", 5), ("list", 5), ("map", 20), ("list", 20)):
        blocks = {"location": area_of(R("e38", "syn", f"loc_{d}_{b}.stat")), "exact": area_of(R("e38", "syn", f"exact_{d}_{b}.stat")), "adder": add}
        bk = None if d == "par" else banks[f"sky130_sram_{WORDS[b]}x{8 if d == 'map' else 13}_wpr{4 if b == 5 else 8}"]
        a = {"sram": e36["area_mm2"]["map"]["sram"] if bk is None else 8 * bk["area_um2"] / 1e6, "rom": MACROS[d] * e95["rom"]["macro_mm2"], "logic": sum(blocks.values()) / 1e6}
        a["total"], e = sum(a.values()), {}
        for m in "AB":
            f = R("e38", "power", f"{d}_{m}_{b}_")
            pj = e101 if bk is None else bk["read"]["tt_25"]["pJ"] * k
            q = e36["energy_uJ"][m]["map" if d != "list" else "list"]
            e[m] = {"logic": total(f + "power.rpt") * T_US, "reads": reads[f"{d}_rtl_{m}_{b}"] * pj * 1e-6, "rom": q["rom"],
                    "static": q["static"] if bk is None else 8 * bk["read"]["tt_25"]["static_uW"] * T_US * 1e-6}
            e[m]["total"] = sum(e[m].values())
            e[m]["words_read"] = reads[f"{d}_rtl_{m}_{b}"]
            e[m]["blocks"] = block_energy(f + "blocks.rpt")
            if bk is not None:
                e[m]["reads_range"] = [e[m]["words_read"] * bk["read"]["tt_25"][q] * k * 1e-6 for q in ("pJ_min", "pJ_max")]
        line(names[d] % b if d != "par" else names[d], {"area_mm2": a, "blocks_um2": blocks, "energy_uJ": e, "bank": bk and bk["name"]})
    P = res["paths"]
    say("  logic by block (uJ): " + "; ".join(f"{n}, model {m}: " + ", ".join(f"{b} {v:.3f}" for b, v in P[n]["energy_uJ"][m]["blocks"].items()) for n in P for m in "AB"))
    f = P["8 banks, map, 5 %"]
    say("\nmap on eight banks")
    pct = lambda q, r: {"area_pct": 100 * (q["area_mm2"]["total"] / r["area_mm2"]["total"] - 1), **{f"energy_{m}_pct": 100 * (q["energy_uJ"][m]["total"] / r["energy_uJ"][m]["total"] - 1) for m in "AB"}}
    res["map8_against"] = {}
    for n in ("25 banks, as built", "25 banks, new control"):
        x = res["map8_against"][n] = pct(f, P[n])
        say(f"  against {n}: area {x['area_pct']:+.1f} %, energy {x['energy_A_pct']:+.1f} % (A), {x['energy_B_pct']:+.1f} % (B)")
    y = res["map8_against"]["25 banks, new control"]
    res["product_against_new_control_pct"] = {m: 100 * ((1 + y["area_pct"] / 100) * (1 + y[f"energy_{m}_pct"] / 100) - 1) for m in "AB"}
    say("  product of area and energy against the same control on 25 banks: " + ", ".join(f"{v:+.1f} % ({m})" for m, v in res["product_against_new_control_pct"].items()))
    res["list_against_map"], res["against_e37"] = {}, {}
    for b in (5, 20):
        x = res["list_against_map"][b] = pct(P[f"8 banks, list, {b} %"], P[f"8 banks, map, {b} %"])
        say(f"  list against map at {b} %: area {x['area_pct']:+.1f} %, energy {x['energy_A_pct']:+.1f} % (A), {x['energy_B_pct']:+.1f} % (B)")
    for n in P:
        if n != "25 banks, as built":
            x = res["against_e37"][n] = pct(P[n], e37["paths"][n])
            say(f"  {n}, against the schedule of E37: area {x['area_pct']:+.1f} %, energy {x['energy_A_pct']:+.1f} % (A), {x['energy_B_pct']:+.1f} % (B)")

    # area of both paths against the protected fraction: SRAM as in E37, logic linear between 5 % and 20 %
    laid = sorted({(int(x), int(y)) for x, y in (re.match(r"sky130_sram_(\d+)x(\d+)", n).groups() for n in banks)})
    best = {q: min(v["area_um2"] for n, v in banks.items() if n.startswith(f"sky130_sram_{q[0]}x{q[1]}_")) / 1e6 for q in laid}

    def sram8(bits, words):
        q = sorted((n, v) for (n, b), v in best.items() if b == bits)
        for (n0, a0), (n1, a1) in zip(q, q[1:]):
            if words <= n1:
                return 8 * (a0 + (a1 - a0) * (words - n0) / (n1 - n0))
        return 8 * q[-1][1]

    def path_mm2(d, bits, x):
        g = {b: P[f"8 banks, {d}, {b} %"]["area_mm2"] for b in (5, 20)}
        return g[5]["rom"] + g[5]["logic"] + (g[20]["logic"] - g[5]["logic"]) * (x - 5) / 15 + sram8(bits, 80 * x)
    grid = [5 + 0.1 * i for i in range(151)]
    gap = [path_mm2("list", 13, x) - path_mm2("map", 8, x) for x in grid]
    res["path_curve"] = {d: [[x, path_mm2(d, b, x)] for x in grid[::5]] for d, b in (("map", 8), ("list", 13))}
    res["crossing_pct"] = [x + 0.1 * g0 / (g0 - g1) for x, g0, g1 in zip(grid, gap, gap[1:]) if (g0 < 0) != (g1 < 0)]
    say("  equal areas of map and list at " + (", ".join(f"{x:.1f} %" for x in res["crossing_pct"]) or "no fraction between 5 % and 20 %"))

    # ------------------------------------------------------------------ after placement and routing
    if os.path.exists(R("e38", "layout", "layout.json")):
        L = res["layout"] = J("e38", "layout", "layout.json")
        say(f"\nfinal path after placement and routing (map of model A): block {L['die_um'][0]:.0f} x {L['die_um'][1]:.2f} um, {L['die_mm2']:.4f} mm2; "
            f"macros {L['macro_mm2']:.4f}, standard cells {L['cell_mm2']:.4f} (without fill and tap; from synthesis {f['area_mm2']['logic']:.4f})")
        say(f"  wires {L['wire_mm']:.0f} mm, {L['vias']} vias, violations of the routing rules {L['route_violations']}, of the antenna rules {L['antenna_violations']}; netlist against layout: {L['lvs']}")
        say("  " + open(R("e38", "layout", "overlay.txt")).read().strip().split("\n")[-1])
        for f_, key, what in (("timing_routed.txt", "routed", "with the extracted wires"), ("timing_routed_margin.txt", "routed_margin", "the same with 0.25 / 0.10 ns of clock uncertainty and 5 % of variation within the chip")):
            T, V = res["timing_" + key], res["violations_" + key] = {}, {}
            for q in open(R("e38", "layout", f_)).read().split("---- ")[1:]:
                c, w = q.split("\n")[0].split(", wires ")
                T.setdefault(c, {})[w] = paths_of(q)
                res.setdefault("behind_rom_outputs", {}).setdefault(c, {})[w] = int(re.search(r"^violations: .*: (\d+)$", q, re.M)[1])
                V.setdefault(c, {})[w] = {n: int(k) for k, n in re.findall(r"(\d+) (setup|hold|slew|capacitance)", re.search(r"^violations: (.*)$", q, re.M)[1])}
            say(f"  least slack in ns {what} (min / max wires)")
            for c, x in T.items():
                say(f"    {CORNER[c]:20s} setup " + " / ".join(f"{x[w]['all, setup']:+.2f}" for w in ("min", "max")) + ", hold " + " / ".join(f"{x[w]['all, hold']:+.2f}" for w in ("min", "max"))
                    + "; violations with the thickest wires: " + ", ".join(f"{k} {n}" for n, k in V[c]["max"].items()))
            if key == "routed":
                res["bank_clock_high_ns"] = {}
                for q in open(R("e38", "layout", f_)).read().split("---- ")[1:]:
                    c = q.split(",")[0]
                    h = [float(x) for x in re.search(r"^clock of the banks high for ([\d.]+) to ([\d.]+) ns, simulated from ([\d.]+) to ([\d.]+) ns", q, re.M).groups()]
                    o = res["bank_clock_high_ns"].setdefault(c, h)
                    o[0], o[1] = min(o[0], h[0]), max(o[1], h[1])
                say("  clock of the banks high for: " + "; ".join(f"{CORNER[c]} {h[0]:.2f} to {h[1]:.2f} ns" for c, h in res["bank_clock_high_ns"].items())
                    + f"; the banks are simulated from {h[2]:.1f} to {h[3]:.1f} ns")
        e = {}
        for m in "AB":
            g = f["energy_uJ"][m]
            nets = J("e38", "layout", "power", f"delays_{m}_nets.json")          # nets that no standard cell drives
            clk, nets = nets["clock pin"]["uJ"], nets["total_uJ"]
            e[m] = {"logic": total(R("e38", "layout", "power", f"delays_{m}_power.rpt")) * T_US + nets, **{q: g[q] for q in ("reads", "rom", "static")}}
            e[m]["logic_without_delays"] = total(R("e38", "layout", "power", f"routed_{m}_power.rpt")) * T_US + J("e38", "layout", "power", f"routed_{m}_nets.json")["total_uJ"]
            e[m]["total"] = sum(e[m][q] for q in ("logic", "reads", "rom", "static"))
            e[m]["against_netlist_pct"] = 100 * (e[m]["total"] / g["total"] - 1)
            q = open(R("e38", "layout", "power", f"delays_{m}_power.rpt")).read()
            e[m]["groups"] = {k.lower(): float(re.search(rf"^{k}\s+(?:\S+\s+){{3}}(\S+)", q, re.M)[1]) * T_US for k in ("Sequential", "Combinational", "Clock")}
            e[m]["groups"]["clock"] += clk                              # with the net at the clock pin
            e[m]["groups"]["block pins and macro outputs"] = nets - clk
        res["routed_energy_uJ"] = e
        say("  energy with wires, clock tree and glitches (uJ): " + " / ".join(f"{e[m]['total']:.2f}" for m in "AB") + " (logic " + " / ".join(f"{e[m]['logic']:.2f}" for m in "AB")
            + "; without glitches " + " / ".join(f"{e[m]['logic_without_delays']:.2f}" for m in "AB") + "), against the netlist without them " + " / ".join(f"{e[m]['against_netlist_pct']:+.1f} %" for m in "AB"))
        say("  logic by group (uJ): " + "; ".join(f"model {m}: " + ", ".join(f"{k} {v:.2f}" for k, v in e[m]["groups"].items()) for m in "AB"))

    # ------------------------------------------------------------------ the accelerator with each path
    say("\naccelerator                   protection share of the area (compact / baseline crossbar)   total energy (uJ)   protection share of the energy")
    rest_a = e95["area"]["fixed_mm2"] if "fixed_mm2" in e95["area"] else e95["area"]["A"]["fixed_mm2"]
    rest_a -= e95["area"]["address_map_mm2"] + ex["area_mm2"]["multipliers"] + ex["area_mm2"]["combiner"]
    rows = {n: (P[n]["area_mm2"]["total"], {m: P[n]["energy_uJ"][m]["total"] for m in "AB"}) for n in P if "20 %" not in n}
    if "layout" in res:
        rows["8 banks, map, laid out"] = (res["layout"]["die_mm2"], {m: res["routed_energy_uJ"][m]["total"] for m in "AB"})
    for n, (pa, pe) in rows.items():
        row = {}
        for c, v in CROSSBAR_MM2.items():
            t = rest_a + v + pa
            row[c] = {"total_mm2": t, "share_pct": 100 * pa / t, "added_pct": 100 * pa / (rest_a + v)}
        for m in "AB":
            r = e95["energy"][m]["A_uJ"] - ex["energy_uJ"][m]["multipliers"] - ex["energy_uJ"][m]["combiner"] + e95["energy"][m]["C_uJ"]
            row[m] = {"rest_uJ": r, "protection_uJ": pe[m], "total_uJ": r + pe[m], "share_pct": 100 * pe[m] / (r + pe[m]), "added_pct": 100 * pe[m] / r, "per_mac_pJ": (r + pe[m]) / 416520 * 1e6}
        res["accelerator"][n] = row
        say(f"  {n:26s} {row['compact']['share_pct']:.1f} % of {row['compact']['total_mm2']:.2f} / {row['baseline']['share_pct']:.1f} % of {row['baseline']['total_mm2']:.2f} mm2"
            f" (+{row['compact']['added_pct']:.0f} / +{row['baseline']['added_pct']:.0f} %)      " + " / ".join(f"{row[m]['total_uJ']:.2f}" for m in "AB")
            + "      " + " / ".join(f"{row[m]['share_pct']:.1f} %" for m in "AB") + " (" + " / ".join(f"+{row[m]['added_pct']:.0f} %" for m in "AB") + ")")
    say("  (the laid-out row counts the whole block, its wires and its clock tree; no other row and no other block of the accelerator has them)")
    # area against the budget, SRAM between the laid-out macros
    res["curve"], res["curve_points"] = e37["curve"], e37["curve_points"]
    a = f["area_mm2"]
    res["fixed_mm2"] = {**e37["fixed_mm2"], "rom": a["rom"], "logic": a["logic"]}
    say("\narea at the baseline converter scheme against the budget: "
        + ", ".join(f"{c['budget_pct']} % {sum(res['fixed_mm2'].values()) + c['sram_mm2']:.2f}" for c in res["curve"] if c["budget_pct"] in (1, 5, 10, 20, 50)) + " mm2")
    json.dump(res, open(R("e38", "e38_summary.json"), "w"), indent=1)
    open(R("e38", "e38_summary.txt"), "w").write("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
