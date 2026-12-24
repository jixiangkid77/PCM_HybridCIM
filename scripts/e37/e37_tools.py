#!/usr/bin/env python3
"""P2R-E37 tools: the exact path on eight banks, for the map and for the list, at 5 % and at 20 % of the weights.

  alloc     the allocation of a budget: the protected weights of every layer
  tables    ROM images (map words of E9.1, list pointers) and the contents of the eight banks with 8-bit words (map)
            and 13-bit words (list); at 5 % the map image must be the image of E9.1
  decode    ROM images and banks read back as the hardware does, against the allocation
  stim      stimulus and expected results of the stand-alone bench (rtl/e37/tb/tb_e37_path.v) from the traces of a
            full inference recorded by E36: start, activations, lane-0 address, and the PCM partial sum of the allocation

The budgets follow the layer-aware rule of the protection ratios in data/source_models: every layer gets a share of the
budget in proportion to its sensitivity, and what exceeds a full layer is shared again among the others. The ratios at
5 % give the sensitivities of the layers that are not full, up to a common factor. Within a layer the weights of
largest magnitude are protected (scripts/data/03_split_protected.py).
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "e36"))
from e36_tools import LAYERS, K, image, rdhex  # noqa: E402

NB = 8
ONES = (1 << 40) - 1
RATIOS = {"A": "LayerAware_Ratios.json", "B": "LayerAware_Ratios_B.json"}


def s8(x):
    return x - 256 if x > 127 else x


def ratios(root, M, budget):
    r = json.load(open(os.path.join(root, "data/source_models", RATIOS[M])))
    r = {n: r[n + ".weight"] for n, _, _ in LAYERS}
    if budget == 5:
        return r
    size = {n: k for n, k, _ in LAYERS}
    left, full = budget / 100 * sum(size.values()), {n for n in r if r[n] >= 1.0}
    left -= sum(size[n] for n in full)
    while True:                                                    # shares in proportion to the protected counts at 5 %
        act = [n for n in r if n not in full]
        c = left / sum(r[n] * size[n] for n in act)
        over = [n for n in act if c * r[n] >= 1.0]
        if not over:
            return {n: 1.0 if n in full else c * r[n] for n in r}
        for n in over:
            full.add(n)
            left -= size[n]


def protected(root, M, budget):
    """per layer: the set of protected weight indices"""
    d = os.path.join(root, "data", f"rtl_inputs_{M}")
    out = {}
    rr = ratios(root, M, budget)
    for name, n, _ in LAYERS:
        given = set(rdhex(os.path.join(d, f"idx_{name}_sram.hex")))
        w = [abs(s8(x)) for x in rdhex(os.path.join(d, f"weights_{name}.hex"))]
        k = int(round(rr[name] * n))
        order = sorted(range(n), key=lambda i: (-w[i], i))         # stable: the lower index first among equal magnitudes
        mine = set(order[:k])
        if budget == 5:
            assert mine == given, f"model {M}, {name}: the rule does not give the stored split"
        out[name] = mine
    return out


def entries(root, M, prot):
    """entry by entry in ROM order: [(lane, weight)] of the protected weights, and all weights of the entry"""
    d = os.path.join(root, "data", f"rtl_inputs_{M}")
    out = []
    for li, (name, n, fi) in enumerate(LAYERS):
        w = rdhex(os.path.join(d, f"weights_{name}.hex"))
        for o in range(n // fi):
            for c in range(math.ceil(fi / K)):
                ix = [o * fi + K * c + k for k in range(min(K, fi - K * c))]
                out.append((li, [(k, w[i]) for k, i in enumerate(ix) if i in prot[name]], [w[i] for i in ix]))
    return out


def cmd_alloc(a):
    for M in "AB":
        p = protected(a.root, M, a.budget)
        print(f"model {M}, {a.budget} %: {sum(map(len, p.values()))} of {sum(n for _, n, _ in LAYERS)} weights; "
              + ", ".join(f"{n} {len(p[n])} ({100 * len(p[n]) / k:.1f} %)" for n, k, _ in LAYERS))


def cmd_tables(a):
    for M in "AB":
        prot = protected(a.root, M, a.budget)
        ent = entries(a.root, M, prot)
        slot, cnt, base, start, words, lay = 0, 0, [], [], [], -1
        items = []
        for li, p, _ in ent:
            if li != lay:
                lay, cnt = li, 0
                base.append(slot)
            start.append(slot)
            words.append((cnt << 25) | sum(1 << k for k, _ in p))
            items += [(k << 8) | w for k, w in p]
            slot, cnt = slot + len(p), cnt + len(p)
        lw = []
        for i in range(0, len(ent), 4):
            v = start[i] << 20
            for k in range(4):
                v |= (len(ent[i + k][1]) if i + k < len(ent) else 0) << (5 * k)
            lw.append(v)
        t = f"{M}_{a.budget}"
        image(os.path.join(a.out, f"map_{t}.hex"), words, 7)
        image(os.path.join(a.out, f"ptr_{t}.hex"), lw, 2)
        depth = math.ceil(slot / NB)
        for b in range(NB):
            it = items[b::NB]
            open(os.path.join(a.out, f"bank8_{t}_{b}.hex"), "w").write("\n".join(f"{x & 255:02x}" for x in it) + "\n")
            open(os.path.join(a.out, f"bank13_{t}_{b}.hex"), "w").write("\n".join(f"{x:04x}" for x in it) + "\n")
        open(os.path.join(a.out, f"base_{t}.hex"), "w").write("\n".join(f"{x:04x}" for x in base) + "\n")
        place = "".join(str(int(i in prot[n])) for n, k, _ in LAYERS for i in range(k))      # 1 = protected, all layers in order
        open(os.path.join(a.out, f"place_{t}.hex"), "w").write("\n".join(" ".join(place[i:i + 64]) for i in range(0, len(place), 64)) + "\n")
        same = ""
        if a.budget == 5:
            ref = rdhex(os.path.join(a.root, "reports/e9/e9_1/tables", f"e9rom_{M}.hex"))
            mine = rdhex(os.path.join(a.out, f"map_{t}.hex"))
            assert mine == ref, "the map image differs from that of E9.1"
            same = "; the map image is that of E9.1"
        rows = [(start[i] % NB + len(e[1]) + NB - 1) // NB if e[1] else 0 for i, e in enumerate(ent)]
        print(f"model {M}, {a.budget} %: {slot} protected weights in {NB} banks of {depth} words, largest count {max(w >> 25 for w in words)}, "
              f"entries by rows read {[rows.count(i) for i in range(5)]}{same}")


def cmd_decode(a):
    for M in "AB":
        ent, t = entries(a.root, M, protected(a.root, M, a.budget)), f"{M}_{a.budget}"
        base = rdhex(os.path.join(a.out, f"base_{t}.hex"))
        rm, rp = rdhex(os.path.join(a.out, f"map_{t}.hex")), rdhex(os.path.join(a.out, f"ptr_{t}.hex"))
        b8, b13 = ([rdhex(os.path.join(a.out, f"{x}_{t}_{b}.hex")) for b in range(NB)] for x in ("bank8", "bank13"))
        bad = [0, 0]
        for e, (li, p, _) in enumerate(ent):
            v = ONES ^ rm[e // 383 * 384 + e % 383]
            s, got = base[li] + (v >> 25), []
            for k in range(K):
                if (v >> k) & 1:
                    got.append((k, b8[s % NB][s // NB]))
                    s += 1
            bad[0] += got != p
            v = ONES ^ rp[(e // 4) // 383 * 384 + (e // 4) % 383]
            c = [(v >> (5 * k)) & 31 for k in range(4)]
            s = (v >> 20) + sum(c[:e % 4])
            it = [b13[x % NB][x // NB] for x in range(s, s + c[e % 4])]
            bad[1] += [(x >> 8, x & 255) for x in it] != p
        print(f"model {M}, {a.budget} %: {len(ent)} entries, {sum(len(p) for _, p, _ in ent)} protected weights; "
              f"entries that differ: map {bad[0]}, list {bad[1]}")


def entry_of(layer, a0):
    first = [0, 6, 102, 2022, 2442][layer]
    fi = LAYERS[layer][2]
    if layer < 2:
        return first + a0 // K
    return first + a0 // fi * math.ceil(fi / K) + a0 % fi // K


def cmd_stim(a):
    M = a.model
    ent = entries(a.root, M, protected(a.root, M, a.budget))
    res = [int(x.split()[1], 16) for x in open(a.results)]          # results of the accelerator, in order
    ev, go, reads, rows = {}, [], 0, 0
    slot, s0 = 0, []
    for _, p, _ in ent:
        s0.append(slot)
        slot += len(p)
    for x in open(a.trace):
        t = x.split()
        c, a0 = int(t[0]), int(t[5][-4:], 16)
        ev[c] = [t[1], t[2], t[3], t[4], t[5][-4:]]
        if t[2] == "1":
            v = [s8(int(t[4][2 * (24 - k):2 * (24 - k) + 2], 16)) for k in range(K)]
            e = entry_of(int(t[3]), a0)
            p, w = ent[e][1], ent[e][2]
            ex = sum(v[k] * s8(q) for k, q in p)
            go.append((c, ex, sum(v[k] * s8(q) for k, q in enumerate(w))))
            reads += len(p)
            rows += (s0[e] % NB + len(p) + NB - 1) // NB if p else 0
    assert len(go) == len(res) == 16684
    wrong = sum((g[2] & 0xFFFFFF) != r for g, r in zip(go, res))    # the crossbar model is exact here
    if a.budget == 5:
        ref = [int(x.split()[1], 16) for x in open(a.sums)]
        assert [g[1] & 0xFFFFFF for g in go] == ref, "the exact sums differ from those of the accelerator"
    pcm = {}
    for (c, ex, tot) in go:
        pcm[c + 9] = (1, (tot - ex) & 0xFFFFFF)
    cur, last, n = ["0", "0", "0", "0" * 50, "0" * 4], None, 0
    keep = 0
    with open(a.out + "_in.txt", "w") as fo:
        for c in sorted(set(ev) | set(pcm) | {x + 1 for x in pcm}):
            cur = ev.get(c, cur)
            pv = 1 if c in pcm else 0
            keep = pcm[c][1] if pv else keep
            line = f"{cur[0]} {cur[1]} {cur[2]} {cur[3]} {cur[4]} {pv} {keep:06x}"
            if line != last:
                fo.write(f"{c} {line}\n")
                n += 1
            last = line
    with open(a.out + "_res.txt", "w") as fo:
        for g, r in zip(go, res):
            fo.write(f"{g[0] + 10} {r:06x}\n")
    print(f"model {M}, {a.budget} %: {n} input changes, {len(go)} steps, {reads} protected reads in {rows} rows; "
          f"products of all weights against the results of the accelerator: {wrong} differ")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for c in ("alloc", "tables", "decode", "stim"):
        p = sp.add_parser(c)
        p.add_argument("--root", default=".")
        p.add_argument("--budget", type=int, default=5)
        if c in ("tables", "decode"):
            p.add_argument("--out", required=True)
        if c == "stim":
            for x in ("model", "trace", "sums", "results", "out"):
                p.add_argument("--" + x, required=True)
    a = ap.parse_args()
    {"alloc": cmd_alloc, "tables": cmd_tables, "decode": cmd_decode, "stim": cmd_stim}[a.cmd](a)


if __name__ == "__main__":
    main()
