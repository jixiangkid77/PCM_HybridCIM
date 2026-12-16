"""Core of the E22 experiments: stuck PCM cells in the P2 hybrid SRAM/PCM accelerator under drift
and drift compensation.

Cell layout (P2): a signed INT8 weight q is stored sign-magnitude in two columns, positive and
negative, each with four 2-bit cells on the planes x1, x4, x16, x64. The 8 cells of a weight have
the trailing shape (2, 4) = (polarity, plane). Conductances are in digit units: a programmed cell
holding digit d reads d (plus write noise) at t0 = 1 s. A layer whose weights are all protected has
no PCM array (as in P2, where such a layer runs on the exact path only).

A layer is held densely for the defect-free encoding (one active polarity per weight) and sparsely
for the weights whose cells differ from it in a given arm ("affected" weights: every weight with a
defective cell, plus the extra exact-path weights of the equal-budget control). One evaluation then
costs about as much as a defect-free one.

Defects (protocol v2, section 3): every physical cell is defective with probability p; a share s of
the defects is stuck-SET (fully crystalline, conductance 3 k exp(se z), drift nu_x), the rest
stuck-RESET (conductance 0). A SET-pairing partner is a healthy cell written to full SET,
conductance 3 kp exp(se z').

Arms (protocol v2, section 4):
  nofault     no defects
  none        P2 as it is (protected cells RESET; stuck cells read as they fall; no record)
  reenc       closest-value encoding around the recorded stuck cells
  reda        drift-aware re-encoding: the net recorded stuck contribution is offset at its
              predicted mid-window amplification (1 + a(1e6)) / 2
  reda_w      the same for the window [1e3, 1e6] s: (a(1e3) + a(1e6)) / 2
  reda_fa     reda with the record-aware reference
  pair        SET pairing, closest value on the free cells
  pair_r      pair, and the recorded pairing residuals and unpaired stuck cells offset drift-aware
  pair_rf     pair_r with the record-aware reference (scheme without the fallback)
  pair_<ref>  pair with another reference
  scheme      pair_r + record-aware reference + exact-path fallback of every weight with a
              stuck-SET cell on x16/x64 (its cells RESET, its stuck current cancelled digitally)
  scheme_std  scheme with the standard reference
  fb16        fallback on x16/x64 as in scheme, closest-value encoding elsewhere, no pairing
  fball       fallback of every weight with a stuck-SET cell, closest value around stuck-RESET
  pair_eb     pair_r + record-aware reference + as many extra exact-path weights per layer as
              scheme moves there, chosen by |w| without the record (equal-budget control)
A ":x" or ":b<n>" suffix sets the precision of the recorded conductances (exact, or n bits over
[0, 6k] digit units with 1 % read error); without a suffix the condition's b is used.

References (closed loop, M2 and M3; one gain per layer unless noted; reads at t0 = 1 s and t,
ideal, i.e. without ADC and read noise):
  unw  summed current of all columns (both polarities, all planes) with an all-ones read
       voltage: the GDC of Joshi et al. 2020; the standard reference here
  ufa  unw minus the recorded conductance of the cells the record marks as crystalline
  gdc  sum over the weights of |analog weight| (shift-added, with the digital cancellation), i.e.
       the sum of |output| over one-hot calibration inputs: the GDC of the IBM analog hardware
       toolkit (Rasch et al. 2023)
  gfa  gdc with the recorded contribution of crystalline cells that are not cancelled digitally
       taken out of each weight before the absolute value
  tot  plane-weighted (4^j) summed current          tfa  tot minus the recorded crystalline cells
  pp   one gain per plane (summed current of the plane)
  med  median over physical columns (plane, polarity, 64-row tile) of the per-column ratio
  rc   dedicated reference cells: 64 defect-free cells at each of the digits 1, 2, 3 per layer
A layer whose defect-free encoding holds less than P0_MIN programmed digit units cannot measure its
own drift; in every arm it takes the median gain of the other layers (a plane of pp below P0_PLANE
takes the layer's unw gain). The rule depends on the layer only, so all arms treat a layer alike.
Under M1 the gain is P2's open-loop t^+0.10.
"""
import math

import numpy as np
import torch

P4 = np.array([1.0, 4.0, 16.0, 64.0])
SIGMA_W = 0.03 * 127.0 / math.sqrt(sum(16.0 ** j for j in range(4)))   # P2 write noise (sd) per cell
NU_X = (0.005, 0.002)            # fully crystalline cells (stuck-SET, partners)
M1_NU, M1_COMP = (0.10, 0.03), 0.10
M2_NU = (0.049, 0.008)
M3_MU, M3_SD = {1: 0.060, 2: 0.050, 3: 0.040}, 0.008
T_DA = 1.0e6                     # horizon of the drift-aware encodings
T_W0 = 1.0e3                     # start of the window of reda_w
READ_ERR = 0.01                  # relative read error of the write-verify measurement
P_MAX = 0.01                     # largest defect rate in the plan (sets the sparse draw)
SUB = 64                         # rows per subarray (tile)
N_RC = 64                        # dedicated reference cells per digit level and layer
READ_ALL = False                 # E22e: fully protected layers keep (and read) their array
P0_MIN, P0_PLANE = 64.0, 16.0    # programmed digit units a reference needs (layer, plane)
REFS = ("unw", "ufa", "gdc", "gfa", "tot", "tfa", "pp", "med", "rc")


def ref_of(arm, model):
    """Reference used by an arm (None = open loop)."""
    if model == "M1":
        return None
    base = arm.split(":")[0]
    if base in ("reda_fa", "pair_rf", "scheme", "fb16", "fball", "pair_eb"):
        return "ufa"
    if base.startswith("pair_") and base[5:] in REFS:
        return base[5:]
    return "unw"


def a_nominal(t, model):
    """Predicted amplification of a crystalline cell after nominal compensation."""
    nu = {"M1": M1_COMP, "M2": M2_NU[0], "M3": 0.050}[model]
    return t ** (nu - NU_X[0])


def a_bar(base, model):
    """Offset factor of the drift-aware encodings (minimax over their window)."""
    if base == "reda_w":
        return 0.5 * (a_nominal(T_W0, model) + a_nominal(T_DA, model))
    return 0.5 * (1.0 + a_nominal(T_DA, model))


# ----------------------------------------------------------------------------------------------
# random draws (numpy, deterministic per seed and layer; shared by every arm and condition)
# ----------------------------------------------------------------------------------------------
def layer_draws(seed, li, shape):
    """Draws of one layer. shape = (out, K). Every cell keeps its draws across arms and conditions,
    and the defect positions are nested in p (a cell defective at p is defective at every p' > p).
    Returns wnz, nuz (out, K, 2, 4) float16, nuw (out, K) float32, for the cells with u < P_MAX:
    pos (flat cell index, sorted), u, z (n, 6) = stuck spread, partner spread, stuck nu_x,
    partner nu_x, stuck read error, partner read error; and rcz (3 N_RC, 2) for the reference
    cells (write noise, drift)."""
    ss = np.random.SeedSequence([int(seed), int(li), 2211])
    g = [np.random.Generator(np.random.PCG64(s)) for s in ss.spawn(6)]
    n_cells = shape[0] * shape[1] * 8
    wnz = g[0].standard_normal(shape + (2, 4), dtype=np.float32).astype(np.float16)
    nuz = g[1].standard_normal(shape + (2, 4), dtype=np.float32).astype(np.float16)
    nuw = g[2].standard_normal(shape, dtype=np.float32)
    u = g[3].random(n_cells)
    pos = np.flatnonzero(u < P_MAX)
    z = g[4].standard_normal((pos.size, 6), dtype=np.float32).astype(np.float64)
    rcz = g[5].standard_normal((3 * N_RC, 2))
    return {"wnz": wnz, "nuz": nuz, "nuw": nuw, "pos": pos, "u": u[pos], "z": z, "rcz": rcz}


def record_value(g_true, z_read, bits, scale):
    """Measured conductance kept in the defect record (b bits over [0, 6 scale])."""
    if bits == "x":
        return np.array(g_true, np.float64, copy=True)
    b = int(bits)
    step = 6.0 * scale / (2 ** b - 1)
    read = g_true * (1.0 + READ_ERR * z_read)
    return np.clip(np.round(read / step), 0, 2 ** b - 1) * step


def layer_defects(dr, cond):
    """Defective cells of one layer for a condition: flat weight index, polarity, plane, type
    (1 stuck-SET, 2 stuck-RESET), conductances, nu_x of the cell and of its partner, read errors."""
    p, s, k, se = cond["p"], cond["s"], cond["k"], cond["se"]
    kp = cond.get("kp", k)
    sel = dr["u"] < p
    pos, u, z = dr["pos"][sel], dr["u"][sel], dr["z"][sel]
    is_set = u < p * s
    w, rem = np.divmod(pos, 8)
    pol, j = np.divmod(rem, 4)
    return {"w": w, "pol": pol, "j": j, "type": np.where(is_set, 1, 2),
            "g_true": np.where(is_set, 3.0 * k * np.exp(se * z[:, 0]), 0.0),
            "g_part": 3.0 * kp * np.exp(se * z[:, 1]),
            "nux": NU_X[0] + NU_X[1] * z[:, 2], "nux_p": NU_X[0] + NU_X[1] * z[:, 3],
            "zr": z[:, 4], "zr_p": z[:, 5]}


# ----------------------------------------------------------------------------------------------
# closest-value encoding with real-valued stuck offsets
# ----------------------------------------------------------------------------------------------
class Encoder:
    """For every pair of free-cell masks (positive column, negative column) I keep the achievable
    differences d = x - y of the free digits, each with its smallest x + y. encode() picks the
    achievable d closest to a real target; a tie goes to the smaller x + y, then the lower d."""

    def __init__(self):
        vals = {}
        for m in range(16):
            v = np.array([0])
            for j in range(4):
                if m >> j & 1:
                    v = (v[:, None] + np.arange(4)[None, :] * 4 ** j).ravel()
            vals[m] = np.unique(v)
        self.tab = {}
        for a in range(16):
            for b in range(16):
                X, Y = np.meshgrid(vals[a], vals[b], indexing="ij")
                d, c, x = (X - Y).ravel(), (X + Y).ravel(), X.ravel()
                o = np.lexsort((c, d))
                d, c, x = d[o], c[o], x[o]
                first = np.r_[True, d[1:] != d[:-1]]
                D = d[first]
                self.tab[a * 16 + b] = (D.astype(np.float64), c[first], x[first], x[first] - D)

    def encode(self, tau, fa, fb):
        """tau (n,) real targets; fa, fb (n,) free masks (bit j = plane j free). Returns x, y."""
        n = tau.shape[0]
        x = np.zeros(n, np.int64)
        y = np.zeros(n, np.int64)
        key = fa.astype(np.int64) * 16 + fb.astype(np.int64)
        for kk in np.unique(key):
            sel = np.flatnonzero(key == kk)
            D, C, Xs, Ys = self.tab[int(kk)]
            if D.size == 1:
                x[sel], y[sel] = Xs[0], Ys[0]
                continue
            t = tau[sel]
            hi = np.clip(np.searchsorted(D, t), 1, D.size - 1)
            lo = hi - 1
            dlo, dhi = np.abs(t - D[lo]), np.abs(D[hi] - t)
            pick = np.where((dhi < dlo) | ((dhi == dlo) & (C[hi] < C[lo])), hi, lo)
            x[sel], y[sel] = Xs[pick], Ys[pick]
        return x, y


def digits_of(v):
    v = np.asarray(v, np.int64)
    return np.stack([(v >> (2 * j)) & 3 for j in range(4)], axis=-1)


# ----------------------------------------------------------------------------------------------
# one layer: dense defect-free part and sparse affected weights
# ----------------------------------------------------------------------------------------------
class Layer:
    """Integer weights Wq (out, K), protection mask, and the defect-free cells of one layer."""

    def __init__(self, name, Wq, prot):
        self.name = name
        self.Wq = np.asarray(Wq, np.int64)
        self.out, self.K = self.Wq.shape
        self.prot = np.asarray(prot, bool)
        # E22 (as in P2's accuracy model): a layer whose weights are all protected has no PCM array; with
        # READ_ALL (E22e) every layer keeps its array, as the fixed crossbar of P2 does (Sections III-B, V-G)
        self.has_array = True if READ_ALL else not bool(self.prot.all())
        self.target = np.where(self.prot, 0, self.Wq).ravel()
        self.sgn = np.sign(self.target).astype(np.float64)
        self.pol = (self.target < 0).astype(np.int64)
        self.dig = digits_of(np.abs(self.target))                   # (n, 4) active polarity
        self.T = (self.K + SUB - 1) // SUB
        self._eb = None

    def eb_order(self):
        """Unprotected weights by decreasing |w| (ties by index): the equal-budget picks."""
        if self._eb is None:
            cand = np.flatnonzero(~self.prot.ravel())
            o = np.lexsort((cand, -np.abs(self.Wq.ravel()[cand])))
            self._eb = cand[o]
        return self._eb


def programmed(dig, wnz_cells, nuz_cells, nuw_w, model, wn, fixed=None):
    """Conductance at t0 and drift exponent of programmed cells holding digits dig, shape (..., 4)
    for one column or (..., 2, 4) for both. fixed marks cells that are not programmed (stuck or
    crystalline). Write noise: wn = "none"; "phys" on the cells with d > 0; "p2" on every cell of a
    column that holds a programmed digit (P2's model, where the noise of the x64 cell is present
    even when its digit is 0)."""
    d = dig.astype(np.float64)
    free = np.ones(dig.shape, bool) if fixed is None else ~fixed
    if wn == "none":
        mask = np.zeros(dig.shape, bool)
    elif wn == "phys":
        mask = (dig > 0) & free
    elif wn == "p2":
        mask = np.broadcast_to(((dig > 0) & free).any(-1, keepdims=True), dig.shape) & free
    else:
        raise ValueError(wn)
    g0 = d + SIGMA_W * wnz_cells * mask
    if model == "M1":
        nu = np.broadcast_to((M1_NU[0] + M1_NU[1] * nuw_w).reshape(nuw_w.shape + (1,) * (dig.ndim - nuw_w.ndim)),
                             dig.shape)
    elif model == "M2":
        nu = M2_NU[0] + M2_NU[1] * nuz_cells
    else:
        mu = np.select([dig == 1, dig == 2, dig == 3], [M3_MU[1], M3_MU[2], M3_MU[3]], 0.05)
        nu = mu + M3_SD * nuz_cells
    return np.where(mask | (dig > 0), g0, 0.0), np.array(nu, np.float64)


SIGN_POL = np.array([1.0, -1.0])[None, :, None]


def build_arm(L, dr, df, arm, cond, enc, n_extra=0):
    """Affected weights of one layer in one arm.

    Returns dict(widx (n,), g0 (n, 2, 4) conductance at t0, nu (n, 2, 4), grec (n, 2, 4) recorded
    conductance of crystalline cells, xk_all (n, 2, 4) cells the record marks as crystalline,
    xk_unc (n, 2, 4) the ones not cancelled digitally, exact (n,) weights on the exact path,
    corr0 (n, 4) recorded stuck conductance of fallback weights per plane (positive minus negative
    column), dsum / dsum_nf (4,) programmed digits per plane in the arm / in the defect-free
    encoding of these weights, n_fb (fallback weights), n_slot (of them, weights that were not
    already exact), n_extra)."""
    base, _, prec = arm.partition(":")
    bits = prec[1:] if prec.startswith("b") else ("x" if prec == "x" else cond.get("b", "x"))
    model, wn, k = cond["model"], cond["wn"], cond["k"]
    kp = cond.get("kp", k)
    live = base != "nofault" and L.has_array
    w_def = np.unique(df["w"]) if live else np.zeros(0, np.int64)
    extra = np.zeros(0, np.int64)
    if base == "pair_eb" and n_extra and L.has_array:
        extra = np.sort(L.eb_order()[:n_extra])
    widx = np.union1d(w_def, extra)
    n = widx.size
    out = {"widx": widx, "n_fb": 0, "n_slot": 0, "n_extra": int(extra.size)}
    if n == 0:
        z = np.zeros((0, 2, 4))
        out.update(g0=z, nu=z, grec=z, xk_all=z.astype(bool), xk_unc=z.astype(bool), exact=np.zeros(0, bool),
                   corr0=np.zeros((0, 4)), dsum=np.zeros(4), dsum_nf=np.zeros(4))
        return out
    typ = np.zeros((n, 2, 4), np.int64)
    gt, gm, nux = np.zeros((n, 2, 4)), np.zeros((n, 2, 4)), np.zeros((n, 2, 4))
    gp, gpm, nuxp = np.zeros((n, 2, 4)), np.zeros((n, 2, 4)), np.zeros((n, 2, 4))
    if live:
        loc = np.searchsorted(widx, df["w"])
        typ[loc, df["pol"], df["j"]] = df["type"]
        gt[loc, df["pol"], df["j"]] = df["g_true"]
        gm[loc, df["pol"], df["j"]] = np.where(df["type"] == 1, record_value(df["g_true"], df["zr"], bits, k), 0.0)
        nux[loc, df["pol"], df["j"]] = df["nux"]
        sel = df["type"] == 1                 # the partner of a stuck-SET cell: same plane, other column
        gp[loc[sel], 1 - df["pol"][sel], df["j"][sel]] = df["g_part"][sel]
        gpm[loc[sel], 1 - df["pol"][sel], df["j"][sel]] = record_value(df["g_part"][sel], df["zr_p"][sel], bits, kp)
        nuxp[loc[sel], 1 - df["pol"][sel], df["j"][sel]] = df["nux_p"][sel]
    S, R = typ == 1, typ == 2
    q = L.Wq.ravel()[widx]
    prot = L.prot.ravel()[widx]
    exact = prot | np.isin(widx, extra)
    target = np.where(exact, 0, q).astype(np.float64)
    wnz = dr["wnz"].reshape(-1, 2, 4)[widx].astype(np.float64)
    nuz = dr["nuz"].reshape(-1, 2, 4)[widx].astype(np.float64)
    nuw = dr["nuw"].ravel()[widx].astype(np.float64)

    def intended():
        d = digits_of(np.abs(target).astype(np.int64))
        zz = np.zeros_like(d)
        return np.stack([np.where(target[:, None] > 0, d, zz), np.where(target[:, None] < 0, d, zz)], axis=1)

    def encode_free(free, offset, scale):
        fa = (free[:, 0, :] * (1 << np.arange(4))).sum(-1)
        fb = (free[:, 1, :] * (1 << np.arange(4))).sum(-1)
        x, y = enc.encode(target - offset * scale, fa, fb)
        return np.stack([digits_of(x), digits_of(y)], axis=1)

    pair_based = base.startswith("pair") or base in ("scheme", "scheme_std")
    residual_repair = base in ("pair_r", "pair_rf", "scheme", "scheme_std", "pair_eb")
    partner = np.zeros((n, 2, 4), bool)
    fb = np.zeros(n, bool)
    if base in ("scheme", "scheme_std", "fb16"):
        fb = S[:, :, 2:].any(axis=(1, 2))
    elif base == "fball":
        fb = S.any(axis=(1, 2))
    if base == "none":
        dig = np.where(S | R, 0, intended())
    elif base in ("reenc", "reda", "reda_w", "reda_fa", "fb16", "fball"):
        off = (SIGN_POL * P4[None, None, :] * gm * S).sum(axis=(1, 2))
        dig = encode_free(~(S | R), off, a_bar(base, model) if base.startswith("reda") else 1.0)
    elif pair_based:
        Sp, Sm, Rp, Rm = S[:, 0], S[:, 1], R[:, 0], R[:, 1]
        part_m = Sp & ~Sm & ~Rm               # partner goes into the negative column
        part_p = Sm & ~Sp & ~Rp               # partner goes into the positive column
        paired = (Sp & Sm) | part_m | part_p
        unp = np.stack([Sp & Rm, Sm & Rp], axis=1)
        partner = np.stack([part_p, part_m], axis=1)
        free = ~(S | R | partner | np.stack([paired, paired], axis=1))
        known = unp | ((S | partner) & np.stack([paired, paired], axis=1)) if residual_repair else unp
        rec = np.where(S, gm, np.where(partner, gpm, 0.0))
        off = (SIGN_POL * P4[None, None, :] * rec * known).sum(axis=(1, 2))
        dig = encode_free(free, off, a_bar(base, model) if residual_repair else 1.0)
    else:
        raise ValueError(arm)
    corr0 = np.zeros((n, 4))
    if fb.any():
        dig[fb] = 0
        partner[fb] = False
        corr0[fb] = (SIGN_POL * gm[fb] * S[fb]).sum(axis=1)
    out["n_fb"] = int(fb.sum())
    out["n_slot"] = int((fb & ~exact).sum())
    exact = exact | fb
    fixed = S | R | partner
    g0, nu = programmed(dig, wnz, nuz, nuw, model, wn, fixed=fixed)
    g0 = np.where(S, gt, np.where(partner, gp, np.where(R, 0.0, g0)))
    nu = np.where(S, nux, np.where(partner, nuxp, nu))
    rec_on = base not in ("nofault", "none")
    xk_all = (S | partner) & rec_on
    xk_unc = xk_all & ~(S & fb[:, None, None])
    dig_nf = digits_of(np.abs(np.where(prot, 0, q)))
    out.update(g0=g0, nu=nu, grec=np.where(S, gm, np.where(partner, gpm, 0.0)), xk_all=xk_all, xk_unc=xk_unc,
               exact=exact, corr0=corr0, dsum=(dig * ~fixed).sum(axis=(0, 1)).astype(np.float64),
               dsum_nf=dig_nf.sum(axis=0).astype(np.float64))
    return out


# ----------------------------------------------------------------------------------------------
# device side: defect-free dense part per (seed, time), references and effective weights per arm
# ----------------------------------------------------------------------------------------------
class DeviceLayer:
    """Torch copy of the dense defect-free cells of one layer for one seed and model, and the
    layer's dedicated reference cells."""

    def __init__(self, L, dr, model, wn, device, dtype=torch.float32, override=None):
        self.L, self.device, self.dtype, self.model = L, device, dtype, model
        n = L.out * L.K
        ar = np.arange(n)
        wnz = dr["wnz"].reshape(n, 2, 4)[ar, L.pol].astype(np.float64)
        nuz = dr["nuz"].reshape(n, 2, 4)[ar, L.pol].astype(np.float64)
        g0, nu = programmed(L.dig, wnz, nuz, dr["nuw"].ravel().astype(np.float64), model, wn)
        if override is not None:                  # (g0, nu) given directly (P2's own draws)
            g0, nu = override
        tt = lambda a: torch.tensor(np.asarray(a), device=device, dtype=dtype)
        self.g0 = tt(g0)                                  # (n, 4)
        self.nu = tt(nu)
        self.sgn = tt(L.sgn)
        self.posmask = tt(L.target > 0)
        self.negmask = tt(L.target < 0)
        self.exactW = tt(np.where(L.prot.ravel(), L.Wq.ravel(), 0))
        self.Wq = tt(L.Wq.ravel())
        self.p4 = tt(P4)
        self.sp = tt(SIGN_POL)
        self.dsum = L.dig.sum(axis=0).astype(np.float64)
        rd = np.repeat(np.array([1.0, 2.0, 3.0]), N_RC)
        rz = dr["rcz"]
        rc0 = rd + (SIGMA_W * rz[:, 0] if wn != "none" else 0.0)
        if model == "M1":
            rnu = M1_NU[0] + M1_NU[1] * rz[:, 1]
        elif model == "M2":
            rnu = M2_NU[0] + M2_NU[1] * rz[:, 1]
        else:
            rnu = np.array([M3_MU[int(d)] for d in rd]) + M3_SD * rz[:, 1]
        self.rc0, self.rcnu = tt(rc0), tt(rnu)

    def at(self, t):
        """Defect-free cell conductances at time t (n, 4)."""
        if t == 1.0:
            return self.g0
        return self.g0 * torch.pow(torch.tensor(float(t), device=self.device, dtype=self.dtype), -self.nu)

    def stats(self, g):
        """Defect-free reference quantities: summed currents (unw, tot, per plane), the sum of
        |analog weight| (absw), and per-column sums."""
        out, K, T = self.L.out, self.L.K, self.L.T
        s = {"unw": g.sum(), "tot": (g * self.p4).sum(), "pp": g.sum(0), "absw": (g * self.p4).sum(1).abs().sum()}
        gp = (g * self.posmask[:, None]).reshape(out, K, 4)
        gn = (g * self.negmask[:, None]).reshape(out, K, 4)
        pad = T * SUB - K
        if pad:
            gp = torch.nn.functional.pad(gp, (0, 0, 0, pad))
            gn = torch.nn.functional.pad(gn, (0, 0, 0, pad))
        s["col"] = torch.stack([gp.reshape(out, T, SUB, 4).sum(2), gn.reshape(out, T, SUB, 4).sum(2)], dim=2)
        return s

    def rc_at(self, t):
        if t == 1.0:
            return self.rc0.sum()
        return (self.rc0 * torch.pow(torch.tensor(float(t), device=self.device, dtype=self.dtype), -self.rcnu)).sum()


class ArmDev:
    """Torch copy of an arm's affected weights in one layer."""

    def __init__(self, DL, A):
        dev, dt = DL.device, DL.dtype
        self.n = int(A["widx"].size)
        self.dsum, self.dsum_nf = A["dsum"], A["dsum_nf"]
        if not self.n:
            return
        tt = lambda a: torch.tensor(np.asarray(a), device=dev, dtype=dt)
        self.w = torch.tensor(A["widx"], device=dev)
        self.g0, self.nu, self.grec = tt(A["g0"]), tt(A["nu"]), tt(A["grec"])
        self.xk_all, self.xk_unc = tt(A["xk_all"]), tt(A["xk_unc"])
        self.exact = torch.tensor(A["exact"], device=dev)
        self.corr0 = tt(A["corr0"])
        self.pol = torch.tensor(DL.L.pol[A["widx"]], device=dev)

    def at(self, t, DL):
        if t == 1.0:
            return self.g0
        return self.g0 * torch.pow(torch.tensor(float(t), device=DL.device, dtype=DL.dtype), -self.nu)


def ref_value(DL, g_nf, s_nf, AD, t, ref):
    """What a reference reads for one arm at time t: a number, (4,) for pp, columns for med."""
    if ref == "rc":
        return DL.rc_at(t)
    tt = float(t)
    dx = tt ** (-NU_X[0])
    p4 = DL.p4
    if AD.n == 0:
        if ref == "med":
            return s_nf["col"]
        return s_nf[{"ufa": "unw", "tfa": "tot", "gdc": "absw", "gfa": "absw"}.get(ref, ref)]
    ga = AD.at(t, DL)
    gnf = g_nf[AD.w]
    if ref in ("gdc", "gfa"):
        v = ga[:, 0] - ga[:, 1] - AD.corr0 * dx
        if ref == "gfa":
            v = v - (AD.grec * DL.sp * AD.xk_unc).sum(1) * dx
        return s_nf["absw"] - (gnf * p4).sum(1).abs().sum() + (v * p4).sum(1).abs().sum()
    if ref in ("unw", "ufa"):
        v = s_nf["unw"] - gnf.sum() + ga.sum()
        return v - (AD.grec * AD.xk_all).sum() * dx if ref == "ufa" else v
    if ref in ("tot", "tfa"):
        v = s_nf["tot"] - (gnf * p4).sum() + (ga * p4).sum()
        return v - (AD.grec * AD.xk_all * p4).sum() * dx if ref == "tfa" else v
    if ref == "pp":
        return s_nf["pp"] - gnf.sum(0) + ga.sum((0, 1))
    if ref == "med":
        K, T = DL.L.K, DL.L.T
        col = s_nf["col"].clone()
        flat = col.reshape(-1, 2, 4)
        cidx = torch.div(AD.w, K, rounding_mode="floor") * T + torch.div(AD.w % K, SUB, rounding_mode="floor")
        flat.index_put_((cidx, AD.pol), -gnf, accumulate=True)
        flat.index_add_(0, cidx, ga)
        return col
    raise ValueError(ref)


def gain_from(ref, v0, v1, t, model):
    """Compensation gain from the reference read at t0 (v0) and at t (v1): a number, or (4,) per
    plane for pp."""
    if model == "M1":
        return float(t) ** M1_COMP
    if t == 1.0:
        return 1.0
    if ref == "pp":
        ok = (v0 > 0) & (v1 > 0)
        return torch.where(ok, v0 / torch.where(ok, v1, torch.ones_like(v1)), torch.ones_like(v0))
    if ref == "med":
        c0, c1 = v0.reshape(-1), v1.reshape(-1)
        keep = (c0 > 0.5) & (c1 > 0)
        return float(torch.median(c0[keep] / c1[keep])) if bool(keep.any()) else 1.0
    a, b = float(v0), float(v1)
    return a / b if a > 0 and b > 0 else 1.0


def arm_gain(DL, g0_nf, s0_nf, g_nf, s_nf, AD, t, ref, model):
    """Gain of one arm in one layer. Whether a layer can measure its own drift is decided by the
    layer, not by the arm: a layer whose defect-free encoding holds less than P0_MIN programmed
    digit units returns None in every arm, and fill_gains() gives it the median gain of the other
    layers. Under pp a plane below P0_PLANE (defect-free) takes the layer's unw gain."""
    if ref is None:
        return float(t) ** M1_COMP
    if t == 1.0:
        return 1.0
    pd = DL.dsum
    if pd.sum() < P0_MIN:
        return None
    g = gain_from(ref, ref_value(DL, g0_nf, s0_nf, AD, 1.0, ref), ref_value(DL, g_nf, s_nf, AD, t, ref), t, model)
    if ref == "pp":
        low = torch.tensor(pd < P0_PLANE, device=DL.device)
        if bool(low.any()):
            gu = gain_from("unw", ref_value(DL, g0_nf, s0_nf, AD, 1.0, "unw"), ref_value(DL, g_nf, s_nf, AD, t, "unw"),
                           t, model)
            g = torch.where(low, torch.full_like(g, gu), g)
    return g


def fill_gains(gains):
    """Layers without a usable reference (None) take the median gain of the other layers of the
    same arm (elementwise for per-plane gains); without any usable layer the gain is 1."""
    ok = [g for g in gains.values() if g is not None]
    if len(ok) == len(gains):
        return dict(gains), []
    if not ok:
        fill = 1.0
    elif all(isinstance(g, float) for g in ok):
        fill = float(np.median(ok))
    else:                         # per-plane gains: the same median, plane by plane
        fill = torch.as_tensor(np.median(np.stack([torch.as_tensor(g, dtype=torch.float64).reshape(-1).expand(4)
                                                   .cpu().numpy() for g in ok]), axis=0))
    out = {k: (fill if g is None else g) for k, g in gains.items()}
    return out, [k for k, g in gains.items() if g is None]


def _gp4(DL, gain):
    gv = torch.as_tensor(gain, device=DL.device, dtype=DL.dtype).reshape(-1)
    return DL.p4 * (gv if gv.numel() == 4 else gv[0])


def effective_weight(DL, g_nf, AD, t, gain):
    """Effective integer-domain weight (out, K) for the ideal readout of one arm at time t."""
    gp4 = _gp4(DL, gain)
    W = DL.exactW + DL.sgn * (g_nf * gp4).sum(1)
    if AD.n:
        ga = AD.at(t, DL)
        corr = AD.corr0 * (float(t) ** (-NU_X[0]))
        W[AD.w] = torch.where(AD.exact, DL.Wq[AD.w], torch.zeros_like(DL.Wq[AD.w])) + \
            ((ga[:, 0] - ga[:, 1] - corr) * gp4).sum(1)
    return W.reshape(DL.L.out, DL.L.K)


def cell_tensors(DL, g_nf, AD, t):
    """Dense per-cell conductances (out, K, 2, 4), exact weights (out, K) and digital
    cancellation per plane (out, K, 4) of one arm at time t, for the bit-level readout."""
    n = DL.L.out * DL.L.K
    G = torch.zeros((n, 2, 4), device=DL.device, dtype=DL.dtype)
    G[:, 0] = g_nf * DL.posmask[:, None]
    G[:, 1] = g_nf * DL.negmask[:, None]
    exactW = DL.exactW.clone()
    corr = torch.zeros((n, 4), device=DL.device, dtype=DL.dtype)
    if AD.n:
        G[AD.w] = AD.at(t, DL)
        exactW[AD.w] = torch.where(AD.exact, DL.Wq[AD.w], torch.zeros_like(DL.Wq[AD.w]))
        corr[AD.w] = AD.corr0 * (float(t) ** (-NU_X[0]))
    o, K = DL.L.out, DL.L.K
    return G.reshape(o, K, 2, 4), exactW.reshape(o, K), corr.reshape(o, K, 4)


def adc_quant(x, fs, bits):
    levels = (1 << bits) - 1
    q = torch.clamp(torch.round(x / fs * levels), 0, levels)
    return q / levels * fs


def adc_mvm(G, V, gain, in_bits=8, adc_bits=5, clip_log=None):
    """Bit-serial analog readout of P2: G (out, K, 2, 4) cell conductances, V (K, M) integer
    inputs (two's complement for signed inputs). One 5-bit conversion per (input bit, plane,
    polarity, tile) over [0, rows x 3 / g_j]; shift-add; the gain g_j applied after the ADC.
    Returns the compensated partial sums per plane (4, out, M), without the 4^j plane weight."""
    out, K = G.shape[0], G.shape[1]
    dev, dt = G.device, G.dtype
    T = (K + SUB - 1) // SUB
    Kp = T * SUB
    rows = torch.full((T,), float(SUB), device=dev, dtype=dt)
    if Kp != K:
        rows[-1] = float(K - (T - 1) * SUB)
    gv = torch.as_tensor(gain, device=dev, dtype=dt).reshape(-1)
    gv = gv.expand(4) if gv.numel() == 1 else gv
    Vi = V.to(torch.int32)
    if Kp != K:
        Vi = torch.nn.functional.pad(Vi, (0, 0, 0, Kp - K))
    Gp = G if Kp == K else torch.nn.functional.pad(G, (0, 0, 0, 0, 0, Kp - K))
    res = torch.zeros((4, out, V.shape[1]), device=dev, dtype=dt)
    for i in range(in_bits):
        bits = ((Vi >> i) & 1).to(dt).reshape(T, SUB, -1)          # (T, SUB, M)
        bw = float(-(1 << i) if i == in_bits - 1 else (1 << i))
        for j in range(4):
            fs = (rows * 3.0 / gv[j])[:, None, None]
            acc = None
            for pol in range(2):
                Wt = Gp[:, :, pol, j].reshape(out, T, SUB).permute(1, 0, 2)   # (T, out, SUB)
                x = torch.bmm(Wt, bits)                                     # (T, out, M)
                if clip_log is not None:
                    clip_log[j][0] += int((x > fs).sum())
                    clip_log[j][1] += x.numel()
                x = adc_quant(x, fs, adc_bits).sum(0)
                acc = x if acc is None else acc - x
            res[j] += bw * acc
    return res * gv[:, None, None]
