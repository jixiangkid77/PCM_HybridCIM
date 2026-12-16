#!/usr/bin/env python3
"""
v84_zhalf.py   The margin of the layer-aware allocation over the uniform one with 0.55 sigma_p on the digits of
zero only (noise model Nh), ResNet-50 with the ideal converter, on the 2,000 images of the v8.4 runs (ten seeds;
Nh has no run on the 10,000 images). Paired over seeds with the functions of scripts/analysis/v84_values.py:
the exact mean, the interval that joins a t interval and a two-level bootstrap, and the t interval alone.

Usage (from the repository root):
  python3 scripts/analysis/v84_zhalf.py --repo . > reports/analysis/v84_zhalf.txt
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v84_values as V  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    a = ap.parse_args()
    d = os.path.join(a.repo, "reports", "v84")
    recs = (V.C.read_jsonl(os.path.join(d, "v84_r50_run1.jsonl"))
            + V.C.read_jsonl(os.path.join(d, "v84_r50_run2.jsonl")))
    X = V.A.Cells(recs, 2000)
    print("ResNet-50, ideal converter, Nh (0.55 sigma_p on the digits of zero of unprotected weights only), "
          "2,000 images")
    for t in (1.0, 1e6):
        w = X.get("layer_aware", "Nh", "noadc", t)
        u = X.get("uniform", "Nh", "noadc", t)
        q = V.diff(w, u)
        qt = V.diff(w, u, kind="t")
        print(f"  t = {t:g} s: W {V.m(w)}, U {V.m(u)}; W - U {V.dtxt(q, a=w, b=u)}; "
              f"t interval {qt['lo']} to {qt['hi']}")


if __name__ == "__main__":
    main()
