"""Core of E32 and E33: how much protection ResNet-50 needs under different drift models, and how
large a budget the layer-aware allocation needs for it.

I keep the cells, draws, write-noise models, reference and gain rules of E22 (e22_core) and only
generalize the drift exponent and the compensation:

  family "g"    nu ~ N(mu, sd), drawn per weight (one nu for the eight cells of a weight, as in P2's
                (4)) or per cell (one nu per device)
  family "ibm"  the state-dependent model of IBM's doped-GST devices used by Rasch et al. 2023 and the
                analog hardware toolkit: mu(x) = clip(-0.0155 ln x + 0.0244, 0.049, 0.1),
                sd(x) = clip(-0.0125 ln x - 0.0059, 0.008, 0.045), x = G / Gmax; a cell holding digit d
                sits at x = w d / 3, where w is the share of Gmax that the digit 3 uses; drawn per cell
  loop "open"   the output is scaled by t^mu, with the mean exponent known (P2's t^+0.10 for (4))
  loop "closed" one gain per layer from the summed current of all columns at t0 and t (E22's unw
                reference, the global drift compensation of Joshi et al. 2020)

With mu = 0.10, sd = 0.03, per weight, open loop this is P2's model M1; with mu = 0.049, sd = 0.008,
per cell, closed loop it is E22's M2. Both reproduce E22's arithmetic step for step, so that the cells
E32 shares with E22 come out image for image the same on the same GPU and software.

Protection (E33): P1's layer-aware allocation (Ji and Namba, IEEE Access 2026, Section III-C, the
function make_layer_aware_ratios of its ImageNet code) on P1's measured per-layer drift sensitivity of
ResNet-50 (data/p1_resnet50/Data_StepB1_LayerSensitivity_AGG.csv, mean Top-1 drop over 10 trials);
within a layer the weights of largest |w| (P2's make_masks). At beta = 50 % it gives P2's ratios.
"""
import csv
import hashlib
import math
import os

import sys

import numpy as np
import torch

_HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in (os.path.join(_HERE, "..", "e22", "e22e"), os.path.join(_HERE, "e22e")):
    if os.path.isdir(_sub) and _sub not in sys.path:
        sys.path.insert(0, _sub)
import e22_core as C  # noqa: E402

SENS_SHA = "5b24948a2b682ded89b4a214c28e3bea70b5f2b11fd73739da1a1a8483d24bcc"
IBM = {"mu": (-0.0155, 0.0244, 0.049, 0.1), "sd": (-0.0125, -0.0059, 0.008, 0.045)}


# ----------------------------------------------------------------------------------------------
# drift models
# ----------------------------------------------------------------------------------------------
def model_id(m):
    """Short id of a drift model, e.g. g0.049-0.008-c-cl, ibm0.25-c-cl."""
    if m["fam"] == "g":
        return f"g{m['mu']:g}-{m['sd']:g}-{m['draw']}-{'cl' if m['loop'] == 'closed' else 'op'}"
    return f"ibm{m['w']:g}-c-{'cl' if m['loop'] == 'closed' else 'op'}"


def g_model(mu, sd, draw, loop):
    assert draw in ("w", "c") and loop in ("open", "closed")
    return {"fam": "g", "mu": float(mu), "sd": float(sd), "draw": draw, "loop": loop}


def ibm_model(w, loop="closed"):
    assert loop == "closed"            # the state-dependent mean has no single open-loop exponent
    return {"fam": "ibm", "w": float(w), "draw": "c", "loop": loop}


def _clip_lin(a, b, lo, hi, x):
    return np.clip(a * np.log(x) + b, lo, hi)


def ibm_level_stats(w):
    """mu and sd of the digits 1, 2, 3 at window share w (index = digit; digit 0 takes the RESET
    bound, which no programmed cell uses)."""
    mu, sd = np.empty(4), np.empty(4)
    mu[0], sd[0] = IBM["mu"][3], IBM["sd"][3]
    for d in (1, 2, 3):
        x = w * d / 3.0
        mu[d] = float(_clip_lin(*IBM["mu"], x))
        sd[d] = float(_clip_lin(*IBM["sd"], x))
    return mu, sd


def drift_nu(dig, nuz_a, nuw, m):
    """Drift exponent (n, 4) float64 of the active-polarity cells of one layer. nuz_a (n, 4) and nuw (n,)
    are E22's standard normals (cell and weight draws), as float64."""
    if m["fam"] == "g":
        if m["draw"] == "w":           # E22's M1: M1_NU[0] + M1_NU[1] * nuw, the same for the four cells
            return np.array(np.broadcast_to((m["mu"] + m["sd"] * nuw).reshape(nuw.shape + (1,)), dig.shape),
                            np.float64)
        return np.array(m["mu"] + m["sd"] * nuz_a, np.float64)        # E22's M2
    mu, sd = ibm_level_stats(m["w"])
    return np.array(mu[dig] + sd[dig] * nuz_a, np.float64)


# ----------------------------------------------------------------------------------------------
# one layer: E22's defect-free dense layer with the drift exponent set from outside
# ----------------------------------------------------------------------------------------------
class DLayer(C.DeviceLayer):
    """E22's DeviceLayer for the defect-free arm, built from conductances g0 (n, 4) at t0 = 1 s; the drift
    exponent is set per drift model by set_nu(). at() and the gains are E22's."""

    def __init__(self, L, g0, device, dtype=torch.float32):
        self.L, self.device, self.dtype, self.model = L, device, dtype, "M2"
        tt = lambda a: torch.tensor(np.asarray(a), device=device, dtype=dtype)
        self.g0 = tt(g0)
        self.nu = None
        self.sgn = tt(L.sgn)
        self.posmask = tt(L.target > 0)
        self.negmask = tt(L.target < 0)
        self.exactW = tt(np.where(L.prot.ravel(), L.Wq.ravel(), 0))
        self.Wq = tt(L.Wq.ravel())
        self.p4 = tt(C.P4)
        self.sp = tt(C.SIGN_POL)
        self.dsum = L.dig.sum(axis=0).astype(np.float64)

    def set_nu(self, nu):
        self.nu = torch.tensor(np.asarray(nu), device=self.device, dtype=self.dtype)


def nofault_arm(DL, wn):
    """E22's defect-free arm (no affected weights)."""
    return C.ArmDev(DL, C.build_arm(DL.L, None, {"w": np.zeros(0, np.int64)}, "nofault",
                                    {"model": "M2", "wn": wn, "k": 1.0}, None))


def gains_at(DLs, ADs, g0, gt, t, m):
    """Compensation gain of every layer at time t (E22's rules): open loop t^mu; closed loop the unw
    reference, a layer with less than P0_MIN programmed digit units taking the median of the others."""
    if m["loop"] == "open":
        return {p: float(t) ** m["mu"] for p in DLs}, []
    raw = {}
    for p, DL in DLs.items():
        s0, st = {"unw": g0[p].sum()}, {"unw": gt[p].sum()}
        raw[p] = C.arm_gain(DL, g0[p], s0, gt[p], st, ADs[p], t, "unw", "M2")
    return C.fill_gains(raw)


# ----------------------------------------------------------------------------------------------
# protection (P1's allocation)
# ----------------------------------------------------------------------------------------------
def load_sensitivity(path):
    with open(path, "rb") as f:
        raw = f.read()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != SENS_SHA:
        raise SystemExit(f"{path}: SHA-256 {sha} is not that of P1's sensitivity table ({SENS_SHA})")
    rows = list(csv.DictReader(raw.decode().splitlines()))
    return {r["layer"]: float(r["mean_drop_top1"]) for r in rows}, {r["layer"]: int(r["n_params"]) for r in rows}


def p1_layer_aware_ratios(layer_params, sensitivity_drops, budget):
    """P1's make_layer_aware_ratios (iterative reallocation with saturation handling), unchanged."""
    total_params = sum(layer_params.values())
    target_protected = budget * total_params
    names = list(layer_params.keys())
    drops = np.array([max(sensitivity_drops.get(n, 0), 0) for n in names])
    if drops.sum() < 1e-10:
        return {n: budget for n in names}
    ratios = {n: 0.0 for n in names}
    locked = set()
    remaining = target_protected
    for _ in range(10):
        active = [i for i, n in enumerate(names) if n not in locked]
        if not active:
            break
        a_drops = np.array([drops[i] for i in active])
        if a_drops.sum() < 1e-10:
            for i in active:
                n_i = layer_params[names[i]]
                ratios[names[i]] = min(ratios[names[i]] + remaining / len(active) / n_i, 1.0)
            break
        weights = a_drops / a_drops.sum()
        overflow = 0.0
        for j, i in enumerate(active):
            name = names[i]
            n_i = layer_params[name]
            alloc = remaining * weights[j]
            r_add = alloc / n_i
            if ratios[name] + r_add >= 1.0:
                overflow += (ratios[name] + r_add - 1.0) * n_i
                ratios[name] = 1.0
                locked.add(name)
            else:
                ratios[name] += r_add
        if overflow < 1:
            break
        remaining = overflow
    return ratios


def allocation_ratios(alloc, imc, sens_path):
    """Per-layer protected fractions of an allocation: none, u<beta> (uniform) or la<beta> (P1's
    layer-aware), beta in percent."""
    if alloc == "none":
        return {p + ".weight": 0.0 for p in imc}
    beta = float(alloc[2:] if alloc.startswith("la") else alloc[1:]) / 100.0
    if alloc.startswith("u"):
        return {p + ".weight": beta for p in imc}
    sens, n_params = load_sensitivity(sens_path)
    layer_params = {p + ".weight": imc[p].w_orig.numel() for p in imc}      # named_parameters order (P1's)
    bad = [k for k, v in layer_params.items() if n_params.get(k) != v]
    if bad:
        raise SystemExit(f"P1's sensitivity table does not match the network: {bad[:3]}")
    return p1_layer_aware_ratios(layer_params, sens, beta)


def masks_for_ratios(imc, ratios):
    """P2's make_masks: top-k by |w_orig| per layer, k = round(r numel), on the layer's own device."""
    out = {}
    for p, m in imc.items():
        numel = m.w_orig.numel()
        r = float(ratios.get(p + ".weight", 0.0))
        k = max(0, min(int(round(r * numel)), numel))
        mk = torch.zeros(numel, dtype=torch.bool)
        if k > 0:
            idx = torch.topk(m.w_orig.abs().flatten(), k, largest=True, sorted=False).indices.cpu()
            mk[idx] = True
        out[p] = mk.view(m.shape[0], -1).numpy()
    return out


def protected_share(masks):
    n = sum(int(v.size) for v in masks.values())
    return sum(int(v.sum()) for v in masks.values()) / n
