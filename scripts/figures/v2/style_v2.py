"""Common style of the figures of figures/v2 that are drawn at their printed size.

The style is that of scripts/figures/short/short_style.py (one column 3.5 in, page width 7.16 in, 8.5 pt text);
only the bitmap resolution differs, 600 dpi instead of 300.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "short"))
from short_style import *  # noqa: E402,F401,F403
import matplotlib.pyplot as plt  # noqa: E402


def save(fig, out, name, tight=False):
    os.makedirs(out, exist_ok=True)
    kw = {"bbox_inches": "tight", "pad_inches": 0.02} if tight else {}
    fig.savefig(os.path.join(out, name + ".pdf"), **kw)
    fig.savefig(os.path.join(out, name + ".png"), dpi=600, **kw)
    plt.close(fig)
    print("wrote", os.path.join(out, name + ".pdf"))
