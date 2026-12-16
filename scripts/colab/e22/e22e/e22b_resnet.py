"""E22b / E22c / E22d: ResNet-50 on ImageNet with stuck PCM cells, the ideal readout (E22b) and P2's
bit-serial 5-bit ADC readout (E22c); E22d (--part nux) repeats cells of E22b with the crystalline
drift of a condition's nux.

The network and its INT8 mapping follow P2's ResNet-50 experiment (scripts/colab/final_imc_sweep.py):
torchvision ResNet-50 (IMAGENET1K_V1), every conv and the fc on PCM, per-layer weight scale
max|w| / 127, per-layer INT8 input scale from the float model on the first 256 images, BN, ReLU,
residual adds and pooling in float, protection top-k by |w| with the layer-aware ratios at
beta = 50 % (setting RB) or none (setting RA). What I add is in e22_core.

Usage
  python e22b_resnet.py --anchor --val-root DIR --out A.jsonl
      P2's ResNet-50 numbers through this code (defect-free arm, P2's noise model and P2's draws,
      2,000 images, seeds 0-2); exits with code 2 when a mean differs from P2 by more than 0.003
  python e22b_resnet.py --part primary|sens|adc|nux --val-root DIR --out OUT.jsonl [--n-images 5000]
  python e22b_resnet.py ... --onnx MODEL.onnx --npy X.npy,Y.npy
      the same code on a converted ONNX ResNet-50 and pre-processed images (code checks only)
"""
import argparse
import os
import platform
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e22_core as C          # noqa: E402
import e22_io as IO           # noqa: E402
from e22_plan import RESNET, setting_flags   # noqa: E402

NU_X0 = C.NU_X      # crystalline drift of the frozen E22 cells; a condition with "nux" (E22d) replaces the mean

MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]

# P2's layer-aware protection ratios of ResNet-50 at beta = 50 % (scripts/colab/final_imc_sweep.py)
LA50 = {'conv1.weight': 1.0, 'layer1.0.conv1.weight': 1.0, 'layer1.0.conv2.weight': 1.0, 'layer1.0.conv3.weight': 1.0, 'layer1.0.downsample.0.weight': 1.0, 'layer1.1.conv1.weight': 1.0, 'layer1.1.conv2.weight': 1.0, 'layer1.1.conv3.weight': 1.0, 'layer1.2.conv1.weight': 1.0, 'layer1.2.conv2.weight': 1.0, 'layer1.2.conv3.weight': 1.0, 'layer2.0.conv1.weight': 1.0, 'layer2.0.conv2.weight': 1.0, 'layer2.0.conv3.weight': 1.0, 'layer2.0.downsample.0.weight': 1.0, 'layer2.1.conv1.weight': 0.3139224542532097, 'layer2.1.conv2.weight': 1.0, 'layer2.1.conv3.weight': 1.0, 'layer2.2.conv1.weight': 0.7481958762228557, 'layer2.2.conv2.weight': 0.7851334304171103, 'layer2.2.conv3.weight': 1.0, 'layer2.3.conv1.weight': 0.8811710713220798, 'layer2.3.conv2.weight': 0.947845694462583, 'layer2.3.conv3.weight': 1.0, 'layer3.0.conv1.weight': 1.0, 'layer3.0.conv2.weight': 0.3040100979378327, 'layer3.0.conv3.weight': 1.0, 'layer3.0.downsample.0.weight': 0.6034380688996772, 'layer3.1.conv1.weight': 0.3366460635423506, 'layer3.1.conv2.weight': 0.25182995808876624, 'layer3.1.conv3.weight': 1.0, 'layer3.2.conv1.weight': 0.350532713663473, 'layer3.2.conv2.weight': 0.14803075516320582, 'layer3.2.conv3.weight': 0.9150460814660699, 'layer3.3.conv1.weight': 0.40671052551710457, 'layer3.3.conv2.weight': 0.26997144040188326, 'layer3.3.conv3.weight': 0.7974303630159543, 'layer3.4.conv1.weight': 0.5731399231808593, 'layer3.4.conv2.weight': 0.18412669419858074, 'layer3.4.conv3.weight': 0.8117378207165067, 'layer3.5.conv1.weight': 1.0, 'layer3.5.conv2.weight': 0.26389310869903465, 'layer3.5.conv3.weight': 1.0, 'layer4.0.conv1.weight': 1.0, 'layer4.0.conv2.weight': 0.21587428824653768, 'layer4.0.conv3.weight': 0.5700890682300144, 'layer4.0.downsample.0.weight': 1.0, 'layer4.1.conv1.weight': 1.0, 'layer4.1.conv2.weight': 0.14541239689121316, 'layer4.1.conv3.weight': 0.4098665823628218, 'layer4.2.conv1.weight': 1.0, 'layer4.2.conv2.weight': 0.03427243952451976, 'layer4.2.conv3.weight': 0.14549422058721106, 'fc.weight': 0.566373337303667}

# P2's results of this model (reports/accuracy/final_imc_results.json of final_imc_sweep.py: 2,000
# images, subset seed 42, seeds 0-2, no ADC, layer-aware protection at beta = 50 %)
P2_REFERENCE = {"clean": 0.7645, "noadc_LA": {1.0: [0.716, 0.7265, 0.7185], 1e6: [0.6875, 0.7015, 0.693]}}


# ---------- IMC modules ----------
class IMCLayer(nn.Module):
    """A conv or linear layer of the network on the hybrid array. Modes: float (calibration),
    ref (exact INT8), ideal (effective weight), adc (bit-serial 5-bit readout)."""

    def __init__(self, mod, path):
        super().__init__()
        self.path = path
        self.is_conv = isinstance(mod, nn.Conv2d)
        w = mod.weight.detach().to(torch.float32)
        self.shape = tuple(w.shape)
        wmax = w.abs().max()
        self.w_scale = float(wmax / 127.0) if wmax > 0 else 1.0
        self.register_buffer("w_orig", w.clone())
        self.register_buffer("Wq4", torch.round(w / (self.w_scale + 1e-9)))
        self.register_buffer("bias", None if mod.bias is None else mod.bias.detach().to(torch.float32).clone())
        if self.is_conv:
            self.stride, self.padding, self.dilation, self.groups = mod.stride, mod.padding, mod.dilation, mod.groups
            assert self.groups == 1
        self.mode = "float"
        self.act_scale = 1.0
        self.W_eff = None
        self.state = None

    def _lin(self, xq, W4):
        if self.is_conv:
            return F.conv2d(xq, W4, None, self.stride, self.padding, self.dilation)
        return xq @ W4.t()

    def forward(self, x):
        if self.mode == "float":
            out = self._lin(x, self.w_orig)
        else:
            xq = torch.round(x / (self.act_scale + 1e-9)).clamp(-128, 127)
            deq = self.act_scale * self.w_scale
            if self.mode == "ref":
                out = self._lin(xq, self.Wq4) * deq
            elif self.mode == "ideal":
                out = self._lin(xq, self.W_eff.reshape(self.shape)) * deq
            else:
                out = self._adc(xq) * deq
        if self.bias is not None:
            out = out + (self.bias.view(1, -1, 1, 1) if self.is_conv else self.bias)
        return out

    def _adc(self, xq):
        DLp, g_t, AD, t, gv = self.state
        if not DLp.L.has_array:                                     # exact path only (no PCM array)
            return self._lin(xq, DLp.exactW.reshape(self.shape))
        G, exactW, corr = C.cell_tensors(DLp, g_t, AD, t)          # built per batch to keep memory low
        if self.is_conv:
            B, _, H, W = xq.shape
            kh, kw = self.shape[2], self.shape[3]
            OH = (H + 2 * self.padding[0] - self.dilation[0] * (kh - 1) - 1) // self.stride[0] + 1
            OW = (W + 2 * self.padding[1] - self.dilation[1] * (kw - 1) - 1) // self.stride[1] + 1
            V = F.unfold(xq, (kh, kw), self.dilation, self.padding, self.stride)       # (B, K, L)
            K = V.shape[1]
            V = V.permute(1, 0, 2).reshape(K, -1)
        else:
            B = xq.shape[0]
            V = xq.t()
        out_ch = G.shape[0]
        acc = torch.empty((out_ch, V.shape[1]), device=V.device, dtype=V.dtype)
        # columns per chunk: the (tiles, out, columns) partial sums stay below the budget
        budget = 2.5e8 if V.is_cuda else 2e7
        step = max(1, int(budget // (((G.shape[1] + C.SUB - 1) // C.SUB) * out_ch)))
        for a in range(0, V.shape[1], step):
            Vc = V[:, a:a + step]
            r = exactW @ Vc
            res = C.adc_mvm(G, Vc, gv)
            for j in range(4):
                r = r + float(4 ** j) * (res[j] - gv[j] * (corr[:, :, j] @ Vc))
            acc[:, a:a + step] = r
        if self.is_conv:
            return acc.reshape(out_ch, B, OH * OW).permute(1, 0, 2).reshape(B, out_ch, OH, OW)
        return acc.t()


def wrap(model):
    """Replace every conv and linear layer by an IMC layer, in the order of named_parameters()
    (P2's order, which its seeded draws follow)."""
    mods = dict(model.named_modules())
    out = {}
    for n, _ in list(model.named_parameters()):
        if not n.endswith(".weight"):
            continue
        path = n[:-len(".weight")]
        m = mods.get(path)
        if not isinstance(m, (nn.Conv2d, nn.Linear)):
            continue
        new = IMCLayer(m, path)
        parent = model
        parts = path.split(".")
        for p in parts[:-1]:
            parent = parent[int(p)] if p.isdigit() else getattr(parent, p)
        if parts[-1].isdigit():
            parent[int(parts[-1])] = new
        else:
            setattr(parent, parts[-1], new)
        out[path] = new
    return out


def set_mode(imc, mode):
    for m in imc.values():
        m.mode = mode


# ---------- images ----------
def subset_indices(n_total, n, seed):
    rng = np.random.RandomState(seed)
    return np.sort(rng.choice(n_total, size=min(n, n_total), replace=False))


def load_imagenet(val_root, n, seed, cache_dir, workers):
    """Resize 256, centre crop 224 (P2's transform before ToTensor), kept as uint8."""
    from torchvision import datasets, transforms
    tag = os.path.join(cache_dir, f"imagenet_val_{n}_seed{seed}")
    if os.path.exists(tag + "_x.npy"):
        return np.load(tag + "_x.npy", mmap_mode="r"), np.load(tag + "_y.npy")
    tx = transforms.Compose([transforms.Resize(256), transforms.CenterCrop(224), transforms.PILToTensor()])
    ds = datasets.ImageFolder(val_root, transform=tx)
    idx = subset_indices(len(ds), n, seed)
    dl = torch.utils.data.DataLoader(torch.utils.data.Subset(ds, idx.tolist()), batch_size=64,
                                     shuffle=False, num_workers=workers)
    xs, ys = [], []
    for xb, yb in dl:
        xs.append(xb.numpy())
        ys.append(yb.numpy())
    X, y = np.concatenate(xs), np.concatenate(ys)
    np.save(tag + "_x.npy", X)
    np.save(tag + "_y.npy", y)
    print(f"cached {len(y)} images ({len(ds)} in the folder)", flush=True)
    return X, y


class Images:
    def __init__(self, X, y, device, normalized=False):
        self.y = np.asarray(y)
        self.normalized = normalized
        self.X = torch.as_tensor(np.array(X), device=device)
        self.mean = torch.tensor(MEAN, device=device).view(1, 3, 1, 1)
        self.std = torch.tensor(STD, device=device).view(1, 3, 1, 1)

    def subset(self, idx):
        new = Images.__new__(Images)
        new.y, new.normalized, new.mean, new.std = self.y[idx], self.normalized, self.mean, self.std
        new.X = self.X[torch.as_tensor(idx, device=self.X.device)]
        return new

    def batch(self, a, b):
        x = self.X[a:b]
        if self.normalized:
            return x.float()
        return x.float().div(255).sub(self.mean).div(self.std)


@torch.no_grad()
def evaluate(model, im, batch, n=None):
    n = len(im.y) if n is None else n
    pred = []
    for a in range(0, n, batch):
        pred.append(model(im.batch(a, min(a + batch, n))).argmax(1).cpu())
    return torch.cat(pred).numpy() == im.y[:n]


@torch.no_grad()
def calibrate(model, imc, im, n=256, batch=64):
    """Per-layer INT8 input scale: max |x| / 127 over the first n images, float model (P2)."""
    mx = {p: 0.0 for p in imc}
    hooks = []
    for p, m in imc.items():
        def h(mod, inp, _p=p):
            mx[_p] = max(mx[_p], float(inp[0].detach().abs().max()))
        hooks.append(m.register_forward_pre_hook(h))
    set_mode(imc, "float")
    for a in range(0, n, batch):
        model(im.batch(a, min(a + batch, n)))
    for hk in hooks:
        hk.remove()
    for p, m in imc.items():
        m.act_scale = mx[p] / 127.0 if mx[p] > 0 else 1.0


def masks_for(imc, prot, device):
    """Protection top-k by |w_orig| per layer (P2's make_masks)."""
    out = {}
    for p, m in imc.items():
        numel = m.w_orig.numel()
        if prot is None:
            r = 0.0
        elif prot == "LA50":
            r = float(LA50.get(p + ".weight", LA50.get(p, 0.0)))
        elif prot.startswith("uniform:"):
            r = float(prot.split(":")[1])
        else:
            raise ValueError(prot)
        k = max(0, min(int(round(r * numel)), numel))
        mk = torch.zeros(numel, dtype=torch.bool)
        if k > 0:
            # on the layer's own device, as P2 does (ties at the k-th value are resolved the same way)
            idx = torch.topk(m.w_orig.abs().flatten(), k, largest=True, sorted=False).indices.cpu()
            mk[idx] = True
        out[p] = mk.view(m.shape[0], -1).numpy()
    return out


# ---------- P2 anchor ----------
def run_anchor(args, model, imc, im, device):
    """P2's no-ADC result through this code: the defect-free arm with P2's noise model (write noise
    on the four cells of every unprotected weight), P2's per-weight drift and open-loop t^+0.10, and
    P2's own draws (RandomState(1000 + s) for nu, RandomState(5000 + s) for the write noise, layer
    by layer in P2's order). The defect-free cells are set from those draws; everything after that
    (effective weight, layers, calibration, images) is the code of the runs."""
    rows = IO.load_rows(args.out)
    if any(r.get("kind") == "anchor" for r in rows):
        print("[anchor] already in", args.out, flush=True)
        if check_anchor(rows):
            return True
        # an anchor that did not reproduce P2 is run again (after a fix); the old file is kept
        k = 1
        while os.path.exists(f"{args.out}.failed{k}"):
            k += 1
        os.replace(args.out, f"{args.out}.failed{k}")
        print(f"[anchor] kept the earlier result as {args.out}.failed{k}; running the anchor again", flush=True)
    masks = masks_for(imc, args.anchor_prot, device)
    net = Net(imc, masks)
    for p, m in imc.items():
        m.W_eff = m.Wq4.reshape(m.shape[0], -1).to(device)
    set_mode(imc, "ideal")
    hits = evaluate(model, im, 64)           # P2's batch size
    out = [dict(kind="anchor", what="clean", acc=float(hits.mean()), p2=P2_REFERENCE["clean"])]
    print(f"[anchor] clean INT8 top-1 {hits.mean():.4f} (P2: {P2_REFERENCE['clean']:.4f})", flush=True)
    cond = dict(model="M1", wn="p2", p=0.0, s=0.0, k=1.0, se=0.0, b="x")
    for t in (1.0, 1e6):
        accs = []
        for s in range(3):
            rng_nu, rng_wn = np.random.RandomState(1000 + s), np.random.RandomState(5000 + s)
            for li, p in enumerate(net.paths):
                L = net.layers[p]
                shp = L.Wq.shape
                nu = rng_nu.normal(C.M1_NU[0], C.M1_NU[1], shp) if t != 1.0 else np.full(shp, C.M1_NU[0])
                wn = rng_wn.normal(0.0, C.SIGMA_W, shp + (4,)).astype(np.float32).astype(np.float64)
                nu = nu.astype(np.float32).astype(np.float64)
                g0 = np.where((L.target != 0)[:, None], L.dig + wn.reshape(-1, 4), 0.0)
                dr = {"wnz": np.zeros(shp + (2, 4), np.float16), "nuz": np.zeros(shp + (2, 4), np.float16),
                      "nuw": np.zeros(shp, np.float32), "rcz": np.zeros((3 * C.N_RC, 2))}
                DL = C.DeviceLayer(L, dr, "M1", "p2", device, torch.float32,
                                   override=(g0, np.repeat(nu.reshape(-1, 1), 4, axis=1)))
                A = C.ArmDev(DL, C.build_arm(L, dr, {"w": np.zeros(0, np.int64)}, "nofault", cond, None))
                imc[p].W_eff = C.effective_weight(DL, DL.at(t), A, t, float(t) ** C.M1_COMP if t != 1.0 else 1.0)
            hits = evaluate(model, im, 64)
            accs.append(float(hits.mean()))
            print(f"[anchor] t={t:g} seed {s} top-1 {hits.mean():.4f} (P2: {P2_REFERENCE['noadc_LA'][t][s]:.4f})", flush=True)
        ref = float(np.mean(P2_REFERENCE["noadc_LA"][t]))
        print(f"[anchor] t={t:g} mean {np.mean(accs):.4f} (P2: {ref:.4f}, difference {np.mean(accs) - ref:+.4f})", flush=True)
        out.append(dict(kind="anchor", what=f"noadc_LA_t{t:g}", acc=float(np.mean(accs)), seeds=accs, p2=ref))
    for r in out:
        IO.append_row(args.out, r)
    return check_anchor(out)


def check_anchor(rows):
    worst = max(abs(r["acc"] - r["p2"]) for r in rows if r.get("kind") == "anchor")
    ok = worst <= 0.003
    print(f"[anchor] largest difference from P2: {worst:.4f} -> {'OK' if ok else 'NOT REPRODUCED'}", flush=True)
    return ok


# ---------- runs ----------
class Net:
    def __init__(self, imc, masks):
        self.paths = list(imc)
        self.layers = {p: C.Layer(p, imc[p].Wq4.reshape(imc[p].shape[0], -1).cpu().numpy().astype(np.int64), masks[p])
                       for p in self.paths}


def fallback_count(L, df):
    """Unprotected weights that scheme moves to the exact path (stuck-SET on x16 or x64)."""
    if not L.has_array:
        return 0
    sel = (df["type"] == 1) & (df["j"] >= 2)
    w = np.unique(df["w"][sel])
    return int((~L.prot.ravel()[w]).sum())


ADC_BUDGET = 400.0      # seconds per evaluation of the bit-serial readout for 1,000 images


def adc_size(args, model, imc, im, device, plan):
    """Times the defect-free arm of the first condition on 40 images through the bit-serial readout."""
    c = plan[0]
    wn_mode, prot = setting_flags(c["setting"])
    if args.prot_override and prot is not None:
        prot = args.prot_override
    net = Net(imc, masks_for(imc, prot, device))
    cond = dict(model=c["model"], wn=wn_mode, p=c["p"], s=c["s"], k=c["k"], se=c["se"], b=c["b"])
    t = max(c["times"])
    for li, p in enumerate(net.paths):
        L = net.layers[p]
        dr = C.layer_draws(c["seeds"][0], li, L.Wq.shape)
        DL = C.DeviceLayer(L, dr, c["model"], wn_mode, device, torch.float32)
        A = C.ArmDev(DL, C.build_arm(L, dr, {"w": np.zeros(0, np.int64)}, "nofault", cond, None))
        g = float(t) ** C.M1_COMP if c["model"] == "M1" else 1.0
        imc[p].state = (DL, DL.at(t), A, t, torch.full((4,), g, device=device))
    set_mode(imc, "adc")
    probe = im.subset(np.arange(0, len(im.y), max(1, len(im.y) // 40))[:40])
    t0 = time.time()
    evaluate(model, probe, args.batch_adc)
    per_img = (time.time() - t0) / len(probe.y)
    for p in net.paths:
        imc[p].state = None
    n = 1000 if per_img * 1000 <= ADC_BUDGET else 500
    print(f"bit-serial readout: {per_img:.2f} s per image -> {n} images per evaluation", flush=True)
    return n


def run_part(args, model, imc, im, device):
    plan = [c for c in RESNET[args.part] if not args.conds or c["id"] in args.conds.split(",")]
    C.READ_ALL = args.part == "readall"          # E22e: set before any Layer is built (Layers are cached per mask)
    assert all(bool(c.get("readall")) == C.READ_ALL for c in plan)
    adc = args.part == "adc"
    if adc:
        n_adc = args.n_adc
        if n_adc == 0:
            # automatic size: 1,000 images if one evaluation takes at most ADC_BUDGET seconds, else 500;
            # a resumed run keeps the size it started with
            heads = [r for r in IO.load_rows(args.out) if r.get("kind") == "meta"]
            n_adc = heads[0]["n_img"] if heads else adc_size(args, model, imc, im, device, plan)
        # every k-th image of the (class-ordered) subset, so that all classes are covered
        stride = max(1, len(im.y) // n_adc)
        im = im.subset(np.arange(0, len(im.y), stride)[:n_adc])
    n_eval = len(im.y)
    meta = {"script": "e22b_resnet", "part": args.part, "n_img": int(n_eval), "subset_seed": args.subset_seed,
            "n_subset": args.n_images, "model": args.onnx or "torchvision resnet50 IMAGENET1K_V1",
            "device": str(device), "torch": torch.__version__, "python": platform.python_version()}
    IO.check_meta(args.out, meta)
    done = IO.done_keys(IO.load_rows(args.out))
    enc = C.Encoder()
    total = sum(len(c["seeds"]) * len(c["arms"]) * len(c["times"]) for c in plan)
    n_done = sum(1 for c in plan for s in c["seeds"] for t in c["times"] for a in c["arms"] if (c["id"], s, t, a) in done)
    print(f"plan {total} evaluations, {n_done} done; {n_eval} images; readout {'5-bit ADC' if adc else 'ideal'}", flush=True)
    t_start, k = time.time(), n_done
    nets = {}
    for c in plan:
        wn_mode, prot = setting_flags(c["setting"])
        if args.prot_override and prot is not None:
            prot = args.prot_override
        if prot not in nets:
            nets[prot] = Net(imc, masks_for(imc, prot, device))
        net = nets[prot]
        cond = dict(model=c["model"], wn=wn_mode, p=c["p"], s=c["s"], k=c["k"], kp=c.get("kp", c["k"]), se=c["se"],
                    b=c["b"])
        C.NU_X = (c["nux"], NU_X0[1]) if "nux" in c else NU_X0     # read by e22_core at call time
        for seed in c["seeds"]:
            if args.seeds and seed not in [int(v) for v in args.seeds.split(",")]:
                continue
            times = [t for t in c["times"] if not args.times or t in [float(v) for v in args.times.split(",")]]
            arms_c = [a for a in c["arms"] if not args.arms or a in args.arms.split(",")]
            todo = [(t, a) for t in times for a in arms_c if (c["id"], seed, t, a) not in done]
            if not todo:
                continue
            tp = time.time()
            DL, A_all, AD, info = {}, {a: {} for a in arms_c}, {a: {} for a in arms_c}, {}
            for li, p in enumerate(net.paths):
                L = net.layers[p]
                dr = C.layer_draws(seed, li, L.Wq.shape)
                df = C.layer_defects(dr, cond)
                DL[p] = C.DeviceLayer(L, dr, c["model"], wn_mode, device, torch.float32)
                nfb = fallback_count(L, df)
                for a in arms_c:
                    A = C.build_arm(L, dr, df, a, cond, enc, nfb)
                    A_all[a][p] = {k_: A[k_] for k_ in ("widx", "n_fb", "n_slot", "n_extra")}
                    AD[a][p] = C.ArmDev(DL[p], A)
                info[p] = dict(n_w=int(L.Wq.size), n_prot=int(L.prot.sum()), has_array=L.has_array,
                               n_def=int(df["w"].size) if L.has_array else 0,
                               n_set=int((df["type"] == 1).sum()) if L.has_array else 0, n_slot=nfb)
                del dr
            IO.append_row(args.out, dict(kind="info", cond=c["id"], seed=seed, nu_x=list(C.NU_X), read_all=C.READ_ALL,
                                         gpu=torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
                                         layers=info,
                                         sec=time.time() - tp))
            print(f"{c['id']} seed {seed}: draws and arms ready ({time.time() - tp:.0f} s)", flush=True)
            closed = c["model"] != "M1"
            g0 = {p: DL[p].at(1.0) for p in net.paths}
            s0 = {p: DL[p].stats(g0[p]) for p in net.paths} if closed else None
            for t in times:
                gt = {p: DL[p].at(t) for p in net.paths}
                st = {p: DL[p].stats(gt[p]) for p in net.paths} if closed else None
                g_true = {}
                for p in net.paths:
                    if closed:
                        a_, b_ = float(s0[p]["unw"]), float(st[p]["unw"])
                        g_true[p] = a_ / b_ if a_ > 0 and b_ > 0 else None
                    else:
                        g_true[p] = float(t) ** C.M1_COMP
                for a in arms_c:
                    if (c["id"], seed, t, a) in done:
                        continue
                    t0 = time.time()
                    ref = C.ref_of(a, c["model"])
                    gains = {}
                    raw = {p: C.arm_gain(DL[p], g0[p], s0[p] if closed else None, gt[p], st[p] if closed else None,
                                         AD[a][p], t, ref, c["model"]) for p in net.paths}
                    full, filled = C.fill_gains(raw)
                    gains["_filled"] = filled
                    for p in net.paths:
                        A = AD[a][p]
                        g = full[p]
                        gains[p] = [float(v) for v in torch.as_tensor(g).reshape(-1)]
                        if adc:
                            gv = torch.as_tensor(g, device=device, dtype=torch.float32).reshape(-1)
                            gv = gv.expand(4).clone() if gv.numel() == 1 else gv
                            imc[p].state = (DL[p], gt[p], A, t, gv)
                        else:
                            imc[p].W_eff = C.effective_weight(DL[p], gt[p], A, t, g)
                    set_mode(imc, "adc" if adc else "ideal")
                    hits = evaluate(model, im, args.batch_adc if adc else args.batch)
                    for p in net.paths:
                        imc[p].state = None
                    IO.append_row(args.out, dict(
                        kind="eval", cond=c["id"], seed=seed, t=t, arm=a, n=int(n_eval), acc=float(hits.mean()),
                        hits=IO.pack_hits(hits), gain=gains, g_true=g_true,
                        n_fb=sum(A_all[a][p]["n_fb"] for p in net.paths),
                        n_slot=sum(A_all[a][p]["n_slot"] for p in net.paths),
                        n_extra=sum(A_all[a][p]["n_extra"] for p in net.paths),
                        n_aff=sum(int(A_all[a][p]["widx"].size) for p in net.paths), sec=time.time() - t0))
                    k += 1
                    rate = (time.time() - t_start) / max(k - n_done, 1)
                    print(f"[{k}/{total}] {c['id']} seed {seed} t={t:<8g} {a:13s} top-1 {hits.mean():.4f} "
                          f"({time.time() - t0:.1f} s; about {rate * (total - k) / 60:.0f} min left)", flush=True)
            del DL, A_all, AD, g0, s0
            if device.type == "cuda":
                torch.cuda.empty_cache()
    print("done", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anchor", action="store_true")
    ap.add_argument("--anchor-prot", default="LA50")
    ap.add_argument("--part", choices=sorted(RESNET))
    ap.add_argument("--out", required=True)
    ap.add_argument("--val-root")
    ap.add_argument("--n-images", type=int, default=5000)
    ap.add_argument("--n-adc", type=int, default=0, help="images of the bit-serial readout; 0 = automatic")
    ap.add_argument("--subset-seed", type=int, default=42)
    ap.add_argument("--cache-dir", default=".")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--batch", type=int, default=250)
    ap.add_argument("--batch-adc", type=int, default=16)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--conds", default="")
    ap.add_argument("--seeds", default="")
    ap.add_argument("--times", default="")
    ap.add_argument("--arms", default="", help="restrict to these arms of the plan")
    ap.add_argument("--onnx", default="")
    ap.add_argument("--npy", default="")
    ap.add_argument("--prot-override", default="")
    args = ap.parse_args()
    torch.set_grad_enabled(False)
    device = torch.device(args.device)
    if args.onnx:
        import onnx
        from onnx2torch import convert
        model = convert(onnx.load(args.onnx)).eval()
    else:
        from torchvision import models
        model = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V1).eval()
    imc = wrap(model)
    model = model.to(device)
    if args.npy:
        xp, yp = args.npy.split(",")
        X, y = np.load(xp, mmap_mode="r"), np.load(yp)
        n = 2000 if args.anchor else args.n_images
        im = Images(np.asarray(X[:n]), y[:n], device, normalized=True)
    else:
        n = 2000 if args.anchor else args.n_images
        X, y = load_imagenet(args.val_root, n, args.subset_seed, args.cache_dir, args.workers)
        im = Images(np.asarray(X), y, device)
    calibrate(model, imc, im)
    print(f"{len(imc)} PCM layers, {sum(m.w_orig.numel() for m in imc.values())} weights; {len(im.y)} images; "
          f"device {device}", flush=True)
    if args.anchor:
        sys.exit(0 if run_anchor(args, model, imc, im, device) else 2)
    else:
        if not args.part:
            ap.error("--part is needed")
        run_part(args, model, imc, im, device)


if __name__ == "__main__":
    main()
