#!/usr/bin/env python3
"""P2R-E36 summary: area and energy of the three protection paths, where the list and the map cross, and the
part of the digital periphery that exists only for the protection.

Inputs (all below the repository root)
  reports/e36/syn/*.stat              areas of the logic blocks
  reports/e36/power/*                 power of the whole paths and of single blocks over one inference
  reports/e36/bank/<macro>/           LEF and read energies of the 13-bit bank and of the 8-bit bank built with it
  reports/e10/e10_1s, reports/e9/e9_5 the 8-bit bank and the address map of the accelerator
  reports/e8_7                        the power of every cell of the chip netlist
Output: reports/e36/e36_summary.txt, e36_summary.json, exact_path.json
"""
import argparse
import gzip
import json
import math
import os
import re

import numpy as np

T_US = 6.175745e3            # time of one inference (ms) in uJ per W
READS = {"A": 267143, "B": 205664}
ALL_READS = 416520           # reads of all weights in one inference
ROM_UM2 = 48061.0            # one ROM macro of 384 words of 40 bit, 383 of them used
A4K_UM2 = 280752.67745       # the 4,096 x 8 bit macro
N_LENET, N_RESNET = 61470, 25502912
DESIGNS = ("map", "dmap", "list")
BLOCKS = {"map": ("amu9_top", "sram_pool_25bank_2c", "sram_mac"), "dmap": ("e36_dptr", "e36_dpool", "sram_mac"),
          "list": ("e36_ptr", "e36_pool", "sram_mac")}
MACROS = {"map": 7, "dmap": 7, "list": 2}
LOOKUPS = {"map": 2484, "dmap": 2484, "list": 622}


def stat_area(root, top):
    t = open(os.path.join(root, "reports/e36/syn", top + ".stat")).read()
    return float(re.findall(r"Chip area for (?:top )?module '\\" + top + r"': ([\d.]+)", t)[-1])


def total(path):
    return float([x for x in open(path) if x.startswith("Total")][0].split()[4])


def bank(root, name):
    d = os.path.join(root, "reports/e36/bank", name)
    w, h = map(float, re.search(r"SIZE ([\d.]+) BY ([\d.]+)", open(os.path.join(d, name + ".lef")).read()).groups())
    s = json.load(open(os.path.join(d, "result.json")))["summary"]
    g = s["E_read_gated_pJ"][1:8]                       # reads after a read, as in the system
    return {"size_um": [w, h], "area_um2": w * h, "read_pJ": sum(g) / len(g), "read_min_pJ": min(g), "read_max_pJ": max(g),
            "static_uW": s["P_stop_uW"], "reads_ok": f"{s['reads_ok']}/{s['reads']}"}


def exact_path(root):
    """energy of the exact multipliers and of the combiner in the chip netlist (E8.7)

    The cell names of model A are recorded; the netlist of model B has the same cells with other numbers behind the
    address map, so its offset is the one at which the cell powers of the multipliers agree."""
    base = os.path.join(root, "reports/e8_7")
    pos = {}
    for x in gzip.open(os.path.join(base, "A/names.tsv.gz"), "rt"):
        t = x.split()
        if len(t) > 3 and t[1] == "cell":
            for k in ("U_SMAC", "U_COMB"):
                if t[2].startswith("u_imc." + k + "."):
                    pos.setdefault(k, []).append(int(t[0][1:]))
    pw = {}
    for m in "AB":
        pw[m] = {}
        for x in gzip.open(os.path.join(base, m, "power/gate_instances.rpt.gz"), "rt"):
            t = x.split()
            if len(t) == 5 and re.match(r"-?\d", t[0]):
                pw[m][int(t[4][1:])] = float(t[3])
    a = np.array([pw["A"][i] for i in pos["U_SMAC"]])
    best = max(range(-300, 301), key=lambda s: np.corrcoef(a, [pw["B"].get(i + s, 0.0) for i in pos["U_SMAC"]])[0, 1])
    corr = float(np.corrcoef(a, [pw["B"][i + best] for i in pos["U_SMAC"]])[0, 1])
    e = {"A": {k: sum(pw["A"][i] for i in pos[k]) * 6.175755e3 for k in pos},
         "B": {k: sum(pw["B"][i + best] for i in pos[k]) * 6.175755e3 for k in pos}}
    t = open(os.path.join(base, "A/stat_final.txt")).read()
    area = {k: float(re.search(r"Chip area for module '[^']*\\" + m + r"': ([\d.]+)", t).group(1)) / 1e6
            for k, m in (("multipliers", "sram_mac"), ("combiner", "combiner"))}
    return {"area_mm2": area, "energy_uJ": {m: {"multipliers": e[m]["U_SMAC"], "combiner": e[m]["U_COMB"]} for m in "AB"},
            "offset_of_model_B": best, "correlation_of_cell_powers": corr}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--bank13", default="sky130_sram_128x13_wpr2")
    ap.add_argument("--bank8", default="sky130_sram_128x8_wpr4")
    root = ap.parse_args().root
    out = os.path.join(root, "reports/e36")
    P = lambda *x: os.path.join(out, *x)
    log = []

    def say(x=""):
        log.append(x)
        print(x)

    e95 = json.load(open(os.path.join(root, "reports/e9/e9_5/e9_5_summary.json")))
    pub = json.load(open(os.path.join(root, "reports/e10/e10_1s/e10_1_summary.json")))
    E8 = pub["system_read_pJ"]["r10"]["mean"]
    ST8 = pub["summary"]["r10"]["P_stop_uW"]
    b8, b13 = bank(root, ap.parse_args().bank8), bank(root, ap.parse_args().bank13)
    k = E8 / b8["read_pJ"]                               # both banks extracted with one tool version, scaled to E10.1
    E13, ST13 = b13["read_pJ"] * k, b13["static_uW"] * ST8 / b8["static_uW"]
    say("P2R-E36: the address map against a list of the protected weights, 130 nm, LeNet-5, 5 % protected")
    say(f"bank 128 x 8: {b8['size_um'][0]} x {b8['size_um'][1]} um, {b8['read_pJ']:.3f} pJ per read here, {E8:.3f} pJ in E10.1; "
        f"bank 128 x 13: {b13['size_um'][0]} x {b13['size_um'][1]} um = {b13['area_um2']:.0f} um2, {b13['read_pJ']:.3f} pJ here, "
        f"{E13:.3f} pJ scaled by {k:.4f}; reads correct {b8['reads_ok']} and {b13['reads_ok']}")
    abank = {"map": b8["area_um2"], "dmap": b8["area_um2"], "list": b13["area_um2"]}
    res = {"bank8": b8, "bank13": b13, "read13_scaled_pJ": E13, "area_mm2": {}, "energy_uJ": {"A": {}, "B": {}}}
    say("\narea (mm2)          SRAM banks  ROM macros  logic  total   (logic by block, um2)")
    for d in DESIGNS:
        lb = {b: stat_area(root, b) for b in BLOCKS[d]}
        r = {"sram": 25 * abank[d] / 1e6, "rom": MACROS[d] * ROM_UM2 / 1e6, "logic": sum(lb.values()) / 1e6, "blocks_um2": lb}
        r["total"] = r["sram"] + r["rom"] + r["logic"]
        res["area_mm2"][d] = r
        say(f"  {d:5s}             {r['sram']:.4f}      {r['rom']:.4f}      {r['logic']:.4f} {r['total']:.4f}   "
            + ", ".join(f"{b} {v:.0f}" for b, v in lb.items()))
    say("\nenergy per inference (uJ)   logic   SRAM reads  ROM     static  total")
    for m in "AB":
        drom = {"A": 0.10595, "B": 0.10685}[m]          # D_ROM of E9.5
        rd = {"A": 0.0894, "B": 0.0902}[m]               # reads alone (E9.5), the rest is static power
        for d in DESIGNS:
            x = {"logic": total(P("power", f"{d}_{m}_power.rpt")) * T_US,
                 "reads": READS[m] * (E13 if d == "list" else E8) * 1e-6,
                 "rom": rd * LOOKUPS[d] / LOOKUPS["map"] + (drom - rd) * MACROS[d] / 7,
                 "static": 25 * (ST13 if d == "list" else ST8) * T_US * 1e-6,
                 "input_nets_not_included": json.load(open(P("power", f"{d}_{m}_ports.json")))["sum_without_clock_uJ"]}
            x["total"] = x["logic"] + x["reads"] + x["rom"] + x["static"]
            x["blocks"] = {t.split()[4]: float(t.split()[3]) * T_US for t in open(P("power", f"{d}_{m}_blocks.rpt"))
                           if re.search(r" U_[A-Z]+$", t.rstrip())}
            res["energy_uJ"][m][d] = x
            say(f"  model {m} {d:5s}             {x['logic']:.3f}   {x['reads']:.3f}       {x['rom']:.3f}   {x['static']:.3f}   {x['total']:.3f}   "
                + ", ".join(f"{b} {v:.3f}" for b, v in x["blocks"].items()))
    say("\ncheck against the recorded blocks (uJ): " + "; ".join(
        f"model {m}: address map {total(P('power', f'block_amu9_top_{m}_power.rpt')) * T_US:.4f} (E9.4 {r1}), pool logic "
        f"{total(P('power', f'block_sram_pool_25bank_2c_{m}_power.rpt')) * T_US:.4f} (E10.2 {r2})"
        for m, r1, r2 in (("A", 3.9087, 2.3888), ("B", 3.9307, 2.2036))))
    A, L = res["area_mm2"], res["area_mm2"]["list"]
    say("\nlist against the maps")
    for d in ("map", "dmap"):
        say(f"  area {100 * (L['total'] / A[d]['total'] - 1):+.1f} % against {d}; energy " + ", ".join(
            f"{100 * (res['energy_uJ'][m]['list']['total'] / res['energy_uJ'][m][d]['total'] - 1):+.1f} % (model {m})" for m in "AB"))
    # crossing in the protected fraction: bank area linear in its words
    s8 = (A4K_UM2 - b8["area_um2"]) / (4096 - 128)
    s13 = s8 * 13 / 8
    X = {}
    for d in ("map", "dmap"):
        fixed = (A[d]["rom"] - L["rom"] + A[d]["logic"] - L["logic"]) * 1e6
        w = 128 + (fixed / 25 - (b13["area_um2"] - b8["area_um2"])) / (s13 - s8)
        X[d] = 25 * w / N_LENET
        say(f"  LeNet-5: the list becomes larger than {d} above {100 * X[d]:.1f} % (bank area per word {s8:.1f} and {s13:.1f} um2)")
    rom, sb = ROM_UM2 / (383 * 40), A4K_UM2 / 32768
    ent, grp = N_RESNET / 25, N_RESNET / 100
    dbit = ent * (25 + 22) - grp * (22 + 20)             # map: 22-bit address per entry; list: one address and four counts
    X["resnet50"] = dbit * rom / (5 * N_RESNET * sb)
    say(f"  ResNet-50, memories alone (ROM {rom:.3f}, SRAM {sb:.2f} um2 per bit): above {100 * X['resnet50']:.1f} %; at 50 % the list takes "
        f"{5 * 0.5 * N_RESNET * sb / 1e6:.0f} mm2 more SRAM and saves {dbit * rom / 1e6:.0f} mm2 of ROM, at 5 % {5 * 0.05 * N_RESNET * sb / 1e6:.0f} and "
        f"{dbit * rom / 1e6:.0f} mm2")
    # energy: linear in the protected reads through the two models
    for d in ("map", "dmap"):
        f = {}
        for q in (d, "list"):
            ea, eb = (res["energy_uJ"][m][q]["total"] for m in "AB")
            sl = (ea - eb) / (READS["A"] - READS["B"])
            f[q] = (ea - sl * READS["A"], sl)
        r = (f[d][0] - f["list"][0]) / (f["list"][1] - f[d][1]) if f["list"][1] > f[d][1] else math.inf
        X["energy_reads_" + d] = r
        say(f"  energy: {d} {f[d][0]:.2f} uJ + {1e6 * f[d][1]:.1f} pJ per protected read, list {f['list'][0]:.2f} uJ + {1e6 * f['list'][1]:.1f} pJ; "
            f"equal at {r:.0f} reads ({ALL_READS} are all reads of the network)")
    res["crossing"] = X
    # the exact path inside the digital periphery
    ex = exact_path(root)
    json.dump(ex, open(P("exact_path.json"), "w"), indent=1)
    say(f"\nexact path in the digital periphery: area {ex['area_mm2']['multipliers']:.4f} + {ex['area_mm2']['combiner']:.4f} mm2; numbers of model B shifted by "
        f"{ex['offset_of_model_B']} (correlation of the cell powers {ex['correlation_of_cell_powers']:.3f})")
    bl, ab = e95["fig7"]["blocks_mm2"], e95["fig7"]["as_built"]
    prot = bl["address_map"] + ab["sram_banked_mm2"] + sum(ex["area_mm2"].values())
    for n, t in (("compact", ab["total_compact_mm2"]), ("baseline", ab["total_baseline_mm2"])):
        say(f"  area of the protection {prot:.3f} of {t:.2f} mm2 ({n} converters): {100 * prot / t:.1f} %, added {100 * prot / (t - prot):.0f} %")
    res["shares"] = {}
    for m in "AB":
        e = e95["energy"][m]
        x = sum(ex["energy_uJ"][m].values())
        p, t = e["B_uJ"] + e["D_uJ"] + x, e["total_AD_uJ"]
        hold = total(P("power", f"combiner_hold_{m}_power.rpt")) * T_US
        old = total(P("power", f"combiner_{m}_power.rpt")) * T_US
        t2 = t - ex["energy_uJ"][m]["combiner"] + hold
        p2 = p - ex["energy_uJ"][m]["combiner"] + hold
        res["shares"][m] = {"protection_uJ": p, "total_uJ": t, "share": p / t, "added": p / (t - p), "combiner_uJ": old, "combiner_hold_uJ": hold,
                            "share_with_hold": p2 / t2}
        say(f"  model {m}: multipliers {ex['energy_uJ'][m]['multipliers']:.3f}, combiner {ex['energy_uJ'][m]['combiner']:.3f} uJ; protection {p:.2f} of {t:.2f} uJ, "
            f"{100 * p / t:.1f} %, added {100 * p / (t - p):.0f} %; combiner alone {old:.3f}, with a hold register {hold:.3f} uJ, the share then {100 * p2 / t2:.1f} %")
    json.dump(res, open(P("e36_summary.json"), "w"), indent=1)
    open(P("e36_summary.txt"), "w").write("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
