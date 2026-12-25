#!/usr/bin/env python3
"""P2R-E39 tools: the ROM macros of the address map with the contents of other allocations.

The map is mask-programmed: another allocation keeps the size and the pins of the seven macros and changes their stored
bits. What the bits change is the lowest level that the bitline of a one cell reaches while its neighbours discharge. E9.2
read every row of the 14 macros of la5 after layout and kept that level for every one cell.

  bins      the seven macros of an allocation as files for the ROM compiler (5 bytes per word, high byte first)
  rank      a linear fit of the level of the one cells with two discharging neighbours to the data of E9.2, checked on
            macros that it has not seen; its lowest value in every macro of every allocation; two macros that I simulate
            after layout with their four lowest rows (scripts/e39/e39_rom.sh): the lowest of all, and the lowest of un5
            and rnd5
  result    the rule of E9.2 on the simulated reads: lowest bitline of a one cell and highest of a zero cell against the
            switching level (reports/e9_rom/e9_2/vm/vm.txt), the right row and word selected, the words right
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "e8", "rom_margin"))
import e8_4_rom_bench as B  # noqa: E402

E92 = "reports/e9_rom/e9_2"
WB, WPR, ROWS, MACROS, WORDS = 5, 8, 48, 7, 384
COLS = WB * 8 * WPR
FINAL = ["none", "la5", "un5", "rnd5", "chan", "conv", "each", "eight"]
RULE = 0.10


def image(path):
    data = b"".join(int(x, 16).to_bytes(WB, "big") for x in open(path).read().split())
    assert len(data) == MACROS * WORDS * WB
    return [data[k * WORDS * WB:(k + 1) * WORDS * WB] for k in range(MACROS)]


def bits(data):
    bm = np.array(B.bitmap(data, WB, WPR, COLS))
    assert bm.shape == (ROWS, COLS)
    return bm


def cells(bm):
    """the one cells below row 0 whose two neighbours in the row are zero cells, and what the fit takes of each"""
    z = 1 - np.pad(bm, ((0, 0), (2, 2)), constant_values=1)          # 1 = zero cell; outside the array there is none
    out, where = [], []
    for r in range(1, ROWS):
        for c in np.flatnonzero((bm[r] == 1) & (z[r, 1:-3] == 1) & (z[r, 3:-1] == 1)):
            above = bm[:r, c]
            run = int(np.argmax(above[::-1] == 1)) if above.any() else r
            zeros, second = int((above == 0).sum()), int(z[r, c] + z[r, c + 4])
            sides = int(z[:r, c + 1].sum() + z[:r, c + 3].sum())       # zero cells above the read row in the two neighbours
            out.append([1, r, run, zeros, second, int(z[r].sum()), sides, r * second])
            where.append((r, int(c)))
    return np.array(out, float).reshape(-1, 8), where


def measured():
    X, Y, G = [], [], []
    for M in "AB":
        for k in range(MACROS):
            n = f"e9rom_{M}_40x2688_w8_r48k{k}"
            bm = bits(open(f"{E92}/bins/{n}.bin", "rb").read())
            r = json.load(open(f"{E92}/{n}/tt_cs/result.json"))
            level = {(cy["row"], int(c)): v for cy, x in zip(r["meta"]["cycles"], r["cycles"]) if cy["kind"] == "read" and cy["row"] > 0
                     for c, v in (x.get("bl1_by_col") or {}).items()}
            f, w = cells(bm)
            keep = [i for i, p in enumerate(w) if p in level]
            X.append(f[keep])
            Y += [level[w[i]] for i in keep]
            G += [f"{M}{k}"] * len(keep)
    return np.vstack(X), np.array(Y), np.array(G)


def switching():
    return {x.split()[0]: float(x.split()[1]) for x in open(f"{E92}/vm/vm.txt")}


def cmd_bins(a):
    for k, d in enumerate(image(f"{a.contents}/map_{a.model}_{a.alloc}.hex")):
        open(f"{a.out}/e39rom_{a.model}_{a.alloc}_k{k}.bin", "wb").write(d)


def cmd_rank(a):
    X, Y, G = measured()
    fit = lambda s: np.linalg.lstsq(X[s], Y[s], rcond=None)[0]
    err, low = np.zeros(len(Y)), []
    for g in np.unique(G):
        s = G == g
        p = X[s] @ fit(~s)
        err[s] = Y[s] - p
        low.append(Y[s].min() - p.min())
    c, vm = fit(np.ones(len(Y), bool)), switching()["tt:25:1.80"]
    print(f"levels of E9.2 at tt, 25 C, 1.80 V: {len(Y)} one cells with two discharging neighbours, {Y.min():.3f} to {Y.max():.3f} V; switching level {vm:.3f} V")
    print(f"fit, macros left out one at a time: standard error {1e3 * err.std():.0f} mV, r^2 {1 - (err ** 2).sum() / ((Y - Y.mean()) ** 2).sum():.2f}; "
          f"lowest level of a macro, simulated minus fitted: {1e3 * min(low):+.0f} to {1e3 * max(low):+.0f} mV")
    print("lowest fitted level (V) of every macro; number of one cells with two discharging neighbours in all seven")
    best = []
    for M in "AB":
        for al in FINAL:
            v, n = [], 0
            for k, d in enumerate(image(f"{a.contents}/map_{M}_{al}.hex")):
                f, w = cells(bits(d))
                n += len(w)
                p = f @ c if len(w) else np.array([np.inf])
                v.append(p.min())
                if al != "la5" and len(w):
                    rows = {}
                    for q, (r, col) in sorted(zip(p, w)):
                        rows.setdefault(r, (q, col))
                    pick = sorted(rows.items(), key=lambda x: x[1][0])[:4]
                    best.append((p.min(), M, al, k, [r * WPR + x[1] % WPR for r, x in pick]))
            print(f"  model {M}, {al:5s} " + " ".join("  -  " if np.isinf(x) else f"{x:.3f}" for x in v) + f"  {n:6d}")
    out = []
    for group in (FINAL, ("un5", "rnd5")):
        q, M, al, k, ad = min(x for x in best if x[2] in group)
        out.append(f"{M} {al} {k} {','.join(map(str, ad))}")
        print(f"simulated after layout: model {M}, {al}, macro {k}, fitted {q:.3f} V, {q - vm:+.3f} V over the switching level; words {ad}")
    open(a.pick, "w").write("\n".join(out) + "\n")


def cmd_result(a):
    vm = switching()
    ok = True
    for d in a.dirs:
        r, n = json.load(open(f"{d}/result.json")), os.path.basename(os.path.dirname(os.path.abspath(d)))
        cond = open(f"{d}/cond").read().strip()
        rd = [(cy, x) for cy, x in zip(r["meta"]["cycles"], r["cycles"]) if cy["kind"] == "read"]
        tgt = [x for cy, x in rd if cy["row"] > 0]
        assert all(x.get("complete") for _, x in rd), f"{d}: not finished"
        low, high = min(x["bl1_min_V"] for x in tgt), max(x["bl0_max_V"] for _, x in rd if x.get("bl0_max_V") is not None)
        right, acc = sum(bool(x["ok"]) for _, x in rd), max(x.get("t_access_ns") or 0 for _, x in rd)
        chosen = all(x.get("selection_ok") for _, x in rd)
        good = chosen and (cond not in vm or low - vm[cond] >= RULE and high <= vm[cond] - RULE) and (right == len(rd) or cond == "fs:-40:1.60")
        ok &= good
        m = f"one cells at least {low:.3f} V, {low - vm[cond]:+.3f} V over the switching level; zero cells at most {high:.3f} V; " if cond in vm else ""
        o = "bitlines only, as in E9.2" if cond == "fs:-40:1.60" else f"{right} of {len(rd)} words right, access at most {acc:.2f} ns"      # the column multiplexer passes no full level there
        print(f"{n} {cond}, {r['meta']['cload_fF']:.0f} fF: {m}{o}: {'ok' if good else 'BELOW THE RULE'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("bins"); p.add_argument("--contents", required=True); p.add_argument("--model", required=True); p.add_argument("--alloc", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("rank"); p.add_argument("--contents", required=True); p.add_argument("--pick", required=True)
    p = sub.add_parser("result"); p.add_argument("dirs", nargs="+")
    a = ap.parse_args()
    {"bins": cmd_bins, "rank": cmd_rank, "result": cmd_result}[a.cmd](a)
