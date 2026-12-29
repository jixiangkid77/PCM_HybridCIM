"""E44 on ResNet-50: the cells of e44_plan with a converter of any resolution, its full scale fixed or set after programming.

The network, its INT8 weights, images, draws, arrays, drift and gains are those of E32 and E35, the masks those of E40 and E42.1. New is the
readout: one conversion per input bit, digit, sign and 64 rows as in e22_core.adc_mvm, with the resolution and the full scale of the plan.
Digits without a programmed cell and input bits that no activation uses give zero sums and are left out. On a GPU the partial sums are
computed in half precision if the self-test finds the difference from single precision small.

  python e44_net.py --parts check --val-root DIR --out CHECK.jsonl          three cells of E32, by the driver of E35
  python e44_net.py --selftest --val-root DIR --out SELFTEST.json           budgets; this readout against the ideal one and that of E35;
                                                                            half or single precision; its time per image
  python e44_net.py --parts first,six,five [--single] --val-root DIR --out RESULT.jsonl
A result file holds one JSON line per evaluation and goes on where it stopped, with the same code, images and GPU type.
"""
import argparse
import hashlib
import json
import os
import platform
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e44_plan as PL          # noqa: E402
import e42_1_net as N          # noqa: E402

B, C, E, E32R, IO, R = N.B, N.C, N.E, N.E32R, N.B.IO, N.R
SUB = C.SUB


def code_sha():
    out = N.code_sha()
    for name in ("e44_plan.py", "e44_net.py"):
        with open(os.path.join(HERE, name), "rb") as f:
            out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


# ------------------------------------------------------------------ the arrays of a layer behind their converters
class Columns:
    """The programmed cells of one layer as matrices (subarray, output, 64 rows), one per sign and digit"""

    def __init__(self, DL, g_t, AD, t, gain, half):
        G, self.exact, corr = C.cell_tensors(DL, g_t, AD, t)
        assert not bool(corr.any())                                         # no defective cells here
        self.out, self.K = G.shape[0], G.shape[1]
        self.T = (self.K + SUB - 1) // SUB
        self.gain = float(torch.as_tensor(gain).reshape(-1)[0])
        self.rows = [min(SUB, self.K - a) for a in range(0, self.K, SUB)]
        self.dtype = torch.half if half else torch.float32
        self.planes = []
        for s in range(2):
            for j in range(4):
                w = G[:, :, s, j]
                if bool((w != 0).any()):
                    w = F.pad(w, (0, self.T * SUB - self.K)).reshape(self.out, self.T, SUB).permute(1, 0, 2)
                    self.planes.append((s, j, w.contiguous().to(self.dtype)))

    def scale(self, conv, top):
        """full scale per digit and subarray"""
        bits, own = PL.CONV[conv]
        full = [[(min(3.0 * r, top[j]) if own else 3.0 * r) / self.gain for r in self.rows] for j in range(4)]
        self.levels, self.full = float(2 ** bits - 1), full

    def sums(self, V, top=None):
        """V (K, M) integer activations -> accumulated digital sum (out, M) without the exact weights; top: largest partial sum per digit"""
        Vi = F.pad(V.to(torch.int32), (0, 0, 0, self.T * SUB - self.K))
        res = torch.zeros((self.out, V.shape[1]), device=V.device, dtype=torch.float32)
        for i in range(8):
            b = (Vi >> i) & 1
            if not bool(b.any()):
                continue
            b, bw = b.reshape(self.T, SUB, -1).to(self.dtype), float(-(1 << i) if i == 7 else (1 << i))
            for s, j, w in self.planes:
                x = torch.bmm(w, b)
                if top is not None:
                    top[j] = max(top[j], float(x.max()))
                    continue
                f = self.full[j]
                up = torch.tensor([self.levels / v if v > 0 else 0.0 for v in f], device=x.device, dtype=self.dtype)[:, None, None]
                x = x.mul_(up).round_().clamp_(0, self.levels)
                y = x[:-1].sum(0, dtype=torch.float32) * (f[0] / self.levels) + x[-1].float() * (f[-1] / self.levels)
                res.add_(y, alpha=bw * float(4 ** j) * (-1.0 if s else 1.0))
        return res * self.gain


def forward(self, xq):
    """in the place of IMCLayer._adc, for the state that prepare() gives a layer"""
    q = self.state
    if q["exact"] is not None:                                              # a layer without an array
        return self._lin(xq, q["exact"].reshape(self.shape))
    col, top = q["col"] or q["make"](), q["top"]
    if q["conv"]:
        col.scale(*q["conv"])
    if self.is_conv:
        n, (H, W), (kh, kw) = xq.shape[0], xq.shape[2:], self.shape[2:]
        OH = (H + 2 * self.padding[0] - self.dilation[0] * (kh - 1) - 1) // self.stride[0] + 1
        OW = (W + 2 * self.padding[1] - self.dilation[1] * (kw - 1) - 1) // self.stride[1] + 1
        V = F.unfold(xq, (kh, kw), self.dilation, self.padding, self.stride)
        V = V.permute(1, 0, 2).reshape(V.shape[1], -1)
    else:
        V = xq.t()
    acc = torch.empty((col.out, V.shape[1]), device=V.device, dtype=torch.float32)
    step = max(1, int((2.5e8 if V.is_cuda else 2e7) // (col.T * col.out)))
    for a in range(0, V.shape[1], step):
        v = V[:, a:a + step]
        acc[:, a:a + step] = col.exact @ v + (col.sums(v, top) if top is None else ideal_part(col, v, top))
    if self.is_conv:
        return acc.reshape(col.out, n, OH * OW).permute(1, 0, 2).reshape(n, col.out, OH, OW)
    return acc.t()


def ideal_part(col, v, top):
    """no conversion: the sums as they are, and the largest of them per digit"""
    col.sums(v, top)
    w = sum((-1.0 if s else 1.0) * float(4 ** j) * m.float() for s, j, m in col.planes)                # (T, out, 64)
    v = F.pad(v, (0, 0, 0, col.T * SUB - col.K)).reshape(col.T, SUB, -1)
    return torch.bmm(w, v).sum(0) * col.gain


OLD = R.IMCLayer._adc                      # the readout of E35, for the self-test
R.IMCLayer._adc = forward


def state(DL, g_t, AD, t, gain, half, keep=True):
    """columns of a layer, kept or made anew in every batch (keep = False, for little memory)"""
    if not DL.L.has_array:
        return {"exact": DL.exactW}
    make = lambda: Columns(DL, g_t, AD, t, gain, half)
    return {"exact": None, "make": make, "col": make() if keep else None, "conv": None, "top": None}


def prepare(imc, prep, DLs, ADs, gt, gains, t, half, keep=True):
    for p in prep.paths:
        imc[p].state = state(DLs[p], gt[p], ADs[p], t, gains[p], half, keep)
    R.set_mode(imc, "adc")


def largest_sums(model, imc, images, batch):
    """largest partial sum of every layer and digit over `images`, at 1 s"""
    top = {p: [0.0] * 4 for p in imc}
    for p, m in imc.items():
        m.state["top"] = top[p]
    R.evaluate(model, images, batch)
    for m in imc.values():
        m.state["top"] = None
    return top


def set_converter(imc, conv, top):
    for p, m in imc.items():
        m.state["conv"] = (conv, top[p] if top else None)


# ------------------------------------------------------------------ run
def arrays(imc, prep, alloc, seed, sens, draws, device):
    if prep is None or prep.alloc != alloc:
        prep = E32R.Prepared(imc, alloc, sens)
        prep.alloc = alloc
    if draws is None or draws[0] != seed:
        draws = (seed, E32R.seed_draws(prep, seed))
    return (prep, draws) + B.build_layers(prep, draws[1], device)


def run(args, model, imc, im, device):
    half = device.type == "cuda" and not args.single
    use, rest = PL.images(len(im.y), args.n)
    ev, other = im.subset(use), im.subset(np.asarray(rest))
    N.CHECK(args.out, {"script": "e44_net", "n_img": int(len(im.y)), "n": int(len(ev.y)), "n_set": int(len(other.y)), "subset_seed": args.subset_seed,
                             "model": "random weights (code check)" if args.random_weights else "torchvision resnet50 IMAGENET1K_V1", "images": args.npy or "imagenet val",
                             "device": str(device), "gpu_name": B.gpu_name(device), "torch": torch.__version__, "python": platform.python_version(),
                             "half": half, "batch": args.batch, "batch_adc": args.batch_adc, "code": code_sha()})
    done = {PL.key(r) for r in IO.load_rows(args.out) if r.get("kind") == "eval"}
    cells = [c for c in PL.plan(args.parts.split(",")) if not args.only_seeds or str(c["seed"]) in args.only_seeds.split(",")]
    todo, groups = [c for c in cells if PL.key(c) not in done], {}
    print(f"plan {len(cells)} evaluations, {len(cells) - len(todo)} done; {len(ev.y)} images, {len(other.y)} others for the full scale", flush=True)
    for c in todo:
        groups.setdefault((c["alloc"], c["seed"]), []).append(c)
    k, left, spent = len(cells) - len(todo), {b: sum((c["conv"] == "ideal") == b for c in todo) for b in (True, False)}, {True: [], False: []}
    prep = draws = None
    for (alloc, seed), cs in sorted(groups.items(), key=lambda g: (g[0][1], PL.ALLOCS.index(g[0][0]))):
        t0 = time.time()
        prep, draws, DLs, ADs, g0 = arrays(imc, prep, alloc, seed, args.sens, draws, device)
        ones, top = {p: 1.0 for p in prep.paths}, None
        if any(PL.CONV.get(c["conv"], (0, False))[1] for c in cs):
            prepare(imc, prep, DLs, ADs, g0, ones, 1.0, half, device.type == "cuda")
            top = largest_sums(model, imc, other, args.batch_adc)
            B.clear(imc)
        IO.append_row(args.out, dict(kind="info", alloc=alloc, seed=seed, share=prep.share, largest_sums=top, sec=time.time() - t0))
        for case in sorted({c["case"] for c in cs}, key=list(PL.SPEC).index):
            m, t = PL.SPEC[case], 1.0 if case == "t0" else PL.T
            if m is None:
                gt, gains = g0, ones
            else:
                B.set_nu(prep, DLs, draws[1], m)
                gt = {p: DLs[p].at(t) for p in prep.paths}
                gains, _ = E.gains_at(DLs, ADs, g0, gt, t, m)
            ready = False
            for c in sorted((x for x in cs if x["case"] == case), key=lambda x: ("ideal", "s6", "s5", "f5", "f8").index(x["conv"])):
                t0, plain = time.time(), c["conv"] == "ideal"
                if plain:
                    B.set_readout(imc, prep, DLs, ADs, gt, gains, t, "ideal", device)
                else:
                    if not ready:
                        B.clear(imc)
                        prepare(imc, prep, DLs, ADs, gt, gains, t, half, device.type == "cuda")
                        ready = True
                    set_converter(imc, c["conv"], top)
                hits = R.evaluate(model, ev, args.batch if plain else args.batch_adc)
                sec = time.time() - t0
                IO.append_row(args.out, dict(kind="eval", part=c["part"], alloc=alloc, conv=c["conv"], case=case, seed=seed, n=int(len(ev.y)), acc=float(hits.mean()),
                                             hits=IO.pack_hits(hits), gain={p: float(torch.as_tensor(gains[p]).reshape(-1)[0]) for p in prep.paths}, sec=sec))
                k += 1
                left[plain] -= 1
                spent[plain].append(sec)
                eta = sum(np.mean(spent[b]) * left[b] for b in left if spent[b]) / 60
                print(f"[{k}/{len(cells)}] {c['part']:5s} {alloc:5s} {c['conv']:5s} {case:20s} seed {seed} top-1 {hits.mean():.4f} ({sec:.0f} s; about {eta:.0f} min left)", flush=True)
            B.clear(imc)
        del DLs, ADs, g0
        if device.type == "cuda":
            torch.cuda.empty_cache()
    print("done", flush=True)


def selftest(args, model, imc, im, device):
    """budgets; layer by layer on two images behind la10 of seed 100 after drift at spread 0.03: this readout at 20 bits in single precision
    against the ideal one (largest difference below 1e-3 of the largest output), and at 5 bits with the full scale of the accelerator against
    e22_core.adc_mvm (relative rms difference below 1e-3). Half precision is used if it moves the outputs of no layer behind s5 or s6 by
    more than 0.3 of what the converter itself does (rms): the error of the converter then grows by at most 5 %. The value for f8 is
    reported. Time per image."""
    out, ok, half = {}, True, device.type == "cuda"
    total = sum(m.w_orig.numel() for m in imc.values())
    for a in PL.ALLOCS:
        out[f"share_{a}"] = sum(int(v.sum()) for v in N.make_masks(imc, a, args.sens).values()) / total
        ok &= abs(out[f"share_{a}"] - 0.1) < 1e-4
    prep, draws, DLs, ADs, g0 = arrays(imc, None, "la10", 100, args.sens, None, device)
    B.set_nu(prep, DLs, draws[1], PL.HIGH)
    gt = {p: DLs[p].at(PL.T) for p in prep.paths}
    gains, _ = E.gains_at(DLs, ADs, g0, gt, PL.T, PL.HIGH)
    prepare(imc, prep, DLs, ADs, g0, {p: 1.0 for p in prep.paths}, 1.0, False, half)
    top = largest_sums(model, imc, im.subset(np.asarray(PL.images(len(im.y), PL.N_IMAGES)[1][: args.batch_adc])), args.batch_adc)
    B.clear(imc)
    B.set_readout(imc, prep, DLs, ADs, gt, gains, PL.T, "ideal", device)
    inputs, hooks = {}, [m.register_forward_pre_hook(lambda mod, x, _p=p: inputs.__setitem__(_p, x[0].detach())) for p, m in imc.items()]
    model(im.batch(0, 2))
    for h in hooks:
        h.remove()
    names = [p for p in prep.paths if DLs[p].L.has_array]
    names = names[:: max(1, len(names) // args.layers)] if args.layers else names
    PL.CONV["x20"] = (20, False)
    worst, old, moved = 0.0, 0.0, {}
    rms = lambda x: float(x.pow(2).mean().sqrt())
    for p in names:
        m = imc[p]
        yi = m(inputs[p])
        out_of = {}
        for hp in (False, True) if half else (False,):
            m.state, m.mode = state(DLs[p], gt[p], ADs[p], PL.T, gains[p], hp), "adc"
            for conv in ("s5", "s6", "f8") if hp else ("x20", "f5", "s5", "s6", "f8"):
                m.state["conv"] = (conv, top[p])
                out_of[conv, hp] = m(inputs[p])
        for conv in ("s5", "s6", "f8") if half else ():
            moved[f"{p} {conv}"] = rms(out_of[conv, True] - out_of[conv, False]) / max(rms(out_of[conv, False] - yi), 1e-12)
        gv = torch.full((4,), float(torch.as_tensor(gains[p]).reshape(-1)[0]), device=device)
        m.state = (DLs[p], gt[p], ADs[p], PL.T, gv)
        ref = OLD(m, torch.round(inputs[p] / (m.act_scale + 1e-9)).clamp(-128, 127)) * m.act_scale * m.w_scale
        ref = ref if m.bias is None else ref + (m.bias.view(1, -1, 1, 1) if m.is_conv else m.bias)
        m.state, m.mode = None, "ideal"
        worst, old = max(worst, float((out_of["x20", False] - yi).abs().max()) / float(yi.abs().max())), max(old, rms(out_of["f5", False] - ref) / rms(ref))
    f8 = max((v for k, v in moved.items() if k.endswith("f8")), default=None)
    moved = {k: v for k, v in moved.items() if not k.endswith("f8")}
    far = max(moved, key=moved.get) if moved else None
    out.update(layers=len(names), bits20_against_ideal=worst, against_e22_core=old, half_precision_over_converter=moved[far] if far else None, in_layer=far,
               half_precision_over_converter_f8=f8)
    half = half and moved[far] <= 0.3
    out["half"] = half
    ok &= worst < 1e-3 and old < 1e-3
    B.clear(imc)
    prepare(imc, prep, DLs, ADs, gt, gains, PL.T, half, device.type == "cuda")
    set_converter(imc, "f5", None)
    bs, t0 = args.batch_adc, 0.0
    for a in range(3):                                                       # one batch to warm up, two timed
        if a == 1:
            t0 = time.time()
        R.evaluate(model, im.subset(np.arange(a * bs, (a + 1) * bs) % len(im.y)), bs)
    out["seconds_per_image"] = (time.time() - t0) / (2 * bs)
    n_conv = sum(c["conv"] != "ideal" for c in PL.plan(PL.PLAN))
    out["hours"] = out["seconds_per_image"] * (PL.N_IMAGES * n_conv + PL.N_SET * 2 * len(PL.SEEDS["s6"])) / 3600
    out["pass"] = bool(ok)
    B.clear(imc)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    for k, v in out.items():
        print(f"  {k}: {v}")
    print("SELFTEST", "PASS" if ok else "FAIL", flush=True)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default="")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--n", type=int, default=PL.N_IMAGES)
    ap.add_argument("--single", action="store_true", help="single precision")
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
    ap.add_argument("--only-seeds", default="")
    ap.add_argument("--layers", type=int, default=0, help="number of layers of the self-test, 0 for all")
    ap.add_argument("--npy", default="")
    ap.add_argument("--random-weights", action="store_true")
    args = ap.parse_args()
    torch.set_grad_enabled(False)
    device = torch.device(args.device)
    if device.type == "cuda" and torch.cuda.get_device_capability(device)[0] >= 8:
        torch.backends.cudnn.allow_tf32 = False
        torch.backends.cuda.matmul.allow_tf32 = False
    from torchvision import models
    N.NET.update(name="resnet50", random=args.random_weights)
    torch.manual_seed(0)
    model = models.resnet50(weights=None if args.random_weights else models.ResNet50_Weights.IMAGENET1K_V1).eval()
    imc = R.wrap(model)
    model = model.to(device)
    if args.npy:
        X, y = (np.load(f) for f in args.npy.split(","))
        im = R.Images(np.asarray(X[:args.n_images]), y[:args.n_images], device, normalized=True)
    else:
        X, y = R.load_imagenet(args.val_root, args.n_images, args.subset_seed, args.cache_dir, args.workers)
        im = R.Images(np.asarray(X), y, device)
    R.calibrate(model, imc, im, n=min(256, len(im.y)))
    print(f"resnet50: {len(imc)} PCM layers, {sum(m.w_orig.numel() for m in imc.values())} weights; {len(im.y)} images; device {device}", flush=True)
    if args.selftest:
        sys.exit(0 if selftest(args, model, imc, im, device) else 2)
    if args.parts == "check":
        B.run(args, model, imc, im, device)
    else:
        run(args, model, imc, im, device)


if __name__ == "__main__":
    main()
