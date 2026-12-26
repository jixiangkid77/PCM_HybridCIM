"""E42.1 on ResNet-50 and DenseNet-121 (ImageNet): the cells of e42_1_plan with the driver of E35 and the arrays, draws and
readout of E32. What I add is the second network and the placements whose number of weights per layer is in e42_1_frozen.json.

Usage
  python e42_1_net.py --net resnet50 --parts check,law --val-root DIR --out RESNET.jsonl
  python e42_1_net.py --net densenet121 --parts bare,place --val-root DIR --out DENSENET.jsonl
  python e42_1_net.py --net NET --selftest --val-root DIR --out SELFTEST.json       (the masks; the accuracy with INT8 and no arrays)
  python e42_1_net.py ... --npy X.npy,Y.npy [--random-weights] [--only-seeds S]    (code checks on other images)
"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for sub in (("..", "e40"), ("..", "e35"), ("..", "e32"), ("..", "e22", "e22e")):
    if os.path.isdir(os.path.join(HERE, *sub)):
        sys.path.insert(1, os.path.join(HERE, *sub))
import e40_resnet as A         # noqa: E402
import e42_1_plan as PL        # noqa: E402

B, C, E, E32R, R = A.B, A.C, A.E, A.E32R, A.B.R
WEIGHTS = {"resnet50": "ResNet50_Weights", "densenet121": "DenseNet121_Weights"}
NET = {}


def largest(imc, counts):
    """in every layer the given number of weights of largest magnitude"""
    out = {}
    for p, m in imc.items():
        w = m.w_orig.detach().abs().cpu().numpy().reshape(m.w_orig.shape[0], -1)
        mk, k = np.zeros(w.size, dtype=bool), int(counts[p])
        if k:
            mk[np.argpartition(w.ravel(), w.size - k)[w.size - k:]] = True
        out[p] = mk.reshape(w.shape)
    return out


def make_masks(imc, alloc, sens_path):
    if alloc == "none":
        return {p: np.zeros((m.w_orig.shape[0], m.w_orig.numel() // m.w_orig.shape[0]), dtype=bool) for p, m in imc.items()}
    if alloc[:2] in ("hb", "hr", "hl"):
        return largest(imc, PL.FROZEN[NET["name"]]["counts"][alloc])
    if alloc[0] == "u":
        return largest(imc, {p: round(float(alloc[1:]) / 100.0 * m.w_orig.numel()) for p, m in imc.items()})
    return A_make_masks(imc, alloc, sens_path)


class Prepared(A.Prepared):
    """E40's Prepared for the masks above"""

    def __init__(self, imc, alloc, sens_path):
        if NET["name"] == "resnet50" and alloc[:2] not in ("hb", "hr", "hl"):
            super().__init__(imc, alloc, sens_path)
            return
        self.ratios = None
        self.masks = make_masks(imc, alloc, sens_path)
        self.paths = list(imc)
        self.layers = {p: C.Layer(p, imc[p].Wq4.reshape(imc[p].shape[0], -1).cpu().numpy().astype(np.int64), self.masks[p])
                       for p in self.paths}
        self.share = E.protected_share(self.masks)


def code_sha():
    out = SHA40()
    for name in ("e42_1_plan.py", "e42_1_net.py", "e42_1_frozen.json"):
        with open(os.path.join(HERE, name), "rb") as f:
            out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


def check_meta(path, meta):
    return CHECK(path, dict(meta, script="e42_1_net", model="random weights (code check)" if NET["random"] else f"torchvision {NET['name']} IMAGENET1K_V1"))


def selftest(args, model, imc, im, device):
    """every placement at its budget and with the frozen numbers of weights; the accuracy with INT8 weights and inputs"""
    out, ok = {}, True
    total = sum(m.w_orig.numel() for m in imc.values())
    for a in PL.LAW if NET["name"] == "resnet50" else PL.DENSE:
        mk = make_masks(imc, a, args.sens)
        share, b = sum(int(v.sum()) for v in mk.values()) / total, float(a.lstrip("abghlmru")) / 100.0
        good = share <= b + 1e-5 if a[:2] == "hl" else abs(share - b) < 1e-4
        if a[0] == "h":
            good &= all(int(mk[p].sum()) == PL.FROZEN[NET["name"]]["counts"][a][p] for p in imc)
        ok &= bool(good)
        out[a] = {"share": share, "layers_in_full": sum(bool(v.all()) for v in mk.values()), "layers_without": sum(not v.any() for v in mk.values()), "ok": bool(good)}
        print(f"  {a:5s} {100 * share:7.3f} % of the weights, {out[a]['layers_in_full']:3d} layers in full, {out[a]['layers_without']:3d} without: {'ok' if good else 'WRONG'}", flush=True)
    R.set_mode(imc, "ref")
    out["int8_top1"] = float(R.evaluate(model, im, args.batch).mean())
    print(f"  INT8 without arrays: top-1 {100 * out['int8_top1']:.2f} %")
    out["pass"] = bool(ok)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print("SELFTEST", "PASS" if ok else "FAIL", flush=True)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", choices=tuple(PL.NETS), required=True)
    ap.add_argument("--parts", default="")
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
    ap.add_argument("--only-seeds", default="")
    ap.add_argument("--npy", default="")
    ap.add_argument("--random-weights", action="store_true")
    args = ap.parse_args()
    for p in filter(None, args.parts.split(",")):
        if p not in PL.NETS[args.net]:
            ap.error(f"{args.net} has no part {p}")
    NET.update(name=args.net, random=args.random_weights)
    torch.set_grad_enabled(False)
    device = torch.device(args.device)
    if device.type == "cuda" and torch.cuda.get_device_capability(device)[0] >= 8:
        torch.backends.cudnn.allow_tf32 = False
        torch.backends.cuda.matmul.allow_tf32 = False
    from torchvision import models
    torch.manual_seed(0)
    model = getattr(models, args.net)(weights=None if args.random_weights else getattr(models, WEIGHTS[args.net]).IMAGENET1K_V1).eval()
    imc = R.wrap(model)
    model = model.to(device)
    if args.npy:
        X, y = (np.load(f) for f in args.npy.split(","))
        im = R.Images(np.asarray(X[:args.n_images]), y[:args.n_images], device, normalized=True)
    else:
        X, y = R.load_imagenet(args.val_root, args.n_images, args.subset_seed, args.cache_dir, args.workers)
        im = R.Images(np.asarray(X), y, device)
    R.calibrate(model, imc, im, n=min(256, len(im.y)))
    print(f"{args.net}: {len(imc)} PCM layers, {sum(m.w_orig.numel() for m in imc.values())} weights; {len(im.y)} images; device {device}", flush=True)
    if args.selftest:
        sys.exit(0 if selftest(args, model, imc, im, device) else 2)
    B.run(args, model, imc, im, device)


A_make_masks, SHA40, CHECK = A.make_masks, A.code_sha, B.IO.check_meta
B.PL, B.E32R.Prepared, B.code_sha, B.IO.check_meta = PL, Prepared, code_sha, check_meta

if __name__ == "__main__":
    main()
