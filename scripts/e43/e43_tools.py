#!/usr/bin/env python3
"""E43: the tools of E39 (scripts/e39/e39_tools.py) for the placements of the drift law on LeNet-5: hb5, hr5 and gm5 of
reports/e43/placements.json, next to la5. All have 3,074 protected weights and fit the final circuit."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "e39"))
import e39_tools as T  # noqa: E402

LAW, STOCK = ("hb5", "hr5", "gm5"), T.protected


def protected(root, M, name):
    if name not in LAW:
        return STOCK(root, M, name)
    z = json.load(open(os.path.join(root, "reports", "e43", "placements.json")))[M][name]["places"]
    return {n: set(z[n]) for n, _, _ in T.LAYERS}


T.protected = T.E37.protected = protected
T.FINAL, T.LARGE = ["la5", *LAW], []
if __name__ == "__main__":
    T.main()
