#!/usr/bin/env python3
"""e38_transit.py   (P2R-E38: a netlist in which the signals of the multicycle paths are unknown while they may still move)

The timing analysis allows some registers more than one cycle to their end points (scripts/e38/e38_constraints.tcl). At the
clock edges in between, their logic may still move, and an enable or a selection that glitches there would let a wrong
value in, although the function of the logic is right. This script writes the netlist of the map with
  - every start register of such a path unknown (x) from the clock edge at which it changes until 2 ns before the edge at
    which it may be used,
  - the entry arithmetic unknown except in its third cycle,
and cell models that report every register that takes an unknown value and every clock gate with an unknown enable. In a
four-state simulator x passes a gate only where the other inputs do not decide its output, so a run without a report shows
that no edge in between depends on these signals, whatever their delays. The memory models give x until their word stands
(+unknown). Two of the paths cannot be treated in this way, because their start registers are also used after one cycle. From
the sum register to itself: the sum is taken with the same gate as the operands. From the address and layer of the entry to
the registers of the entry, which take an entry worked out ahead one cycle after a change: the bench written by --bench holds
both unknown in this cycle and looks at the inputs of these registers for 4,000 entries.

Usage: e38_transit.py --net <netlist> --cells <cell models> --out <netlist> --out-cells <cell models> --bench <testbench>
"""
import argparse
import re

ap = argparse.ArgumentParser()
for k in ("net", "cells", "out", "out-cells", "bench"):
    ap.add_argument("--" + k, required=True)
a = ap.parse_args()
CYCLES = [(r"U_AHEAD_(ls|lv|lk)|lbase|U_PLACE_base|ls|lv|buf_w.*|U_PLACE_words|U_MAC_w|w|BANK_\d__g_m_q|BANK_\d__g_l_on", 2), (r"(U_CORE_)?cap_m", 5)]
ARITH = r"U_CORE_U_ENTRY_U_ARITH_(v0|e0|flat0)"

s, n, m = open(a.net).read(), {}, 0


def cell(q):
    """a start register: its cell with the outputs unknown for T ns after a change"""
    global m
    kind, name, pins = q.group(1), q.group(2), q.group(3)
    out = re.search(r"\.(Q|X|Y|Q_N|COUT|SUM|HI|LO)\(\s*([\w$]+)\s*(\[\d+\])?\s*\)", pins)
    if out is None:
        return q.group(0)
    if out.group(1) == "Q":
        for pat, c in CYCLES:
            if re.fullmatch(pat, out.group(2)):
                n[c] = n.get(c, 0) + 1
                return f"  {kind}_late #(.T({10 * c - 2})) {name} ({pins});"
    elif re.fullmatch(ARITH, out.group(2)):
        m += 1
        net = out.group(2) + (out.group(3) or "")
        pins = pins.replace(out.group(0), f".{out.group(1)}(early_{m})")
        return f"  wire early_{m};\n  {kind} {name} ({pins});\n  assign {net} = (U_CORE_U_ENTRY_calc == 2'd3) ? early_{m} : 1'bx;"
    return q.group(0)


s = re.sub(r"^  (sky130_fd_sc_hd__\w+) (\S+) \((.*?)\);", cell, s, flags=re.M | re.S)
assert n.get(2, 0) > 300 and n.get(5) == 3 and m == 22, (n, m)
open(a.out, "w").write(s)

# ---------------------------------------------------------------- the entry worked out ahead, with address and layer unknown
E = "U_CORE_U_ENTRY_"
regs = [q[0] for q in re.findall(r"^  sky130_fd_sc_hd__\w*df\w+ (\S+) \(([^;]*?)\);", open(a.net).read(), re.M | re.S) if re.search(rf"\.Q\(\s*{E}r_(e1?|f|v)\b", q[1])]
assert len(regs) == 34, len(regs)
open(a.bench, "w").write(f"""`timescale 1ns/1ps
module tb_e38_entry_x;      // written by scripts/e38/e38_transit.py
    reg clk = 0;
    e38_map DUT (.clk(clk), .rst_n(1'b1), .layer_id(3'd0), .a0(16'd0), .start_req(1'b0));
    integer i, bad = 0, seen = 0, seed = 5;
    wire [{len(regs) - 1}:0] d = {{{", ".join(f"DUT.{x}.D" for x in regs)}}};
    initial begin
        force DUT.{E}U_PICK_sel = 1'b1; force DUT.{E}calc = 2'd0;
        for (i = 0; i < 8000; i = i + 1) begin
            force DUT.{E}U_PICK_a = {{1'b1, 21'd0}} | ($random(seed) & 22'h1fffff);
            if (i[0]) begin force DUT.{E}U_ARITH_a0 = $random(seed); force DUT.{E}U_ARITH_layer_id = $random(seed); end
            else      begin force DUT.{E}U_ARITH_a0 = 16'hxxxx;      force DUT.{E}U_ARITH_layer_id = 3'bxxx; end
            #1 if (!i[0]) bad = bad + (^d === 1'bx); else seen = seen + (^d === 1'bx);
        end
        $display("E38: entry worked out ahead, address and layer unknown: %0d of 4000 with an unknown value at a register%s", bad, bad + seen == 0 ? "" : ": ERROR");
        $finish;
    end
endmodule
""")

c, out = open(a.cells).read(), []
for mod in re.findall(r"^module .*?^endmodule\n", c, re.M | re.S):
    name = re.match(r"module (\w+)", mod).group(1)
    if "dlclkp" in name:
        mod = mod.replace("endmodule", "  reg seen = 0;\n  always @(posedge CLK) if (GATE === 1'bx && !seen) begin seen = 1; $display(\"E38: ERROR %0t: %m: unknown enable\", $time); end\nendmodule")
    elif "always @(posedge" in mod:
        de = " && DE !== 1'b0" if "input wire DE" in mod else ""
        chk = f"  reg seen = 0;\n  always @(posedge CLK) if (D === 1'bx{de} && !seen) begin seen = 1; $display(\"E38: ERROR %0t: %m takes an unknown value\", $time); end\n"
        mod = mod.replace("endmodule", chk + "endmodule")
        late = mod.replace(f"module {name} (", f"module {name}_late #(parameter T = 18) (").replace("assign Q = IQ;", "reg late; initial late = 1'b0;\n  always @(IQ) begin late <= 1'bx; late <= #(T) IQ; end\n  assign Q = late;")
        assert late.count("late <=") == 2, name
        out.append(late)
    out.append(mod)
head = c[:c.index("module ")]
open(a.out_cells, "w").write(head + "".join(out))
print(f"{n[2]} registers with two cycles, {n[5]} with five, {m} outputs of the entry arithmetic")
