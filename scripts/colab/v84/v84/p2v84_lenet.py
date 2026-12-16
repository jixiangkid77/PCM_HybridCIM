#!/usr/bin/env python3
"""LeNet-5 (Model A) experiments for v8.4 of the P2 manuscript (protocol v2.1, Run 1): anchors to Table I,
E31 (noise models), E29 (whole channels, with budget-matched controls), E30 (calibrated full scale, also with
the RESET residual of Section IV-D).

Built on the unchanged LeNet package of the public PCM_HybridCIM repository (scripts/colab/lenet_pre_package),
which produced the MNIST numbers of Table I. Results are appended to a JSONL file; a rerun skips finished
evaluations and re-checks every anchor before it runs anything.
"""
import argparse
import hashlib
import json
import os
import sys
import time

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p2v84_common as C  # noqa: E402

G = T = V = None   # run_lenet_gpu, imc_torch, imc_vec (imported in main)
ORIG = {}
SHAPES = {"conv1": (6, 1, 5, 5), "conv2": (16, 6, 5, 5), "fc1": (120, 400), "fc2": (84, 120), "fc3": (10, 84)}
POSITIONS = {"conv1": 784, "conv2": 100, "fc1": 1, "fc2": 1, "fc3": 1}
TIMES4 = (1.0, 1e2, 1e4, 1e6)
MASKS3 = ("algo_only", "uniform", "layer_aware")
RES_R100 = 3.0 / 100.0


# ----------------------------------------------------------------------------------------------- masks
def groups(L):
    shp = SHAPES[L]
    if len(shp) == 4:
        out, cin, kh, kw = shp
        return [list(range(c * kh * kw, (c + 1) * kh * kw)) for c in range(cin)], out
    out, cin = shp
    return [[c] for c in range(cin)], out


def fill(scores, sizes, k, ceil=False):
    """Whole groups in decreasing score order (ties by index): floor = while the total stays <= k; ceil = the
    smallest such prefix whose total is >= k."""
    order = sorted(range(len(scores)), key=lambda g: (-scores[g], g))
    used, chosen = 0, []
    for g in order:
        if ceil:
            if used >= k:
                break
            chosen.append(g)
            used += sizes[g]
        elif used + sizes[g] <= k:
            chosen.append(g)
            used += sizes[g]
    return chosen, used


def top_k_mask(W, k):
    """The k largest |w| of a layer (ties by flat index)."""
    flat = np.abs(W).ravel()
    order = np.lexsort((np.arange(flat.size), -flat))
    mk = np.zeros(flat.size, dtype=bool)
    mk[order[:k]] = True
    return mk.reshape(W.shape)


def channel_masks(model):
    """CI-L1, CI-W, CO-L1 at the per-layer counts of Model A, their 'ceil' variants (at least the count), and
    budget-matched controls W-kCI and W-kCO (the largest weights of each layer, as many as CI-L1 and CO-L1)."""
    out = {n: {} for n in ("CI-L1", "CI-W", "CO-L1", "CI-L1c", "CI-Wc", "CO-L1c", "W-kCI", "W-kCO")}
    for L in V.LAYERS:
        W = np.abs(model["W"][L]).astype(np.float64)
        wm = model["mask"][L]
        k = int(wm.sum())
        cols, nout = groups(L)
        for name in ("CI-L1", "CI-W", "CO-L1"):
            for ceil in (False, True):
                mk = np.zeros(W.shape, dtype=bool)
                if k >= W.size:
                    mk[:] = True
                elif k > 0:
                    if name == "CO-L1":
                        chosen, _ = fill(W.sum(axis=1).tolist(), [W.shape[1]] * nout, k, ceil)
                        mk[chosen, :] = True
                    else:
                        l1 = [float(W[:, c].sum()) for c in cols]
                        if name == "CI-L1":
                            scores = l1
                        else:
                            mx = max(l1) if l1 else 1.0
                            scores = [float(wm[:, c].mean()) + 1e-9 * (lv / mx) for c, lv in zip(cols, l1)]
                        chosen, _ = fill(scores, [nout * len(c) for c in cols], k, ceil)
                        for g in chosen:
                            mk[:, cols[g]] = True
                assert (int(mk.sum()) <= k) if not ceil else (int(mk.sum()) >= min(k, W.size))
                out[name + ("c" if ceil else "")][L] = mk
        out["W-kCI"][L] = top_k_mask(model["W"][L], int(out["CI-L1"][L].sum()))
        out["W-kCO"][L] = top_k_mask(model["W"][L], int(out["CO-L1"][L].sum()))
    return out


# ----------------------------------------------------------------------------------------------- readout
def _finish(acc, kind, tm, L):
    if kind == "raw":
        return acc
    if kind == "fc3":
        return T.requant_fc3_t(acc, tm["rshift"][L])
    return T.requant_relu_t(acc, tm["rshift"][L])


def install_patch():
    if ORIG:
        return
    ORIG["matmul"] = T.imc_matmul_t

    def matmul(tm, L, Vm, cfg, kind, wn_L=None):
        ext_all = tm.get("ext_all")
        tm2 = dict(tm, ext=ext_all.get(L)) if ext_all else tm
        return C.gen_matmul(tm2, L, Vm, cfg, kind, wn_L, ORIG["matmul"], _finish)

    T.imc_matmul_t = matmul


def make_noise(name, wn_base, wn2_base, cells):
    kp, fa, fr = C.NOISE[name]
    if fr == 0.0:
        if (kp, fa) == (1.0, 1.0):
            return wn_base, None
        return {L: C.active_noise(wn_base[L], cells[L], kp, fa) for L in V.LAYERS}, None
    return None, {L: {"A": C.active_noise(wn_base[L], cells[L], kp, fa), "R1": fr * wn_base[L],
                      "R2": fr * wn2_base[L], "clamp": name in C.CLAMP} for L in V.LAYERS}


def ext_for(readout, bits, n2, cal, res, clip, record=False, planes=None):
    """Per-layer extras; None (P2's own path) for noadc and adc_pre without the two-array models."""
    if readout in ("noadc", "noadcc", "adc_pre") and n2 is None and not res and not record:
        return None
    out = {}
    for L in V.LAYERS:
        e = {}
        if n2 is not None:
            e["noise2"] = n2[L]
        if planes is not None:
            e["planes"] = planes[L]
        if res:
            e["res"] = res
        if record:
            e.update(readout="ideal", record=True, rec=[[0.0] * 8 for _ in range(4)])
        elif readout in ("noadc", "noadcc"):
            e.update(readout="ideal", compact=(readout == "noadcc"))
        elif readout in ("adc_pre", "fixed", "fixedc"):
            e.update(readout="fixed", bits=bits, clip=clip, compact=(readout == "fixedc"))
        elif readout == "cal":
            e.update(readout="cal", bits=bits, cal=cal[L], clip=clip)
        out[L] = e
    return out


def run(tm, mask_t, X, y, nu, wn, t, readout, bits, chunk, ext_all):
    for L in V.LAYERS:
        tm["mask"][L] = mask_t[L]
    tm["nu"] = nu
    tm["ext_all"] = ext_all
    cfg = dict(T.DEFAULT_CFG)
    cfg["drift_t"] = t
    cfg["comp"] = G.COMP if t != 1.0 else 0.0
    cfg["adc_bits"] = bits if readout == "adc_pre" and ext_all is None else None
    cfg["comp_pre"] = readout not in ("noadc", "noadcc")
    hits = []
    with torch.no_grad():
        for i in range(0, len(X), chunk):
            if i > 0 and ext_all:                      # converter counters on the first chunk only
                for e in ext_all.values():
                    e.pop("clip", None)
            _, preds = T.forward_batch_t(X[i:i + chunk], tm, cfg, wn=wn)
            hits.append(preds.cpu().numpy() == y[i:i + chunk])
    tm["ext_all"] = None
    return np.concatenate(hits)


def calibrate(tm, mask_t, Xc, wn, n2, res, chunk):
    ext_all = ext_for("rec", 5, n2, None, res, None, record=True)
    for L in V.LAYERS:
        tm["mask"][L] = mask_t[L]
    tm["nu"] = {L: torch.zeros_like(tm["W"][L]) for L in V.LAYERS}   # unused at t0 (no drift)
    tm["ext_all"] = ext_all
    cfg = dict(T.DEFAULT_CFG, drift_t=1.0, comp=0.0, adc_bits=None, comp_pre=True)
    with torch.no_grad():
        for i in range(0, len(Xc), chunk):
            T.forward_batch_t(Xc[i:i + chunk], tm, cfg, wn=wn)
    tm["ext_all"] = None
    return {L: [list(r) for r in ext_all[L]["rec"]] for L in V.LAYERS}


def conversions(tm, mask_np, cells_np):
    """As the ResNet-50 count: full, full_all (fully protected layers read), gated, gated_pair."""
    out = dict(full=0, full_all=0, gated=0, gated_pair=0)
    for L in V.LAYERS:
        W = tm["W_np"][L]
        mk = mask_np[L]
        Wu = np.where(mk, 0, W)
        out_dim, K = W.shape
        Tn = (K + 63) // 64
        n = POSITIONS[L] * 8 * 4 * 2 * Tn * out_dim
        out["full_all"] += n
        if not (Wu != 0).any():
            continue
        out["full"] += n
        for j in range(4):
            nz = (cells_np[L][:, :, j] > 0) & (~mk)
            col = []
            for sgn in (1, -1):
                sel = nz & ((Wu > 0) if sgn > 0 else (Wu < 0))
                selp = np.zeros((out_dim, Tn * 64), dtype=bool)
                selp[:, :K] = sel
                c = selp.reshape(out_dim, Tn, 64).any(axis=2)
                col.append(c)
                out["gated"] += POSITIONS[L] * 8 * int(c.sum())
            out["gated_pair"] += POSITIONS[L] * 8 * 2 * int((col[0] | col[1]).sum())
    return out


# ----------------------------------------------------------------------------------------------- plan
def cellspec(exp, mask, noise, readout, t, seed, bits=5, **kw):
    d = dict(exp=exp, mask=mask, noise=noise, readout=readout, bits=bits, t=float(t), seed=int(seed))
    d.update(kw)
    return d


def key(c):
    k = "|".join(str(c[x]) for x in ("exp", "mask", "noise", "readout", "bits", "t", "seed"))
    return (k + ("|" + c["rule"] if c.get("rule") else "") + ("|res" if c.get("res") else "")
            + ("|" + c["gpu_check"] if c.get("gpu_check") else ""))


def plan(seeds=5):
    S = range(seeds)
    P = [cellspec("CLEAN", "algo_only", "clean", "noadc", 1.0, 0)]     # diagnostic of the stack (no gate)
    for ro in ("noadc", "adc_pre"):
        for t in TIMES4:
            for mk in MASKS3:
                for s in S:
                    P.append(cellspec("A0", mk, "N0", ro, t, s))
    for t in (1.0, 1e6):
        P.append(cellspec("EQ", "layer_aware", "N0", "fixed", t, 0))
    for nz in ("Nh", "N1", "Rh", "Rhc", "Rhp"):
        for ro in ("noadc", "adc_pre"):
            for t in TIMES4:
                for mk in MASKS3:
                    for s in S:
                        P.append(cellspec("E31", mk, nz, ro, t, s))
    for nz in ("N0", "N1", "Rhc"):                       # whole channels: compact layout, ideal and 5-bit
        for t in (1.0, 1e6):
            for mk in ("CI-L1", "CI-W", "CO-L1", "CI-L1c", "CI-Wc", "CO-L1c"):
                for s in S:
                    P.append(cellspec("E29", mk, nz, "noadcc" if nz in C.CLAMP else "noadc", t, s))
                    P.append(cellspec("E29", mk, nz, "fixedc", t, s))
            # individual weights at the channel counts; under Rhc in the same layout as the channel masks (no cells
            # in fully protected rows, columns and layers), the layer-aware allocation included
            for mk in ("W-kCI", "W-kCO") + (("layer_aware",) if nz in C.CLAMP else ()):
                for s in S:
                    if nz in C.CLAMP:
                        P.append(cellspec("E29", mk, nz, "noadcc", t, s))
                        P.append(cellspec("E29", mk, nz, "fixedc", t, s))
                    else:
                        P.append(cellspec("E29", mk, nz, "noadc", t, s))
                        P.append(cellspec("E29", mk, nz, "adc_pre", t, s))
    for nz in ("N1", "Rhc"):
        for t in (1.0, 1e6):
            for mk in MASKS3:
                for s in S:
                    P.append(cellspec("E30", mk, nz, "cal", t, s, bits=5, rule="shared"))
                    P.append(cellspec("E30", mk, nz, "cal", t, s, bits=5, rule="perbit"))
                    P.append(cellspec("E30", mk, nz, "cal", t, s, bits=4, rule="shared"))
    for t in (1.0, 1e6):
        for mk in ("algo_only", "layer_aware"):
            for s in S:
                P.append(cellspec("E30r", mk, "N1", "cal", t, s, bits=5, rule="shared", res=RES_R100))
    return P


# ----------------------------------------------------------------------------------------------- main
def main():
    global G, T, V
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mnist_root", default="./_mnist")
    ap.add_argument("--protocol_sha", default="")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--chunk", type=int, default=1000)
    ap.add_argument("--n_heldout", type=int, default=512)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--models", default="", help="code tests: comma list of noise models to keep")
    ap.add_argument("--anchor_tol", type=float, default=0.003, help="each anchor seed (30 of 10,000 images)")
    ap.add_argument("--anchor_tol_mean", type=float, default=0.001, help="mean over the five seeds of a group")
    ap.add_argument("--accept_anchor", default="")
    ap.add_argument("--hex_test", action="store_true", help="code tests only: the 100 RTL images instead of MNIST")
    ap.add_argument("--no_ref", action="store_true", help="code tests only: anchors are not compared with Table I")
    args = ap.parse_args()
    pkg = os.path.join(args.repo, "scripts", "colab", "lenet_pre_package")
    sys.path.insert(0, pkg)
    import run_lenet_gpu as _G
    import imc_torch as _T
    import imc_vec as _V
    G, T, V = _G, _T, _V
    install_patch()
    refj = json.load(open(os.path.join(args.repo, "reports", "accuracy", "lenet_imc_full_pre.json")))
    ref, p2_clean = refj["data"], float(refj["meta"]["clean"])
    common_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p2v84_common.py")
    script_sha = C.sha256_files([os.path.abspath(__file__), common_path])     # driver and common module together
    common_sha = C.sha256_file(common_path)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    gpu = torch.cuda.get_device_name(0) if device == "cuda" else "cpu"
    dt = torch.float32
    model = V.load_model(os.path.join(args.repo, "data", "rtl_inputs_A"), os.path.join(args.repo, "data", "rtl_inputs_A_v3"))
    tm = T.to_torch_model(model, device=device, dtype=dt)
    tm["W_np"] = model["W"]
    cells_np = {L: tm["cells"][L].cpu().numpy() for L in V.LAYERS}
    if args.hex_test:
        src = os.path.join(args.repo, "data", "rtl_inputs_A")
        X, y = G.load_images_hex(os.path.join(src, "images"), os.path.join(src, "image_labels.txt"), 100)
        Xc, hidx = X[:args.n_heldout], np.arange(min(args.n_heldout, len(X)))
    else:
        sc = G.calibrate_input_scale(args.mnist_root, 1000)
        X, y = G.load_images_mnist(0, sc, args.mnist_root,
                                   selfcheck_hex=os.path.join(args.repo, "data", "rtl_inputs_A", "images", "img_001.hex"))
        from torchvision import datasets, transforms
        tf = transforms.Compose([transforms.ToTensor(), transforms.Normalize((0.1307,), (0.3081,))])
        tr = datasets.MNIST(args.mnist_root, train=True, download=True, transform=tf)
        hidx = np.sort(np.random.RandomState(4242).choice(np.arange(1000, len(tr)), size=args.n_heldout, replace=False))
        Xc = np.stack([np.round(tr[int(i)][0].numpy() / sc).clip(-128, 127).astype(np.int64).flatten() for i in hidx])

    masks_np = {"algo_only": {L: np.zeros_like(model["mask"][L], dtype=bool) for L in V.LAYERS},
                "uniform": G.make_uniform_mask(model), "layer_aware": model["mask"]}
    masks_np.update(channel_masks(model))
    masks = {k: G.masks_to_torch(v, device) for k, v in masks_np.items()}
    per_layer = {k: {L: int(v[L].sum()) for L in V.LAYERS} for k, v in masks_np.items()}
    nus = [T.nu_torch(model, 1000 + s, device, dt) for s in range(args.seeds)]
    wns = [T.writenoise_torch(model, 5000 + s, device, dt) for s in range(args.seeds)]
    wn2s = [T.writenoise_torch(model, 7000 + s, device, dt) for s in range(args.seeds)]

    C.repair_tail(args.out)
    recs = C.read_jsonl(args.out)
    accept = [a for a in args.accept_anchor.split(",") if a]
    info0 = [r for r in recs if r.get("kind") == "info"]
    if info0 and info0[0].get("heldout_sha") != hashlib.sha256(hidx.tobytes()).hexdigest()[:16]:
        raise SystemExit(f"{args.out}: the held-out images differ from those of the first session; send this message")
    if recs:
        if {r.get("script_sha") for r in recs if r.get("kind") in ("eval", "info", "cal")} - {script_sha}:
            raise SystemExit(f"{args.out} was written by another version of this script; use a new file")
        C.check_anchors(recs, args.anchor_tol, args.anchor_tol_mean, accept=accept, min_group=args.seeds)
    done = {r["key"] for r in recs if r.get("kind") == "eval"}
    cals = {r["key"]: r["rec"] for r in recs if r.get("kind") == "cal"}
    fout = open(args.out, "a")

    def write(rec):
        fout.write(json.dumps(rec) + "\n")
        fout.flush()
        os.fsync(fout.fileno())

    if not recs:
        conv = {k: conversions(tm, masks_np[k], cells_np) for k in MASKS3}
        planes = {}
        for k in MASKS3:
            pr = {L: C.plane_presence(tm["cells"][L], tm["W"][L], masks[k][L]) for L in V.LAYERS}
            nw = {L: float(tm["W"][L].numel()) for L in V.LAYERS}
            planes[k] = {"present": {L: [int(v) for v in pr[L].tolist()] for L in V.LAYERS},
                         "cells_kept": sum(float(pr[L].sum()) * nw[L] for L in V.LAYERS) / (4 * sum(nw.values()))}
        print("digit planes present per layer (x1, x4, x16, x64) and cells kept without empty planes:",
              json.dumps(planes), flush=True)
        write({"kind": "info", "gpu": gpu, "torch": torch.__version__, "n_eval": int(len(X)),
               "per_layer": per_layer, "conversions_per_image": conv, "planes": planes, "protocol_sha": args.protocol_sha,
               "heldout_sha": hashlib.sha256(hidx.tobytes()).hexdigest()[:16], "script_sha": script_sha,
               "common_sha": common_sha})
        print("protected per layer:", json.dumps(per_layer))
        print("conversions per image:", conv, flush=True)

    P = plan(args.seeds)
    if args.only:
        P = [c for c in P if c["exp"] in args.only.split(",")]
    if args.models:
        P = [c for c in P if c["noise"] in args.models.split(",")]
    prev_gpus = {r.get("gpu") for r in recs if r.get("kind") == "eval"}
    if prev_gpus and gpu not in prev_gpus:               # a new GPU type re-runs one 5-bit anchor first (B0.6),
        g = [cellspec("A0g", "layer_aware", "N0", "noadc", 1.0, 0, gpu_check=gpu),      # ideal and 5-bit, and the
             cellspec("A0g", "layer_aware", "N0", "adc_pre", 1.0, 0, gpu_check=gpu)]   # references of
        for c in P:                                      # the checks EQ that are still to run
            if c["exp"] == "EQ" and key(c) not in done and c["t"] != 1.0:
                g.append(cellspec("A0g", c["mask"], "N0", "adc_pre", c["t"], c["seed"], gpu_check=gpu))
        P = g + P
    todo = [c for c in P if key(c) not in done]
    if args.limit:
        todo = todo[:args.limit]
    print(f"plan {len(P)} | done {len(P) - len([c for c in P if key(c) not in done])} | to run {len(todo)}", flush=True)
    for n, c in enumerate(todo):
        t0 = time.time()
        s, t = c["seed"], c["t"]
        wn, n2 = (None, None) if c["noise"] == "clean" else make_noise(c["noise"], wns[s], wn2s[s], tm["cells"])
        res = float(c.get("res", 0.0) or 0.0)
        if res and n2 is None:          # the residual needs the two-array readout; carry the model's own noise into it
            n2 = {L: {"A": wn[L], "R1": torch.zeros_like(wn[L]), "R2": torch.zeros_like(wn[L])} for L in V.LAYERS}
            wn = None
        clip = C.new_counters()
        cal = None
        if c["readout"] == "cal":
            ck = f"{c['mask']}|{c['noise']}|{s}" + ("|res" if res else "")
            if ck not in cals:
                cals[ck] = calibrate(tm, masks[c["mask"]], Xc, wn, n2, res, args.chunk)
                write({"kind": "cal", "key": ck, "rec": cals[ck], "gpu": gpu, "script_sha": script_sha})
            rec_ = cals[ck]
            cal = ({L: [max(r) for r in rec_[L]] for L in V.LAYERS} if c.get("rule") == "shared"
                   else {L: [list(r) for r in rec_[L]] for L in V.LAYERS})
        planes = None
        if c["noise"] in C.PRUNE:
            if n2 is None or c["readout"] in ("cal", "noadcc", "fixedc"):
                raise ValueError("the layout without empty planes: two-array models, noadc or adc_pre only")
            planes = {L: C.plane_presence(tm["cells"][L], tm["W"][L], masks[c["mask"]][L]) for L in V.LAYERS}
        ext_all = ext_for(c["readout"], c["bits"], n2, cal, res, clip, planes=planes)
        h = run(tm, masks[c["mask"]], X, y, nus[s], wn, t, c["readout"], c["bits"], args.chunk, ext_all)
        el = time.time() - t0
        rec = dict(kind="eval", key=key(c), **c, top1=float(h.mean()), elapsed=round(el, 2), gpu=gpu,
                   hits1=C.pack(h), script_sha=script_sha)
        if clip[1]:
            rec.update(C.counter_rates(clip))
        extra = ""
        stop = None
        group_ok = None
        if c["exp"] == "CLEAN":
            rec["p2_ref"] = p2_clean
            rec["diff_clean"] = float(h.mean()) - p2_clean
            extra = f"  P2 clean {100*p2_clean:.2f} diff {100*rec['diff_clean']:+.2f}"
        if c["exp"] in ("A0", "A0g"):
            rk = f"{c['mask']}|{'noADC' if c['readout'] == 'noadc' else '5b'}|{t:.0e}"
            rv = None if args.no_ref else (ref[rk]["vals"][s] if rk in ref else None)
            rec["p2_ref"] = rv
            rec["diff"] = None if rv is None else float(h.mean()) - rv
            if not args.no_ref:
                if rv is None or abs(rec["diff"]) > args.anchor_tol:
                    if key(c) in accept:
                        rec["accepted"] = True
                    else:
                        rec["kind"] = "anchor_fail"
                        stop = "an anchor seed differs from Table I by more than the tolerance"
                if c["exp"] == "A0" and stop is None:
                    gm = C.group_mean_fail(C.read_jsonl(args.out, report=lambda *_: None), rec, args.anchor_tol_mean,
                                           min_group=args.seeds)
                    if gm and gm[0] in accept:
                        group_ok = gm
                    elif gm:
                        stop = f"the mean over the seeds of {gm[0]} differs from Table I by {gm[1]:+.4f}"
            extra = "" if rv is None else f"  P2 {100*rv:.2f} diff {100*rec['diff']:+.2f}"
        if c["exp"] == "EQ":
            a0 = [r for r in C.read_jsonl(args.out, report=lambda *_: None) if r.get("kind") == "eval"
                  and r["exp"] in ("A0", "A0g") and r["readout"] == "adc_pre" and r["t"] == t and r["seed"] == s
                  and r["mask"] == c["mask"]]
            a0 = [r for r in a0 if r.get("gpu") == gpu]         # the reference of the same GPU type
            nd = int((C.unpack(a0[-1]["hits1"], len(X)) != h).sum()) if a0 else None
            rec["eq_ndiff"] = nd
            rec["eq_ok"] = nd is not None and nd <= 2          # a real fault changes many images, not one or two
            if not rec["eq_ok"]:
                rec["kind"] = "anchor_fail"
                stop = "the new readout code does not reproduce P2's 5-bit anchor"
            extra = f"  images that differ from P2's 5-bit anchor: {nd}"
        write(rec)
        if group_ok:
            write({"kind": "anchor_group_accepted", "key": group_ok[0], "mean_diff": group_ok[1], "gpu": gpu,
                   "script_sha": script_sha})
        if stop and rec["kind"] == "eval":
            write({"kind": "anchor_group_fail", "key": C.anchor_group(rec), "detail": stop, "gpu": gpu,
                   "script_sha": script_sha})
        print(f"[{n+1}/{len(todo)}] {c['exp']:4s} {c['mask']:11s} {c['noise']:5s} {c['readout']:7s}{c['bits']}b "
              f"{c.get('rule', ''):6s} t={t:.0e} s{s} top1 {100*h.mean():6.2f} ({el:.1f}s){extra}", flush=True)
        if stop:
            raise SystemExit(f"LeNet anchor check failed ({stop}); stop and send this output")
    fout.close()
    print("finished", flush=True)


if __name__ == "__main__":
    main()
