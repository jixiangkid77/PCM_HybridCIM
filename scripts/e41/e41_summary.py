#!/usr/bin/env python3
"""P2R-E41: one summary of the exact path for wider arrays, from the reports of e41_run.sh.

Area      logic before placement (syn/*.stat), hierarchical, with the products of eight or four banks.
Timing    worst slack at ss, -40 C, 1.60 V and 10 ns with the cycles that the RTL gives every path (syn/*.timing).
Energy    logic per step = power x time / steps (power/, logs/energy_*).
Against all weights digital, both with the same kind of memory, for the store that a converter serves:
  dense8    banks of 8-bit words, up to 1,600 words deep
  dense64   words of 64 bits, up to 1,600 words
  fast64    words of 64 bits, up to 128 words
Area and energy per read come from the laid-out banks of 128, 400 and 1,600 words with 8 and 13 bits (reports/e36, reports/e37):
linear in the bits, linear in the words between the depths, never below 128 words. The words of 64 bits are extrapolations.
The path reads every word that holds a weight of the step, at a random place in it. The map is charged with a read of all its words
for every step, at most. The array and its converter are in neither side; the crossbar model of E7 gives 0.63 pJ per multiply-accumulate at
22 nm and 17.7 times as much at 130 nm (reports/e7_neurosim).
"""
import json, os, re

R = "reports/e41"
BANK = {128: ((36152.0, 43400.4), (13.203, 16.271)), 400: ((58996.7, 74483.0), (19.355, 26.553)), 1600: ((137000.8, 184530.0), (44.638, 64.987))}   # um2, pJ at 8 and 13 bits
KIND = {"dense8": (8, 1600), "dense64": (64, 1600), "fast64": (64, 128)}
MAC22 = 0.63                                            # pJ, crossbar and converter at 22 nm
MAC130 = MAC22 * 2.32708e6 / 131429                     # the same model at 130 nm: reports/e7_neurosim/result_*.log
E37 = json.load(open("reports/e37/e37_summary.json"))
A_ROM_BIT = E37["fixed_mm2"]["rom"] * 1e6 / (-(-61470 // 25) * 40)      # um2: seven macros for 61,470 weights, 25 to a word of 40 bits
ROM_PJ = 35.5                                           # one read of 40 bits: reports/e38

def bank(words, bits, i):
    """area (i = 0) or energy per read (1) of a bank"""
    v = {d: x[i][0] + (bits - 8) * (x[i][1] - x[i][0]) / 5 for d, x in BANK.items()}
    w = max(words, 128)
    lo, hi = (128, 400) if w <= 400 else (400, 1600)
    return v[lo] + (w - lo) * (v[hi] - v[lo]) / (hi - lo)

def store(total, M, kind):
    """area of a store of `total` bytes behind M multipliers, and the energy of one read"""
    bits, cap = KIND[kind]
    banks = M * 8 // bits if M * 8 >= bits else 1
    words = -(-total // (banks * bits // 8)); n = -(-words // cap); deep = -(-words // n)
    return banks * n * bank(deep, bits, 0), bank(deep, bits, 1)

def stat(name, top):
    t = open(f"{R}/syn/{name}.stat").read()
    return float(re.findall(r"Chip area for (?:top )?module '\\" + top + r"': ([\d.]+)", t)[-1])

DOT = {8: stat("dot8", "e41_dot8"), 4: stat("dot4", "e41_dot4")}

def logic(name):
    K, M = map(int, re.match(r"\w+?_k(\d+)_m(\d+)", name).groups())
    own = stat(name, "e41_full" if name.startswith("full") else "e41_exact")
    return K, M, own, (M // 8) * DOT[8] if M >= 8 else DOT[4]

def delays(name):
    out = {}
    for blk in open(f"{R}/syn/{name}.timing").read().split("corner ")[1:]:
        c = out[blk.split()[0]] = {m[0].strip(): [float(m[1]), int(m[2])] for m in re.findall(r"^path (.+?)\s+([\d.]+) ns of\s+(\d+)", blk, re.M)}
        c["worst slack"] = float(re.search(r"worst slack (-?[\d.]+)", blk).group(1))
    return out

def energy(name):
    f = f"{R}/logs/energy_{name}.log"; out = {}
    if not os.path.exists(f): return out
    cur = None
    for l in open(f):
        m = re.match(r"(\w+) K = \d+, M = \d+: (\d+) steps, (\d+) protected", l)
        if m: cur = {"dist": m[1], "steps": int(m[2]), "n": int(m[3]) / int(m[2])}
        m = re.match(r"E41: (\d+) steps in (\d+) cycles, (\d+) words read, (\d+) wrong", l)
        if m: cur.update(cycles=int(m[2]), words=int(m[3]) / int(m[1]), wrong=int(m[4]))
        if l.startswith("RESULT"): cur["pass"] = "PASS" in l
        m = re.search(r" Total\s+\S+\s+\S+\s+\S+\s+(\S+).*unannotated (\d+)", l)
        if m: cur.update(mW=float(m[1]) * 1e3, unannotated=int(m[2])); cur["logic_pJ"] = float(m[1]) * cur["cycles"] * 1e4 / cur["steps"]; out[cur["dist"]] = cur
    return out

names = sorted((f[:-5] for f in os.listdir(f"{R}/syn") if f.endswith(".stat") and f[0] in "pf"), key=lambda s: (logic(s)[0], s[0] != "f", logic(s)[1], s))
B = json.load(open(f"{R}/e41_banks.json")); txt = []; res = {"logic": {}, "against": {}}
say = lambda s="": (print(s), txt.append(s))
say("P2R-E41: the exact path for arrays of 25, 64, 128 and 256 rows, one output per conversion of nine cycles, 130 nm\n")
for f, what in (("rtl", "rtl"), ("control", "control")):
    p = f"{R}/logs/{f}.txt"
    if os.path.exists(p):
        t = open(p).read()
        if f == "rtl":
            say(f"rtl: {t.count('RESULT: PASS')} of {t.count('RESULT:')} benches pass, {sum(int(x) for x in re.findall(r': (\d+) steps', t)):,} steps, {sum(int(x) for x in re.findall(r'(\d+) wrong', t))} wrong")
        else: say(f"control: {t.strip().splitlines()[-1]}")
say("\nlogic before placement (um2); longest paths at ss, -40 C, 1.60 V (ns) and the time they have; worst slack at 10 ns")
say(f"{'':28s}{'banks':>6s}{'rest':>10s}{'products':>10s}{'total':>10s}{'to bank':>13s}{'lanes':>13s}{'row':>13s}{'products':>13s}{'groups':>13s}{'slack':>8s}")
for n in names:
    K, M, own, dot = logic(n); d = delays(n)["ss_n40C_1v60"]
    res["logic"][n] = {"K": K, "M": M, "rest_um2": own, "products_um2": dot, "total_um2": own + dot, "timing": delays(n), "energy": energy(n)}
    g = lambda k: f"{d[k][0]:8.2f} /{d[k][1]:3d}" if k in d else " " * 13
    say(f"{n:28s}{M:6d}{own:10.0f}{dot:10.0f}{own + dot:10.0f}" + "".join(g(k).rjust(13) for k in ("first place and lanes to bank", "lanes to activation", "row to activation", "product, to group or sum", "groups to sum")) + f"{d['worst slack']:8.2f}")
say("\nenergy of the logic per step at tt (pJ), weights read per step, cycles per step")
for n in names:
    for k, e in res["logic"][n]["energy"].items():
        assert e["pass"] and e["wrong"] == 0 and e["unannotated"] == 0, (n, k)
        say(f"{n:28s}{k:8s}{e['logic_pJ']:9.1f}{e['words']:9.2f}{e['cycles'] / e['steps']:9.2f}")
CFG = ((25, 8, "path_k25_m8_net", "full_k25_m8", "path_k25_m4_net_early"), (64, 16, "path_k64_m16_net_gaps", "full_k64_m16", "path_k64_m8_net_early"),
       (128, 32, "path_k128_m32_net_gaps", "full_k128_m32", "path_k128_m16_net_early"), (256, 64, "path_k256_m64_net_gaps", "full_k256_m64", "path_k256_m32_net_early"))
stat40 = json.load(open("reports/e40/e40_stat.json"))
tot = {name: v["total_um2"] for name, v in res["logic"].items()}

def words_read(al, K, per, stat40=stat40):
    """words of `per` bytes that a step reads on average, its first weight at a random place in a word"""
    s = w = 0.0
    for p, h in stat40["count"][al][str(K)].items():
        u = stat40["layers"][p]["uses"]
        for n, c in h.items():
            n = int(n); w += c * u
            if n: s += c * u * sum(-(-(o + n) // per) for o in range(per)) / per
    return s / w

def map_bits(K):
    return K + 15 + (K.bit_length() if K >= 128 else 0)     # lanes, place of the first weight, from 128 rows on also the number

res["two_units"], res["even"] = {}, {}
say("\none path without a limit, against a unit for whole layers and a path with half the banks that share the products (logic, um2)")
for K, M, p, f, half in CFG:
    two = res["logic"][f]["rest_um2"] + res["logic"][half]["rest_um2"] + res["logic"][p]["products_um2"]
    a, b = res["logic"][p]["energy"].get("all"), res["logic"][f]["energy"].get("full")
    res["two_units"][K] = {"one_um2": tot[p], "two_um2": two, "all_protected_pJ": a and a["logic_pJ"], "digital_pJ": b and b["logic_pJ"]}
    say(f"K = {K:3d}: {tot[p]:8.0f} and {two:8.0f}, {100 * (two / tot[p] - 1):+.1f} %" + (f"; a step with every weight protected takes {a['logic_pJ']:.0f} pJ in the logic of the path, {b['logic_pJ']:.0f} pJ in the unit" if a and b else ""))

say("\nweights per converter from which on path, map and store take less area than all weights digital")
for K, M, p, f, _ in CFG:
    e = {}
    for kind in KIND:
        for al in ("la5", "gm10", "la20"):
            q = stat40["count"][al][str(K)]; sh = B["alloc"][al]["weights"]; C = K
            area = lambda C: (tot[p] + C / K * map_bits(K) * A_ROM_BIT + store(-(-sh * C // 1), M, kind)[0], tot[f] + store(C, M, kind)[0])
            while area(C)[0] > area(C)[1] and C < 10 ** 7: C += max(K, K * int(C / K / 50))
            e[f"{kind}/{al}"] = C if C < 10 ** 7 else None
    res["even"][K] = e
    say(f"K = {K:3d}: " + ", ".join(f"{k} {v:,} ({v / K:.0f} outputs)" if v else f"{k} never" for k, v in e.items()))

say("\nper conversion, with a store of 1,600 weights for every bank of the digital side: energy (pJ) and area (mm2)")
for K, M, p, f, _ in CFG:
    lp, lf = res["logic"][p], res["logic"][f]
    if "full" not in lf["energy"]: continue
    C = 1600 * M; rom = -(-map_bits(K) // 40) * ROM_PJ
    say(f"K = {K}, {C:,} weights in {C // K} outputs; map at most {rom:.0f} pJ")
    q0 = B["alloc"]["la5"]; used = q0["T9"][str(K)]["mean"] / q0["reads"]
    arr = (used * MAC22, used * MAC130)
    for kind in KIND:
        per = KIND[kind][0] // 8; row = []
        a_d, r_d = store(C, M, kind); e_d = used * (lf["energy"]["full"]["logic_pJ"] / K + r_d / per); a_d += lf["total_um2"]
        for al in ("la5", "gm5", "mx5", "gm10", "gm20", "la20"):
            e = lp["energy"].get(al)
            if not e: continue
            a_s, r_s = store(-(-B["alloc"][al]["weights"] * C // 1), M, kind)
            E = e["logic_pJ"] + rom + words_read(al, K, per) * r_s; A_ = lp["total_um2"] + a_s + C / K * map_bits(K) * A_ROM_BIT
            res["against"][f"{K}/{kind}/{al}"] = {"path_pJ": E, "path_mm2": A_ / 1e6}
            row.append(f"{al} {E:.0f} / {A_ / 1e6:.2f}")
        res["against"][f"{K}/{kind}/digital"] = {"pJ": e_d, "mm2": a_d / 1e6, "weights": used, "array_22nm_pJ": arr[0], "array_130nm_pJ": arr[1]}
        say(f"  {kind:8s} digital {e_d:6.0f} / {a_d / 1e6:5.2f}   path " + ", ".join(row))
    say(f"  array and converter for {used:.1f} weights: {arr[0]:.0f} pJ at 22 nm, {arr[1]:.0f} pJ at 130 nm")
LAW = "reports/e42_1/e42_1_stat.json"
if os.path.exists(f"{R}/logs/energy_path_k25_m8_net_law.log"):
    law, BL, res["law"] = json.load(open(LAW)), json.load(open(f"{R}/e41_banks_law.json"))["alloc"], {}
    say("\nplacements of the drift law (E42.1), the same circuits and memories: energy per conversion (pJ), and against the layer-aware allocation of as many weights")
    for K, M, p, f, _ in CFG:
        en = energy(p + "_law") if os.path.exists(f"{R}/logs/energy_{p}_law.log") else {}
        old, rom, C = res["logic"][p]["energy"], -(-map_bits(K) // 40) * ROM_PJ, 1600 * M
        for kind in KIND if en else ():
            per, row = KIND[kind][0] // 8, []
            for al in ("hb5", "hr5", "la10", "hb10", "hr10", "hb20", "hr20"):
                assert en[al]["pass"] and en[al]["wrong"] == 0 and en[al]["unannotated"] == 0, (p, al)
                E = en[al]["logic_pJ"] + rom + words_read(al, K, per, law) * store(-(-BL[al]["weights"] * C // 1), M, kind)[1]
                res["law"][f"{K}/{kind}/{al}"] = {"path_pJ": E, "logic_pJ": en[al]["logic_pJ"], "words": en[al]["words"]}
                la, gm = ((res["law"] if f"{x}{al[2:]}" == "la10" else res["against"]).get(f"{K}/{kind}/{x}{al[2:]}", {}).get("path_pJ") for x in ("la", "gm"))
                row.append(f"{al} {E:.0f}" + (f" ({100 * (E / la - 1):+.0f} % against la{al[2:]}" + (f", {100 * (E / gm - 1):+.0f} % gm{al[2:]})" if gm else ")") if la and al[:2] == "hr" else ""))
            say(f"  K = {K:3d} {kind:8s} " + ", ".join(row))
    say("with the array and converter at 130 nm on both sides: energy of the conversion against the layer-aware allocation of as many weights (%), mean number of weights of ResNet-50")
    for K, M, p, f, _ in CFG:
        for kind in KIND if f"{K}/dense8/hr5" in res["law"] else ():
            x, get = res["against"][f"{K}/{kind}/digital"]["array_130nm_pJ"], lambda al: res["law" if f"{K}/{kind}/{al}" in res["law"] else "against"][f"{K}/{kind}/{al}"]["path_pJ"]
            res["law"][f"{K}/{kind}/with_array"] = {b: 100 * ((get(f"hr{b}") + x) / (get(f"la{b}") + x) - 1) for b in (5, 10, 20)}
            say(f"  K = {K:3d} {kind:8s} array and converter {x:.0f} pJ: " + ", ".join(f"hr{b} {v:+.0f}" for b, v in res["law"][f"{K}/{kind}/with_array"].items()))
json.dump(res, open(f"{R}/e41_summary.json", "w"), indent=1); open(f"{R}/e41_summary.txt", "w").write("\n".join(txt) + "\n")
