#!/usr/bin/env python3
"""e38_window.py   (P2R-E38: a bank deck with address and select valid only around the clock edge, or with a shorter clock)

Rewrites the sources of a0..a8 and csb0 in a deck of scripts/e8/sram/e8_4c_sram_bench.py: every value of a cycle is
applied from --setup before the rising clock edge to --hold after it, and its complement outside this window. If all
words are still written and read correctly, these times are upper bounds of the setup and hold times of the pins.
With --high and --slew the clock is high for --high (between its 50 % points) and takes --slew from 20 % to 80 % of an
edge, as the clock may arrive at the macro in the layout; the times of the rising edges stay. Several times: the first for
the first --each edges, the next for as many after them. --first leaves the edges before the given one as they are: the
banks of the block are only read, so the writes that fill the words keep the clock of half a period.

Usage: e38_window.py --deck tb.sp --setup 0.3 --hold 0.6
       e38_window.py --deck tb.sp --high 5.0,7.0 --slew 0.75 --first 11 --each 8
"""
import argparse
import re

ap = argparse.ArgumentParser()
ap.add_argument("--deck", required=True)
ap.add_argument("--setup", type=float, help="ns")
ap.add_argument("--hold", type=float, help="ns")
ap.add_argument("--high", help="ns, or several with commas")
ap.add_argument("--slew", type=float, help="ns")
ap.add_argument("--first", type=int, default=0, help="number of the first clock edge that changes")
ap.add_argument("--each", type=int, default=8, help="clock edges for each time of --high")
a = ap.parse_args()
s = open(a.deck).read()


def points(name):
    t = re.search(r"^V%s \S+ 0 PWL\(([^)]*)\)" % name, s, re.M).group(1).split()
    return [(float(x) * 1e9, float(y)) for x, y in zip(t[::2], t[1::2])]


def at(pts, t):
    v = pts[0][1]
    for x, y in pts:
        if x <= t:
            v = y
    return v


clk = points("clk0")
vdd = max(y for _, y in clk)
rise = [(p[0] + q[0]) / 2 for p, q in zip(clk, clk[1:]) if p[1] == 0 and q[1] > 0]
E = 0.05                                                    # half of the edge, ns
if a.high:
    F = a.slew / 0.6 / 2                                    # half of the edge from 0 to the supply
    high = [float(x) for x in a.high.split(",")]
    w = [(0.0, 0.0)]
    for i, t in enumerate(rise):
        f, h = (F, high[min((i - a.first) // a.each, len(high) - 1)]) if i >= a.first else (E, 5.0)
        w += [(t - f, 0.0), (t + f, vdd), (t + h - f, vdd), (t + h + f, 0.0)]
    new = " ".join(f"{x * 1e-9:.6e} {y:g}" for x, y in w + [(clk[-1][0], 0.0)])
    s = re.sub(r"^(Vclk0 \S+ 0 PWL\()[^)]*\)", lambda m: m.group(1) + new + ")", s, flags=re.M)
for n in ["csb0"] + [f"a{i}" for i in range(9)] if a.setup is not None else []:
    p = points(n)
    v = [vdd if at(p, t) > vdd / 2 else 0.0 for t in rise]
    w = [(0.0, vdd - v[0])]
    for t, x in zip(rise, v):
        for c, y in ((t - a.setup, x), (t + a.hold, vdd - x)):
            if w[-1][1] != y:
                w += [(c - E, w[-1][1]), (c + E, y)]
    new = " ".join(f"{x * 1e-9:.6e} {y:g}" for x, y in w)
    s = re.sub(r"^(V%s \S+ 0 PWL\()[^)]*\)" % n, lambda m: m.group(1) + new + ")", s, flags=re.M)
open(a.deck, "w").write(s)
print(f"{len(rise)} clock edges" + (f", clock high for {a.high} ns with edges of {a.slew} ns from edge {a.first} on" if a.high else f", inputs valid from {a.setup} ns before to {a.hold} ns after each"))
