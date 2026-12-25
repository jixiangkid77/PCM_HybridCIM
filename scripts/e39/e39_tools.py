#!/usr/bin/env python3
"""P2R-E39 tools: the final protection path with other allocations of the protected weights.

  alloc     the protected weights of every allocation, per layer
  tables    for one allocation: ROM image of the address map, contents of the eight banks, first places of the layers,
            configuration words of the accelerator, cells of the crossbar (0 = vacated), place of every protected weight
  decode    ROM image and banks read back as the hardware does, against the allocation
  stim      stimulus and expected results of the stand-alone bench (rtl/e37/tb/tb_e37_path.v) from the traces of E36
  steps     steps of an inference by the number of bank rows that they read, for every allocation
  wide      the sources of the path and its benches with wider fields, for allocations that the final circuit cannot hold

Allocations. In a layer the weights of largest magnitude are taken, unless stated otherwise.
  none      no protected weight
  la5       the layer-aware allocation at 5 % (that of E37 and E38)
  un5       5 % of every layer
  rnd5      as many weights as un5 at random places of the network
  chan      whole input channels, the largest by L1 norm: 1 of 1, 1 of 6, 20 of 400, 1 of 120 and 4 of 84 channels
  conv      both convolutional layers in full, nothing else
  each      corner case: the largest weight of every entry of the map, then the largest of the others up to 3,200 places
  eight     corner case: the last eight neurons of fc1 in full, 3,200 weights
  la20, un20, la50, un50    layer-aware and uniform at 20 % and 50 %
  all       every weight
The first eight fit the final circuit: 3,200 places in the banks and 12 bits for the count. The others need deeper banks and
a longer count; the sources are the same, with the widths below.
"""
import argparse
import json
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "e37"))
import e37_tools as E37  # noqa: E402
from e37_tools import K, LAYERS, NB, entries, rdhex, s8  # noqa: E402

FINAL = ["none", "la5", "un5", "rnd5", "chan", "conv", "each", "eight"]
LARGE = ["la20", "un20", "la50", "un50", "all"]
CHANNELS = {"conv1": 1, "conv2": 1, "fc1": 20, "fc2": 1, "fc3": 4}
SEED = 39
MACROS, PER_MACRO = 7, 383
PLACES = 3200                                             # in the banks of the final circuit
WIDE = {"CW": 16, "SW": 16, "WORD": 41, "BANK": 13}       # bits of the count, of a place, of a ROM word, of a row address


def weights(root, M):
    return {n: rdhex(os.path.join(root, "data", f"rtl_inputs_{M}", f"weights_{n}.hex")) for n, _, _ in LAYERS}


def largest(w, k):
    return set(sorted(range(len(w)), key=lambda i: (-abs(s8(w[i])), i))[:k])


def protected(root, M, name):
    """per layer: the set of protected weight indices"""
    w = weights(root, M)
    if name == "none":
        return {n: set() for n in w}
    if name == "all":
        return {n: set(range(k)) for n, k, _ in LAYERS}
    if name == "conv":
        return {n: set(range(k)) if n.startswith("conv") else set() for n, k, _ in LAYERS}
    if name.startswith("la"):
        return STOCK(root, M, int(name[2:]))
    if name.startswith("un"):
        return {n: largest(w[n], int(round(int(name[2:]) / 100 * k))) for n, k, _ in LAYERS}
    if name == "rnd5":
        total = sum(k for _, k, _ in LAYERS)
        pick = sorted(random.Random(SEED).sample(range(total), sum(int(round(0.05 * k)) for _, k, _ in LAYERS)))
        out, first = {}, 0
        for n, k, _ in LAYERS:
            out[n] = {i - first for i in pick if first <= i < first + k}
            first += k
        return out
    if name == "chan":                                    # a channel of a convolution has 25 weights per output, one of a full layer has one
        out = {}
        for n, k, fi in LAYERS:
            size = 25 if n.startswith("conv") else 1
            norm = [0] * (fi // size)
            for i, x in enumerate(w[n]):
                norm[i % fi // size] += abs(s8(x))
            top = set(sorted(range(len(norm)), key=lambda c: (-norm[c], c))[:CHANNELS[n]])
            out[n] = {i for i in range(k) if i % fi // size in top}
        return out
    if name == "each":
        out = {n: set() for n in w}
        for n, k, fi in LAYERS:
            for o in range(0, k, fi):
                for c in range(o, o + fi, K):
                    out[n].add(max(range(c, min(c + K, o + fi)), key=lambda i: (abs(s8(w[n][i])), -i)))
        rest = sorted(((-abs(s8(x)), li, i) for li, (n, _, _) in enumerate(LAYERS) for i, x in enumerate(w[n]) if i not in out[n]))
        for _, li, i in rest[:PLACES - sum(map(len, out.values()))]:
            out[LAYERS[li][0]].add(i)
        return out
    if name == "eight":
        return {n: set(range(k - PLACES, k)) if n == "fc1" else set() for n, k, _ in LAYERS}
    raise SystemExit(f"unknown allocation {name}")


STOCK = E37.protected
E37.protected = protected                                 # the stimulus of E37 for these allocations


def word_bits(name):
    return 40 if name in FINAL else WIDE["WORD"]


def rom_image(path, words, bits):
    ones = (1 << bits) - 1
    assert max(words) <= ones, "a word is longer than the ROM word"
    img = [ones ^ words[m * PER_MACRO + r] if r < PER_MACRO and m * PER_MACRO + r < len(words) else ones for m in range(MACROS) for r in range(PER_MACRO + 1)]
    open(path, "w").write("\n".join(f"{x:0{(bits + 3) // 4}x}" for x in img) + "\n")


def cmd_alloc(a):
    for M in "AB":
        for name in FINAL + LARGE:
            p = protected(a.root, M, name)
            print(f"model {M}, {name:5s} {sum(map(len, p.values())):6d} of {sum(k for _, k, _ in LAYERS)} weights; "
                  + ", ".join(f"{n} {len(p[n])} ({100 * len(p[n]) / k:.1f} %)" for n, k, _ in LAYERS))


def cmd_tables(a):
    M, name, t = a.model, a.alloc, os.path.join(a.out, f"%s_{a.model}_{a.alloc}")
    prot = protected(a.root, M, name)
    ent = entries(a.root, M, prot)
    slot, cnt, base, words, items, lay, start = 0, 0, [], [], [], -1, []
    for li, p, _ in ent:
        if li != lay:
            lay, cnt = li, 0
            base.append(slot)
        start.append(slot)
        words.append((cnt << K) | sum(1 << k for k, _ in p))
        items += [w for _, w in p]
        slot, cnt = slot + len(p), cnt + len(p)
    if name in FINAL:
        assert slot <= PLACES and max(w >> K for w in words) < 4096, "the allocation does not fit the final circuit"
    rom_image(t % "map" + ".hex", words, word_bits(name))
    for b in range(NB):
        open(t % "bank8" + f"_{b}.hex", "w").write("\n".join(f"{x:02x}" for x in (items[b::NB] or [0])) + "\n")
    open(t % "base" + ".hex", "w").write("\n".join(f"{x:04x}" for x in base) + "\n")
    w = weights(a.root, M)
    place = [int(i in prot[n]) for n, k, _ in LAYERS for i in range(k)]
    cells = [0 if i in prot[n] else w[n][i] for n, k, _ in LAYERS for i in range(k)]
    open(t % "place" + ".hex", "w").write("\n".join(" ".join(map(str, place[i:i + 64])) for i in range(0, len(place), 64)) + "\n")
    open(t % "cells" + ".hex", "w").write("\n".join(" ".join(f"{x:02x}" for x in cells[i:i + 64]) for i in range(0, len(cells), 64)) + "\n")
    n_p = [len(prot[n]) for n, _, _ in LAYERS]             # {size, first place} of the protected and of the other weights of a layer
    n_o = [k - q for (_, k, _), q in zip(LAYERS, n_p)]
    cfg = [(n_p[i] << 16) | sum(n_p[:i]) for i in range(5)] + [(n_o[i] << 16) | sum(n_o[:i]) for i in range(5)]
    open(t % "config" + ".hex", "w").write("\n".join(f"{x:08x}" for x in cfg) + "\n")
    if name == "la5":
        T = os.path.join(a.root, "reports/e37/tables")
        for mine, ref in [("map", "map"), ("base", "base"), ("place", "place")] + [(f"bank8_{M}_{name}_{b}", f"bank8_{M}_5_{b}") for b in range(NB)]:
            f = mine + ".hex" if mine.startswith("bank8") else f"{mine}_{M}_{name}.hex"
            g = ref + ".hex" if ref.startswith("bank8") else f"{ref}_{M}_5.hex"
            assert open(os.path.join(a.out, f)).read() == open(os.path.join(T, g)).read(), f"{f} differs from {g} of E37"
        assert cfg == rdhex(os.path.join(a.root, "data", f"rtl_inputs_{M}_v3", "layer_config.hex")), "the configuration differs from that of the accelerator"
    per = [len(p) for _, p, _ in ent]
    rows = [(start[i] % NB + per[i] + NB - 1) // NB if per[i] else 0 for i in range(len(ent))]
    print(f"model {M}, {name}: {slot} protected weights, largest count {max(w >> K for w in words)}, {sum(q == 0 for q in per)} entries without and "
          f"{sum(q == len(x[2]) for q, x in zip(per, ent))} with only protected weights, entries by rows of the banks {[rows.count(i) for i in range(5)]}")


def cmd_decode(a):
    t = os.path.join(a.out, f"%s_{a.model}_{a.alloc}")
    bits = word_bits(a.alloc)
    ent = entries(a.root, a.model, protected(a.root, a.model, a.alloc))
    base, rom = rdhex(t % "base" + ".hex"), rdhex(t % "map" + ".hex")
    bank = [rdhex(t % "bank8" + f"_{b}.hex") for b in range(NB)]
    cells, w = rdhex(t % "cells" + ".hex"), weights(a.root, a.model)
    bad, left = 0, 0
    first = {n: sum(k for _, k, _ in LAYERS[:i]) for i, (n, _, _) in enumerate(LAYERS)}
    for e, (li, p, _) in enumerate(ent):
        v = ((1 << bits) - 1) ^ rom[e // PER_MACRO * (PER_MACRO + 1) + e % PER_MACRO]
        s, got = base[li] + (v >> K), []
        for k in range(K):
            if (v >> k) & 1:
                got.append((k, bank[s % NB][s // NB]))
                s += 1
        bad += got != p
    for n, k, _ in LAYERS:                                 # every weight is held once: in the banks or in the crossbar
        prot = protected(a.root, a.model, a.alloc)[n]
        left += sum(cells[first[n] + i] != (0 if i in prot else w[n][i]) for i in range(k))
    print(f"model {a.model}, {a.alloc}: {len(ent)} entries read back, {bad} differ; cells of the crossbar that differ {left}")
    if bad or left:
        raise SystemExit(1)


def cmd_stim(a):
    a.budget = a.alloc
    E37.cmd_stim(a)


def cmd_steps(a):
    """how often every entry is used in an inference, and with it the steps by the rows of the banks that they read"""
    for M in "AB":
        use = {}
        for x in open(a.trace.replace("%", M)):
            t = x.split()
            if t[2] == "1":
                e = E37.entry_of(int(t[3]), int(t[5][-4:], 16))
                use[e] = use.get(e, 0) + 1
        for name in FINAL + LARGE:
            slot, rows, words, most = 0, [0] * 5, 0, 0
            for e, (_, p, _) in enumerate(entries(a.root, M, protected(a.root, M, name))):
                r = (slot % NB + len(p) + NB - 1) // NB if p else 0
                rows[r] += use.get(e, 0)
                words += len(p) * use.get(e, 0)
                most = max(most, len(p))
                slot += len(p)
            print(f"model {M}, {name}: steps by rows {' '.join(map(str, rows))}; {words} protected weights read, at most {most} in a step")


# the fields that grow with the number of protected weights; (file, text, replacement, number of places)
def edits():
    W, B, C, S = WIDE["WORD"], WIDE["BANK"], WIDE["CW"], WIDE["SW"]
    rom = [("[39:0]", f"[{W - 1}:0]", 3), ("{40{1'b1}}", f"{{{W}{{1'b1}}}}", 3), ("40'h", f"{W}'h", 3), ("other[38:0], other[39]", f"other[{W - 2}:0], other[{W - 1}]", 1)]
    return {
        "rtl/e38/e38_map.v": [("wire [39:0]      dout", f"wire [{W - 1}:0]      dout", 1), ("wire [39:0]      dsel", f"wire [{W - 1}:0]      dsel", 1)],
        "rtl/e38/e38_exact.v": [("{{(11-RW){1'b0}}, row}", f"{{{{({B}-RW){{1'b0}}}}, row}}", 2)],
        "rtl/e38/pcm_imc_unit_e38.v": [("wire [11:0]  s0;", f"wire [{S - 1}:0]  s0;", 1), (".CW(12), .SW(12)", f".CW({C}), .SW({S})", 1), (".LIST(0), .SW(12)", f".LIST(0), .SW({S})", 1)],
        "rtl/e38/tb/e38_banks_sim.v": [("[10:0] addr", f"[{B - 1}:0] addr", 3), ("[0:2047]", f"[0:{2 ** B - 1}]", 1), ("i < 2048", f"i < {2 ** B}", 1)],
        "rtl/e38/tb/e38_rom_sim.v": rom,
        "rtl/e38/tb/tb_e38_order.v": [("[39:0]", f"[{W - 1}:0]", 2), ("[0:8*2048-1]", f"[0:8*{2 ** B}-1]", 1), ("[0:2047]", f"[0:{2 ** B - 1}]", 1), ("i < 2048", f"i < {2 ** B}", 2)],
    }


def cmd_wide(a):
    for f, ed in edits().items():
        s = open(os.path.join(a.root, f)).read()
        for old, new, n in ed:
            assert s.count(old) == n, f"{f}: {old!r} found {s.count(old)} times, expected {n}"
            s = s.replace(old, new)
        open(os.path.join(a.out, os.path.basename(f)), "w").write(s)
    print(f"wide sources: {', '.join(os.path.basename(f) for f in edits())}; " + ", ".join(f"{k} {v}" for k, v in WIDE.items()))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for c in ("alloc", "tables", "decode", "stim", "steps", "wide"):
        p = sp.add_parser(c)
        p.add_argument("--root", default=".")
        if c in ("tables", "decode", "stim", "wide"):
            p.add_argument("--out", required=True)
        if c in ("tables", "decode", "stim"):
            p.add_argument("--model", required=True)
            p.add_argument("--alloc", required=True)
        if c == "steps":
            p.add_argument("--trace", required=True, help="stimulus of E36, % for the model")
        if c == "stim":
            for x in ("trace", "sums", "results"):
                p.add_argument("--" + x, required=True)
    a = ap.parse_args()
    {"alloc": cmd_alloc, "tables": cmd_tables, "decode": cmd_decode, "stim": cmd_stim, "steps": cmd_steps, "wide": cmd_wide}[a.cmd](a)


if __name__ == "__main__":
    main()
