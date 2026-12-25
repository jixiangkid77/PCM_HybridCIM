#!/usr/bin/env python3
"""e38_macros.py   (P2R-E38: the memory macros of the final path for placement and routing)

  netlist   the synthesised netlist with every bank and ROM as its laid-out macro: 400 x 8 bit banks (nine address bits, the
            write pins tied off) and the seven ROM macros of a model
"""
import argparse
import re

ap = argparse.ArgumentParser()
sp = ap.add_subparsers(dest="cmd", required=True)
p = sp.add_parser("netlist")
p.add_argument("--in", dest="src", required=True)
p.add_argument("--out", required=True)
p.add_argument("--model", default="A")
a = ap.parse_args()

if a.cmd == "netlist":
    s = open(a.src).read()
    s = re.sub(r"\be9_rom\s+(mac_(\d)__U_ROM)\b", rf"e9rom_{a.model}_40x2688_w8_r48k\2 \1", s)
    assert len(re.findall(r"\be9rom_\w+ mac_", s)) == 7
    s = re.sub(r"\be37_bank8\s+(BANK_\d__g_m_U_BANK)\s*\(\s*\.addr\(\{ 2'h0, row \}\),\s*\.clk\(([^)]*)\),\s*\.csb\(1'h0\),\s*\.dout\(([^)]*)\)\s*\);",
               r"sky130_sram_400x8_wpr4 \1 (\n    .addr0(row),\n    .clk0(\2),\n    .csb0(1'h0),\n    .web0(1'h1),\n    .spare_wen0(1'h0),\n    .din0(9'h0),\n    .dout0({ \1_spare, \3 })\n  );", s)
    n = re.findall(r"(BANK_\d__g_m_U_BANK)_spare", s)
    assert len(n) == 8, n
    s = s.replace("  wire [7:0] BANK_0__g_m_q ;", "  wire [7:0] BANK_0__g_m_q ;\n" + "".join(f"  wire {x}_spare;\n" for x in n), 1)
    assert "wire BANK_0__g_m_U_BANK_spare" in s
    open(a.out, "w").write(s)
