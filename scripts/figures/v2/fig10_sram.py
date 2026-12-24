#!/usr/bin/env python3
"""Figure 10 of figures/v2: energy per access of the two SRAM macros of the compiler and of the address-map
ROM. The figure is figures/short/fig6_sram (scripts/figures/short/fig6_sram.py, same data and drawing, one column
wide), written here at 600 dpi as the other figures of this folder.

Usage: python3 scripts/figures/v2/fig10_sram.py --paper2 . --out figures/v2
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import style_v2  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "short"))
import short_style  # noqa: E402


def save(fig, out, name):
    style_v2.save(fig, out, "fig10_sram")


short_style.save = save
runpy.run_path(os.path.join(HERE, "..", "short", "fig6_sram.py"), run_name="__main__")
