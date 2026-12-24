#!/usr/bin/env python3
"""P2R-E34 tools: goldens of images 1-N for models A and B, and the judgement of the RTL runs.

  goldens  python3 scripts/e34/e34_tools.py goldens --paper2 DIR --work DIR [--n 100]
           every layer of every image with scripts/data/gen_full_golden_v3.py (unchanged) into
           WORK/golden/<M>/img_<kkk>/ (file names *_img1.hex, as the testbench reads them); G0a: the goldens of
           image 1 equal data/golden value for value (the stored files have CRLF line ends)
  judge    python3 scripts/e34/e34_tools.py judge --paper2 DIR --work DIR --out DIR [--n 100]
           G1 every run: its own image and golden folder, "RESULT: ALL TESTS PASSED" (boot, image load,
           completion, 7 layer streams equal to their goldens value for value, predicted class = argmax of the
           golden logits); G2 the predicted class of every run equals the golden prediction; G3 the counters that
           do not depend on the image (completion cycle, SRAM reads, lane-cycles, pool line) equal those of E9.1;
           top-1 against the MNIST labels
"""
import argparse
import json
import os
import re
import subprocess
import sys

STAGES = ("conv1", "pool1", "conv2", "pool2", "fc1", "fc2", "fc3")
MODELS = ("A", "B")


def values(path):
    with open(path) as f:
        return [int(x, 16) for x in f.read().split() if not x.startswith("//")]


def gdir(work, m, k):
    return os.path.join(work, "golden", m, f"img_{k:03d}")


def cmd_goldens(a):
    gen = os.path.join(a.paper2, "scripts", "data", "gen_full_golden_v3.py")
    bad = 0
    for m in MODELS:
        for k in range(1, a.n + 1):
            out = gdir(a.work, m, k)
            pred = os.path.join(out, f"golden_pred_{m}_img1.txt")
            if os.path.exists(pred):
                continue
            img = os.path.join(a.paper2, "data", f"rtl_inputs_{m}", "images", f"img_{k:03d}.hex")
            r = subprocess.run([sys.executable, gen, "--src-dir", os.path.join(a.paper2, "data", f"rtl_inputs_{m}"),
                                "--image", img, "--out-dir", out, "--model-tag", m],
                               capture_output=True, text=True)
            with open(os.path.join(out, "gen.log") if os.path.isdir(out) else os.devnull, "w") as f:
                f.write(r.stdout + r.stderr)
            if r.returncode != 0 or not os.path.exists(pred):
                print(f"FAIL  golden of model {m}, image {k}: exit {r.returncode}")
                print(r.stdout[-2000:] + r.stderr[-2000:])
                return 1
        print(f"model {m}: goldens of images 1-{a.n} in {os.path.join(a.work, 'golden', m)}")
    for m in MODELS:
        for s in STAGES:
            mine = values(os.path.join(gdir(a.work, m, 1), f"golden_{s}_{m}_img1.hex"))
            ref = values(os.path.join(a.paper2, "data", "golden", f"golden_{s}_{m}_img1.hex"))
            if mine != ref:
                print(f"FAIL  G0a model {m} {s}: the golden of image 1 differs from data/golden")
                bad += 1
    if bad:
        return 1
    print("PASS  G0a the goldens of image 1 equal data/golden (both models, 7 stages, value for value)")
    return 0


RE_DONE = re.compile(r"inference complete at cycle (\d+)")
RE_T4 = re.compile(r"T4\s+\[(PASS|FAIL)\] predicted_class = (\d+)")
RE_LAYER = re.compile(r"\[(PASS|FAIL)\] (conv1|pool1|conv2|pool2|fc1|fc2|fc3) ")
RE_TOT = re.compile(r"Total: (\d+) passed, (\d+) failed")
RE_IMG = re.compile(r"^\s*IMG\s+= (\S+)\s*$", re.M)
RE_GOLD = re.compile(r"^\s*GOLDEN_DIR = (\S+)\s*$", re.M)
RE_SRAM = re.compile(r"SRAM protected-weight reads \(per MAC op\): (\d+)")
RE_LANE = re.compile(r"raw lane-cycles, NOT the energy count: (\d+)")
RE_POOL = re.compile(r"E10 POOL: lane reads (\d+), bank reads (\d+) \(per bank (\d+) to (\d+)\), conflict cycles (\d+), "
                     r"address errors (\d+), deepest row (\d+)")
# E9.1 (reports/e9/e9_1/rtl/sim_normal_{A,B}.log): completion cycle, SRAM reads per MAC op, lane-cycles, pool line
E91 = {"A": (617573, 267143, 8747455, (8748261, 8748261, 337359, 361658, 0, 0, 122)),
       "B": (617573, 205664, 7143942, (7144748, 7144748, 278089, 312107, 0, 0, 122))}


def labels(paper2):
    lab = {}
    with open(os.path.join(paper2, "data", "rtl_inputs_A", "image_labels.txt")) as f:
        for ln in f:
            m = re.match(r"\s*img_(\d+)\s+(\d)\s*$", ln)
            if m:
                lab[int(m.group(1))] = int(m.group(2))
    return lab


def cmd_judge(a):
    lab = labels(a.paper2)
    rows, fails = [], []
    for m in MODELS:
        for k in range(1, a.n + 1):
            log = os.path.join(a.work, "sim", m, f"img_{k:03d}.log")
            r = {"model": m, "image": k, "label": lab.get(k)}
            if not os.path.exists(log):
                r["status"] = "missing"
                fails.append(r)
                rows.append(r)
                continue
            txt = open(log, errors="replace").read()
            d, t4, tot = RE_DONE.search(txt), RE_T4.search(txt), RE_TOT.search(txt)
            layers = dict((s, p) for p, s in RE_LAYER.findall(txt))
            gp = open(os.path.join(gdir(a.work, m, k), f"golden_pred_{m}_img1.txt")).read().strip()
            im, gd = RE_IMG.search(txt), RE_GOLD.search(txt)
            own = (im is not None and im.group(1) == f"data/rtl_inputs_{m}/images/img_{k:03d}.hex" and gd is not None
                   and os.path.normpath(gd.group(1)) == os.path.normpath(gdir(a.work, m, k)))
            sr, ln, pl = RE_SRAM.search(txt), RE_LANE.search(txt), RE_POOL.search(txt)
            cnt = (int(d.group(1)) if d else None, int(sr.group(1)) if sr else None, int(ln.group(1)) if ln else None,
                   tuple(int(x) for x in pl.groups()) if pl else None)
            r.update(cycle=cnt[0], sram_reads=cnt[1], lane_cycles=cnt[2], pool=list(cnt[3]) if cnt[3] else None,
                     counters_as_e91=cnt == E91[m], own_files=own,
                     passed=int(tot.group(1)) if tot else None,
                     failed=int(tot.group(2)) if tot else None, pred=int(t4.group(2)) if t4 else None,
                     golden_pred=int(gp), layers_pass=sum(1 for s in STAGES if layers.get(s) == "PASS"),
                     all_passed="RESULT: ALL TESTS PASSED" in txt)
            ok = (own and r["all_passed"] and r["layers_pass"] == 7 and t4 and t4.group(1) == "PASS"
                  and r["pred"] == r["golden_pred"])
            r["status"] = "pass" if ok else "fail"
            if not ok:
                fails.append(r)
            rows.append(r)
    os.makedirs(a.out, exist_ok=True)
    n = len(rows)
    npass = sum(1 for r in rows if r["status"] == "pass")
    cyc = sorted({r.get("cycle") for r in rows if r.get("cycle")})
    lines = [f"P2R-E34: {npass} of {n} runs pass (models A and B, images 1-{a.n})"]
    g1 = npass == n
    lines.append(("PASS" if g1 else "FAIL") + f"  G1 every run: its own image and golden folder, boot, image load, "
                 f"completion, the 7 layer streams equal to their goldens, predicted class = argmax of the golden "
                 f"logits ({npass}/{n})")
    g2 = n > 0 and all(r.get("pred") == r.get("golden_pred") for r in rows)
    lines.append(("PASS" if g2 else "FAIL") + "  G2 predicted class of the RTL = prediction of the software reference, "
                 "every run")
    n3 = sum(1 for r in rows if r.get("counters_as_e91"))
    g3 = n3 == n
    lines.append(("PASS" if g3 else "FAIL") + f"  G3 completion cycle, SRAM reads, lane-cycles and pool counters equal to "
                 f"E9.1 for the model ({n3}/{n})")
    lines.append(f"cycle of completion: {cyc}")
    for m in MODELS:
        rm = [r for r in rows if r["model"] == m and r.get("pred") is not None]
        if rm:
            acc = sum(1 for r in rm if r["pred"] == r["label"]) / len(rm)
            gacc = sum(1 for r in rm if r["golden_pred"] == r["label"]) / len(rm)
            lines.append(f"model {m}: top-1 against the MNIST labels, RTL {100 * acc:.1f} %, software reference "
                         f"{100 * gacc:.1f} % ({len(rm)} images)")
    for r in fails[:20]:
        lines.append(f"  not passed: model {r['model']} image {r['image']}: {r.get('status')} "
                     f"(own files {r.get('own_files')}, passed {r.get('passed')}, failed {r.get('failed')}, "
                     f"layers {r.get('layers_pass')}/7)")
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(a.out, "e34_summary.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(a.out, "e34_runs.json"), "w") as f:
        json.dump({"runs": rows, "G1": g1, "G2": g2, "G3": g3, "cycles": cyc, "e91": E91}, f, indent=1)
    return 0 if (g1 and g2 and g3) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("goldens", "judge"))
    ap.add_argument("--paper2", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--n", type=int, default=100)
    a = ap.parse_args()
    sys.exit(cmd_goldens(a) if a.cmd == "goldens" else cmd_judge(a))


if __name__ == "__main__":
    main()
