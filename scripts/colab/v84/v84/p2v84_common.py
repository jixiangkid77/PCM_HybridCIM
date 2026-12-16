"""Shared parts of the v8.4 experiments of the P2 manuscript (ResNet-50 and LeNet-5).

The P2 simulators (final_imc_sweep.py for ResNet-50, the LeNet package for LeNet-5) are imported unchanged.
Their bit-serial readout imc_matmul_t is replaced by gen_matmul below only for evaluations that need
something P2's function does not do; with tm["ext"] unset, gen_matmul calls P2's own function, so every
anchor and every evaluation without extras runs P2's code.

Extras (tm["ext"], a dict):
  noise2   two-array noise of the self-consistent models (every RESET cell noisy, vacated cells read):
           {"A": active-array noise (out,K,4), "R1": noise of the positive array of zero or protected
           weights, "R2": noise of every inactive array and of the negative array of zero or protected weights},
           or the lazy form {"wn", "wn2", "kp", "fa", "fr"} from which these are computed when needed;
           with "clamp": True every cell conductance is clipped at zero after programming, as in the PCM
           model of [18] (aihwkit: no negative conductances)
  planes   (4,) 0/1 per digit plane of the layer: a plane in which no unprotected weight holds a nonzero digit
           has no cells (layout that drops empty planes); its noise and residual are removed
  compact_layout  whole-channel layout for the two-array models: positions in input rows (or output columns)
           protected in every output (input) have no cells; set by the compact readout and by the ideal readout
           "noadcc" of the runners
  res      residual conductance of every RESET cell in level spacings (3/r of Section IV-D)
  readout  "ideal" | "fixed" (P2's full scale 3m, x c(t) when comp_pre) | "cal" (measured full scale)
  cal      for "cal": per digit j either one full scale or a list of 8 (one per input bit), measured at t0
  bits     converter resolution for "fixed" and "cal"
  compact  analog tiles hold only the input rows that are not protected in every output (whole-channel masks)
  record   calibration pass: keep the maxima of the analog partial sums per digit and input bit over the columns
           that hold a programmed cell of that digit (noise or residual alone does not set a full scale), no
           quantization
  rec      filled in record mode: rec[j][i] = max over positive and negative arrays, columns, tiles, images
  clip     counters [clipped conversions, conversions] (fixed and cal readouts)
"""
import base64
import hashlib
import json
import math
import os

import numpy as np
import torch

# noise models: (programmed-cell factor kp, factor of zero digits of the active array fa, factor of every other
# RESET cell fr), all relative to P2's sigma_p; fr > 0 needs the two-array readout.
NOISE = {
    "N0": (1.0, 1.0, 0.0),     # P2, equation (4)
    "Nh": (1.0, 0.55, 0.0),    # zero digits at the zero-conductance noise of the PCM model of [18]
    "N1": (1.0, 0.0, 0.0),     # no noise on RESET cells
    "Rh": (1.0, 0.55, 0.55),   # self-consistent: every RESET cell noisy, vacated cells read (symmetric: upper bound)
    "Rh2": (2.0, 0.55, 0.55),  # as Rhc, programmed cells at about the level of the model of [18] (clipped at zero)
    "N1x2": (2.0, 0.0, 0.0),
    "N1x4": (4.0, 0.0, 0.0),
    "N1x8": (8.0, 0.0, 0.0),
    "Rhc": (1.0, 0.55, 0.55),  # as Rh, conductances clipped at zero after programming (the model of [18]): primary
    "Rhp": (1.0, 0.55, 0.55),  # as Rhc, in a layout without the digit planes that no unprotected weight uses
}
CLAMP = {"Rhc", "Rhp", "Rh2"}
PRUNE = {"Rhp"}
FA_ZERO_CONDUCTANCE = 0.26348 / (25.0 / 3.0) / 0.0576   # = 0.549: model of [18] at G = 0 over P2's sigma_p


def plane_presence(cells, W, mask):
    """(4,) 0/1: digit planes of a layer in which at least one unprotected nonzero weight has a nonzero digit."""
    u = (~mask) & (W != 0)
    if not bool(u.any()):
        return torch.zeros(cells.shape[-1], device=cells.device, dtype=cells.dtype)
    return (cells[u] > 0).any(dim=0).to(cells.dtype)


def active_noise(wn, cells, kp, fa):
    """Noise of the active array: kp on programmed digits, fa on digits of zero (same draws as N0)."""
    nz = (cells > 0).to(wn.dtype)
    return wn * (kp * nz + fa * (1.0 - nz))


def two_array_content(cells, W, mask, ext):
    """Contents of the positive and negative arrays per digit, shape (out, K, 4) each, in level spacings."""
    u = (~mask) & (W != 0)
    spos = (u & (W > 0)).to(cells.dtype)[..., None]
    sneg = (u & (W < 0)).to(cells.dtype)[..., None]
    nonu = (~u).to(cells.dtype)[..., None]
    P = spos * cells
    N = sneg * cells
    n2 = ext.get("noise2")
    if n2 is not None:
        if "A" in n2:
            A, R1, R2 = n2["A"], n2["R1"], n2["R2"]
        else:       # lazy form: P2's draw wn, the second draw wn2 and the factors of the model
            A = active_noise(n2["wn"], cells, n2["kp"], n2["fa"])
            R1, R2 = n2["fr"] * n2["wn"], n2["fr"] * n2["wn2"]
        P = P + spos * A + sneg * R2 + nonu * R1
        N = N + sneg * A + spos * R2 + nonu * R2
    res = float(ext.get("res", 0.0) or 0.0)
    if res > 0.0:
        z = (cells == 0).to(cells.dtype)
        P = P + res * (spos * z + sneg + nonu)
        N = N + res * (sneg * z + spos + nonu)
    if n2 is not None and n2.get("clamp"):
        P = P.clamp(min=0.0)
        N = N.clamp(min=0.0)
    pl = ext.get("planes")
    if pl is not None:
        P = P * pl
        N = N * pl
    if ext.get("compact_layout"):
        # whole-channel layout: input rows protected in every output and output columns protected in every input
        # have no cells (and so no noise); with the compact readout the rows are also removed from the tiles
        keep = (~mask.all(dim=0))[None, :] & (~mask.all(dim=1))[:, None]
        k = keep.to(P.dtype)[..., None]
        P = P * k
        N = N * k
    return P, N


def effective_weight_two_array(cells, W, mask, nu, t, comp, ext):
    """Ideal-converter weight of the two-array model: exact protected value plus the compensated analog part
    of both arrays of every weight position (vacated cells and zero weights included)."""
    P, N = two_array_content(cells, W, mask, ext)
    cw = torch.tensor([float(1 << (2 * j)) for j in range(cells.shape[-1])], device=W.device, dtype=W.dtype)
    mag = ((P - N) * cw).sum(dim=-1)
    if t != 1.0:
        D = torch.pow(torch.as_tensor(float(t), device=W.device, dtype=W.dtype), comp - nu)
    else:
        D = torch.ones_like(W)
    return torch.where(mask, W, torch.zeros_like(W)) + mag * D


def _quant(x, fs, levels, clip):
    """P2's adc_quant_t (unipolar, round to nearest, clamp), with optional counters (see new_counters)."""
    safe = torch.where(fs > 0, fs, torch.ones_like(fs))
    q = torch.where(fs > 0, torch.round(x / safe * levels), torch.zeros_like(x))
    if clip is not None:
        conv = (fs > 0).expand_as(x)
        clip[0] += int(((q > levels) & conv).sum().item())
        clip[1] += int(q.numel())
        if len(clip) > 4:
            clip[2] += int(((q < 0) & conv).sum().item())
            clip[3] += int((~conv).sum().item())
            clip[4] += int(((~conv) & (x != 0)).sum().item())
    q = torch.clamp(q, 0, levels)
    return q / levels * fs


def new_counters():
    """[0] codes above the largest (top saturation) and [2] codes below zero (floored), both among converted
    slots; [1] all slots; [3] slots with a full scale of zero (not converted) and [4] of these the nonzero partial
    sums; [5] converted slots in columns without a programmed cell of that digit (noise or residual only) and
    [6] of these the slots that do not convert to code 0."""
    return [0, 0, 0, 0, 0, 0, 0]


def counter_rates(c):
    conv = c[1] - c[3]
    out = {"conversions": c[1]}
    if conv > 0:
        out.update(clip_rate=c[0] / conv, floor_rate=c[2] / conv, skipped=c[3] / c[1], skipped_nonzero=c[4] / c[1],
                   empty_share=c[5] / conv)
    if c[5] > 0:
        out["empty_leak"] = c[6] / c[5]
    return out


def _count_empty(clip, q, col, fsv):
    """Converted slots of columns without a programmed cell (col False), and those with a nonzero code."""
    if clip is None or len(clip) < 7:
        return
    e = (~col)[:, :, None] & (fsv > 0).reshape(1, -1, 1)
    clip[5] += int(e.sum().item()) * q.shape[2]
    clip[6] += int(((q != 0) & e).sum().item())


def gen_matmul(tm, L, V, cfg, kind, wn_L, orig, finish):
    """P2's imc_matmul_t with the extras of the module docstring; orig is P2's function, finish the output
    stage (identity for ResNet-50, requantization for LeNet-5)."""
    ext = tm.get("ext")
    if not ext:
        return orig(tm, L, V, cfg, kind, wn_L)
    cells_L, W_L, mask_L, nu_L, bias_L = tm["cells"][L], tm["W"][L], tm["mask"][L], tm["nu"][L], tm["bias"][L]
    device, dtype = W_L.device, W_L.dtype
    cellBit, ncell, sub, in_bits = cfg["cellBit"], cfg["n_mag_cells"], cfg["subArray"], cfg["in_bits"]
    t, comp = cfg["drift_t"], cfg["comp"]
    cmax = (1 << cellBit) - 1
    zeroW = torch.zeros_like(W_L)
    acc = bias_L[:, None] + torch.where(mask_L, W_L, zeroW) @ V
    two = ext.get("noise2") is not None or float(ext.get("res", 0.0) or 0.0) > 0.0
    Wu = torch.where(mask_L, zeroW, W_L)
    if not two and not bool((Wu != 0).any()):
        return finish(acc, kind, tm, L)          # P2: a fully protected layer has no analog contribution
    if ext.get("compact"):
        keep = ~mask_L.all(dim=0)
        if not bool(keep.any()):
            return finish(acc, kind, tm, L)
        cells_L, W_L, mask_L, nu_L, V = cells_L[:, keep], W_L[:, keep], mask_L[:, keep], nu_L[:, keep], V[keep]
        if wn_L is not None:
            wn_L = wn_L[:, keep]
        if two:                                          # the noise of the kept rows, in the same order
            n2 = ext.get("noise2")
            n2c = None if n2 is None else {k: (v[:, keep] if torch.is_tensor(v) else v) for k, v in n2.items()}
            ext = dict(ext, noise2=n2c, compact_layout=True)
        Wu = torch.where(mask_L, torch.zeros_like(W_L), W_L)
    out_dim, K = W_L.shape
    M = V.shape[1]
    if two:
        Pc, Nc = two_array_content(cells_L, W_L, mask_L, ext)
        if t != 1.0:
            D = torch.pow(torch.as_tensor(float(t), device=device, dtype=dtype), -nu_L)
        else:
            D = torch.ones_like(W_L)
        u = (~mask_L) & (W_L != 0)
        progP, progN = (u & (W_L > 0)).to(dtype), (u & (W_L < 0)).to(dtype)
    else:
        signpos = (Wu > 0).to(dtype)
        signneg = (Wu < 0).to(dtype)
        if t != 1.0:
            Dpcm = torch.pow(torch.as_tensor(float(t), device=device, dtype=dtype), -nu_L)
            D = torch.where(mask_L, torch.ones_like(nu_L), Dpcm)
        else:
            D = torch.ones_like(W_L)
        notmask = (~mask_L).to(dtype)
        progP, progN = signpos, signneg
    T = (K + sub - 1) // sub
    Kpad = T * sub
    actual_rows = torch.full((T,), float(sub), device=device, dtype=dtype)
    if Kpad != K:
        actual_rows[-1] = float(K - (T - 1) * sub)

    def padK(a):
        if Kpad == K:
            return a
        o = torch.zeros(a.shape[:-1] + (Kpad,), device=device, dtype=dtype)
        o[..., :K] = a
        return o

    Vpad = torch.zeros((Kpad, M), device=device, dtype=dtype)
    Vpad[:K, :] = V
    Vint = Vpad.to(torch.int64)
    Vbits_t = torch.stack([((Vint >> i) & 1).to(dtype) for i in range(in_bits)], dim=0).reshape(in_bits, T, sub, M)
    readout = ext.get("readout", "ideal")
    record = bool(ext.get("record", False))
    levels = float((1 << int(ext.get("bits", 5))) - 1)
    comp_pre = bool(cfg.get("comp_pre", False)) and comp != 0.0 and t > 0.0
    cscale = math.exp(-comp * math.log(t)) if comp_pre else 1.0
    fs_fixed = actual_rows * cmax
    if comp_pre:
        fs_fixed = fs_fixed * cscale
    clip = ext.get("clip")
    pcm = torch.zeros((out_dim, M), device=device, dtype=dtype)
    for j in range(ncell):
        if record or (clip is not None and len(clip) > 6):
            # columns (output, tile) that hold a programmed cell of digit j: only these set the full scale;
            # a column of noise or residual alone does not, and a digit without any such column gets FS = 0
            nz = (cells_L[:, :, j] > 0).to(dtype)
            colP = padK(progP * nz).reshape(out_dim, T, sub).sum(-1) > 0
            colN = padK(progN * nz).reshape(out_dim, T, sub).sum(-1) > 0
        if two:
            CjD_pos = padK(Pc[:, :, j] * D).reshape(out_dim, T, sub)
            CjD_neg = padK(Nc[:, :, j] * D).reshape(out_dim, T, sub)
        else:
            Cj = cells_L[:, :, j]
            if wn_L is not None:
                Cj = Cj + wn_L[:, :, j] * notmask
            CjD_pos = padK(Cj * D * signpos).reshape(out_dim, T, sub)
            CjD_neg = padK(Cj * D * signneg).reshape(out_dim, T, sub)
        wj = float(1 << (cellBit * j))
        for i in range(in_bits):
            Bi = Vbits_t[i]
            ppos = torch.einsum('trm,otr->otm', Bi, CjD_pos)
            pneg = torch.einsum('trm,otr->otm', Bi, CjD_neg)
            if record:
                r = ext["rec"][j]
                if bool(colP.any()):
                    r[i] = max(r[i], float(ppos[colP].max()))
                if bool(colN.any()):
                    r[i] = max(r[i], float(pneg[colN].max()))
            elif readout == "fixed":
                fsv = fs_fixed[None, :, None]
                ppos = _quant(ppos, fsv, levels, clip)
                pneg = _quant(pneg, fsv, levels, clip)
                if clip is not None and len(clip) > 6:
                    _count_empty(clip, ppos, colP, fs_fixed)
                    _count_empty(clip, pneg, colN, fs_fixed)
            elif readout == "cal":
                c = ext["cal"][j]
                v = float(c[i]) if isinstance(c, (list, tuple)) else float(c)
                # one measured full scale per digit (or per digit and input bit), never above what the tile
                # can hold (3 x its rows), times the compensation of the reference
                fsv = torch.minimum(torch.full_like(actual_rows, v), actual_rows * cmax) * cscale
                ppos = _quant(ppos, fsv[None, :, None], levels, clip)
                pneg = _quant(pneg, fsv[None, :, None], levels, clip)
                if clip is not None and len(clip) > 6:
                    _count_empty(clip, ppos, colP, fsv)
                    _count_empty(clip, pneg, colN, fsv)
            contrib = (ppos - pneg).sum(dim=1)
            bw = -(1 << i) if i == in_bits - 1 else (1 << i)
            pcm = pcm + (float(bw) * wj) * contrib
    if comp != 0.0:
        pcm = pcm * (math.exp(comp * math.log(t)) if t > 0 else 1.0)
    return finish(acc + pcm, kind, tm, L)


# ----------------------------------------------------------------------------------------------- bookkeeping
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha256_files(paths):
    """One SHA-256 over several files (the driver script and this module): the per-record version guard."""
    h = hashlib.sha256()
    for path in paths:
        with open(path, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def pack(h):
    return base64.b64encode(np.packbits(np.asarray(h).astype(np.uint8)).tobytes()).decode()


def unpack(s, n):
    return np.unpackbits(np.frombuffer(base64.b64decode(s), dtype=np.uint8))[:n].astype(bool)


def read_jsonl(path, report=print):
    """All complete records of a JSONL file; an unparsable last line (a write cut off by a disconnect) is
    skipped and reported; an unparsable line elsewhere is an error."""
    if not os.path.exists(path):
        return []
    lines = open(path, encoding="utf-8").read().split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    out = []
    for n, line in enumerate(lines):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            if n == len(lines) - 1:
                report(f"[resume] skipping an incomplete last line of {path} ({len(line)} characters)")
            else:
                raise SystemExit(f"{path}: line {n + 1} is not valid JSON; send this message")
    return out


def repair_tail(path, report=print):
    """A write cut off by a disconnect leaves a partial last line; the next append would merge with it. Keep a
    copy of the file and cut the partial line before anything is appended."""
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return
    with open(path, "rb") as f:
        f.seek(-1, os.SEEK_END)
        if f.read(1) == b"\n":
            return
    data = open(path, "rb").read()
    cut = data.rfind(b"\n") + 1
    bak = f"{path}.cut{len(data)}.bak"
    with open(bak, "wb") as f:
        f.write(data)
    with open(path, "r+b") as f:
        f.truncate(cut)
    report(f"[resume] removed a partial last line of {path} ({len(data) - cut} bytes; copy in {bak})")


def anchor_group(r):
    return "G:" + "|".join(str(r[x]) for x in ("mask", "noise", "readout", "t"))


def check_anchors(records, tol_seed, tol_mean, report=print, accept=(), min_group=3):
    """Anchor gate (protocol B0.6): every stored anchor within tol_seed of P2's value, and the mean over the seeds
    of every complete group (mask, noise, readout, time; at least min_group seeds) within tol_mean. A failure
    stops the run unless its key (one anchor, or "G:" + group) is in accept: a reviewed exception, recorded in
    the deviations of the protocol."""
    accept = {a for a in accept if a}
    accept |= {r.get("key") for r in records if r.get("accepted")}                     # accepted in an earlier session
    accept |= {r.get("key") for r in records if r.get("kind") == "anchor_group_accepted"}
    bad = [(r.get("key"), r.get("diff")) for r in records if r.get("kind") == "anchor_fail" and r.get("key") not in accept]
    a0 = [r for r in records if r.get("kind") == "eval" and r.get("exp") in ("A0", "A0g") and r.get("p2_ref") is not None]
    bad += [(r.get("key"), r["diff"]) for r in a0 if abs(r["diff"]) > tol_seed and r.get("key") not in accept]
    groups = {}
    for r in a0:
        if r["exp"] == "A0":
            groups.setdefault(anchor_group(r), {})[r["seed"]] = r["diff"]
    for g, d in groups.items():
        if len(d) >= min_group and abs(sum(d.values()) / len(d)) > tol_mean and g not in accept:
            bad.append((g, sum(d.values()) / len(d)))
    if bad:
        for k, d in bad:
            report(f"anchor outside tolerance: {k} diff {d}")
        raise SystemExit("an anchor differs from P2's Table I value; the run is stopped (this is not a disconnect: "
                         "rerunning does not help). Send this output.")


def group_mean_fail(records, rec, tol_mean, accept=(), min_group=3):
    """After a new anchor: the mean difference of its group, if the group is now complete and outside tol_mean
    (and not accepted); else None."""
    g = anchor_group(rec)
    d = {r["seed"]: r["diff"] for r in records if r.get("kind") == "eval" and r.get("exp") == "A0"
         and r.get("p2_ref") is not None and anchor_group(r) == g}
    d[rec["seed"]] = rec["diff"]
    done_ok = {r.get("key") for r in records if r.get("kind") == "anchor_group_accepted"}
    if len(d) >= min_group and g not in set(accept) | done_ok:
        m = sum(d.values()) / len(d)
        if abs(m) > tol_mean:
            return g, m
    return None
