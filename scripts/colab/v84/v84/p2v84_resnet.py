#!/usr/bin/env python3
"""ResNet-50 experiments for v8.4 of the P2 manuscript (protocol v2.1).

Run 1: the anchors of Table I (ideal converter at four drift times; 5-bit converter at 1 s and 10^6 s), the
noise models of E31 with the ideal converter, E29 (whole channels) and E14 (AdaBS) with the ideal converter.
Run 2: the 5-bit cells of E31, E30 (calibrated full scale), E29 and E14, some of them conditional on Run 1 by
the rules of the protocol (section 4).

Built on the unchanged final_imc_sweep.py of the public PCM_HybridCIM repository (imported, never edited).
Every evaluation is appended to a JSONL file at once; a rerun skips finished evaluations and re-checks every
anchor before it runs anything.
"""
import argparse
import copy
import hashlib
import json
import math
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p2v84_common as C  # noqa: E402

F = None  # final_imc_sweep, imported in main() from the repository path
ORIG = {}
CHANCE = 0.011
TIMES4 = (1.0, 1e2, 1e4, 1e6)
MASKS3 = ("none", "uniform", "layer_aware")
BIG = 10000                                               # images of the E31L cells


# ----------------------------------------------------------------------------------------------- data
def subset_indices(n_total, n, seed):
    """P2's subset rule: sorted RandomState(seed).choice(n_total, n, replace=False)."""
    rng = np.random.RandomState(seed)
    return np.sort(rng.choice(n_total, size=min(n, n_total), replace=False))


def heldout_indices(n_total, n_excl, excl_seed, n, seed, also_exclude=()):
    """n images outside the E22 evaluation subset and outside also_exclude."""
    excl = set(subset_indices(n_total, n_excl, excl_seed).tolist()) | set(also_exclude)
    rest = np.array([i for i in range(n_total) if i not in excl])
    rng = np.random.RandomState(seed)
    return np.sort(rest[rng.choice(len(rest), size=n, replace=False)])


def same_inputs(recs, act_hash, held_sha, path):
    """A resumed or dependent run must use the activation ranges and held-out images of the first session."""
    info = [r for r in recs if r.get("kind") == "info"]
    if info and (info[0].get("act_hash") != act_hash or info[0].get("heldout_bytes_sha") != held_sha):
        raise SystemExit(f"{path}: the activation ranges or the held-out images differ from those of its first "
                         f"session ({info[0].get('act_hash')}, {info[0].get('heldout_bytes_sha')} against {act_hash}, "
                         f"{held_sha}); send this message")


def big_indices(n_total, n, held, also_exclude=(), seed=4343):
    """n images outside the held-out set and also_exclude (the larger set of the decision cells of D2,
    protocol B0.7): sorted RandomState(seed).choice over the rest."""
    excl = set(np.asarray(held).tolist()) | set(also_exclude)
    rest = np.array([i for i in range(n_total) if i not in excl])
    rng = np.random.RandomState(seed)
    return np.sort(rest[rng.choice(len(rest), size=min(n, len(rest)), replace=False)])


def make_loader(val_root, idx, batch_size, num_workers, size=224):
    from torchvision import datasets, transforms
    tx = transforms.Compose([transforms.Resize(int(round(size * 256 / 224))), transforms.CenterCrop(size),
                             transforms.ToTensor(), transforms.Normalize(F.IMAGENET_MEAN, F.IMAGENET_STD)])
    ds = datasets.ImageFolder(val_root, transform=tx)
    sub = torch.utils.data.Subset(ds, [int(i) for i in idx])
    return torch.utils.data.DataLoader(sub, batch_size=batch_size, shuffle=False, num_workers=num_workers,
                                       pin_memory=torch.cuda.is_available())


# ----------------------------------------------------------------------------------------------- masks
def layer_k(m, ratio):
    return max(0, min(int(round(float(ratio) * m.numel)), m.numel))


def ratio_of(ratios, p):
    return float(ratios.get(p + ".weight", ratios.get(p, 0.0)))


def channel_groups(m):
    """Column groups of Wq2d (out, K) for input channels (in-major layout), and the number of output rows."""
    shp = tuple(m.w_orig.shape)
    if len(shp) == 4:
        out, cin, kh, kw = shp
        per = kh * kw
        return [list(range(c * per, (c + 1) * per)) for c in range(cin)], out
    out, cin = shp
    return [[c] for c in range(cin)], out


def greedy_fill(scores, sizes, k):
    """Whole groups in decreasing score order while the running total stays <= k; ties by index."""
    order = sorted(range(len(scores)), key=lambda g: (-scores[g], g))
    used, chosen = 0, []
    for g in order:
        if used + sizes[g] <= k:
            chosen.append(g)
            used += sizes[g]
    return chosen, used


def channel_masks(imc, ratios, w_masks, device):
    """CI-L1, CI-W and CO-L1 masks with the per-layer budgets of the layer-aware allocation."""
    out = {"CI-L1": {}, "CI-W": {}, "CO-L1": {}}
    stats = {n: [0, 0] for n in out}
    for p, m in imc.items():
        k = layer_k(m, ratio_of(ratios, p))
        W2 = m.w_orig.reshape(m.out_ch, -1).abs().cpu().double()
        wm = w_masks[p].cpu()
        cols, nout = channel_groups(m)
        shape = tuple(m.Wq2d.shape)
        for name in out:
            mk = torch.zeros(shape, dtype=torch.bool)
            if k >= m.numel:
                mk[:] = True
                used = m.numel
            elif k > 0:
                if name == "CO-L1":
                    chosen, used = greedy_fill(W2.sum(dim=1).tolist(), [W2.shape[1]] * nout, k)
                    for g in chosen:
                        mk[g, :] = True
                else:
                    l1 = [float(W2[:, c].sum()) for c in cols]
                    if name == "CI-L1":
                        scores = l1
                    else:
                        frac = [float(wm[:, c].double().mean()) for c in cols]
                        mx = max(l1) if l1 else 1.0
                        scores = [f + 1e-9 * (l / mx) for f, l in zip(frac, l1)]   # fraction first, L1 breaks ties
                    chosen, used = greedy_fill(scores, [nout * len(c) for c in cols], k)
                    for g in chosen:
                        mk[:, cols[g]] = True
            else:
                used = 0
            assert int(mk.sum()) == used
            out[name][p] = mk.to(device)
            stats[name][0] += used
            stats[name][1] += m.numel
    return out, {n: v[0] / v[1] for n, v in stats.items()}


# ----------------------------------------------------------------------------------------------- noise
def gen_wn2(imc, seed, device, dt):
    """Second draw for the self-consistent models: the inactive array and the negative array of zero or
    protected weights (RandomState(7000 + s), same scale as P2's write noise)."""
    sc = F.writenoise_sigma_cell()
    rng = np.random.RandomState(seed)
    return {p: torch.tensor(rng.normal(0.0, sc, m.Wq2d.shape + (F.NCELL,)), device=device, dtype=dt)
            for p, m in imc.items()}


_DRAWS = {}


def draws(imc, seed, device, dt, what):
    """P2's draws of one seed (write noise 5000 + s, drift 1000 + s) and the second draw (7000 + s), kept for the
    seed in use: the plans run seed by seed, so each draw is made once per seed and block instead of per cell."""
    if _DRAWS.get("seed") != seed:
        _DRAWS.clear()
        _DRAWS["seed"] = seed
    if what not in _DRAWS:
        if what == "wn":
            _DRAWS[what] = F.gen_wn(imc, 5000 + seed, device, dt)
        elif what == "nu":
            _DRAWS[what] = F.gen_nu(imc, 1000 + seed, device, dt)
        else:
            _DRAWS[what] = gen_wn2(imc, 7000 + seed, device, dt)
    return _DRAWS[what]


def make_noise(imc, name, seed, device, dt):
    """(wn for P2's code, noise2 per module): models with fr = 0 change only P2's own draws; the
    self-consistent models also need the second draw and the two-array readout. The draws are not modified."""
    kp, fa, fr = C.NOISE[name]
    wn = draws(imc, seed, device, dt, "wn")
    if fr == 0.0:
        if (kp, fa) == (1.0, 1.0):
            return wn, None
        return {p: C.active_noise(wn[p], m.cells, kp, fa) for p, m in imc.items()}, None
    wn2 = draws(imc, seed, device, dt, "wn2")
    n2 = {p: {"wn": wn[p], "wn2": wn2[p], "kp": kp, "fa": fa, "fr": fr, "clamp": name in C.CLAMP}
          for p in imc}                                                                  # lazy: no copies
    return None, n2


def mean_sigma_n1(imc, mask):
    """Mean per-weight write-noise sigma (INT8 units) of the unprotected nonzero weights under N1 and N0."""
    sc = F.writenoise_sigma_cell()
    s1 = s0 = n = 0.0
    for p, m in imc.items():
        u = (~mask[p]) & (m.Wq2d != 0)
        if not bool(u.any()):
            continue
        w2 = torch.tensor([float(16 ** j) for j in range(F.NCELL)], device=m.cells.device, dtype=m.cells.dtype)
        var1 = ((m.cells > 0).to(m.cells.dtype) * w2).sum(-1)
        s1 += float(torch.sqrt(var1[u]).sum()) * sc
        s0 += float(u.sum()) * sc * math.sqrt(float(w2.sum()))
        n += float(u.sum())
    return {"N1": s1 / max(n, 1.0), "N0": s0 / max(n, 1.0)}


# ----------------------------------------------------------------------------------------------- patches
def _finish(acc, kind, tm, L):
    if kind == "raw":
        return acc
    if kind == "fc3":
        return F.requant_fc3_t(acc, tm["rshift"][L])
    return F.requant_relu_t(acc, tm["rshift"][L])


def install_patches():
    """Route P2's readout through gen_matmul (P2's own function whenever a module has no extras) and the
    ideal-converter weight through the two-array formula for the self-consistent noise models."""
    if ORIG:
        return
    ORIG["matmul"] = F.imc_matmul_t
    ORIG["mini_tm"] = F._IMCBase._mini_tm
    ORIG["weff"] = F._IMCBase._effective_weight_noadc

    def matmul(tm, L, V, cfg, kind, wn_L=None):
        return C.gen_matmul(tm, L, V, cfg, kind, wn_L, ORIG["matmul"], _finish)

    def mini_tm(self):
        tm = ORIG["mini_tm"](self)
        tm["ext"] = getattr(self, "ext", None)
        return tm

    def weff(self):
        ext = getattr(self, "ext", None)
        if not ext or (ext.get("noise2") is None and not ext.get("res")):
            return ORIG["weff"](self)
        nu = self.nu if self.nu is not None else torch.zeros_like(self.Wq2d)
        return C.effective_weight_two_array(self.cells, self.Wq2d, self.mask, nu, self.cfg["drift_t"],
                                            self.cfg["comp"], ext)

    F.imc_matmul_t = matmul
    F._IMCBase._mini_tm = mini_tm
    F._IMCBase._effective_weight_noadc = weff


def set_state(imc, act_scales, mask, nu, wn, t, readout, bits=5, n2=None, cal=None, clip=None, record=False,
              prune=False):
    """readout: noadc (ideal converter), noadcc (ideal converter, whole-channel layout without cells in the
    protected rows and columns; differs from noadc only for the two-array models), adc_pre (P2's own 5-bit path,
    anchors only), fixed / fixedc (P2's full scale through gen_matmul, plain or compact), cal (measured full scale),
    rec (calibration pass).
    prune (two-array models only): layout without the digit planes that no unprotected weight of the layer uses."""
    if prune and n2 is None:
        raise ValueError("the layout without empty planes is defined for the two-array models")
    comp = F.DRIFT_MEAN if t != 1.0 else 0.0
    ideal = readout in ("noadc", "noadcc")
    mode = "imc_noadc" if ideal else "imc"
    adc_bits = bits if readout == "adc_pre" else None
    F.set_run_state(imc, act_scales, mask, nu, wn, t, adc_bits, comp, mode=mode)
    for p, m in imc.items():
        m.cfg["comp_pre"] = not ideal
        ext = {}
        if n2 is not None:
            ext["noise2"] = n2[p]
        if prune:
            ext["planes"] = C.plane_presence(m.cells, m.Wq2d, mask[p])
        if readout == "noadcc" and n2 is not None:
            ext["compact_layout"] = True
        if readout in ("fixed", "fixedc"):
            ext.update(readout="fixed", bits=bits, clip=clip, compact=(readout == "fixedc"))
        elif readout == "cal":
            ext.update(readout="cal", bits=bits, cal=cal[p], clip=clip)
        elif readout == "rec":
            ext.update(readout="ideal", record=True, rec=[[0.0] * 8 for _ in range(F.NCELL)])
        elif not ideal and n2 is not None:
            raise ValueError("adc_pre is P2's own path; the two-array models use 'fixed'")
        m.ext = ext or None


# ----------------------------------------------------------------------------------------------- AdaBS
def bn_modules(model):
    return [m for m in model.modules() if isinstance(m, nn.BatchNorm2d)]


def bn_snapshot(model):
    return [copy.deepcopy(m.state_dict()) for m in bn_modules(model)] + [[m.momentum for m in bn_modules(model)]]


def bn_restore(model, snap):
    for m, sd, mom in zip(bn_modules(model), snap[:-1], snap[-1]):
        m.load_state_dict(sd)
        m.momentum = mom
        m.eval()


@torch.no_grad()
def adabs(model, calib_loader, device):
    """Recompute running mean and variance of every BN layer on the held-out images (cumulative average)."""
    mods = bn_modules(model)
    for m in mods:
        m.reset_running_stats()
        m.momentum = None
        m.train()
    for x, _ in calib_loader:
        model(x.to(device))
    for m in mods:
        m.eval()


# ----------------------------------------------------------------------------------------------- evaluation
@torch.no_grad()
def eval_hits(model, loader, device, after_first=None):
    """Top-1 and top-5 hits per image; after_first() runs after the first batch (the converter counters are kept
    on the first batch only: their rates need no more images, and counting every batch would slow the 5-bit
    readout down several times)."""
    hits1, hits5 = [], []
    for b, (x, y) in enumerate(loader):
        if b == 1 and after_first is not None:
            after_first()
        out = model(x.to(device))
        _, p5 = out.topk(5, 1, True, True)
        corr = p5.eq(y.to(device).view(-1, 1))
        hits1.append(corr[:, 0].cpu())
        hits5.append(corr.any(1).cpu())
    return torch.cat(hits1).numpy().astype(bool), torch.cat(hits5).numpy().astype(bool)


@torch.no_grad()
def calibrate(model, imc, act_scales, mask, wn, n2, calib_loader, device):
    """Maxima of the analog partial sums per layer, digit and input bit at t0 (ideal propagation)."""
    set_state(imc, act_scales, mask, None, wn, 1.0, "rec", n2=n2)
    for x, _ in calib_loader:
        model(x.to(device))
    out = {p: [list(r) for r in m.ext["rec"]] for p, m in imc.items()}
    for m in imc.values():
        m.ext = None
    return out


def cal_table(rec, rule):
    """Full scales for the readout 'cal' from a calibration record: shared per digit, or per digit and bit."""
    if rule == "shared":
        return {p: [max(r[j]) for j in range(len(r))] for p, r in rec.items()}
    return {p: [list(r[j]) for j in range(len(r))] for p, r in rec.items()}


def conversions(imc, mask, positions):
    """Conversions per image. full: P2 converts every (input bit, digit, sign, subarray, column) of a layer with
    an analog part; full_all: the same with the fully protected layers read (fixed array of III-B, R1/2 models);
    gated: columns of a digit and sign without any programmed cell are not converted; gated_pair: a digit's
    positive and negative columns are gated together (needed when RESET cells have a nonzero mean)."""
    out = dict(full=0, full_all=0, gated=0, gated_pair=0)
    for p, m in imc.items():
        mk = mask[p]
        Wu = torch.where(mk, torch.zeros_like(m.Wq2d), m.Wq2d)
        out_dim, K = m.Wq2d.shape
        T = (K + 63) // 64
        pos = positions[p]
        n = pos * 8 * 4 * 2 * T * out_dim
        out["full_all"] += n
        if not bool((Wu != 0).any()):
            continue
        out["full"] += n
        for j in range(F.NCELL):
            nz = (m.cells[:, :, j] > 0) & (~mk)
            col = []
            for sgn in (1, -1):
                sel = nz & ((Wu > 0) if sgn > 0 else (Wu < 0))
                selp = torch.zeros((out_dim, T * 64), dtype=torch.bool, device=sel.device)
                selp[:, :K] = sel
                c = selp.reshape(out_dim, T, 64).any(dim=2)
                col.append(c)
                out["gated"] += pos * 8 * int(c.sum().item())
            out["gated_pair"] += pos * 8 * 2 * int((col[0] | col[1]).sum().item())
    return out


def plane_stats(imc, mask):
    """Digit planes: layers with an analog part, per digit the number of those layers in which the plane is empty,
    and the fraction of PCM cells kept by a layout that drops every empty plane (fully protected layers: none)."""
    empty, n_an, kept, total = [0] * F.NCELL, 0, 0.0, 0.0
    for p, m in imc.items():
        pres = C.plane_presence(m.cells, m.Wq2d, mask[p])
        n = float(m.Wq2d.numel())
        total += F.NCELL * n
        kept += float(pres.sum()) * n
        if bool(pres.any()):
            n_an += 1
            for j in range(F.NCELL):
                empty[j] += int(pres[j] == 0)
    return {"analog_layers": n_an, "empty_planes": empty, "cells_kept": kept / total}


# ----------------------------------------------------------------------------------------------- plans
def cellspec(exp, mask, noise, readout, t, seed, adabs=False, bits=5, tier=1, **kw):
    d = dict(exp=exp, mask=mask, noise=noise, readout=readout, bits=bits, t=float(t), seed=int(seed),
             adabs=bool(adabs), tier=tier)
    d.update(kw)
    return d


def key(c):
    return "|".join(str(c[k]) for k in ("exp", "mask", "noise", "readout", "bits", "t", "seed", "adabs"))


def plan_run1():
    P = [cellspec("CLEAN", "none", "clean", "noadc", 1.0, 0)]   # diagnostic of the software stack (no gate)
    for s in range(3):                                   # anchors of Table I, ideal converter
        for t in TIMES4:
            for mk in MASKS3:
                P.append(cellspec("A0", mk, "N0", "noadc", t, s))
    for s in range(3):                                   # E31, seeds paired with Table I, four times
        for nz in ("Nh", "N1", "Rh"):
            for t in TIMES4:
                for mk in MASKS3:
                    P.append(cellspec("E31", mk, nz, "noadc", t, s))
    for s in range(3, 10):                               # E31, more seeds at the decision times
        for nz in ("N0", "Nh", "N1", "Rh"):
            for t in (1.0, 1e6):
                for mk in MASKS3:
                    P.append(cellspec("E31", mk, nz, "noadc", t, s))
    for s in range(10):                                  # E31, conductance clipped at zero (primary RESET model)
        for nz in ("Rhc", "Rhp"):                        # and the layout without empty planes (v2.1)
            for t in (1.0, 1e6):
                for mk in MASKS3:
                    P.append(cellspec("E31", mk, nz, "noadc", t, s))
    for s in range(10):                                  # D2 on 10,000 images (protocol B0.7)
        for nz, times in (("N0", (1e6,)), ("N1", (1.0, 1e6)), ("Rhc", (1.0, 1e6))):
            for t in times:
                for mk in ("uniform", "layer_aware"):
                    P.append(cellspec("E31L", mk, nz, "noadc", t, s, nimg=BIG))
    for s in range(3):                                   # E31, programmed-cell noise and the IBM-like model
        for nz in ("Rh2", "N1x2", "N1x4", "N1x8"):
            for t in (1.0, 1e6):
                for mk in MASKS3:
                    P.append(cellspec("E31", mk, nz, "noadc", t, s))
    for s in range(3):                                   # E29, ideal converter; under Rhc every layout has no
        for nz in ("N0", "N1", "Rhc"):                   # cells in its fully protected rows, columns and layers
            for t in (1.0, 1e6):                         # (noadcc), the per-weight control included
                for mk in ("CI-L1", "CI-W", "CO-L1") + (("layer_aware",) if nz in C.CLAMP else ()):
                    P.append(cellspec("E29", mk, nz, "noadcc" if nz in C.CLAMP else "noadc", t, s))
    for s in range(3):                                   # E14, ideal converter
        for nz in ("N0", "N1", "Rhc"):
            for t in (1.0, 1e6):
                for mk in MASKS3:
                    P.append(cellspec("E14", mk, nz, "noadc", t, s, adabs=True))
    P.append(cellspec("A0", "layer_aware", "N0", "adc_pre", 1.0, 0, tier=2))   # 5-bit anchors
    for s in range(3):
        for mk in ("layer_aware", "uniform"):
            P.append(cellspec("A0", mk, "N0", "adc_pre", 1e6, s, tier=2))
    for t in (1.0, 1e6):                                 # gen_matmul = P2's 5-bit path, image for image
        P.append(cellspec("EQ", "layer_aware", "N0", "fixed", t, 0, tier=2))
    return P


def mean_top1(recs, **sel):
    v = [r["top1"] for r in recs if r.get("kind") == "eval" and all(r.get(k) == x for k, x in sel.items())]
    return (sum(v) / len(v), len(v)) if v else (None, 0)


def plan_run2(run1, run2):
    """The cells of section 4.1, in order of decision; conditional cells follow the rules written there."""
    S = range(3)
    best = {}
    for nz in ("N0", "N1"):
        m = {ci: mean_top1(run1, exp="E29", mask=ci, noise=nz, readout="noadc", t=1e6)
             for ci in ("CI-L1", "CI-W", "CO-L1")}
        if any(v[1] < 3 for v in m.values()):
            raise SystemExit("Run 1 is incomplete (E29 at 10^6 s); finish Run 1 before Run 2")
        best[nz] = max(m, key=lambda ci: (m[ci][0], ci == "CI-W"))
    tier1, tier2, tier3 = [], [], []
    for s in S:
        tier1 += [cellspec("B1", "none", "N1", "fixed", 1.0, s), cellspec("B1", "layer_aware", "N1", "fixed", 1e6, s),
                  cellspec("B1", "uniform", "N1", "fixed", 1e6, s),
                  cellspec("B4", "none", "N1", "cal", 1.0, s, rule="shared"),
                  cellspec("B7", "none", "N1", "cal", 1.0, s, rule="perbit"),
                  cellspec("B2", "layer_aware", "Rhc", "fixed", 1e6, s), cellspec("B2", "uniform", "Rhc", "fixed", 1e6, s),
                  cellspec("B12", "uniform", "N0", "fixed", 1.0, s),
                  cellspec("B8", best["N0"], "N0", "fixedc", 1e6, s), cellspec("B8", best["N1"], "N1", "fixedc", 1e6, s),
                  cellspec("B9", "layer_aware", "N1", "fixed", 1e6, s, adabs=True),
                  cellspec("B9", "uniform", "N1", "fixed", 1e6, s, adabs=True)]
    for s in S:
        tier2 += [cellspec("B1", mk, "N1", "fixed", 1.0, s) for mk in ("layer_aware", "uniform")]
        tier2 += [cellspec("B2", "none", "Rhc", "fixed", 1.0, s),
                  cellspec("B4", "layer_aware", "N1", "cal", 1.0, s, rule="shared"),
                  cellspec("B4", "layer_aware", "N1", "cal", 1e6, s, rule="shared"),
                  cellspec("B4", "layer_aware", "Rhc", "cal", 1e6, s, rule="shared"),
                  cellspec("B4", "none", "Rhc", "cal", 1.0, s, rule="shared"),
                  cellspec("B5", "none", "N0", "cal", 1.0, s, rule="shared"),
                  cellspec("B6", "layer_aware", "N1", "cal", 1e6, s, bits=4, rule="shared"),
                  cellspec("B7", "layer_aware", "N1", "cal", 1e6, s, rule="perbit")]
    tier2.append(cellspec("B12", "uniform", "N0", "fixed", 1e6, 0))           # clipping at 10^6 s (D6)
    b4 = [r["top1"] for r in run2 if r.get("kind") == "eval" and r["exp"] == "B4" and r["mask"] == "none"
          and r["noise"] == "N1" and r["t"] == 1.0]
    if len(b4) == 3 and sum(b4) / 3 > CHANCE:                            # B10
        tier3 += [cellspec("B10", "none", "N1", "cal", 1.0, s, adabs=True, rule="shared") for s in S]
    m, n = mean_top1(run1, exp="E31", mask="none", noise="N1", readout="noadc", t=1e6)
    if n >= 3 and m > 0.05:                                              # B11
        for s in S:
            tier3 += [cellspec("B11", "none", "N1", "fixed", 1e6, s),
                      cellspec("B11", "none", "N1", "cal", 1e6, s, rule="shared")]
    for c in tier1:
        c["tier"] = 1
    for c in tier2:
        c["tier"] = 2
    for c in tier3:
        c["tier"] = 3
    return tier1 + tier2 + tier3


# ----------------------------------------------------------------------------------------------- main
def load_p2_ref(path):
    d = json.load(open(path))
    return {(r["readout"], r["arm"], float(r["drift_t"]), int(r["seed"])): float(r["top1"]) for r in d["rows"]}


def main():
    global F
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="clone of PCM_HybridCIM (final_imc_sweep.py is imported from it)")
    ap.add_argument("--val_root", required=True)
    ap.add_argument("--run", type=int, choices=[1, 2], required=True)
    ap.add_argument("--out", required=True, help="JSONL of this run (appended; reruns skip finished evaluations)")
    ap.add_argument("--run1", default="", help="Run 2: the JSONL of Run 1 (read only)")
    ap.add_argument("--protocol_sha", default="")
    ap.add_argument("--n_images", type=int, default=2000)
    ap.add_argument("--n_heldout", type=int, default=512)
    ap.add_argument("--batch_size", type=int, default=64)
    ap.add_argument("--num_workers", type=int, default=4)
    ap.add_argument("--anchor_tol", type=float, default=0.0125, help="each anchor seed (25 of 2,000 images)")
    ap.add_argument("--anchor_tol_mean", type=float, default=0.006, help="mean over the seeds of an anchor group "
                    "(12 images)")
    ap.add_argument("--weights", default="IMAGENET1K_V1", help="torchvision weights; 'random' only for code tests")
    ap.add_argument("--img_size", type=int, default=224, help="224 for every run; smaller only for code tests")
    ap.add_argument("--tiers", default="", help="comma list of tiers to run (Run 1: 1 = ideal converter, 2 = 5-bit "
                    "anchors); empty = all")
    ap.add_argument("--only", default="", help="code tests: comma list of experiments to keep")
    ap.add_argument("--models", default="", help="code tests: comma list of noise models to keep")
    ap.add_argument("--limit", type=int, default=0, help="code tests: run at most this many evaluations")
    ap.add_argument("--no_ref", action="store_true", help="code tests: anchors are not compared with Table I")
    ap.add_argument("--accept_anchor", default="", help="comma list of anchor keys whose failure was reviewed and "
                    "accepted (recorded in the deviations of the protocol); empty for every normal run")
    args = ap.parse_args()

    sys.path.insert(0, os.path.join(args.repo, "scripts", "colab"))
    import final_imc_sweep as _F
    F = _F
    install_patches()
    p2_ref = load_p2_ref(os.path.join(args.repo, "reports", "accuracy", "final_imc_results.json"))
    p2_clean = float(json.load(open(os.path.join(args.repo, "reports", "accuracy", "final_imc_results.json")))
                     ["clean"]["top1"])
    common_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p2v84_common.py")
    script_sha = C.sha256_files([os.path.abspath(__file__), common_path])     # driver and common module together
    common_sha = C.sha256_file(common_path)
    from torchvision import datasets, models

    device = "cuda" if torch.cuda.is_available() else "cpu"
    gpu = torch.cuda.get_device_name(0) if device == "cuda" else "cpu"
    dt = torch.float32
    samples = datasets.ImageFolder(args.val_root).samples
    n_total = len(samples)
    odd = [i for i, (pth, _) in enumerate(samples) if os.path.basename(pth) == "ILSVRC2012_val_00019877.JPEG"]
    eval_idx = subset_indices(n_total, args.n_images, 42)
    held_idx = heldout_indices(n_total, min(5000, n_total - args.n_heldout - len(odd)), 42, args.n_heldout, 4242, odd)
    assert not set(eval_idx.tolist()) & set(held_idx.tolist())
    big_idx = big_indices(n_total, BIG, held_idx, odd)
    assert not set(big_idx.tolist()) & set(held_idx.tolist())

    def bytes_sha(idx):
        h = hashlib.sha256()
        for i in idx:
            h.update(hashlib.sha256(open(samples[int(i)][0], "rb").read()).digest())
        return h.hexdigest()[:16]

    loader = make_loader(args.val_root, eval_idx, args.batch_size, args.num_workers, args.img_size)
    held = make_loader(args.val_root, held_idx, args.batch_size, args.num_workers, args.img_size)
    print(f"device {device} ({gpu}) | run {args.run} | eval {len(eval_idx)} | held-out {len(held_idx)}", flush=True)

    if args.weights == "random":
        model = models.resnet50(weights=None).eval().to(dt).to(device)
    else:
        model = models.resnet50(weights=getattr(models.ResNet50_Weights, args.weights)).eval().to(dt).to(device)
    pcm_paths = [n[:-len(".weight")] for n, _ in model.named_parameters() if F.is_pcm_weight(n)]
    C.repair_tail(args.out)
    recs = C.read_jsonl(args.out)
    run1 = C.read_jsonl(args.run1) if args.run == 2 else []
    src = [r for r in recs + run1 if r.get("kind") == "info" and r.get("act_scales")]
    if src:              # the activation ranges of the first session, so that resumes and Run 2 use the same ones
        act_scales = {p: float(v) for p, v in src[0]["act_scales"].items()}
        assert set(act_scales) == set(pcm_paths)
    else:                # P2: ranges from the first 4 batches of 64 of the evaluation loader, whatever the batch size
        calib = make_loader(args.val_root, eval_idx[:256], 64, args.num_workers, args.img_size)
        act_scales = F.float_calibrate(model, pcm_paths, calib, device, 4)
        del calib
    act_hash = hashlib.sha256(json.dumps({p: float(v) for p, v in act_scales.items()}, sort_keys=True).encode()).hexdigest()[:16]
    imc = F.build_imc_resnet(model, device=device, dtype=dt)
    arms = F.build_arms3(imc, F.LAYER_AWARE_RATIOS, device, 0.5)
    ch, ch_frac = channel_masks(imc, F.LAYER_AWARE_RATIOS, arms["layer_aware"], device)
    arms.update(ch)
    numel = sum(m.numel for m in imc.values())
    frac = {k: sum(int(arms[k][p].sum()) for p in imc) / numel for k in ("uniform", "layer_aware")}
    frac.update(ch_frac)
    print("protected fraction: " + ", ".join(f"{k} {100*v:.2f}%" for k, v in frac.items()), flush=True)

    accept = [a for a in args.accept_anchor.split(",") if a]
    if recs:
        shas = {r.get("script_sha") for r in recs if r.get("kind") in ("eval", "info", "cal")}
        if shas - {script_sha}:
            raise SystemExit(f"{args.out} was written by another version of this script; use a new file")
        same_inputs(recs, act_hash, bytes_sha(held_idx), args.out)
        C.check_anchors(recs, args.anchor_tol, args.anchor_tol_mean, accept=accept)
    done = {r["key"] for r in recs if r.get("kind") == "eval"}
    cals = {r["key"]: r["rec"] for r in recs if r.get("kind") == "cal"}
    fout = open(args.out, "a")

    def write(rec):
        fout.write(json.dumps(rec) + "\n")
        fout.flush()
        os.fsync(fout.fileno())

    if not recs:
        positions = {}
        hooks = [m.register_forward_hook(lambda mod, inp, o, _p=p: positions.__setitem__(
            _p, int(o.shape[2] * o.shape[3]) if o.dim() == 4 else 1)) for p, m in imc.items()]
        F.set_run_state(imc, act_scales, {p: torch.ones(m.Wq2d.shape, dtype=torch.bool, device=device)
                                          for p, m in imc.items()}, None, None, 1.0, None, 0.0, mode="imc_noadc")
        with torch.no_grad():
            model(next(iter(loader))[0][:1].to(device))
        for h in hooks:
            h.remove()
        conv = {mk: conversions(imc, arms[mk], positions) for mk in MASKS3}
        info = {"kind": "info", "run": args.run, "gpu": gpu, "torch": torch.__version__, "n_eval": len(eval_idx),
                "eval_bytes_sha": bytes_sha(eval_idx), "heldout_bytes_sha": bytes_sha(held_idx),
                "big_bytes_sha": bytes_sha(big_idx[:BIG]),
                "protected_fraction": frac, "conversions_per_image": conv, "act_hash": act_hash,
                "sigma_per_weight": {mk: mean_sigma_n1(imc, arms[mk]) for mk in MASKS3},
                "act_scales": {p: float(v) for p, v in act_scales.items()},
                "planes": {mk: plane_stats(imc, arms[mk]) for mk in MASKS3},
                "script_sha": script_sha, "common_sha": common_sha, "protocol_sha": args.protocol_sha,
                "final_imc_sweep_sha256": C.sha256_file(os.path.join(args.repo, "scripts", "colab", "final_imc_sweep.py"))}
        write(info)
        print("conversions per image: " + json.dumps(conv), flush=True)
        print("mean write-noise sigma per unprotected nonzero weight: " + json.dumps(info["sigma_per_weight"]), flush=True)
        print("digit planes (layers with an analog part, empty planes x1/x4/x16/x64, cells kept without empty "
              "planes): " + json.dumps(info["planes"]), flush=True)

    if args.run == 2:
        sh1 = {r.get("script_sha") for r in run1 if r.get("kind") in ("eval", "info", "cal")}
        if sh1 - {script_sha}:
            raise SystemExit("Run 1 was written by another version of the code (driver or common module); "
                             "Run 2 must use the same version (record a deviation before changing this)")
        C.check_anchors(run1, args.anchor_tol, args.anchor_tol_mean, accept=accept)
        same_inputs(run1, act_hash, bytes_sha(held_idx), args.run1)
        have1 = {r["key"] for r in run1 if r.get("kind") == "eval"}
        miss = [key(c) for c in plan_run1() if key(c) not in have1]
        if miss:
            raise SystemExit(f"Run 1 is incomplete ({len(miss)} cells missing, first {miss[0]}); finish Run 1 first")
        eq = [r for r in run1 if r.get("kind") == "eval" and r["exp"] == "EQ"]
        if len(eq) < 2 or not all(r.get("eq_ok") for r in eq):
            raise SystemExit("Run 1 has no passed equivalence check of the 5-bit path; finish Run 1 first")

    def gpus_of(recs_, ideal):
        """GPU types that already ran cells of this kind (ideal converter or 5-bit)."""
        return {r.get("gpu") for r in recs_ if r.get("kind") == "eval"
                and (r.get("readout") in ("noadc", "noadcc")) == ideal}

    def build():
        if args.run == 1:
            P = plan_run1()
        else:
            P = plan_run2(run1, C.read_jsonl(args.out, report=lambda *_: None))
        if args.only:
            P = [c for c in P if c["exp"] in args.only.split(",")]
        if args.models:
            P = [c for c in P if c["noise"] in args.models.split(",")]
        if args.tiers:
            P = [c for c in P if str(c["tier"]) in args.tiers.split(",")]
        # a GPU type that has not run cells of a kind yet re-runs one anchor of that kind first (B0.6)
        now = C.read_jsonl(args.out, report=lambda *_: None)
        prev = now + run1
        g = []
        if any(c["readout"] in ("noadc", "noadcc") for c in P) and gpus_of(prev, True) and gpu not in gpus_of(prev, True):
            g.append(cellspec("A0g", "layer_aware", "N0", "noadc", 1.0, 0, gpu_check=gpu))
        if any(c["readout"] not in ("noadc", "noadcc") for c in P) and gpus_of(prev, False) \
                and gpu not in gpus_of(prev, False):
            g.append(cellspec("A0g", "layer_aware", "N0", "adc_pre", 1.0, 0, gpu_check=gpu, tier=2))
        for c in P:          # EQ compares with a 5-bit reference computed on the same GPU type
            if c["exp"] != "EQ" or kk(c) in done:
                continue
            same = [r for r in prev if r.get("kind") == "eval" and r.get("exp") in ("A0", "A0g")
                    and r["readout"] == "adc_pre" and r["mask"] == c["mask"] and r["t"] == c["t"]
                    and r["seed"] == c["seed"] and r.get("gpu") == gpu]
            pending = [x for x in P if x["exp"] == "A0" and x["readout"] == "adc_pre" and x["mask"] == c["mask"]
                       and x["t"] == c["t"] and x["seed"] == c["seed"] and kk(x) not in done]
            gc = cellspec("A0g", c["mask"], "N0", "adc_pre", c["t"], c["seed"], gpu_check=gpu, tier=2)
            if not same and not pending and kk(gc) not in {kk(x) for x in g}:
                g.append(gc)
        return g + P

    def kk(c):
        return key(c) + ("|" + c["gpu_check"] if c.get("gpu_check") else "")

    bn0 = bn_snapshot(model)
    durs, n_run = [], 0
    loaders = {len(eval_idx): loader}
    while True:
        plan = build()
        todo = [c for c in plan if kk(c) not in done]
        if not todo or (args.limit and n_run >= args.limit):
            break
        c = todo[0]
        k = kk(c)
        t0 = time.time()
        s, t = c["seed"], c["t"]
        nimg = int(c.get("nimg", len(eval_idx)))
        if nimg not in loaders:                            # the 10,000 images of E31L, built when first needed
            loaders[nimg] = make_loader(args.val_root, big_idx[:nimg], args.batch_size, args.num_workers,
                                        args.img_size)
        nu = draws(imc, s, device, dt, "nu") if t != 1.0 else None
        wn, n2 = (None, None) if c["noise"] == "clean" else make_noise(imc, c["noise"], s, device, dt)
        mask = arms[c["mask"]]
        clip = C.new_counters()
        cal = None
        if c["readout"] == "cal":
            ck = f"{c['mask']}|{c['noise']}|{s}"
            if ck not in cals:
                tc = time.time()
                cals[ck] = calibrate(model, imc, act_scales, mask, wn, n2, held, device)
                write({"kind": "cal", "key": ck, "rec": cals[ck], "elapsed": round(time.time() - tc, 1),
                       "gpu": gpu, "script_sha": script_sha})
            cal = cal_table(cals[ck], c.get("rule", "shared"))
        if c["noise"] in C.PRUNE and c["readout"] not in ("noadc", "noadcc"):
            raise ValueError("the layout without empty planes is evaluated with the ideal converter only")
        set_state(imc, act_scales, mask, nu, wn, t, c["readout"], c["bits"], n2=n2, cal=cal, clip=clip,
                  prune=c["noise"] in C.PRUNE)
        if c["adabs"]:
            adabs(model, held, device)
            clip[:] = C.new_counters()                     # the counters count the evaluation only
        def stop_counting():
            for m_ in imc.values():
                if m_.ext and "clip" in m_.ext:
                    m_.ext["clip"] = None
        h1, h5 = eval_hits(model, loaders[nimg], device, after_first=stop_counting)
        if c["adabs"]:
            bn_restore(model, bn0)
        for m in imc.values():
            m.ext = None
        del wn, n2, nu
        el = time.time() - t0
        durs.append(el)
        rec = dict(kind="eval", key=k, **c, n_img=int(len(h1)), top1=float(h1.mean()), top5=float(h5.mean()),
                   hits1=C.pack(h1), elapsed=round(el, 1), gpu=gpu, script_sha=script_sha, act_hash=act_hash)
        if clip[1]:
            rec.update(C.counter_rates(clip))
        extra = ""
        stop = None
        group_ok = None
        if c["exp"] == "CLEAN":                            # no gate: tells whether the stack reproduces 76.45 %
            rec["p2_ref"] = p2_clean
            rec["diff_clean"] = float(h1.mean()) - p2_clean
            extra = f"  P2 clean {100*p2_clean:.2f} diff {100*rec['diff_clean']:+.2f}"
        if c["exp"] in ("A0", "A0g"):
            ref = None if args.no_ref else p2_ref.get((c["readout"], c["mask"], t, s))
            rec["p2_ref"] = ref
            rec["diff"] = None if ref is None else float(h1.mean()) - ref
            if not args.no_ref:
                if ref is None or abs(rec["diff"]) > args.anchor_tol:
                    if k in accept:
                        rec["accepted"] = True                 # reviewed exception (protocol section 12)
                    else:
                        rec["kind"] = "anchor_fail"
                        stop = "an anchor seed differs from Table I by more than the tolerance"
                if c["exp"] == "A0" and stop is None:
                    gm = C.group_mean_fail(C.read_jsonl(args.out, report=lambda *_: None), rec, args.anchor_tol_mean)
                    if gm and gm[0] in accept:
                        group_ok = gm
                    elif gm:
                        stop = f"the mean over the seeds of {gm[0]} differs from Table I by {gm[1]:+.4f}"
            extra = "" if ref is None else f"  P2 {100*ref:.2f} diff {100*rec['diff']:+.2f}"
        if c["exp"] == "EQ":
            a0 = [r for r in C.read_jsonl(args.out, report=lambda *_: None) if r.get("kind") == "eval"
                  and r["exp"] in ("A0", "A0g") and r["readout"] == "adc_pre" and r["t"] == t and r["seed"] == s
                  and r["mask"] == c["mask"]]
            a0 = [r for r in a0 if r.get("gpu") == gpu]         # the reference of the same GPU type (build() runs
            nd = (int((C.unpack(a0[-1]["hits1"], len(h1)) != h1).sum()) if a0 else None)   # one first if needed)
            rec["eq_ref_gpu"] = a0[-1].get("gpu") if a0 else None
            rec["eq_ndiff"] = nd
            rec["eq_ok"] = nd is not None and nd <= 2          # a real fault changes many images, not one or two
            if not rec["eq_ok"]:
                rec["kind"] = "anchor_fail"
                stop = "the new readout code does not reproduce P2's 5-bit anchor"
            extra = f"  images that differ from P2's 5-bit anchor: {nd}"
        write(rec)
        if group_ok:                                       # a reviewed exception for a group mean (protocol 12)
            write({"kind": "anchor_group_accepted", "key": group_ok[0], "mean_diff": group_ok[1], "gpu": gpu,
                   "script_sha": script_sha})
        if stop and rec["kind"] == "eval":                  # a group mean outside tolerance
            write({"kind": "anchor_group_fail", "key": C.anchor_group(rec), "detail": stop, "gpu": gpu,
                   "script_sha": script_sha})
        done.add(k)
        n_run += 1
        left = sum(1 for x in build() if kk(x) not in done)
        eta = (sum(durs) / len(durs)) * left / 60
        print(f"[{c['exp']:3s} t{c['tier']}] {c['mask']:11s} {c['noise']:4s} {c['readout']:6s}{c['bits']}b "
              f"t={t:.0e} s{s} bn={int(c['adabs'])} n={nimg} top1 {100*h1.mean():6.2f} ({el:.0f}s, {left} left, "
              f"~{eta:.0f} min){extra}", flush=True)
        if stop:
            raise SystemExit(f"anchor check failed ({stop}): stop and send this output; this is not a disconnect, "
                             f"rerunning does not help")
    fout.close()
    print("finished", flush=True)


if __name__ == "__main__":
    main()
