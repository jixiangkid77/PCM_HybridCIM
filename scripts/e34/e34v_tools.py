#!/usr/bin/env python3
"""P2R-E34 with Verilator: the checks of scripts/e34/e34v_rtl_100.sh and scripts/e34/e34v_icarus.sh that
scripts/e34/e34_tools.py does not make.

  pv      python3 scripts/e34/e34v_tools.py pv --paper2 DIR --work DIR
          PV the log of image 1 of each model (run 0) equals the Icarus log of E9.1
          (reports/e9/e9_1/rtl/sim_normal_<M>.log) line for line, without the lines of the three E9.1 monitors, the
          banner of each testbench, the golden folder and the end-of-simulation line of each simulator
  check   python3 scripts/e34/e34v_tools.py check --paper2 DIR --work DIR --out DIR [--n 100]
          G0v the source list of every build (WORK/sim/<M>/deps_<kkk>.txt) equals the compile list of E9.1
              (reports/e9/e9_1/rtl/deps_normal_<M>.txt) without its three monitors and with
              rtl/e9/tb/tb_e34_full_inference.v in place of rtl/tb/tb_lenet5_full_inference_v3.v
          GW  every build of a model reports the same warnings of Verilator as the build of its image 1
          PV  as above
          GR  every run ended with exit code 0 and without a message of Verilator (%Error, %Warning), and every
              log of run 0 ends with "Total: 14 passed, 0 failed"
          GS  the schedule of every run (first and last cycle of each layer, end of inference) equals that of
              image 1 of its model
          GX  the three runs of every image (img_<kkk>.log, _r1, _r2: the variables without a reset at 0, all ones
              and random values, each run with its own seed for the values that the RTL assigns as X) give the
              same log, without the run report of Verilator
          coverage of the data-dependent paths (from the goldens, no gate): outputs at the INT8 limit 127 per
          layer, the largest |fc3 logit|, the smallest margin between the two largest logits, the images that the
          software reference predicts wrongly
          writes OUT/e34v_summary.txt and OUT/e34v_checks.json
  icarus  python3 scripts/e34/e34v_tools.py icarus --paper2 DIR --work DIR --out DIR --images A:9,A:93,...
          GI  the Icarus run of each listed image (WORK/icarus/<M>/img_<kkk>.log, scripts/e34/e34v_icarus.sh) reads the
              same source files and prints the same log as run 0 of Verilator, without the end-of-simulation line
              of each simulator; writes OUT/e34v_icarus.txt and OUT/e34v_icarus.json
"""
import argparse
import hashlib
import json
import os
import re
import sys

MODELS = ("A", "B")
STAGES = ("conv1", "pool1", "conv2", "pool2", "fc1", "fc2", "fc3")
E91_MONITORS = {"rtl/e8/tb/e8_5c_monitor.v", "rtl/e9/tb/e9_1_amu_monitor.v", "rtl/tb/e8_lookup_monitor.v"}
E91_TB = "rtl/tb/tb_lenet5_full_inference_v3.v"
E34_TB = "rtl/e9/tb/tb_e34_full_inference.v"
RUNS = ("", "_r1", "_r2")
RE_SCHED = re.compile(r"^\s*(conv1|pool1|conv2|pool2|fc1|fc2|fc3)\s*: first=\d+ last=\d+ |^\s*argmax/finish :|"
                      r"^Total inference cycles")


def e91_list(paper2, m):
    out = set()
    with open(os.path.join(paper2, "reports", "e9", "e9_1", "rtl", f"deps_normal_{m}.txt")) as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                out.add(ln.rpartition("/paper2/")[2])    # the E9.1 paths are absolute paths below my paper2 folder
    return out


def own_list(paper2, path):
    with open(path) as f:
        return {os.path.relpath(ln.strip(), paper2) for ln in f if ln.strip()}


def tb_lines(path, simulator, keep_golden=False):
    """The lines that the testbench and the design print (the end of each line stripped)."""
    keep = []
    with open(path, errors="replace") as f:
        for ln in f:
            ln = ln.rstrip()
            if "MONITOR]" in ln:
                continue                                     # the three monitors of E9.1
            if not keep_golden and ln.lstrip().startswith("GOLDEN_DIR ="):
                continue
            if ln.startswith("tb_lenet5_full_inference_v3 ") or ln.startswith("tb_e34_full_inference "):
                continue                                     # banner of each testbench
            if simulator == "icarus" and "$finish called at" in ln:
                continue
            if simulator == "verilator" and ln.startswith("- "):
                continue                                     # run report of Verilator ($finish, wall time)
            keep.append(ln)
    while keep and not keep[-1]:
        keep.pop()
    return keep


def compare(ref, mine):
    diff = [i for i in range(max(len(ref), len(mine))) if i >= len(ref) or i >= len(mine) or ref[i] != mine[i]]
    r = {"lines_ref": len(ref), "lines": len(mine), "different_lines": len(diff),
         "first_difference": (diff[0] + 1) if diff else None}
    if diff:
        i = diff[0]
        r["ref"] = ref[i] if i < len(ref) else None
        r["here"] = mine[i] if i < len(mine) else None
    return r


def check_pv(paper2, work):
    res = {}
    for m in MODELS:
        ref = tb_lines(os.path.join(paper2, "reports", "e9", "e9_1", "rtl", f"sim_normal_{m}.log"), "icarus")
        mine = tb_lines(os.path.join(work, "sim", m, "img_001.log"), "verilator")
        res[m] = compare(ref, mine)
    ok = all(r["different_lines"] == 0 and r["lines_ref"] >= 50 for r in res.values())
    return ok, res


def log_key(path):
    h = hashlib.sha256()
    with open(path, errors="replace") as f:
        for ln in f:
            if not ln.startswith("- "):
                h.update(ln.rstrip().encode())
                h.update(b"\n")
    return h.hexdigest()


def warnings_of(path):
    with open(path, errors="replace") as f:
        return sorted(ln.rstrip() for ln in f if ln.startswith("%Warning"))


def hexvals(path, bits):
    out = []
    with open(path) as f:
        for x in f.read().split():
            if x.startswith("//"):
                continue
            v = int(x, 16)
            if bits == 16 and v >= 0x8000:
                v -= 0x10000
            out.append(v)
    return out


def coverage(work, n):
    cov = {}
    for m in MODELS:
        at127 = {s: 0 for s in STAGES[:-1]}
        runs127, maxfc3, margins, wrong = [], 0, [], []
        lab = {}
        for k in range(1, n + 1):
            g = os.path.join(work, "golden", m, f"img_{k:03d}")
            hit = False
            for s in STAGES[:-1]:
                c = sum(1 for v in hexvals(os.path.join(g, f"golden_{s}_{m}_img1.hex"), 8) if v == 127)
                at127[s] += c
                hit = hit or c > 0
            if hit:
                runs127.append(k)
            fc3 = hexvals(os.path.join(g, f"golden_fc3_{m}_img1.hex"), 16)
            maxfc3 = max(maxfc3, max(abs(v) for v in fc3))
            top = sorted(fc3, reverse=True)
            margins.append((top[0] - top[1], k))
            lab[k] = int(open(os.path.join(g, f"golden_pred_{m}_img1.txt")).read().strip())
        cov[m] = {"outputs_at_127": at127, "images_with_an_output_at_127": runs127,
                  "largest_abs_fc3": maxfc3, "smallest_top2_margin": min(margins)[0],
                  "image_of_smallest_margin": min(margins)[1], "golden_pred": lab}
    return cov


def labels(paper2):
    lab = {}
    with open(os.path.join(paper2, "data", "rtl_inputs_A", "image_labels.txt")) as f:
        for ln in f:
            mm = re.match(r"\s*img_(\d+)\s+(\d)\s*$", ln)
            if mm:
                lab[int(mm.group(1))] = int(mm.group(2))
    return lab


def cmd_pv(a):
    ok, res = check_pv(a.paper2, a.work)
    for m, r in res.items():
        print(f"   model {m}: {r['lines']} lines of image 1 against {r['lines_ref']} lines of E9.1, "
              f"{r['different_lines']} different" + (f" (first: line {r['first_difference']}: E9.1 '{r.get('ref')}', "
                                                    f"here '{r.get('here')}')" if r["different_lines"] else ""))
    print(("  PASS" if ok else "  FAIL") + "  PV the log of image 1 equals the Icarus log of E9.1 line for line "
          "(both models)")
    return 0 if ok else 1


def cmd_check(a):
    lines, out = [], {}
    n = 2 * a.n
    # G0v
    bad = []
    want_all = {}
    for m in MODELS:
        want = (e91_list(a.paper2, m) - E91_MONITORS - {E91_TB}) | {E34_TB}
        want_all[m] = sorted(want)
        for k in range(1, a.n + 1):
            p = os.path.join(a.work, "sim", m, f"deps_{k:03d}.txt")
            got = own_list(a.paper2, p) if os.path.exists(p) else set()
            if got != want:
                bad.append({"model": m, "image": k, "missing": sorted(want - got), "extra": sorted(got - want)})
    g0v = not bad
    out["G0v"] = {"pass": g0v, "builds": n, "different": bad[:20], "list": want_all["A"]}
    lines.append(("PASS" if g0v else "FAIL") + f"  G0v the source list of every build equals the compile list of E9.1 "
                 f"without its three monitors, with the E34 testbench ({n - len(bad)}/{n}, {len(want_all['A'])} files)")
    # GW
    badw, nw = [], {}
    for m in MODELS:
        ref = warnings_of(os.path.join(a.work, "sim", m, "comp_001.log"))
        nw[m] = len(ref)
        for k in range(2, a.n + 1):
            if warnings_of(os.path.join(a.work, "sim", m, f"comp_{k:03d}.log")) != ref:
                badw.append(f"{m}{k:03d}")
    gw = not badw
    out["GW"] = {"pass": gw, "warnings_A": nw["A"], "warnings_B": nw["B"], "different": badw}
    lines.append(("PASS" if gw else "FAIL") + f"  GW every build reports the same warnings of Verilator as image 1 of its "
                 f"model (A {nw['A']}, B {nw['B']} warnings; {n - len(badw)}/{n})")
    # PV
    pv, res = check_pv(a.paper2, a.work)
    out["PV"] = {"pass": pv, "models": res}
    lines.append(("PASS" if pv else "FAIL") + "  PV the log of image 1 equals the Icarus log of E9.1 line for line "
                 f"(A: {res['A']['lines']} lines, B: {res['B']['lines']} lines; without the E9.1 monitors, the "
                 f"banner, the golden folder and the end-of-simulation line)")
    # GR, GS, GX
    badr, bads, diff, missing = [], [], [], []
    for m in MODELS:
        sref = None
        for k in range(1, a.n + 1):
            ps = [os.path.join(a.work, "sim", m, f"img_{k:03d}{s}.log") for s in RUNS]
            rcs = [os.path.join(a.work, "sim", m, f"img_{k:03d}{s}.rc") for s in RUNS]
            if not all(os.path.exists(p) for p in ps + rcs):
                missing.append(f"{m}{k:03d}")
                continue
            ok = all(open(p).read().strip() == "0" for p in rcs)
            for p in ps:
                txt = open(p, errors="replace").read()
                ok = ok and "%Error" not in txt and "%Warning" not in txt
            ok = ok and "Total: 14 passed, 0 failed" in open(ps[0], errors="replace").read()
            if not ok:
                badr.append(f"{m}{k:03d}")
            sched = [ln for ln in tb_lines(ps[0], "verilator") if RE_SCHED.search(ln)]
            if k == 1:
                sref = sched
            if len(sched) != 9 or sched != sref:
                bads.append(f"{m}{k:03d}")
            if len({log_key(p) for p in ps}) != 1:
                diff.append(f"{m}{k:03d}")
    gr = not badr and not missing
    gs = not bads and not missing
    gx = not diff and not missing
    out["GR"] = {"pass": gr, "runs": 3 * n, "not_clean": badr, "missing": missing}
    out["GS"] = {"pass": gs, "runs": n, "different": bads}
    out["GX"] = {"pass": gx, "runs": n, "different": diff, "missing": missing}
    lines.append(("PASS" if gr else "FAIL") + f"  GR every run ended with exit code 0 and without a message of Verilator, "
                 f"and run 0 reports 14 passed, 0 failed ({3 * (n - len(badr) - len(missing))}/{3 * n} runs)")
    lines.append(("PASS" if gs else "FAIL") + f"  GS the schedule of every run (first and last cycle of each layer, end "
                 f"of inference) equals that of image 1 of its model ({n - len(bads) - len(missing)}/{n})")
    lines.append(("PASS" if gx else "FAIL") + f"  GX the three runs of every image (variables without a reset at 0, all "
                 f"ones, random; each run with its own seed for the X values of the RTL) give the same log "
                 f"({n - len(diff) - len(missing)}/{n})")
    for name, lst in (("not clean", badr), ("other schedule", bads), ("different logs", diff), ("missing", missing)):
        if lst:
            lines.append(f"  {name}: " + " ".join(lst[:30]))
    # coverage
    cov = coverage(a.work, a.n)
    lab = labels(a.paper2)
    out["coverage"] = cov
    for m in MODELS:
        c = cov[m]
        wrong = [k for k, p in c["golden_pred"].items() if p != lab.get(k)]
        c["golden_wrong"] = wrong
        lines.append(f"coverage model {m}: outputs at the INT8 limit 127 in "
                     f"{len(c['images_with_an_output_at_127'])} of {a.n} images ("
                     + ", ".join(f"{s} {v}" for s, v in c["outputs_at_127"].items()) +
                     f" outputs); largest |fc3 logit| {c['largest_abs_fc3']} (INT16 limit 32767); smallest margin of the "
                     f"two largest logits {c['smallest_top2_margin']} (image {c['image_of_smallest_margin']}); "
                     f"software reference wrong on image(s) {wrong if wrong else 'none'}")
        lines.append(f"   images of model {m} with an output at 127: {c['images_with_an_output_at_127']}")
    for c in cov.values():
        c.pop("golden_pred")
    txt = "\n".join(lines)
    print(txt)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "e34v_summary.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(a.out, "e34v_checks.json"), "w") as f:
        json.dump(out, f, indent=1)
    return 0 if (g0v and gw and pv and gr and gs and gx) else 1


def cmd_icarus(a):
    rows, lines = [], []
    for item in a.images.split(","):
        m, k = item.split(":")
        k = int(k)
        ilog = os.path.join(a.work, "icarus", m, f"img_{k:03d}.log")
        ideps = os.path.join(a.work, "icarus", m, f"deps_{k:03d}.txt")
        vlog = os.path.join(a.work, "sim", m, f"img_{k:03d}.log")
        vdeps = os.path.join(a.work, "sim", m, f"deps_{k:03d}.txt")
        r = {"model": m, "image": k}
        if not all(os.path.exists(p) for p in (ilog, ideps, vlog, vdeps)):
            r["status"] = "missing"
            rows.append(r)
            continue
        same_files = own_list(a.paper2, ideps) == own_list(a.paper2, vdeps)
        c = compare(tb_lines(vlog, "verilator", keep_golden=True), tb_lines(ilog, "icarus", keep_golden=True))
        passed = "RESULT: ALL TESTS PASSED" in open(ilog, errors="replace").read()
        rcf = os.path.join(a.work, "icarus", m, f"img_{k:03d}.rc")
        rc = open(rcf).read().strip() if os.path.exists(rcf) else None
        r.update(same_files=same_files, icarus_all_passed=passed, exit_code=rc, **c)
        r["status"] = "pass" if (same_files and passed and rc == "0" and c["different_lines"] == 0
                                 and c["lines"] >= 50) else "fail"
        rows.append(r)
        lines.append(f"   model {m}, image {k}: Icarus {'all tests passed' if passed else 'NOT all tests passed'}, "
                     f"same source files {same_files}, {c['lines']} lines against {c['lines_ref']} of Verilator, "
                     f"{c['different_lines']} different")
    ok = bool(rows) and all(r["status"] == "pass" for r in rows)
    head = (("PASS" if ok else "FAIL") + f"  GI Icarus Verilog reads the same source files and prints the same log as run 0 "
            f"of Verilator ({sum(r['status'] == 'pass' for r in rows)}/{len(rows)} images: {a.images})")
    txt = "\n".join([head] + lines)
    print(txt)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "e34v_icarus.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(a.out, "e34v_icarus.json"), "w") as f:
        json.dump({"GI": ok, "runs": rows}, f, indent=1)
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("pv", "check", "icarus"))
    ap.add_argument("--paper2", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--images", default="")
    a = ap.parse_args()
    sys.exit({"pv": cmd_pv, "check": cmd_check, "icarus": cmd_icarus}[a.cmd](a))


if __name__ == "__main__":
    main()
