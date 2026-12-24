#!/usr/bin/env python3
"""P2R-E36 tools: a list of the protected weights against the address map in the same flow.

  tables    ROM images of the list and of the direct map and the list banks of both models from the allocation
            (data/rtl_inputs_<M>/idx_*_sram.hex, weights_*.hex), checked against the pool image of
            the accelerator (data/rtl_inputs_<M>_v3/sram_pool.hex)
  decode    the ROM images and banks read back as the hardware does, against the allocation
  stim      stimulus of the stand-alone bench from the trace of a full inference (e36_trace.v)
  cells     functional Verilog models of the standard cells used by a netlist, written from the
            Liberty file (outputs, flip-flops, the clock gate)
"""
import argparse
import json
import math
import os
import re
import sys

LAYERS = [("conv1", 150, 25), ("conv2", 2400, 150), ("fc1", 48000, 400), ("fc2", 10080, 120), ("fc3", 840, 84)]
K = 25


def rdhex(p):
    return [int(x, 16) for x in open(p).read().split()]


def image(path, words, nm):
    """ROM image of nm macros of 384 words (word 383 of each is the parking word, all ones), stored inverted"""
    ones = (1 << 40) - 1
    img = [ones ^ words[m * 383 + r] if r < 383 and m * 383 + r < len(words) else ones for m in range(nm) for r in range(384)]
    with open(path, "w") as fh:
        fh.write("\n".join(f"{x:010x}" for x in img) + "\n")


def cmd_tables(a):
    for M in "AB":
        d = os.path.join(a.paper2, "data", f"rtl_inputs_{M}")
        pool = rdhex(os.path.join(a.paper2, "data", f"rtl_inputs_{M}_v3", "sram_pool.hex"))
        slot, ptr, items, start, masks = 0, [], [], [], []
        for name, n, fi in LAYERS:
            w = rdhex(os.path.join(d, f"weights_{name}.hex"))
            prot = set(rdhex(os.path.join(d, f"idx_{name}_sram.hex")))
            for o in range(n // fi):
                for c in range(math.ceil(fi / K)):
                    lanes = [k for k in range(min(K, fi - K * c)) if o * fi + K * c + k in prot]
                    start.append(slot)
                    masks.append(sum(1 << k for k in lanes))
                    ptr.append((slot // K, slot % K, len(lanes)) if lanes else (0, 0, 0))
                    for k in lanes:
                        items.append((k << 8) | w[o * fi + K * c + k])
                        slot += 1
        assert len(ptr) == 2482 and [x & 0xFF for x in items] == pool and slot == 3074
        # list: one word per four entries {row, bank of the first weight, four numbers}
        lw = []
        for i in range(0, 2482, 4):
            q, m = divmod(start[i], K)
            v = (q << 25) | (m << 20)
            for k in range(4):
                v |= (ptr[i + k][2] if i + k < 2482 else 0) << (5 * k)
            lw.append(v)
        image(os.path.join(a.out, f"e36rom_{M}.hex"), lw, 2)
        # direct map: one word per entry {row, bank of the first weight, assignment bits}
        dw = [((start[i] // K) << 30) | ((start[i] % K) << 25) | masks[i] if masks[i] else 0 for i in range(2482)]
        image(os.path.join(a.out, f"e36dmap_{M}.hex"), dw, 7)
        for b in range(K):
            with open(os.path.join(a.out, f"list_{M}_{b:02d}.hex"), "w") as fh:
                fh.write("\n".join(f"{items[r * K + b] if r * K + b < slot else 0:04x}" for r in range(128)) + "\n")
            with open(os.path.join(a.out, f"pool_{M}_{b:02d}.hex"), "w") as fh:       # the banks of the map: the weight alone
                fh.write("\n".join(f"{items[r * K + b] & 255 if r * K + b < slot else 0:02x}" for r in range(128)) + "\n")
        print(f"model {M}: {slot} protected weights, 2482 entries, {sum(p[2] > 0 for p in ptr)} with protected weights; "
              f"list {len(lw)} words in 2 macros, direct map 2482 words in 7 macros")


def cmd_decode(a):
    """reads the ROM images and bank contents back as the hardware does and compares them with the allocation"""
    for M in "AB":
        d = os.path.join(a.paper2, "data", f"rtl_inputs_{M}")
        want = []                                              # per entry: {lane: weight}
        for name, n, fi in LAYERS:
            w = rdhex(os.path.join(d, f"weights_{name}.hex"))
            prot = set(rdhex(os.path.join(d, f"idx_{name}_sram.hex")))
            for o in range(n // fi):
                for c in range(math.ceil(fi / K)):
                    want.append({k: w[o * fi + K * c + k] for k in range(min(K, fi - K * c)) if o * fi + K * c + k in prot})
        ones = (1 << 40) - 1
        rl, rd = (rdhex(os.path.join(a.out, f"{x}_{M}.hex")) for x in ("e36rom", "e36dmap"))
        lb = [rdhex(os.path.join(a.out, f"list_{M}_{b:02d}.hex")) for b in range(K)]
        pb = [rdhex(os.path.join(a.out, f"pool_{M}_{b:02d}.hex")) for b in range(K)]
        bad = [0, 0]
        for e, ref in enumerate(want):
            v = ones ^ rl[(e // 4) // 383 * 384 + (e // 4) % 383]
            n = [(v >> (5 * k)) & 31 for k in range(4)]
            s = 25 * (v >> 25) + ((v >> 20) & 31) + sum(n[:e % 4])
            it = [lb[x % K][x // K] for x in range(s, s + n[e % 4])]
            bad[0] += {x >> 8: x & 255 for x in it} != ref or len(it) != len(ref)
            v = ones ^ rd[e // 383 * 384 + e % 383]
            s, got = 25 * (v >> 30) + ((v >> 25) & 31), {}
            for k in range(K):
                if (v >> k) & 1:
                    got[k] = pb[s % K][s // K]
                    s += 1
            bad[1] += got != ref
        print(f"model {M}: {len(want)} entries, {sum(map(len, want))} protected weights; entries that differ: list {bad[0]}, direct map {bad[1]}")


def cmd_stim(a):
    n = s = 0
    with open(a.inp) as fi, open(a.out + "_in.txt", "w") as fo, open(a.out + "_sum.txt", "w") as fs:
        for line in fi:
            if line[0] == "#":
                print(line.strip()); continue
            t = line.split()
            if t[0] == "S":
                fs.write(f"{int(t[1])} {t[2]}\n"); s += 1
            else:                       # cycle, start_req, start_go, layer, v_bus, addresses
                fo.write(f"{t[0]} {t[1][0]} {t[1][1]} {t[2]} {t[3]} {t[4]}\n"); n += 1
    print(f"{a.inp}: {n} input changes, {s} sums")


# ------------------------------------------------------------------ cells
def parse_lib(path, names):
    txt = open(path).read()
    out = {}
    for m in re.finditer(r'^\s*cell\s*\(\s*"?([\w$]+)"?\s*\)\s*\{', txt, re.M):
        if m.group(1) not in names:
            continue
        i, d = m.end(), 1
        while d:
            c = txt[i]
            d += (c == "{") - (c == "}")
            i += 1
        out[m.group(1)] = txt[m.end():i - 1]
    return out


def top_groups(body, kind):
    res = []
    for m in re.finditer(kind + r'\s*\(([^)]*)\)\s*\{', body):
        i, d = m.end(), 1
        while d:
            d += (body[i] == "{") - (body[i] == "}")
            i += 1
        res.append((m.group(1).replace('"', "").strip(), body[m.end():i - 1]))
    return res


def attr(g, k):
    m = re.search(r'\b' + k + r'\s*:\s*"?([^";]+)"?\s*;', g)
    return m.group(1).strip() if m else None


def cmd_cells(a):
    names = set()
    for f in a.netlist:
        names |= set(re.findall(r"\b(sky130_fd_sc_hd__\w+)\b", open(f).read()))
    lib = parse_lib(a.lib, names)
    miss = names - set(lib)
    if miss:
        sys.exit(f"cells not in the library: {sorted(miss)}")
    out = ["// functional models written from the Liberty file by scripts/e36/e36_tools.py cells", "`timescale 1ns/1ps"]
    for c in sorted(lib):
        b = lib[c]
        pins = top_groups(b, r"\bpin")
        ins = [p for p, g in pins if attr(g, "direction") == "input"]
        outs = [(p, attr(g, "function")) for p, g in pins if attr(g, "direction") == "output"]
        conv = lambda s: s.replace("'", "").replace("!", "~")
        body = []
        if "dlclkp" in c:
            body = ["reg q;", "initial q = 1'b0;", "always @(CLK or GATE) if (!CLK) q <= GATE;", "assign GCLK = CLK & q;"]
            q = None
        else:
            ff = top_groups(b, r"\bff")
            if top_groups(b, r"\blatch") or (not ff and re.search(r"\bstatetable", b)):
                sys.exit(f"{c}: a latch cell is not modeled")
            if ff:
                iq, iqn = [x.strip() for x in ff[0][0].split(",")]
                g = ff[0][1]
                ck, nx, cl, pr = attr(g, "clocked_on"), attr(g, "next_state"), attr(g, "clear"), attr(g, "preset")
                ev = [f"posedge w_ck"] + (["posedge w_cl"] if cl else []) + (["posedge w_pr"] if pr else [])
                body += [f"reg {iq};", f"initial {iq} = 1'b0;", f"wire {iqn} = ~{iq};", f"wire w_ck = {conv(ck)};"]
                body += [f"wire w_cl = {conv(cl)};"] if cl else []
                body += [f"wire w_pr = {conv(pr)};"] if pr else []
                s = f"{iq} <= {conv(nx)};"
                if pr:
                    s = f"if (w_pr) {iq} <= 1'b1; else " + s
                if cl:
                    s = f"if (w_cl) {iq} <= 1'b0; else " + s
                body.append(f"always @({' or '.join(ev)}) {s}")
            for p, f in outs:
                if f is None:
                    sys.exit(f"{c}: output {p} without a function")
                body.append(f"assign {p} = {conv(f)};")
        ports = ins + [p for p, _ in outs]
        out.append(f"module {c} ({', '.join(['input wire ' + p for p in ins] + ['output wire ' + p for p, _ in outs])});")
        out += ["  " + x for x in body] + ["endmodule"]
    open(a.out, "w").write("\n".join(out) + "\n")
    print(f"{len(lib)} cells -> {a.out}")


def cmd_plain(a):
    """escaped identifiers -> plain names, so that waveform and netlist name every pin alike"""
    s = open(a.inp).read()
    used = set(re.findall(r"(?<![\\\w$])[A-Za-z_][\w$]*", s))
    table = {}

    def sub(m):
        k = m.group(1)
        if k not in table:
            n = re.sub(r"\W", "_", k)
            n = n if re.match(r"[A-Za-z_]", n) else "n" + n
            while n in used:
                n += "_"
            used.add(n)
            table[k] = n
        return table[k] + " "
    s = re.sub(r"\\(\S+)\s", sub, s)
    s = re.sub(r"\b(input|output|wire) signed\b", r"\1", s)          # OpenSTA reads no signed ports
    open(a.out, "w").write(s)
    if a.sta:                                                         # the same netlist for OpenSTA: no parameters
        s = re.sub(r"#\((\s*\.\w+\([^)]*\),?)+\s*\)", "", s)
        s = re.sub(r"(\d+'[hb])([0-9a-fx]+)", lambda m: m.group(1) + m.group(2).replace("x", "0"), s)
        s = re.sub(r"32'd(\d+)", lambda m: f"32'h{int(m.group(1)):08x}", s)
        open(a.sta, "w").write(s)
    print(f"{a.out}: {len(table)} names changed")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("tables"); p.add_argument("--paper2", required=True); p.add_argument("--out", required=True)
    p = sp.add_parser("decode"); p.add_argument("--paper2", required=True); p.add_argument("--out", required=True)
    p = sp.add_parser("stim"); p.add_argument("--in", dest="inp", required=True); p.add_argument("--out", required=True)
    p = sp.add_parser("cells"); p.add_argument("--lib", required=True); p.add_argument("--out", required=True)
    p.add_argument("netlist", nargs="+")
    p = sp.add_parser("plain"); p.add_argument("--in", dest="inp", required=True); p.add_argument("--out", required=True)
    p.add_argument("--sta", default="")
    a = ap.parse_args()
    {"tables": cmd_tables, "decode": cmd_decode, "stim": cmd_stim, "cells": cmd_cells, "plain": cmd_plain}[a.cmd](a)


if __name__ == "__main__":
    main()
