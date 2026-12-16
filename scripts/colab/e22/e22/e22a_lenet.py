"""E22a: the LeNet-5 of P2 (model A) with stuck PCM cells, read through P2's bit-serial 5-bit ADC.

The readout is P2's (imc_vec): one 5-bit conversion per (input bit, plane, polarity, 64-row tile)
over [0, rows x 3 / g], shift-add, compensation gain g after the ADC, protected weights (mask A)
exact from SRAM; requantization as in the RTL. What I add is in e22_core: per-cell conductances,
stuck cells, the arms and the references.

Usage
  python e22a_lenet.py --repo REPO --check
      equivalence with P2's numpy and torch references on the 100 RTL images
  python e22a_lenet.py --repo REPO --part primary --out OUT.jsonl [--mnist-root DIR]
      [--device cuda] [--batch 2000] [--conds L1,L2] [--images rtl]
REPO is the PCM_HybridCIM folder (data/rtl_inputs_A, data/rtl_inputs_A_v3, scripts/imc_vec.py).
"""
import argparse
import os
import platform
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e22_core as C          # noqa: E402
import e22_io as IO           # noqa: E402
from e22_plan import LENET, setting_flags   # noqa: E402

LAYERS = ["conv1", "conv2", "fc1", "fc2", "fc3"]


def imc_vec_module(repo):
    sys.path.insert(0, os.path.join(repo, "scripts"))
    import imc_vec
    return imc_vec


def load_net(repo):
    G = imc_vec_module(repo)
    m = G.load_model(os.path.join(repo, "data", "rtl_inputs_A"), os.path.join(repo, "data", "rtl_inputs_A_v3"))
    return m


def rtl_images(repo, n=100):
    G = imc_vec_module(repo)
    src = os.path.join(repo, "data", "rtl_inputs_A")
    X = np.array([G.read_hex_bytes(os.path.join(src, "images", f"img_{k:03d}.hex")) for k in range(1, n + 1)],
                 dtype=np.int64)
    y = {}
    for ln in open(os.path.join(src, "image_labels.txt")):
        parts = ln.split()
        if len(parts) >= 2 and parts[0].startswith("img_"):
            y[int(parts[0][4:].split(".")[0])] = int(parts[1])
    return X, np.array([y[k] for k in range(1, n + 1)])


def mnist_images(root, repo):
    """MNIST test set quantized with the recipe of the RTL inputs (ToTensor, Normalize(0.1307,
    0.3081), round to INT8 with the input scale from the first 1000 training images); the first
    100 images must equal the 100 RTL input files."""
    from torchvision import datasets, transforms
    tf = transforms.Compose([transforms.ToTensor(), transforms.Normalize((0.1307,), (0.3081,))])
    tr = datasets.MNIST(root, train=True, download=True, transform=tf)
    mx = 0.0
    for i in range(1000):
        mx = max(mx, float(tr[i][0].abs().max()))
    scale = mx / 127.0
    ds = datasets.MNIST(root, train=False, download=True, transform=tf)
    X = np.zeros((len(ds), 784), np.int64)
    y = np.zeros(len(ds), np.int64)
    for i in range(len(ds)):
        x, lab = ds[i]
        X[i] = np.round(x.numpy() / scale).clip(-128, 127).astype(np.int64).ravel()
        y[i] = int(lab)
    Xr, yr = rtl_images(repo)
    same = int((X[:100] == Xr).all(axis=1).sum())
    lab_same = int((y[:100] == yr).sum())
    print(f"MNIST test set {len(X)} images; first 100 equal to the RTL inputs: {same}/100, labels {lab_same}/100",
          flush=True)
    if same != 100 or lab_same != 100:
        raise SystemExit("the quantized MNIST images differ from the RTL inputs; stopping")
    return X, y


# ---------- forward ----------
def requant_relu(acc, rshift):
    sh = torch.floor(acc / (1 << rshift))
    return torch.where(acc <= 0, torch.zeros_like(acc), torch.clamp(sh, max=127))


def requant_fc3(acc, rshift):
    sh = torch.floor(acc / (1 << rshift))
    tr = sh.to(torch.int64) & 0xFFFF
    tr = torch.where((tr & 0x8000) != 0, tr - 0x10000, tr).to(acc.dtype)
    return torch.where(sh > 32767, torch.full_like(sh, 32767.0),
                       torch.where(sh < -131071, torch.full_like(sh, -32768.0), tr))


class LayerState:
    """Everything one layer needs for one (arm, time): cell conductances, exact weights,
    digital cancellation and gain."""

    def __init__(self, G, exactW, corr, gain, bias, rshift, adc=True):
        self.G, self.exactW, self.corr, self.bias, self.rshift, self.adc = G, exactW, corr, bias, rshift, adc
        gv = torch.as_tensor(gain, device=G.device, dtype=G.dtype).reshape(-1)
        self.gv = gv.expand(4).clone() if gv.numel() == 1 else gv
        self.analog = bool((G != 0).any())
        self.clip = [[0, 0] for _ in range(4)]

    def __call__(self, V, kind):
        acc = self.bias[:, None] + self.exactW @ V
        if self.analog:
            if self.adc:
                res = C.adc_mvm(self.G, V, self.gv, clip_log=self.clip)
            else:
                diff = self.G[:, :, 0, :] - self.G[:, :, 1, :]
                res = torch.stack([self.gv[j] * self.adc_free(diff[:, :, j], V) for j in range(4)])
            for j in range(4):
                acc = acc + float(4 ** j) * (res[j] - self.gv[j] * (self.corr[:, :, j] @ V))
        return requant_fc3(acc, self.rshift) if kind == "fc3" else requant_relu(acc, self.rshift)

    @staticmethod
    def adc_free(Wj, V):
        return Wj @ V


def forward(X, st):
    B = X.shape[0]
    x = X.reshape(B, 1, 28, 28)
    V = F.unfold(x, 5, padding=2).permute(1, 0, 2).reshape(25, -1)
    c1 = st["conv1"](V, "relu").reshape(6, B, 784).permute(1, 0, 2).reshape(B, 6, 28, 28)
    p1 = c1.reshape(B, 6, 14, 2, 14, 2).amax(dim=(3, 5))
    V = F.unfold(p1, 5).permute(1, 0, 2).reshape(150, -1)
    c2 = st["conv2"](V, "relu").reshape(16, B, 100).permute(1, 0, 2).reshape(B, 16, 10, 10)
    p2 = c2.reshape(B, 16, 5, 2, 5, 2).amax(dim=(3, 5))
    f1 = st["fc1"](p2.reshape(B, 400).t().contiguous(), "relu")
    f2 = st["fc2"](f1, "relu")
    f3 = st["fc3"](f2, "fc3")
    return f3.t()


def predict(Xt, st, batch):
    out = []
    for i in range(0, Xt.shape[0], batch):
        out.append(forward(Xt[i:i + batch], st).argmax(1))
    return torch.cat(out).cpu().numpy()


# ---------- one condition ----------
def prepare(net, cond, seed, enc, device, dtype):
    layers = {L: C.Layer(L, net["W"][L], net["mask"][L]) for L in LAYERS}
    dr = {L: C.layer_draws(seed, li, layers[L].Wq.shape) for li, L in enumerate(LAYERS)}
    DL = {L: C.DeviceLayer(layers[L], dr[L], cond["model"], cond["wn"], device, dtype) for L in LAYERS}
    df = {L: C.layer_defects(dr[L], cond) for L in LAYERS}
    return layers, dr, DL, df


def fallback_count(L, df):
    """Unprotected weights that scheme moves to the exact path (stuck-SET on x16 or x64)."""
    if not L.has_array:
        return 0
    sel = (df["type"] == 1) & (df["j"] >= 2)
    w = np.unique(df["w"][sel])
    return int((~L.prot.ravel()[w]).sum())


def build_states(net, DL, AD, arm, cond, t, g_nf, s_nf, g0_nf, s0_nf, device, dtype, adc=True):
    """Layer states of one arm at time t: cell tensors, exact weights, cancellation and gain."""
    st, gains = {}, {}
    ref = C.ref_of(arm, cond["model"])
    raw = {L: C.arm_gain(DL[L], g0_nf[L] if g0_nf else None, s0_nf[L] if s0_nf else None, g_nf[L],
                         s_nf[L] if s_nf else None, AD[L], t, ref, cond["model"]) for L in LAYERS}
    full, filled = C.fill_gains(raw)
    for L in LAYERS:
        g = full[L]
        G_, ex, corr = C.cell_tensors(DL[L], g_nf[L], AD[L], t)
        bias = torch.tensor(net["bias"][L], device=device, dtype=dtype)
        st[L] = LayerState(G_, ex, corr, g, bias, net["rshift"][L], adc=adc)
        gains[L] = [float(v) for v in torch.as_tensor(g).reshape(-1)]
    gains["_filled"] = filled
    return st, gains


def arms_for(layers, dr, df, DL, arms, cond, enc):
    n_extra = {L: fallback_count(layers[L], df[L]) for L in LAYERS}
    A = {a: {L: C.build_arm(layers[L], dr[L], df[L], a, cond, enc, n_extra[L]) for L in LAYERS} for a in arms}
    AD = {a: {L: C.ArmDev(DL[L], A[a][L]) for L in LAYERS} for a in arms}
    return A, AD, n_extra


def run_part(args):
    device = torch.device(args.device)
    dtype = torch.float32 if device.type == "cuda" else torch.float64
    net = load_net(args.repo)
    if args.images == "rtl":
        X, y = rtl_images(args.repo)
    else:
        X, y = mnist_images(args.mnist_root, args.repo)
    if args.max_images:
        X, y = X[:args.max_images], y[:args.max_images]
    Xt = torch.tensor(X, device=device, dtype=dtype)
    plan = [c for c in LENET[args.part] if not args.conds or c["id"] in args.conds.split(",")]
    meta = {"script": "e22a_lenet", "part": args.part, "images": args.images, "n_img": int(len(y)),
            "device": str(device), "torch": torch.__version__, "python": platform.python_version()}
    IO.check_meta(args.out, meta)
    done = IO.done_keys(IO.load_rows(args.out))
    enc = C.Encoder()
    total = sum(len(c["seeds"]) * len(c["arms"]) * len(c["times"]) for c in plan)
    n_done = sum(1 for c in plan for s in c["seeds"] for t in c["times"] for a in c["arms"]
                 if (c["id"], s, t, a) in done)
    print(f"plan {total} evaluations, {n_done} done", flush=True)
    t_start = time.time()
    k = n_done
    for c in plan:
        wn_mode, _ = setting_flags(c["setting"])
        cond = dict(model=c["model"], wn=wn_mode, p=c["p"], s=c["s"], k=c["k"], kp=c.get("kp", c["k"]), se=c["se"],
                    b=c["b"])
        for seed in c["seeds"]:
            if args.seeds and seed not in [int(v) for v in args.seeds.split(",")]:
                continue
            times = [t for t in c["times"] if not args.times or t in [float(v) for v in args.times.split(",")]]
            arms_c = [a for a in c["arms"] if not args.arms or a in args.arms.split(",")]
            todo = [(t, a) for t in times for a in arms_c if (c["id"], seed, t, a) not in done]
            if not todo:
                continue
            layers, dr, DL, df = prepare(net, cond, seed, enc, device, dtype)
            arms_A, AD, n_extra = arms_for(layers, dr, df, DL, arms_c, cond, enc)
            info = {L: dict(n_w=int(layers[L].Wq.size), n_prot=int(layers[L].prot.sum()),
                            n_def=int(df[L]["w"].size), n_set=int((df[L]["type"] == 1).sum()),
                            has_array=layers[L].has_array, n_slot=n_extra[L]) for L in LAYERS}
            IO.append_row(args.out, dict(kind="info", cond=c["id"], seed=seed, layers=info))
            g_nf0 = {L: DL[L].at(1.0) for L in LAYERS}
            s_nf0 = {L: DL[L].stats(g_nf0[L]) for L in LAYERS}
            for t in times:
                g_nf = {L: DL[L].at(t) for L in LAYERS}
                s_nf = {L: DL[L].stats(g_nf[L]) for L in LAYERS}
                g_true = {}
                for L in LAYERS:
                    if c["model"] == "M1":
                        g_true[L] = float(t) ** C.M1_COMP
                    else:
                        a_, b_ = float(s_nf0[L]["unw"]), float(s_nf[L]["unw"])
                        g_true[L] = a_ / b_ if a_ > 0 and b_ > 0 else None
                for a in arms_c:
                    if (c["id"], seed, t, a) in done:
                        continue
                    t0 = time.time()
                    st, gains = build_states(net, DL, AD[a], a, cond, t, g_nf, s_nf, g_nf0, s_nf0, device, dtype)
                    pred = predict(Xt, st, args.batch)
                    hits = pred == y
                    clip = {L: [cl[0] / max(cl[1], 1) for cl in st[L].clip] for L in LAYERS}
                    IO.append_row(args.out, dict(
                        kind="eval", cond=c["id"], seed=seed, t=t, arm=a, n=int(len(y)), acc=float(hits.mean()),
                        hits=IO.pack_hits(hits), gain=gains, g_true=g_true, clip=clip,
                        n_fb=sum(arms_A[a][L]["n_fb"] for L in LAYERS),
                        n_slot=sum(arms_A[a][L]["n_slot"] for L in LAYERS),
                        n_extra=sum(arms_A[a][L]["n_extra"] for L in LAYERS),
                        n_aff=sum(int(arms_A[a][L]["widx"].size) for L in LAYERS), sec=time.time() - t0))
                    k += 1
                    el = time.time() - t_start
                    rate = el / max(k - n_done, 1)
                    print(f"[{k}/{total}] {c['id']} seed {seed} t={t:<8g} {a:13s} acc {hits.mean():.4f} "
                          f"({time.time() - t0:.1f} s; about {rate * (total - k) / 60:.0f} min left)", flush=True)
    print("done", flush=True)


# ---------- equivalence checks ----------
def run_check(args):
    """1) nofault without noise and drift, ideal and 5-bit readout, against imc_vec (bit-exact);
    2) nofault with drift (M1, t = 1e6), write noise and comp-aware ADC range against the torch
       reference of P2 (scripts/colab/final_imc_sweep.py: imc_matmul_t with comp_pre);
    3) with p = 0 every arm equals nofault; with s = 0 the pairing and fallback arms equal reenc;
    4) the sparse reference bookkeeping against a dense recomputation from the cell tensors;
    5) the effective weight of the ideal readout against the cell tensors;
    6) no PCM array in a fully protected layer; the layers below the threshold are the same in
       every arm and take the median gain of the other layers.
    (The MNIST images are checked against the RTL inputs at the start of every MNIST run.)"""
    torch.set_grad_enabled(False)
    dev, dt = torch.device("cpu"), torch.float64
    Gv = imc_vec_module(args.repo)
    net = load_net(args.repo)
    X, y = rtl_images(args.repo)
    Xt = torch.tensor(X, dtype=dt)
    enc = C.Encoder()
    ok = True
    # 1) no noise, no drift
    cond = dict(model="M1", wn="none", p=0.0, s=0.0, k=1.0, se=0.0, b="x")
    layers, dr, DL, df = prepare(net, cond, 0, enc, dev, dt)
    _, AD, _ = arms_for(layers, dr, df, DL, ["nofault"], cond, enc)
    for adc_bits in (None, 5):
        g_nf = {L: DL[L].at(1.0) for L in LAYERS}
        st, _ = build_states(net, DL, AD["nofault"], "nofault", cond, 1.0, g_nf, None, None, None, dev, dt,
                             adc=adc_bits is not None)
        mine = forward(Xt, st).numpy()
        cfg = dict(Gv.DEFAULT_CFG)
        cfg["adc_bits"] = adc_bits
        ref, _ = Gv.forward_batch(X, net, cfg)
        same = np.array_equal(mine.astype(np.int64), ref.astype(np.int64))
        print(f"check 1 (adc={adc_bits}): logits equal to imc_vec: {same}; accuracy {np.mean(mine.argmax(1) == y):.2f}")
        ok &= same
    # 2) drift, write noise, comp-aware ADC range
    sys.path.insert(0, os.path.join(args.repo, "scripts", "colab"))
    import final_imc_sweep as FT
    cond = dict(model="M1", wn="p2", p=0.0, s=0.0, k=1.0, se=0.0, b="x")
    layers, dr, DL, df = prepare(net, cond, 3, enc, dev, dt)
    _, AD, _ = arms_for(layers, dr, df, DL, ["nofault"], cond, enc)
    t = 1e6
    g_nf = {L: DL[L].at(t) for L in LAYERS}
    st, _ = build_states(net, DL, AD["nofault"], "nofault", cond, t, g_nf, None, None, None, dev, dt)
    mine = forward(Xt, st).numpy()
    tm = FT.to_torch_model(dict(net, nu={L: np.zeros_like(net["W"][L], dtype=np.float64) for L in LAYERS}),
                           device="cpu", dtype=dt)
    wn = {}
    for li, L in enumerate(LAYERS):
        Lr = layers[L]
        n = Lr.out * Lr.K
        tm["nu"][L] = torch.tensor((C.M1_NU[0] + C.M1_NU[1] * dr[L]["nuw"].astype(np.float64)), dtype=dt)
        wz = dr[L]["wnz"].reshape(n, 2, 4)[np.arange(n), Lr.pol].astype(np.float64)
        wn[L] = torch.tensor((C.SIGMA_W * wz).reshape(Lr.out, Lr.K, 4), dtype=dt)   # P2: all four cells
    cfg = dict(FT.DEFAULT_CFG)
    cfg.update(adc_bits=5, drift_t=t, comp=C.M1_COMP, comp_pre=True)
    ref, _ = FT.forward_batch_t(X, tm, cfg, wn)
    diff = float(np.abs(mine - ref.numpy()).max())
    same_pred = np.array_equal(mine.argmax(1), ref.numpy().argmax(1))
    print(f"check 2 (M1, t=1e6, write noise, 5-bit ADC): max |logit difference| {diff:.3g}; predictions equal: {same_pred}")
    ok &= diff < 1e-6
    # 3) invariants
    # pairs that must be identical: (condition p, s), arm, the arm it must equal
    same = {(0.0, 0.5): [(x, "nofault") for x in ("none", "reenc:x", "reda_w:x", "pair", "pair_r:x", "pair_rf:x",
                                                   "pair_ufa", "scheme:b6", "fball:b6", "reda_fa:x", "pair_eb")] +
            [("pair_gfa", "pair_gdc"), ("pair_tfa", "pair_tot")],
            (5e-3, 0.0): [(x, "reenc:b6") for x in ("pair", "pair_r:b6", "pair_rf:x", "reda_w:x", "pair_ufa",
                                                    "scheme:b6", "fball:b6", "fb16:b6")] +
            [("pair_gfa", "pair_gdc"), ("pair_tfa", "pair_tot")]}
    for (pp, ss), pairs in same.items():
        cond = dict(model="M2", wn="p2", p=pp, s=ss, k=1.0, se=0.05, b="6")
        layers, dr, DL, df = prepare(net, cond, 4, enc, dev, dt)
        g_nf0 = {L: DL[L].at(1.0) for L in LAYERS}
        s_nf0 = {L: DL[L].stats(g_nf0[L]) for L in LAYERS}
        t = 1e5
        g_nf = {L: DL[L].at(t) for L in LAYERS}
        s_nf = {L: DL[L].stats(g_nf[L]) for L in LAYERS}
        arms = sorted({x for pr in pairs for x in pr})
        _, AD, _ = arms_for(layers, dr, df, DL, arms, cond, enc)
        outs = {a: forward(Xt, build_states(net, DL, AD[a], a, cond, t, g_nf, s_nf, g_nf0, s_nf0, dev, dt)[0]).numpy()
                for a in arms}
        for a, r in pairs:
            eq = np.array_equal(outs[a], outs[r])
            print(f"check 3 (p={pp:g}, s={ss:g}): {a:10s} equals {r}: {eq}")
            ok &= eq
    # 4) the sparse reference bookkeeping against a dense recomputation from the cell tensors
    cond = dict(model="M2", wn="p2", p=5e-3, s=0.5, k=1.5, kp=1.0, se=0.1, b="6")
    layers, dr, DL, df = prepare(net, cond, 5, enc, dev, dt)
    arms = ["none", "reenc:b6", "pair", "scheme:b6", "fball:b6", "pair_eb"]
    _, AD, _ = arms_for(layers, dr, df, DL, arms, cond, enc)
    t = 1e5
    dx = t ** (-C.NU_X[0])
    p4 = torch.tensor(C.P4, dtype=dt)
    sp = torch.tensor(C.SIGN_POL, dtype=dt)
    worst = 0.0
    for L in LAYERS:
        g_nf = DL[L].at(t)
        s_nf = DL[L].stats(g_nf)
        o, K, T = layers[L].out, layers[L].K, layers[L].T
        for a in arms:
            ad = AD[a][L]
            G_, _, corr = C.cell_tensors(DL[L], g_nf, ad, t)
            XKa, XKu, GR = (torch.zeros((o * K, 2, 4), dtype=dt) for _ in range(3))
            if ad.n:
                XKa[ad.w], XKu[ad.w], GR[ad.w] = ad.xk_all, ad.xk_unc, ad.grec
            XKa, XKu, GR = (v.reshape(o, K, 2, 4) for v in (XKa, XKu, GR))
            wv = G_[:, :, 0] - G_[:, :, 1] - corr                       # (out, K, 4) analog weight per plane
            Gp = torch.nn.functional.pad(G_, (0, 0, 0, 0, 0, T * C.SUB - K))
            dense = {"unw": G_.sum(), "ufa": G_.sum() - (GR * XKa).sum() * dx, "tot": (G_ * p4).sum(),
                     "tfa": (G_ * p4).sum() - (GR * XKa * p4).sum() * dx, "pp": G_.sum((0, 1, 2)),
                     "gdc": (wv * p4).sum(-1).abs().sum(),
                     "gfa": ((wv - (GR * sp * XKu).sum(2) * dx) * p4).sum(-1).abs().sum(),
                     "med": Gp.reshape(o, T, C.SUB, 2, 4).sum(2)}
            for ref, v in dense.items():
                mine = C.ref_value(DL[L], g_nf, s_nf, ad, t, ref)
                worst = max(worst, float((torch.as_tensor(mine) - v).abs().max() / max(float(v.abs().max()), 1e-12)))
    print(f"check 4 (references, sparse against dense, 6 arms x 5 layers x 8 references): max relative difference {worst:.2e}")
    ok &= worst < 1e-9
    # 5) the effective weight of the ideal readout equals the sum over the cell tensors
    worst = 0.0
    arms5 = ["nofault", "none", "reenc:b6", "reda_w:x", "pair", "pair_r:b6", "scheme:b6", "fb16:b6", "fball:b6",
             "pair_eb", "pair_pp"]
    for model in ("M1", "M2", "M3"):
        cond = dict(model=model, wn="p2", p=5e-3, s=0.5, k=1.5, kp=1.0, se=0.1, b="6")
        layers, dr, DL, df = prepare(net, cond, 6, enc, dev, dt)
        _, AD, _ = arms_for(layers, dr, df, DL, arms5, cond, enc)
        t = 1e6
        g0n = {L: DL[L].at(1.0) for L in LAYERS}
        gtn = {L: DL[L].at(t) for L in LAYERS}
        s0n = {L: DL[L].stats(g0n[L]) for L in LAYERS}
        stn = {L: DL[L].stats(gtn[L]) for L in LAYERS}
        for a in arms5:
            full, _ = C.fill_gains({L: C.arm_gain(DL[L], g0n[L], s0n[L], gtn[L], stn[L], AD[a][L], t,
                                                  C.ref_of(a, model), model) for L in LAYERS})
            for L in LAYERS:
                ad, g = AD[a][L], full[L]
                W = C.effective_weight(DL[L], gtn[L], ad, t, g)
                G_, ex, corr = C.cell_tensors(DL[L], gtn[L], ad, t)
                gv = torch.as_tensor(g, dtype=dt).reshape(-1).expand(4) * p4
                W2 = ex + ((G_[:, :, 0] - G_[:, :, 1] - corr) * gv).sum(-1)
                worst = max(worst, float((W - W2).abs().max()))
    print(f"check 5 (effective weight against the cell tensors, 11 arms x 3 drift models x 5 layers): max difference {worst:.2e}")
    ok &= worst < 1e-9
    # 6) a layer without a PCM array gets no defects; a layer whose defect-free encoding holds fewer
    #    than P0_MIN programmed digit units measures no drift of its own, in every arm and under every
    #    reference, and takes the median gain of the other layers
    cond = dict(model="M2", wn="p2", p=1e-2, s=0.5, k=1.0, se=0.05, b="6")
    layers, dr, DL, df = prepare(net, cond, 7, enc, dev, dt)
    _, AD, _ = arms_for(layers, dr, df, DL, ["none", "pair_ufa", "scheme:b6"], cond, enc)
    no_def = all(AD[a]["conv1"].n == 0 for a in AD) and not layers["conv1"].has_array
    rng = np.random.default_rng(0)
    Wsyn = rng.integers(-127, 128, (64, 576))
    prot = np.ones(Wsyn.shape, bool)
    prot[0, :2] = False                                   # two unprotected weights only
    Ls = C.Layer("syn", Wsyn, prot)
    drs = C.layer_draws(8, 99, Ls.Wq.shape)
    rule_ok, n_low = True, 0
    for ss in (1.0, 0.5):
        cond = dict(model="M2", wn="p2", p=1e-3, s=ss, k=1.0, se=0.05, b="6")
        dfs = C.layer_defects(drs, cond)
        DLs = C.DeviceLayer(Ls, drs, "M2", "p2", dev, dt)
        g0n, gtn = DLs.at(1.0), DLs.at(1e6)
        s0n, stn = DLs.stats(g0n), DLs.stats(gtn)
        for a in ("pair_ufa", "pair_gfa", "pair_tfa", "pair", "pair_pp", "pair_med", "pair_rc", "reenc:x", "reda_w:x",
                  "scheme:b6", "fball:b6"):
            ad = C.ArmDev(DLs, C.build_arm(Ls, drs, dfs, a, cond, enc, 0))
            g = C.arm_gain(DLs, g0n, s0n, gtn, stn, ad, 1e6, C.ref_of(a, "M2"), "M2")
            if DLs.dsum.sum() < C.P0_MIN:
                n_low += 1
                rule_ok &= g is None and C.fill_gains({"syn": g})[0]["syn"] == 1.0
            else:
                rule_ok &= g is not None and bool((torch.as_tensor(g) != 1.0).any())
    # LeNet: the layers below the threshold are the same in every arm (also where an arm programs extra
    # cells to offset stuck ones) and take the median gain of the arm's other layers
    low_nf = sorted(L for L in LAYERS if DL[L].dsum.sum() < C.P0_MIN)
    same_ok, fill_ok, meds = True, True, {}
    for seed in (9, 10, 11):
        cond = dict(model="M2", wn="p2", p=1e-2, s=0.5, k=1.0, se=0.05, b="6")
        layers, dr, DL, df = prepare(net, cond, seed, enc, dev, dt)
        g0n = {L: DL[L].at(1.0) for L in LAYERS}
        gtn = {L: DL[L].at(1e6) for L in LAYERS}
        s0, st_ = {L: DL[L].stats(g0n[L]) for L in LAYERS}, {L: DL[L].stats(gtn[L]) for L in LAYERS}
        arms6 = ["nofault", "none", "reenc:x", "reda_w:x", "pair", "pair_rf:x", "pair_pp", "pair_rc", "scheme:b6"]
        _, AD, _ = arms_for(layers, dr, df, DL, arms6, cond, enc)
        for a in arms6:
            raw = {L: C.arm_gain(DL[L], g0n[L], s0[L], gtn[L], st_[L], AD[a][L], 1e6, C.ref_of(a, "M2"), "M2")
                   for L in LAYERS}
            full, filled = C.fill_gains(raw)
            same_ok &= sorted(filled) == low_nf
            vec = lambda g: torch.as_tensor(g, dtype=torch.float64).reshape(-1).expand(4).cpu().numpy()   # noqa: E731
            med = np.median(np.stack([vec(g) for g in raw.values() if g is not None]), axis=0)
            fill_ok &= all(np.allclose(vec(full[L]), med, rtol=0, atol=1e-12) for L in filled)
            meds[a] = float(med.mean())
    print(f"check 6 (no array in a fully protected layer: {no_def}; the threshold rule holds: {rule_ok}, "
          f"arms below the threshold: {n_low}; LeNet layers below it in every arm {low_nf}: {same_ok}; "
          f"they take the median gain of the other layers: {fill_ok}, e.g. nofault {meds['nofault']:.4f}, "
          f"reenc:x {meds['reenc:x']:.4f})")
    ok &= no_def and rule_ok and n_low > 0 and same_ok and fill_ok and len(low_nf) > 0
    print("ALL CHECKS PASS" if ok else "CHECK FAILED")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--part", choices=sorted(LENET))
    ap.add_argument("--out")
    ap.add_argument("--images", choices=["mnist", "rtl"], default="mnist")
    ap.add_argument("--mnist-root", default="./_mnist")
    ap.add_argument("--max-images", type=int, default=0)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--batch", type=int, default=2000)
    ap.add_argument("--conds", default="")
    ap.add_argument("--seeds", default="", help="restrict to these seeds of the plan")
    ap.add_argument("--times", default="", help="restrict to these read times of the plan")
    ap.add_argument("--arms", default="", help="restrict to these arms of the plan")
    args = ap.parse_args()
    torch.set_grad_enabled(False)
    if args.check:
        sys.exit(0 if run_check(args) else 1)
    if not args.part or not args.out:
        ap.error("--part and --out are needed")
    run_part(args)


if __name__ == "__main__":
    main()
