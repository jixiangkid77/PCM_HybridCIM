#!/usr/bin/env python3
"""P2R-E34: the runs of the Icarus runner (scripts/e34/e34_rtl_100.sh) against the Verilator run
(scripts/e34/e34v_rtl_100.sh), image by image, for every image that the Icarus runner finished.

  python3 scripts/e34/e34_cross.py --paper2 DIR --icarus-work DIR --verilator-work DIR --verilator-out DIR --out DIR
                               [--n 100]

  GC0 the runs are sound: the Verilator run passed the frozen judge (G1-G3 on all runs) and every gate of
      scripts/e34/e34v_tools.py check; the work folders carry the stamps of their runs (the Icarus work folder that of
      rtl/e9/manifests/e34_manifest.md5, the Verilator work folder that of its output folder); every finished Icarus run read
      its own image and golden folder, passed all tests ("RESULT: ALL TESTS PASSED"), ended with exit code 0 and
      wrote nothing to its error output (time_<kkk>.txt holds only the run time)
  GC1 every finished Icarus run: its log equals run 0 of Verilator line for line, without the golden folder (each run
      reads the goldens of its own work folder) and the end-of-simulation line of each simulator
  GC2 every finished Icarus run: both simulators compiled the same source files
  GC3 every finished Icarus run: the goldens of both work folders are equal file for file (both made by
      scripts/data/gen_full_golden_v3.py through scripts/e34/e34_tools.py goldens)
  An image whose Icarus log is missing was not run (the runner stopped before it) and is listed as such.
  Writes OUT/e34_cross.txt and OUT/e34_cross.json.
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e34v_tools as V   # noqa: E402  (tb_lines, compare, own_list)


def md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def golden_names(d):
    return sorted(f for f in os.listdir(d) if f.endswith(".hex") or f.startswith("golden_pred_"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper2", required=True)
    ap.add_argument("--icarus-work", required=True)
    ap.add_argument("--verilator-work", required=True)
    ap.add_argument("--verilator-out", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=100)
    a = ap.parse_args()
    n = 2 * a.n
    p0 = []
    j = json.load(open(os.path.join(a.verilator_out, "e34_runs.json")))
    if not (j["G1"] and j["G2"] and j["G3"] and len(j["runs"]) == n):
        p0.append(f"Verilator: frozen judge not passed on {n} runs")
    ch = json.load(open(os.path.join(a.verilator_out, "e34v_checks.json")))
    if not all(ch[g]["pass"] for g in ("G0v", "GW", "PV", "GR", "GS", "GX")):
        p0.append("Verilator: a gate of scripts/e34/e34v_tools.py check failed")
    if open(os.path.join(a.icarus_work, "manifest.stamp")).read().strip() != \
            md5(os.path.join(a.paper2, "rtl", "e9", "manifests", "e34_manifest.md5")):
        p0.append("Icarus work folder: stamp differs from rtl/e9/manifests/e34_manifest.md5")
    if (open(os.path.join(a.verilator_work, "e34v.stamp")).read().strip()
            != open(os.path.join(a.verilator_out, "e34v.stamp")).read().strip()):
        p0.append("Verilator work and output folders: different stamps")
    rows, done, notrun, b0, b1, b2, b3 = [], [], [], [], [], [], []
    for m in V.MODELS:
        for k in range(1, a.n + 1):
            k3 = f"{k:03d}"
            il = os.path.join(a.icarus_work, "sim", m, f"img_{k3}.log")
            if not os.path.exists(il):
                notrun.append(f"{m}{k3}")
                continue
            done.append(f"{m}{k3}")
            vl = os.path.join(a.verilator_work, "sim", m, f"img_{k3}.log")
            idp = os.path.join(a.icarus_work, "sim", m, f"deps_{k3}.txt")
            vdp = os.path.join(a.verilator_work, "sim", m, f"deps_{k3}.txt")
            ig = os.path.join(a.icarus_work, "golden", m, f"img_{k3}")
            vg = os.path.join(a.verilator_work, "golden", m, f"img_{k3}")
            rc = os.path.join(a.icarus_work, "sim", m, f"img_{k3}.rc")
            tf = os.path.join(a.icarus_work, "sim", m, f"time_{k3}.txt")
            txt = open(il, errors="replace").read()
            sound = (os.path.exists(rc) and open(rc).read().strip() == "0" and os.path.exists(tf)
                     and re.fullmatch(r"\d+ s", open(tf).read().strip()) is not None
                     and "RESULT: ALL TESTS PASSED" in txt
                     and f"IMG        = data/rtl_inputs_{m}/images/img_{k3}.hex" in txt
                     and f"GOLDEN_DIR = {ig}" in txt)
            c = V.compare(V.tb_lines(vl, "verilator"), V.tb_lines(il, "icarus"))
            same_log = c["different_lines"] == 0 and c["lines"] >= 50
            same_files = V.own_list(a.paper2, idp) == V.own_list(a.paper2, vdp)
            names = golden_names(ig)
            same_gold = (names == golden_names(vg) and len(names) == 8
                         and all(sha(os.path.join(ig, f)) == sha(os.path.join(vg, f)) for f in names))
            for lst, ok in ((b0, sound), (b1, same_log), (b2, same_files), (b3, same_gold)):
                if not ok:
                    lst.append(f"{m}{k3}")
            rows.append({"model": m, "image": k, "sound": sound, "same_log": same_log, "lines": c["lines"],
                         "different_lines": c["different_lines"], "first_difference": c["first_difference"],
                         "same_source_files": same_files, "same_goldens": same_gold})
    d = len(done)
    ok0 = not p0 and not b0 and d > 0
    ok1, ok2, ok3 = d > 0 and not b1, d > 0 and not b2, d > 0 and not b3
    lines = [f"Icarus runner finished {d} of {n} runs: " + " ".join(done),
             ("PASS" if ok0 else "FAIL") + f"  GC0 the runs are sound (Verilator: frozen judge and all gates passed; the "
             f"stamps of both work folders; Icarus: own image and golden folder, all tests passed, exit code 0, no "
             f"error output in {d - len(b0)}/{d} runs)",
             ("PASS" if ok1 else "FAIL") + f"  GC1 the Icarus log equals run 0 of Verilator line for line "
             f"({d - len(b1)}/{d}; without the golden folder and the end-of-simulation line)",
             ("PASS" if ok2 else "FAIL") + f"  GC2 both simulators compiled the same source files ({d - len(b2)}/{d})",
             ("PASS" if ok3 else "FAIL") + f"  GC3 the goldens of both work folders are equal file for file "
             f"({d - len(b3)}/{d})",
             f"not run in Icarus (the runner stopped before them): {len(notrun)} runs"]
    for name, lst in (("GC0", p0 + b0), ("different logs", b1), ("other source files", b2), ("other goldens", b3)):
        if lst:
            lines.append(f"  {name}: " + " ".join(lst[:30]))
    txt = "\n".join(lines)
    print(txt)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "e34_cross.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(a.out, "e34_cross.json"), "w") as f:
        json.dump({"finished": done, "not_run": notrun, "GC0": ok0, "GC0_problems": p0 + b0, "GC1": ok1, "GC2": ok2,
                   "GC3": ok3, "runs": rows}, f, indent=1)
    sys.exit(0 if (ok0 and ok1 and ok2 and ok3) else 1)


if __name__ == "__main__":
    main()
