"""E35 on ResNet-50 (ImageNet): the cells of e35_plan with the ideal readout of E32 or the bit-serial 5-bit readout
of E22c.

The network, its INT8 mapping, the images, the draws and the arrays are E32's (e32_resnet.Prepared and seed_draws,
e32_core.DLayer and gains_at); the ideal readout is E32's effective weight and the 5-bit readout is E22c's
(e22b_resnet.IMCLayer in mode "adc", e22_core.adc_mvm), with the compensation gain of each layer applied after the
converter and the full scale divided by it. Readouts: "ideal" (the 5,000 images), "adc" (5-bit) and "ideal_sub" (the
ideal readout of the images of a 5-bit cell, in the same session and on the same arrays). A result file holds one
JSON line per evaluation and resumes where it stopped; it is refused by a run with other code, settings or GPU type.

Usage
  python e35_resnet.py --parts check,seeds --val-root DIR --out SEEDS.jsonl
  python e35_resnet.py --parts adcA --val-root DIR --out ADC.jsonl
  python e35_resnet.py --parts adcB --val-root DIR --out ADC.jsonl     (after adcA has finished in the same file)
  python e35_resnet.py --selftest --val-root DIR --out SELFTEST.json
      the budgets of the allocations; the 5-bit path at 20 bits reproduces the ideal readout layer by layer (seed
      100, no protection on four layers and layer-aware 5 % on every layer, M2 at 1 s and 10^6 s); the time of the
      5-bit readout per image and the hours of adcA and adcB that follow
  python e35_resnet.py ... --npy X.npy,Y.npy [--random-weights] [--only-seeds S]    (code checks on other images)
"""
import argparse
import functools
import hashlib
import json
import os
import platform
import sys
import time

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for sub in (os.path.join(HERE, "..", "e32"), os.path.join(HERE, "..", "e22", "e22e"), os.path.join(HERE, "e22e")):
    if os.path.isdir(sub):
        sys.path.insert(1, sub)
import e22_core as C           # noqa: E402
import e22_io as IO            # noqa: E402
import e22b_resnet as R        # noqa: E402
import e32_core as E           # noqa: E402
import e32_resnet as E32R      # noqa: E402
import e32_plan as P32         # noqa: E402
import e35_plan as PL          # noqa: E402

CODE = ("e22_core.py", "e22b_resnet.py", "e32_core.py", "e32_resnet.py", "e32_plan.py", "e35_plan.py", "e35_resnet.py")


def code_sha():
    """SHA-256 of the code that computes the evaluations: a result file continues only with the same code."""
    mods = {"e22_core.py": C, "e22b_resnet.py": R, "e32_core.py": E, "e32_resnet.py": E32R, "e32_plan.py": P32,
            "e35_plan.py": PL}
    out = {}
    for name in CODE:
        path = os.path.abspath(__file__) if name == "e35_resnet.py" else mods[name].__file__
        with open(path, "rb") as f:
            out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


def done_keys(rows):
    return {(r["readout"], r["alloc"], r["wn"], r["model"], int(r["seed"]), float(r["t"]), int(r["n"]))
            for r in rows if r.get("kind") == "eval"}


def adc_images(im, n):
    """n images spread evenly over the subset (it is ordered by class, so every class is kept)."""
    return im.subset(PL.adc_index(len(im.y), min(n, len(im.y))))


def build_layers(prep, draws, device):
    """E32's defect-free arrays of one allocation and seed (programming noise on programmed cells)."""
    DLs, ADs, g0 = {}, {}, {}
    for p in prep.paths:
        L = prep.layers[p]
        wnz_a, nuz_a, nuw = draws[p]
        g0_np, _ = C.programmed(L.dig, wnz_a.astype(np.float64), nuz_a.astype(np.float64), nuw.astype(np.float64),
                                "M2", "phys")
        DLs[p] = E.DLayer(L, g0_np, device)
        ADs[p] = E.nofault_arm(DLs[p], "phys")
        g0[p] = DLs[p].at(1.0)
    return DLs, ADs, g0


def set_nu(prep, DLs, draws, m):
    for p in prep.paths:
        L = prep.layers[p]
        DLs[p].set_nu(E.drift_nu(L.dig, draws[p][1].astype(np.float64), draws[p][2].astype(np.float64), m))


def set_readout(imc, prep, DLs, ADs, gt, gains, t, readout, device):
    for p in prep.paths:
        if readout == "adc":
            gv = torch.as_tensor(gains[p], device=device, dtype=torch.float32).reshape(-1)
            gv = gv.expand(4).clone() if gv.numel() == 1 else gv
            imc[p].state = (DLs[p], gt[p], ADs[p], t, gv)
        else:
            imc[p].W_eff = C.effective_weight(DLs[p], gt[p], ADs[p], t, gains[p])
    R.set_mode(imc, "adc" if readout == "adc" else "ideal")


def clear(imc):
    for m in imc.values():
        m.state = None
        m.W_eff = None


def gpu_name(device):
    return torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu"


def run(args, model, imc, im, device):
    parts = args.parts.split(",")
    meta = {"script": "e35_resnet", "n_img": int(len(im.y)), "subset_seed": args.subset_seed,
            "model": "random weights (code check)" if args.random_weights else "torchvision resnet50 IMAGENET1K_V1",
            "images": args.npy or "imagenet val", "device": str(device), "gpu_name": gpu_name(device),
            "torch": torch.__version__, "python": platform.python_version(),
            "tf32": os.environ.get("NVIDIA_TF32_OVERRIDE", "unset"), "cudnn_tf32": torch.backends.cudnn.allow_tf32,
            "batch": args.batch, "batch_adc": args.batch_adc,
            "code": code_sha()}
    IO.check_meta(args.out, meta)
    rows = IO.load_rows(args.out)
    gate = None
    if "adcB" in parts:
        old = [r for r in rows if r.get("kind") == "gate"]
        if old:                        # a resumed file keeps the budgets it chose
            gate = old[0]
        else:
            gate = PL.gate_from_rows(rows)
            if gate is None:
                raise SystemExit(f"adcB needs the finished adcA in {args.out}: run part adcA first, in a call "
                                 "of its own")
            gate = dict(kind="gate", **gate)
            IO.append_row(args.out, gate)
            rows.append(gate)
        print(f"adcB budgets from adcA: layer-aware {gate['la']} (gate passed: {gate['la_passed']}), uniform "
              f"{gate['u']} (gate passed: {gate['u_passed']}); converter cost at 1 s: "
              + ", ".join(f"{a} {v['cost']:+.1f}" for a, v in gate["table"].items()), flush=True)
    cells = PL.plan(parts, gate)
    if args.only_seeds:
        keep = {int(v) for v in args.only_seeds.split(",")}
        cells = [c for c in cells if c["seed"] in keep]
    if len(im.y) < PL.N_FULL:          # code checks on fewer images: every cell takes what there is
        cells = [dict(c, n=len(im.y) if c["readout"] == "ideal" else min(c["n"], len(im.y))) for c in cells]
        seen = set()
        cells = [c for c in cells if not (PL.key(c) in seen or seen.add(PL.key(c)))]
    done = done_keys(rows)
    todo = [c for c in cells if PL.key(c) not in done]
    print(f"plan {len(cells)} evaluations, {len(cells) - len(todo)} done; {len(im.y)} images", flush=True)
    if not todo:
        print("done", flush=True)
        return
    subsets = {}
    groups = {}
    for c in todo:                     # in plan order: one group per (allocation, seed): one set of arrays
        groups.setdefault((c["alloc"], c["seed"]), []).append(c)
    left = {r: sum(1 for c in todo if c["readout"] == r) for r in ("ideal", "adc", "ideal_sub")}
    spent = {r: [] for r in left}
    k = len(cells) - len(todo)
    prep, draws, draws_key = None, None, None
    for (alloc, seed), cs in groups.items():
        if prep is None or prep.alloc != alloc:
            prep = E32R.Prepared(imc, alloc, args.sens)                  # one allocation in memory at a time
            prep.alloc = alloc
        if draws_key != seed:                                            # the draws depend on the seed only
            tp = time.time()
            draws, draws_key = E32R.seed_draws(prep, seed), seed
            print(f"seed {seed}: draws ready ({time.time() - tp:.0f} s)", flush=True)
        tp = time.time()
        DLs, ADs, g0 = build_layers(prep, draws, device)
        IO.append_row(args.out, dict(kind="info", alloc=alloc, seed=seed, wn="phys", share=prep.share,
                                     gpu=gpu_name(device), sec=time.time() - tp))
        cur = None
        for c in sorted(cs, key=lambda x: (x["model"] != "t0", x["model"], x["t"])):
            m, t = c["spec"], c["t"]
            if (c["model"], t) != cur:
                cur = (c["model"], t)
                if m is None:
                    assert t == 1.0
                    gt, gains, filled = g0, {p: 1.0 for p in prep.paths}, []
                else:
                    set_nu(prep, DLs, draws, m)
                    gt = {p: DLs[p].at(t) for p in prep.paths}
                    gains, filled = E.gains_at(DLs, ADs, g0, gt, t, m)
            readout, n = c["readout"], c["n"]
            if readout == "ideal":
                images = im
            else:
                if n not in subsets:
                    subsets[n] = adc_images(im, n)
                images = subsets[n]
            t0 = time.time()
            set_readout(imc, prep, DLs, ADs, gt, gains, t, readout, device)
            hits = R.evaluate(model, images, args.batch_adc if readout == "adc" else args.batch)
            clear(imc)
            sec = time.time() - t0
            IO.append_row(args.out, dict(
                kind="eval", part=c["part"], readout=readout, alloc=alloc, wn="phys", model=c["model"], spec=m,
                seed=seed, t=t, n=int(len(images.y)), acc=float(hits.mean()), hits=IO.pack_hits(hits),
                gain={p: float(torch.as_tensor(gains[p]).reshape(-1)[0]) for p in prep.paths}, filled=filled, sec=sec))
            k += 1
            spent[readout].append(sec)
            left[readout] -= 1
            eta = "; ".join(f"{r} about {np.mean(spent[r]) * left[r] / 60:.0f} min left" if spent[r] else
                            f"{r} {left[r]} left, not yet timed" for r in left if left[r] > 0) or "nothing left"
            print(f"[{k}/{len(cells)}] {c['part']:5s} {readout:9s} {alloc:5s} {c['model']:20s} seed {seed} t={t:<7g} "
                  f"n={len(images.y)} top-1 {hits.mean():.4f} ({sec:.1f} s; {eta})", flush=True)
        del DLs, ADs, g0
        if device.type == "cuda":
            torch.cuda.empty_cache()
    print("done", flush=True)


def selftest(args, model, imc, im, device):
    """The budgets of every allocation within 1e-4. The 5-bit path at 20 bits against the ideal readout, layer by
    layer, on eight images (seed 100; no protection on four layers and layer-aware 5 % on every layer; M2 at 1 s and
    10^6 s): the largest difference of a layer output, relative to its largest magnitude, below 1e-3; the 5-bit
    error is reported. The time of the 5-bit readout per image (one batch to warm up, then two timed) and the hours of
    adcA and adcB that follow. Exit code 2 when a check fails."""
    out, ok = {}, True
    for a in PL.A_ALLOCS[1:]:
        share = E32R.Prepared(imc, a, args.sens).share
        out[f"share_{a}"] = share
        ok &= abs(share - float(a.lstrip("lau")) / 100.0) < 1e-4
    x8 = im.batch(0, 8)
    orig = C.adc_mvm
    for alloc in ("none", "la5"):
        prep = E32R.Prepared(imc, alloc, args.sens)
        draws = E32R.seed_draws(prep, 100)
        DLs, ADs, g0 = build_layers(prep, draws, device)
        set_nu(prep, DLs, draws, PL.M2)
        names = list(prep.paths)
        test = ([names[0], next(p for p in names if imc[p].shape[2:] == (3, 3)), names[-2], names[-1]]
                if alloc == "none" else names)
        for t in (1.0, 1e6):
            gt = g0 if t == 1.0 else {p: DLs[p].at(t) for p in prep.paths}
            gains = {p: 1.0 for p in prep.paths} if t == 1.0 else E.gains_at(DLs, ADs, g0, gt, t, PL.M2)[0]
            set_readout(imc, prep, DLs, ADs, gt, gains, t, "ideal", device)
            inputs = {}
            hooks = [imc[p].register_forward_pre_hook(lambda mod, inp, _p=p: inputs.__setitem__(_p, inp[0].detach()))
                     for p in test]
            with torch.no_grad():
                model(x8)
            for h in hooks:
                h.remove()
            e20s, e5s = [], []
            for p in test:
                lay = imc[p]
                with torch.no_grad():
                    lay.mode = "ideal"
                    yi = lay(inputs[p])
                    gv = torch.as_tensor(gains[p], device=device, dtype=torch.float32).reshape(-1).expand(4).clone()
                    lay.state = (DLs[p], gt[p], ADs[p], t, gv)
                    lay.mode = "adc"
                    try:
                        C.adc_mvm = functools.partial(orig, adc_bits=20)
                        y20 = lay(inputs[p])
                    finally:
                        C.adc_mvm = orig
                    y5 = lay(inputs[p])
                    lay.state = None
                scale = float(yi.abs().max())
                e20 = float((y20 - yi).abs().max()) / scale if scale > 0 else 0.0
                rms = float(yi.pow(2).mean().sqrt())
                e5 = float((y5 - yi).pow(2).mean().sqrt()) / rms if rms > 0 else 0.0
                e20s.append(e20)
                e5s.append(e5)
                if alloc == "none":
                    out[f"adc20_vs_ideal_{alloc}_{p}_{t:g}"] = e20
                    out[f"adc5_rms_rel_{alloc}_{p}_{t:g}"] = e5
            out[f"adc20_vs_ideal_{alloc}_max_{t:g}"] = max(e20s)
            out[f"adc5_rms_rel_{alloc}_median_{t:g}"] = float(np.median(e5s))
            ok &= max(e20s) < 1e-3
            clear(imc)
        del DLs, ADs, g0
    # time of the 5-bit readout (layer-aware 5 %, M2 at 10^6 s)
    prep = E32R.Prepared(imc, "la5", args.sens)
    draws = E32R.seed_draws(prep, 100)
    DLs, ADs, g0 = build_layers(prep, draws, device)
    set_nu(prep, DLs, draws, PL.M2)
    gt = {p: DLs[p].at(1e6) for p in prep.paths}
    gains, _ = E.gains_at(DLs, ADs, g0, gt, 1e6, PL.M2)
    set_readout(imc, prep, DLs, ADs, gt, gains, 1e6, "adc", device)
    bs = args.batch_adc
    probe = adc_images(im, 3 * bs)
    with torch.no_grad():
        model(probe.batch(0, bs))                                         # warm-up
        if device.type == "cuda":
            torch.cuda.synchronize()
        t0 = time.time()
        for a in (bs, 2 * bs):
            model(probe.batch(a, a + bs))
        if device.type == "cuda":
            torch.cuda.synchronize()
    per = (time.time() - t0) / (2 * bs)
    clear(imc)
    del DLs, ADs, g0, gt
    n_a = sum(1 for c in PL.PLAN["adcA"] if c["readout"] == "adc")
    n_b = sum(1 for c in PL.adc_b_cells("la50", "u50") if c["readout"] == "adc")
    out["adc_seconds_per_image"] = per
    out["adcA_hours"] = per * PL.N_A * n_a / 3600.0
    out["adcB_hours"] = per * PL.N_B * n_b / 3600.0
    out["gpu"] = gpu_name(device)
    out["pass"] = bool(ok)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    for k_, v in out.items():
        print(f"  {k_}: {v}")
    print(f"5-bit readout: {per:.3f} s per image; adcA ({n_a} evaluations of {PL.N_A} images) about "
          f"{out['adcA_hours']:.1f} h, adcB ({n_b} of {PL.N_B}) about {out['adcB_hours']:.1f} h", flush=True)
    print("SELFTEST", "PASS" if ok else "FAIL", flush=True)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default="", help="comma list of " + ",".join(PL.ORDER))
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument("--val-root")
    ap.add_argument("--n-images", type=int, default=5000)
    ap.add_argument("--subset-seed", type=int, default=42)
    ap.add_argument("--cache-dir", default=".")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--batch", type=int, default=250)
    ap.add_argument("--batch-adc", type=int, default=16)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--sens", default=E32R.SENS)
    ap.add_argument("--only-seeds", default="", help="restrict to these seeds (code checks)")
    ap.add_argument("--npy", default="", help="X.npy,Y.npy of normalized images (code checks)")
    ap.add_argument("--random-weights", action="store_true", help="ResNet-50 with seeded random weights (code checks)")
    args = ap.parse_args()
    if not args.selftest:
        for p in args.parts.split(","):
            if p not in PL.ORDER:
                ap.error(f"unknown part {p}")
    torch.set_grad_enabled(False)
    device = torch.device(args.device)
    if device.type == "cuda" and torch.cuda.get_device_capability(device)[0] >= 8:
        torch.backends.cudnn.allow_tf32 = False      # full FP32: from Ampere on, convolutions use TF32 by default;
        torch.backends.cuda.matmul.allow_tf32 = False    # a T4 keeps E32's settings
    from torchvision import models
    if args.random_weights:
        torch.manual_seed(0)
        model = models.resnet50(weights=None).eval()
    else:
        model = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V1).eval()
    imc = R.wrap(model)
    model = model.to(device)
    if args.npy:
        xp, yp = args.npy.split(",")
        X, y = np.load(xp, mmap_mode="r"), np.load(yp)
        im = R.Images(np.asarray(X[:args.n_images]), y[:args.n_images], device, normalized=True)
    else:
        X, y = R.load_imagenet(args.val_root, args.n_images, args.subset_seed, args.cache_dir, args.workers)
        im = R.Images(np.asarray(X), y, device)
    R.calibrate(model, imc, im, n=min(256, len(im.y)))
    print(f"{len(imc)} PCM layers, {sum(m.w_orig.numel() for m in imc.values())} weights; {len(im.y)} images; "
          f"device {device}", flush=True)
    if args.selftest:
        sys.exit(0 if selftest(args, model, imc, im, device) else 2)
    run(args, model, imc, im, device)


if __name__ == "__main__":
    main()
