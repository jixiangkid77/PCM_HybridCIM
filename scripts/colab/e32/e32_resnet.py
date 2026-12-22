"""E32 / E33 on ResNet-50 (ImageNet, ideal readout): the defect-free array of E22 under the drift models
and allocations of e32_plan.

The network, its INT8 mapping, the images and the evaluation are E22's (e22b_resnet: torchvision
ResNet-50 IMAGENET1K_V1, per-layer weight scale max|w| / 127, INT8 inputs scaled on the first 256
images, the 5,000-image subset of P2 with subset seed 42). A result file holds one JSON line per
evaluation and resumes where it stopped.

Usage
  python e32_resnet.py --parts check,mu,need,prot,budget,noise --val-root DIR --out OUT.jsonl
  python e32_resnet.py --selftest --val-root DIR --out SELFTEST.json     (invariants of the model, seed 100)
  python e32_resnet.py ... --npy X.npy,Y.npy [--random-weights]    (code checks on other images)
"""
import argparse
import hashlib
import json
import os
import platform
import sys
import time

import math

import numpy as np
import torch

MU = 0.049
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for sub in (os.path.join(HERE, "..", "e22", "e22e"), os.path.join(HERE, "e22e")):
    if os.path.isdir(sub):
        sys.path.insert(1, sub)
import e22_core as C           # noqa: E402
import e22_io as IO            # noqa: E402
import e22b_resnet as R        # noqa: E402
import e32_core as E           # noqa: E402
import e32_plan as PL          # noqa: E402

SENS = os.path.join(HERE, "..", "..", "..", "data", "p1_resnet50", "Data_StepB1_LayerSensitivity_AGG.csv")


CODE = ("e22_core.py", "e22b_resnet.py", "e32_core.py", "e32_resnet.py", "e32_plan.py")


def code_sha():
    """SHA-256 of the code that computes the evaluations: a result file continues only with the same code."""
    out = {}
    for name in CODE:
        mod = {"e22_core.py": C, "e22b_resnet.py": R, "e32_core.py": E, "e32_plan.py": PL}.get(name)
        path = os.path.abspath(__file__) if name == "e32_resnet.py" else mod.__file__
        with open(path, "rb") as f:
            out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


def done_keys(rows):
    return {(r["alloc"], r["wn"], r["model"], int(r["seed"]), float(r["t"]))
            for r in rows if r.get("kind") == "eval"}


class Prepared:
    """Integer weights, masks and E22 Layers of one allocation."""

    def __init__(self, imc, alloc, sens_path):
        self.ratios = E.allocation_ratios(alloc, imc, sens_path)
        if alloc == "la50":            # P1's allocation at 50 % must be P2's ratios
            bad = [p for p in imc if abs(self.ratios[p + ".weight"] - R.LA50[p + ".weight"]) > 0.0]
            if bad:
                raise SystemExit(f"la50 differs from P2's ratios in {bad[:3]}")
        self.masks = E.masks_for_ratios(imc, self.ratios)
        self.paths = list(imc)
        self.layers = {p: C.Layer(p, imc[p].Wq4.reshape(imc[p].shape[0], -1).cpu().numpy().astype(np.int64),
                                  self.masks[p]) for p in self.paths}
        self.share = E.protected_share(self.masks)


def seed_draws(prep, seed):
    """E22's draws of one seed, reduced to the active-polarity cells (the cells a weight of either sign
    programs; a protected weight programs none, so the choice of its column does not matter)."""
    out = {}
    for li, p in enumerate(prep.paths):
        Wq = prep.layers[p].Wq
        dr = C.layer_draws(seed, li, Wq.shape)
        n = Wq.size
        ar = np.arange(n)
        pol = (Wq.ravel() < 0).astype(np.int64)
        out[p] = (dr["wnz"].reshape(n, 2, 4)[ar, pol], dr["nuz"].reshape(n, 2, 4)[ar, pol], dr["nuw"].ravel())
        del dr
    return out


def run(args, model, imc, im, device):
    cells = PL.plan(args.parts.split(","))
    if args.only_seeds:
        keep = {int(s) for s in args.only_seeds.split(",")}
        cells = [c for c in cells if c["seed"] in keep]
    meta = {"script": "e32_resnet", "n_img": int(len(im.y)), "subset_seed": args.subset_seed,
            "model": "random weights (code check)" if args.random_weights else
            "torchvision resnet50 IMAGENET1K_V1", "images": args.npy or "imagenet val",
            "device": str(device), "torch": torch.__version__, "python": platform.python_version(),
            "tf32": os.environ.get("NVIDIA_TF32_OVERRIDE", "unset"), "code": code_sha()}
    IO.check_meta(args.out, meta)
    done = done_keys(IO.load_rows(args.out))
    todo = [c for c in cells if PL.key(c) not in done]
    print(f"plan {len(cells)} evaluations, {len(cells) - len(todo)} done; {len(im.y)} images", flush=True)
    if not todo:
        print("done", flush=True)
        return
    gpu = torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu"
    t_start, k0 = time.time(), len(cells) - len(todo)
    k = k0
    groups = {}
    for c in todo:                     # one group per (allocation, seed, write noise): one set of g0
        groups.setdefault((c["alloc"], c["seed"], c["wn"]), []).append(c)
    preps = {}
    draws_seed, draws = None, None
    for (alloc, seed, wn) in sorted(groups, key=lambda g: (g[1], g[0], g[2])):
        if alloc not in preps:
            preps = {alloc: Prepared(imc, alloc, args.sens)}       # one allocation in memory at a time
        prep = preps[alloc]                                          # (the draws depend on the seed only)
        if draws_seed != seed:
            tp = time.time()
            draws, draws_seed = seed_draws(prep, seed), seed
            print(f"seed {seed}: draws ready ({time.time() - tp:.0f} s)", flush=True)
        tp = time.time()
        DLs, ADs, g0 = {}, {}, {}
        for p in prep.paths:
            L = prep.layers[p]
            wnz_a, nuz_a, nuw = draws[p]
            g0_np, _ = C.programmed(L.dig, wnz_a.astype(np.float64), nuz_a.astype(np.float64),
                                    nuw.astype(np.float64), "M2", wn)
            DLs[p] = E.DLayer(L, g0_np, device)
            ADs[p] = E.nofault_arm(DLs[p], wn)
            g0[p] = DLs[p].at(1.0)
        IO.append_row(args.out, dict(kind="info", alloc=alloc, seed=seed, wn=wn, share=prep.share, gpu=gpu,
                                     n_full=sum(int(prep.layers[p].prot.all()) for p in prep.paths),
                                     sec=time.time() - tp))
        by_model = {}
        for c in groups[(alloc, seed, wn)]:
            by_model.setdefault(c["model"], []).append(c)
        for mid, cs in by_model.items():
            m = cs[0]["spec"]
            if m is not None:
                for p in prep.paths:
                    L = prep.layers[p]
                    DLs[p].set_nu(E.drift_nu(L.dig, draws[p][1].astype(np.float64), draws[p][2].astype(np.float64), m))
            for c in sorted(cs, key=lambda x: x["t"]):
                t = c["t"]
                t0 = time.time()
                if m is None:
                    assert t == 1.0
                    gt, gains, filled = g0, {p: 1.0 for p in prep.paths}, []
                else:
                    gt = {p: DLs[p].at(t) for p in prep.paths}
                    gains, filled = E.gains_at(DLs, ADs, g0, gt, t, m)
                for p in prep.paths:
                    imc[p].W_eff = C.effective_weight(DLs[p], gt[p], ADs[p], t, gains[p])
                R.set_mode(imc, "ideal")
                hits = R.evaluate(model, im, args.batch)
                IO.append_row(args.out, dict(
                    kind="eval", part=c["part"], alloc=alloc, wn=wn, model=mid, spec=m, seed=seed, t=t,
                    n=int(len(im.y)), acc=float(hits.mean()), hits=IO.pack_hits(hits),
                    gain={p: float(torch.as_tensor(gains[p]).reshape(-1)[0]) for p in prep.paths}, filled=filled,
                    sec=time.time() - t0))
                k += 1
                rate = (time.time() - t_start) / max(k - k0, 1)
                print(f"[{k}/{len(cells)}] {c['part']:6s} {alloc:5s} {wn:4s} {mid:22s} seed {seed} t={t:<7g} "
                      f"top-1 {hits.mean():.4f} ({time.time() - t0:.1f} s; about {rate * (len(cells) - k) / 60:.0f} "
                      f"min left)", flush=True)
        del DLs, ADs, g0
        if device.type == "cuda":
            torch.cuda.empty_cache()
    print("done", flush=True)


def selftest(args, model, imc, device):
    """Invariants of the model on seed 100 (allocation none, programming noise on programmed cells): the IBM
    model at w = 1 is the M2 model; the effective weights do not depend on the mean of the exponent (open and
    closed loop, per weight and per cell); the closed loop keeps the slope of the effective against the integer
    weights at 1 and the open loop's slope is its gain bias exp(sd^2 ln^2 t / 2), both within 0.3 %; every
    allocation protects its budget. Exit code 2 when an invariant fails."""
    out, ok = {}, True
    for a in ("la5", "la10", "la20", "la30", "la50", "u5", "u10", "u20", "u30", "u50"):
        share = Prepared(imc, a, args.sens).share
        beta = float(a[2:] if a.startswith("la") else a[1:]) / 100.0
        out[f"share_{a}"] = share
        ok &= abs(share - beta) < 1e-4
    prep = Prepared(imc, "none", args.sens)
    draws = seed_draws(prep, 100)
    DLs, ADs, g0 = {}, {}, {}
    for p in prep.paths:
        L = prep.layers[p]
        g0_np, _ = C.programmed(L.dig, draws[p][0].astype(np.float64), draws[p][1].astype(np.float64),
                                draws[p][2].astype(np.float64), "M2", "phys")
        DLs[p] = E.DLayer(L, g0_np, device)
        ADs[p] = E.nofault_arm(DLs[p], "phys")
        g0[p] = DLs[p].at(1.0)
    def nu_prog(p, m):            # the exponent of the programmed cells (digit > 0); the others hold no conductance
        L = prep.layers[p]
        return E.drift_nu(L.dig, draws[p][1].astype(np.float64), draws[p][2].astype(np.float64), m)[L.dig > 0]

    same = all(np.array_equal(nu_prog(p, E.ibm_model(1.0)), nu_prog(p, PL.M2_DRIFT)) for p in prep.paths)
    out["ibm_w1_equals_m2"] = same
    ok &= same

    def weights(m, t):
        for p in prep.paths:
            DLs[p].set_nu(E.drift_nu(prep.layers[p].dig, draws[p][1].astype(np.float64), draws[p][2].astype(np.float64), m))
        gt = {p: DLs[p].at(t) for p in prep.paths}
        gains, _ = E.gains_at(DLs, ADs, g0, gt, t, m)
        return {p: C.effective_weight(DLs[p], gt[p], ADs[p], t, gains[p]) for p in prep.paths}

    wmax = max(float(DLs[p].Wq.abs().max()) for p in prep.paths)
    for dr, lp in (("c", "closed"), ("w", "open"), ("w", "closed"), ("c", "open")):
        Wa = weights(E.g_model(0.031, 0.016, dr, lp), 1e6)
        Wb = weights(E.g_model(0.10, 0.016, dr, lp), 1e6)
        d = max(float((Wa[p] - Wb[p]).abs().max()) for p in prep.paths) / wmax
        out[f"mu_invariance_{dr}_{lp}"] = d
        ok &= d < 1e-5
        del Wa, Wb

    def slope(W):
        num = sum(float((W[p].reshape(-1).double() * DLs[p].Wq.double()).sum()) for p in prep.paths)
        den = sum(float((DLs[p].Wq.double() ** 2).sum()) for p in prep.paths)
        return num / den

    for sd in (0.008, 0.03):
        for t in (1e6, 3e7):
            sc = slope(weights(E.g_model(MU, sd, "c", "closed"), t))
            so = slope(weights(E.g_model(MU, sd, "c", "open"), t))
            bias = math.exp(sd * sd * math.log(t) ** 2 / 2.0)
            out[f"slope_closed_{sd:g}_{t:g}"] = sc
            out[f"slope_open_{sd:g}_{t:g}"] = so
            out[f"open_bias_{sd:g}_{t:g}"] = bias
            ok &= abs(sc - 1.0) < 0.003 and abs(so / bias - 1.0) < 0.003
    out["pass"] = bool(ok)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    for k, v in out.items():
        print(f"  {k}: {v}")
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
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--sens", default=SENS)
    ap.add_argument("--only-seeds", default="", help="restrict to these seeds (code checks)")
    ap.add_argument("--npy", default="", help="X.npy,Y.npy of normalized images (code checks)")
    ap.add_argument("--random-weights", action="store_true", help="ResNet-50 with seeded random weights (code checks)")
    args = ap.parse_args()
    if not args.selftest:
        for p in args.parts.split(","):
            if p not in PL.PLAN:
                ap.error(f"unknown part {p}")
    torch.set_grad_enabled(False)
    device = torch.device(args.device)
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
        sys.exit(0 if selftest(args, model, imc, device) else 2)
    run(args, model, imc, im, device)


if __name__ == "__main__":
    main()
