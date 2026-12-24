#!/usr/bin/env python3
"""P2R-E37 summary: area and energy of the protection path on eight banks, for the map and for the list, at 5 % and
20 % of the LeNet-5 weights, against the path as built and against 25 banks with the same control; the accelerator with the final path; the protected
fraction above which the list becomes the larger one.

Inputs (all below the repository root)
  reports/e37/syn, power, bank         this step
  reports/e36/e36_summary.json, exact_path.json    the path as built: areas, reads, ROM, multipliers and combiner; the energy
                                   of its logic comes from this step (reports/e37/power/built_*), with the same bank outputs
  reports/e9/e9_5/e9_5_summary.json, reports/e10/e10_1s            the accelerator as built; the 128 x 8 bit bank
The read energies of the banks of this step are scaled by the ratio of E10.1 to the 128 x 8 bit bank measured here with the
same extraction and lumping, as E36 scales its bank with its own reference.
Output: reports/e37/e37_summary.txt, e37_summary.json
"""
import argparse
import json
import os
import re

T_US = 6.175745e3            # time of one inference in uJ per W
READS = {("A", 5): 267143, ("B", 5): 205664, ("A", 20): 367344, ("B", 20): 367344}
WORDS = {5: 400, 20: 1600}
MACROS = {"map": 7, "list": 2}
CROSSBAR_MM2 = {"compact": 0.68, "baseline": 2.27}


def area_of(path):
    return float(re.findall(r"Chip area for (?:top )?module '\\\w+': ([\d.]+)", open(path).read())[-1])


def total(path):
    return float([x for x in open(path) if x.startswith("Total")][0].split()[4])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    root = ap.parse_args().root
    R = lambda *x: os.path.join(root, "reports", *x)
    J = lambda *x: json.load(open(R(*x)))
    e36, ex, e95 = J("e36", "e36_summary.json"), J("e36", "exact_path.json"), J("e9", "e9_5", "e9_5_summary.json")
    e101 = J("e10", "e10_1s", "e10_1_summary.json")["system_read_pJ"]["r10"]["mean"]
    log = []

    def say(x=""):
        log.append(x)
        print(x)

    # ------------------------------------------------------------------ banks
    banks = {}
    for d in sorted(os.listdir(R("e37", "bank"))):
        if not os.path.exists(R("e37", "bank", d, d + ".lef")):
            continue
        w, h = map(float, re.search(r"SIZE ([\d.]+) BY ([\d.]+)", open(R("e37", "bank", d, d + ".lef")).read()).groups())
        n, b, wpr = map(int, re.match(r"sky130_sram_(\d+)x(\d+)_wpr(\d+)", d).groups())
        banks[n, b, wpr] = {"name": d, "size_um": [w, h], "area_um2": w * h, "read": {}}
        for f in sorted(os.listdir(R("e37", "bank", d))):
            m = re.match(r"result_(\w+)\.json", f)
            if m:
                s = J("e37", "bank", d, f)["summary"]
                g = s["E_read_gated_pJ"][1:]                  # reads after a read, as in the system
                banks[n, b, wpr]["read"][m.group(1)] = {
                    "pJ": sum(g) / len(g), "pJ_min": min(g), "pJ_max": max(g), "static_uW": s["P_stop_uW"],
                    "t_acc_ns": s["t_acc_gated_ns_max"], "ok": f"{s['reads_ok']}/{s['reads']}", "ok_after_stop": f"{s['reads_ok_after_stop']}/{s['reads_gated']}"}
        if os.path.exists(R("e37", "bank", d, "lvscheck.json")):
            banks[n, b, wpr]["lvs"] = J("e37", "bank", d, "lvscheck.json")
    ref = banks.pop((128, 8, 4))                    # the bank of E10.1, the reference of the read energies
    k = e101 / ref["read"]["tt_25"]["pJ"]
    say("P2R-E37: the exact path on eight banks, 130 nm, LeNet-5")
    say(f"\n128 x 8 bit bank: {ref['read']['tt_25']['pJ']:.2f} pJ per read here, {e36['bank8']['read_pJ']:.2f} in E36, {e101:.2f} in E10.1; scale {k:.4f}")
    say("\nbanks after layout (um)")
    for (n, b, wpr), x in sorted(banks.items()):
        f = R("e37", "bank", x["name"], "lib.txt")
        if os.path.exists(f):                       # a read is two clock transitions, each charged with the dynamic power at 100 MHz
            x["library"] = {m[0]: {"read_pJ": 2 * float(m[1]), "leakage_uW": 1e3 * float(m[2])}
                            for m in re.findall(r" (l689|ldef):.*Dynamic Power: ([\d.]+) mW Leakage Power: ([\d.]+) mW", open(f).read())}
        say(f"  {n:4d} x {b:2d}, {wpr:2d} words per row: {x['size_um'][0]:.1f} x {x['size_um'][1]:.1f}, {x['area_um2']:.0f} um2, {x['area_um2'] / n / b:.2f} um2 per bit"
            + "".join(f"; {c}: {r['pJ']:.2f} pJ per read ({r['pJ_min']:.2f} to {r['pJ_max']:.2f}), {r['pJ'] * k:.2f} scaled, access {r['t_acc_ns']:.2f} ns, "
                      f"correct within two cycles {r['ok_after_stop']}" for c, r in x["read"].items()))
    # The list bank of 1,600 words is not laid out (its supply routing takes hours): a bank grows with the rows by the same
    # amount for both word widths, which the 800-word banks confirm; the read energy grows as that of the map banks.
    res_check = None
    size = lambda n, b: banks[n, b, 8]["size_um"]
    grown = lambda n0, n1: [size(n0, 13)[i] + size(n1, 8)[i] - size(n0, 8)[i] for i in (0, 1)]
    if (1600, 13, 8) not in banks and (800, 13, 8) in banks:
        w, h = grown(800, 1600)
        t = {q: banks[1600, 8, 8]["read"]["tt_25"][q] * banks[400, 13, 4]["read"]["tt_25"][q] / banks[400, 8, 4]["read"]["tt_25"][q]
             for q in ("pJ", "pJ_min", "pJ_max", "static_uW")}
        banks[1600, 13, 8] = {"name": "sky130_sram_1600x13_wpr8", "derived": True, "size_um": [w, h], "area_um2": w * h, "read": {"tt_25": t}}
        a, c = grown(400, 800), size(800, 13)
        res_check = {"rule_um": a, "layout_um": c}
        say(f"  1600 x 13,  8 words per row: not laid out; {w:.1f} x {h:.1f}, {w * h:.0f} um2 from the 800-word list bank and the growth of the map bank; "
            f"{t['pJ']:.2f} pJ per read from the ratio of list and map bank at 400 words")
        say(f"  the same rule from 400 to 800 words: {a[0]:.1f} x {a[1]:.1f} against {c[0]:.1f} x {c[1]:.1f} laid out")
    best = {(n, b): min((y["area_um2"], q) for q, y in banks.items() if q[:2] == (n, b))[1] for n, b in {q[:2] for q in banks}}

    # ------------------------------------------------------------------ paths
    res = {"growth_rule_check": res_check, "read_scale": k, "reference_bank": ref, "banks": {v["name"]: v for v in banks.values()}, "paths": {}, "accelerator": {}}
    say("\nprotection paths              banks   ROM     logic   area (mm2)  |  energy per inference (uJ), models A / B")
    comb = {m: ex["energy_uJ"][m]["combiner"] for m in "AB"}

    def line(name, q):
        res["paths"][name] = q
        a = q["area_mm2"]
        say(f"  {name:26s} {a['sram']:.4f}  {a['rom']:.4f}  {a['logic']:.4f}  {a['total']:.4f}      |  "
            + " / ".join(f"{q['energy_uJ'][m]['total']:.2f}" for m in "AB" if m in q["energy_uJ"])
            + "   (logic " + " / ".join(f"{q['energy_uJ'][m]['logic']:.2f}" for m in "AB")
            + ", reads " + " / ".join(f"{q['energy_uJ'][m]['reads']:.2f}" for m in "AB") + ")")

    def block_energy(f):
        return {t.split()[4]: float(t.split()[3]) * T_US for t in open(f) if re.search(r" U_[A-Z0-9]+$", t.rstrip())}

    # the path as built: addresses of every lane, a pool with a crossbar at its outputs, 25 multipliers, the six-stage combiner
    q0, e = e36["area_mm2"]["map"], {}
    a = {"sram": q0["sram"], "rom": q0["rom"], "logic": q0["logic"] + ex["area_mm2"]["combiner"]}
    a["total"] = sum(a.values())
    for m in "AB":
        q, f = e36["energy_uJ"][m]["map"], R("e37", "power", f"built_{m}_")
        e[m] = {"logic": total(f + "power.rpt") * T_US + comb[m], "reads": q["reads"], "rom": q["rom"], "static": q["static"]}
        e[m]["total"] = sum(e[m].values())
        e[m]["blocks"] = block_energy(f + "blocks.rpt")
    line("25 banks, as built", {"area_mm2": a, "energy_uJ": e})
    # 25 banks and 25 multipliers behind the controller, the location unit and the registers of the eight-bank path
    blocks = {"location": area_of(R("e37", "syn", "loc_par_5.stat")), "exact": area_of(R("e37", "syn", "exact_par_5.stat")), "adder": area_of(R("e37", "syn", "e37_add.stat"))}
    a, e = {"sram": q0["sram"], "rom": q0["rom"], "logic": sum(blocks.values()) / 1e6}, {}
    a["total"] = sum(a.values())
    for m in "AB":
        q, f = e36["energy_uJ"][m]["map"], R("e37", "power", f"par_{m}_5_")
        e[m] = {"logic": total(f + "power.rpt") * T_US, "reads": READS[m, 5] * e101 * 1e-6, "rom": q["rom"], "static": q["static"]}
        e[m]["total"] = sum(e[m].values())
        e[m]["blocks"] = block_energy(f + "blocks.rpt")
    line("25 banks, new control", {"area_mm2": a, "blocks_um2": blocks, "energy_uJ": e})
    for b in (5, 20):
        for d, bits in (("map", 8), ("list", 13)):
            bk = banks[best[WORDS[b], bits]]
            blocks = {"location": area_of(R("e37", "syn", f"loc_{d}_{b}.stat")), "exact": area_of(R("e37", "syn", f"exact_{d}_{b}.stat")),
                      "adder": area_of(R("e37", "syn", "e37_add.stat"))}
            a = {"sram": 8 * bk["area_um2"] / 1e6, "rom": MACROS[d] * e95["rom"]["macro_mm2"], "logic": sum(blocks.values()) / 1e6}
            a["total"] = sum(a.values())
            e = {}
            for m in "AB":
                rd = bk["read"]["tt_25"]
                e[m] = {"logic": total(R("e37", "power", f"{d}_{m}_{b}_power.rpt")) * T_US, "reads": READS[m, b] * rd["pJ"] * k * 1e-6,
                        "rom": e36["energy_uJ"][m]["map" if d == "map" else "list"]["rom"], "static": 8 * rd["static_uW"] * T_US * 1e-6}
                e[m]["total"] = sum(e[m].values())
                e[m]["reads_range"] = [READS[m, b] * rd[q] * k * 1e-6 for q in ("pJ_min", "pJ_max")]
                e[m]["blocks"] = block_energy(R("e37", "power", f"{d}_{m}_{b}_blocks.rpt"))
            line(f"8 banks, {d}, {b} %", {"area_mm2": a, "blocks_um2": blocks, "energy_uJ": e, "bank": bk["name"]})
    P = res["paths"]
    say("  logic by block (uJ): " + "; ".join(f"{n}, model {m}: " + ", ".join(f"{b} {v:.3f}" for b, v in P[n]["energy_uJ"][m]["blocks"].items())
                                              for n in P for m in "AB"))

    # ------------------------------------------------------------------ eight banks against 25, list against map
    f = P["8 banks, map, 5 %"]
    say("\nmap on eight banks")
    for n in ("25 banks, as built", "25 banks, new control"):
        x = {"area_pct": 100 * (f["area_mm2"]["total"] / P[n]["area_mm2"]["total"] - 1),
             **{f"energy_{m}_pct": 100 * (f["energy_uJ"][m]["total"] / P[n]["energy_uJ"][m]["total"] - 1) for m in "AB"}}
        res.setdefault("map8_against", {})[n] = x
        say(f"  against {n}: area {x['area_pct']:+.1f} %, energy {x['energy_A_pct']:+.1f} % (A), {x['energy_B_pct']:+.1f} % (B)")
    y = res["map8_against"]["25 banks, new control"]
    res["product_against_new_control_pct"] = {m: 100 * ((1 + y["area_pct"] / 100) * (1 + y[f"energy_{m}_pct"] / 100) - 1) for m in "AB"}
    say("  product of area and energy against the same control on 25 banks: " + ", ".join(f"{v:+.1f} % ({m})" for m, v in res["product_against_new_control_pct"].items()))
    diff = {}
    for b in (5, 20):
        q, r = P[f"8 banks, list, {b} %"], P[f"8 banks, map, {b} %"]
        diff[b] = q["area_mm2"]["total"] - r["area_mm2"]["total"]
        say(f"  list against map at {b} %: area {100 * (q['area_mm2']['total'] / r['area_mm2']['total'] - 1):+.1f} % ({diff[b]:+.4f} mm2), energy "
            + ", ".join(f"{100 * (q['energy_uJ'][m]['total'] / r['energy_uJ'][m]['total'] - 1):+.1f} % ({m})" for m in "AB"))
    # area of both paths against the protected fraction: SRAM linear between the laid-out banks of 400, 800 and 1,600 words
    # (the smallest layout of each size), logic linear between 5 % and 20 %; a bank has 80 words for each percent, as built
    def sram8(bits, words):
        q = sorted((n, banks[best[n, bits]]["area_um2"] / 1e6) for n in (400, 800, 1600) if (n, bits) in best)
        for (n0, a0), (n1, a1) in zip(q, q[1:]):
            if words <= n1:
                return 8 * (a0 + (a1 - a0) * (words - n0) / (n1 - n0))
        return 8 * q[-1][1]

    def path_mm2(d, bits, pct):
        g = {b: P[f"8 banks, {d}, {b} %"]["area_mm2"] for b in (5, 20)}
        return g[5]["rom"] + g[5]["logic"] + (g[20]["logic"] - g[5]["logic"]) * (pct - 5) / 15 + sram8(bits, 80 * pct)
    grid = [5 + 0.1 * i for i in range(151)]
    gap = [path_mm2("list", 13, x) - path_mm2("map", 8, x) for x in grid]
    res["list_minus_map_mm2"] = {f"{x:.0f}": g for x, g in zip(grid, gap) if abs(x - round(x)) < 1e-6}
    res["path_curve"] = {d: [[x, path_mm2(d, b, x)] for x in grid[::5]] for d, b in (("map", 8), ("list", 13))}
    cross = [x0 + 0.1 * g0 / (g0 - g1) for x0, g0, g1 in zip(grid, gap, gap[1:]) if (g0 < 0) != (g1 < 0)]
    res["crossing_pct"] = cross
    say("  list minus map (mm2): " + ", ".join(f"{q} % {v:+.4f}" for q, v in res["list_minus_map_mm2"].items() if int(q) % 5 == 0 or q in ("7", "8", "9", "11", "12", "13")))
    say("  equal areas at " + (", ".join(f"{x:.1f} %" for x in cross) if cross else "no fraction between 5 % and 20 %"))

    # ------------------------------------------------------------------ the accelerator with each path
    say("\naccelerator                   protection share of the area (compact / baseline crossbar)   total energy (uJ)   protection share of the energy")
    rest_a = e95["area"]["fixed_mm2"] if "fixed_mm2" in e95["area"] else e95["area"]["A"]["fixed_mm2"]
    rest_a -= e95["area"]["address_map_mm2"] + ex["area_mm2"]["multipliers"] + ex["area_mm2"]["combiner"]
    for n in ("25 banks, as built", "25 banks, new control", "8 banks, map, 5 %", "8 banks, list, 5 %"):
        q, row = P[n], {}
        for c, v in CROSSBAR_MM2.items():
            t = rest_a + v + q["area_mm2"]["total"]
            row[c] = {"total_mm2": t, "share_pct": 100 * q["area_mm2"]["total"] / t, "added_pct": 100 * q["area_mm2"]["total"] / (rest_a + v)}
        for m in "AB":
            r = e95["energy"][m]["A_uJ"] - ex["energy_uJ"][m]["multipliers"] - comb[m] + e95["energy"][m]["C_uJ"]
            p = q["energy_uJ"][m]["total"]
            row[m] = {"rest_uJ": r, "protection_uJ": p, "total_uJ": r + p, "share_pct": 100 * p / (r + p), "added_pct": 100 * p / r, "per_mac_pJ": (r + p) / 416520 * 1e6}
        res["accelerator"][n] = row
        say(f"  {n:26s} {row['compact']['share_pct']:.1f} % of {row['compact']['total_mm2']:.2f} / {row['baseline']['share_pct']:.1f} % of {row['baseline']['total_mm2']:.2f} mm2"
            f" (+{row['compact']['added_pct']:.0f} / +{row['baseline']['added_pct']:.0f} %)      " + " / ".join(f"{row[m]['total_uJ']:.2f}" for m in "AB")
            + "      " + " / ".join(f"{row[m]['share_pct']:.1f} %" for m in "AB") + " (" + " / ".join(f"+{row[m]['added_pct']:.0f} %" for m in "AB") + ")")
    # ------------------------------------------------------------------ area against the budget, map on eight banks
    pts = sorted([(128, e36["area_mm2"]["map"]["sram"] / 25)] + [(n, y["area_um2"] / 1e6) for (n, b, w), y in banks.items() if b == 8 and w == best[n, 8][2]]
                 + [(4096, e95["fig7"]["as_built"]["sram_single_mm2"])])

    def bank_mm2(n):                                # linear between the laid-out macros, not below the smallest
        n = max(n, pts[0][0])
        for (n0, a0), (n1, a1) in zip(pts, pts[1:]):
            if n <= n1:
                return a0 + (a1 - a0) * (n - n0) / (n1 - n0)
    f = P["8 banks, map, 5 %"]["area_mm2"]
    res["curve"] = [{"budget_pct": q, "words_per_bank": 80 * q, "sram_mm2": 8 * bank_mm2(80 * q)} for q in range(1, 51)]
    res["curve_points"] = pts
    fixed = {"digital_periphery": rest_a - e95["fig7"]["blocks_mm2"]["act_buffer_and_bias"], "act_buffer_and_bias": e95["fig7"]["blocks_mm2"]["act_buffer_and_bias"],
             "crossbar_baseline": CROSSBAR_MM2["baseline"], "rom": f["rom"], "logic": f["logic"]}
    res["fixed_mm2"] = fixed
    say("\narea at the baseline converter scheme against the budget, SRAM interpolated between the laid-out macros: "
        + ", ".join(f"{c['budget_pct']} % {sum(fixed.values()) + c['sram_mm2']:.2f}" for c in res["curve"] if c["budget_pct"] in (1, 5, 10, 20, 50)) + " mm2")
    json.dump(res, open(R("e37", "e37_summary.json"), "w"), indent=1)
    open(R("e37", "e37_summary.txt"), "w").write("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
