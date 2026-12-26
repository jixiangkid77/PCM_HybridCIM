"""E40 on ResNet-50 (ImageNet): the cells of e40_plan with the network, images, draws, arrays and ideal readout of E32, run
by the driver of E35 (e35_resnet.run). What I add is the masks of the other placements and the count of the protected
weights per conversion.

Usage
  python e40_resnet.py --parts check,place --val-root DIR --out PLACE.jsonl
  python e40_resnet.py --selftest --val-root DIR --out SELFTEST.json     (the masks of every allocation)
  python e40_resnet.py --stat --val-root DIR --out STAT.json             (protected weights per conversion)
  python e40_resnet.py ... --npy X.npy,Y.npy [--random-weights] [--only-seeds S]    (code checks on other images)
"""
import hashlib
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for sub in (os.path.join(HERE, "..", "e35"), os.path.join(HERE, "..", "e32"), os.path.join(HERE, "..", "e22", "e22e")):
    if os.path.isdir(sub):
        sys.path.insert(1, sub)
import e35_resnet as B         # noqa: E402
import e40_plan as PL          # noqa: E402

C, E, E32R = B.C, B.E, B.E32R


def fill(order, size, k):
    """the groups of `order` that fit one after the other into k weights"""
    used, chosen = 0, []
    for g in order:
        if used + size[g] <= k:
            chosen.append(g)
            used += size[g]
    return chosen


def channel_columns(m):
    """columns of the weight matrix (outputs x fan-in) that belong to each input channel"""
    shape = tuple(m.w_orig.shape)
    per = int(np.prod(shape[2:])) if len(shape) == 4 else 1
    return [np.arange(c * per, (c + 1) * per) for c in range(shape[1])]


def masks_channels(imc, ratios):
    out = {}
    for p, m in imc.items():
        w = m.w_orig.detach().abs().cpu().double().reshape(m.w_orig.shape[0], -1).numpy()
        cols = channel_columns(m)
        k = int(round(ratios[p + ".weight"] * w.size))
        norm = [float(w[:, c].sum()) for c in cols]
        mk = np.zeros(w.shape, dtype=bool)
        for g in fill(sorted(range(len(cols)), key=lambda c: (-norm[c], c)), [w.shape[0] * len(c) for c in cols], k):
            mk[:, cols[g]] = True
        out[p] = mk
    return out


def masks_layers(imc, sens_path, budget, per_weight):
    sens, _ = E.load_sensitivity(sens_path)
    names = list(imc)
    size = {p: imc[p].w_orig.numel() for p in names}
    score = {p: max(sens[p + ".weight"], 0.0) / (size[p] if per_weight else 1) for p in names}
    order = sorted(names, key=lambda p: (-score[p], names.index(p)))
    chosen = set(fill(order, size, budget * sum(size.values())))
    return {p: np.full((imc[p].w_orig.shape[0], size[p] // imc[p].w_orig.shape[0]), p in chosen) for p in names}


def ratios_mixed(imc, ratios, budget):
    """whole layers and at most a tenth of every other layer, within the budget, from the shares of la"""
    size = {p: imc[p].w_orig.numel() for p in imc}
    r = {p: ratios[p + ".weight"] for p in imc}
    out = {p: min(r[p], 0.1) for p in imc}
    left = budget * sum(size.values()) - sum(out[p] * size[p] for p in imc)
    order = sorted(imc, key=lambda p: -r[p])
    for full in (1.0, 0.1):
        for p in order:
            if out[p] < full and (full - out[p]) * size[p] <= left:
                left -= (full - out[p]) * size[p]
                out[p] = full
    return {p + ".weight": v for p, v in out.items()}


def masks_global(imc, budget):
    """the weights of largest magnitude of the whole network"""
    w = [m.w_orig.detach().abs().cpu().numpy().reshape(-1) for m in imc.values()]
    a = np.concatenate(w)
    k = int(round(budget * a.size))
    mk = np.zeros(a.size, dtype=bool)
    mk[np.argpartition(a, a.size - k)[a.size - k:]] = True
    out, first = {}, 0
    for (p, m), x in zip(imc.items(), w):
        out[p] = mk[first:first + x.size].reshape(m.w_orig.shape[0], -1)
        first += x.size
    return out


def make_masks(imc, alloc, sens_path):
    if alloc[:2] == "la" or alloc[0] == "u":
        return E.masks_for_ratios(imc, E.allocation_ratios(alloc, imc, sens_path))
    kind, b = alloc[:2], float(alloc[2:]) / 100.0
    la = lambda: E.allocation_ratios(f"la{alloc[2:]}", imc, sens_path)
    return {"ci": lambda: masks_channels(imc, la()), "lw": lambda: masks_layers(imc, sens_path, b, True), "ld": lambda: masks_layers(imc, sens_path, b, False),
            "mx": lambda: E.masks_for_ratios(imc, ratios_mixed(imc, la(), b)), "gm": lambda: masks_global(imc, b)}[kind]()


class Prepared(E32R.Prepared):
    """E32's Prepared, also for the other placements (ci, lw, ld, mx, gm)."""

    def __init__(self, imc, alloc, sens_path):
        if alloc[:2] not in ("ci", "lw", "ld", "mx", "gm"):
            super().__init__(imc, alloc, sens_path)
            return
        self.ratios = None
        self.masks = make_masks(imc, alloc, sens_path)
        self.paths = list(imc)
        self.layers = {p: C.Layer(p, imc[p].Wq4.reshape(imc[p].shape[0], -1).cpu().numpy().astype(np.int64), self.masks[p])
                       for p in self.paths}
        self.share = E.protected_share(self.masks)


def code_sha():
    out = SHA35()
    for name, path in (("e40_plan.py", PL.__file__), ("e40_resnet.py", os.path.abspath(__file__))):
        with open(path, "rb") as f:
            out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


def selftest(args, model, imc, im, device):
    """The masks: la and u10 at their budget; channels all or nothing per column group and within the layer's share of la;
    layers all or nothing and within the budget, with no further layer that would fit; the mixture full or at most a tenth
    per layer and within the budget; the global choice at the budget, with no larger weight outside."""
    out, ok = {}, True
    size = {p: imc[p].w_orig.numel() for p in imc}
    total = sum(size.values())
    for a in PL.ALLOCS:
        mk = make_masks(imc, a, args.sens)
        share = E.protected_share(mk)
        b = float(a[2:] if a[0] != "u" else a[1:]) / 100.0
        n_full = sum(bool(mk[p].all()) for p in imc)
        frac = {p: float(mk[p].mean()) for p in imc}
        good = abs(share - b) < 1e-4 if a[:2] in ("la", "gm") or a[0] == "u" else share <= b + 1e-5
        if a[:2] == "mx":
            good &= all(f == 1.0 or f <= 0.1 + 1.0 / size[p] for p, f in frac.items())
        if a[:2] == "gm":
            w = {p: imc[p].w_orig.detach().abs().cpu().numpy().reshape(mk[p].shape) for p in imc}
            good &= min(float(w[p][mk[p]].min()) for p in imc if mk[p].any()) >= max(float(w[p][~mk[p]].max()) for p in imc if not mk[p].all())
        if a[:2] == "ci":
            r = E.allocation_ratios(f"la{a[2:]}", imc, args.sens)
            for p, m in imc.items():
                cols = channel_columns(m)
                cm = [mk[p][:, c] for c in cols]
                good &= all(x.all() or not x.any() for x in cm)
                good &= int(mk[p].sum()) <= int(round(r[p + ".weight"] * size[p]))
        if a[:2] in ("lw", "ld"):
            left = b * total - sum(size[p] for p in imc if frac[p] == 1.0)
            good &= all(f in (0.0, 1.0) for f in frac.values()) and all(size[p] > left for p in imc if frac[p] == 0.0)
        ok &= bool(good)
        out[a] = {"share": share, "layers_in_full": n_full, "layers_without": sum(f == 0.0 for f in frac.values()), "ok": bool(good),
                  "layers": [p for p in imc if frac[p] == 1.0] if a[:2] in ("lw", "ld") else None}
        print(f"  {a:5s} {100 * share:7.3f} % of the weights, {n_full:2d} layers in full, {out[a]['layers_without']:2d} without: {'ok' if good else 'WRONG'}", flush=True)
    out["pass"] = bool(ok)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print("SELFTEST", "PASS" if ok else "FAIL", flush=True)
    return ok


def stat(args, model, imc, im, device):
    """Protected weights per conversion. One output of a layer sums the weights of a row of the matrix (outputs x fan-in);
    an array of K rows holds K consecutive ones of them. For every allocation, layer and K: how many (output, array) pairs
    have n protected weights, n = 0 to K, and how often a pair is used in an inference (output positions of the layer)."""
    used, hooks = {}, []
    for p, m in imc.items():
        hooks.append(m.register_forward_hook(lambda mod, x, y, _p=p: used.__setitem__(_p, int(np.prod(y.shape[2:])) if y.dim() == 4 else 1)))
    B.R.set_mode(imc, "float")
    model(im.batch(0, 1))
    for h in hooks:
        h.remove()
    out = {"rows": list(PL.ROWS), "layers": {p: {"outputs": int(m.w_orig.shape[0]), "fan_in": m.w_orig.numel() // int(m.w_orig.shape[0]), "uses": used[p]} for p, m in imc.items()}, "count": {}}
    for a in PL.ALLOCS:
        q = make_masks(imc, a, args.sens)
        c = out["count"][a] = {}
        for K in PL.ROWS:
            tot = np.zeros(K + 1)
            c[str(K)] = {}
            for p, mk in q.items():
                n = np.add.reduceat(mk, np.arange(0, mk.shape[1], K), axis=1, dtype=np.int64)
                h = np.bincount(n.ravel(), minlength=K + 1)
                c[str(K)][p] = {int(i): int(v) for i, v in enumerate(h) if v}
                tot += h * used[p]
            z = np.cumsum(tot) / tot.sum()
            print(f"  {a:5s} K = {K:3d}: mean {(tot * np.arange(K + 1)).sum() / tot.sum():6.2f} protected weights per conversion, "
                  f"99 % at most {int(np.searchsorted(z, 0.99))}, most {int(np.flatnonzero(tot).max())}, none in {100 * tot[0] / tot.sum():.1f} %", flush=True)
    with open(args.out, "w") as f:
        json.dump(out, f)
    print("STAT done", flush=True)
    return True


SHA35 = B.code_sha
B.PL, B.E32R.Prepared, B.code_sha, B.selftest = PL, Prepared, code_sha, selftest

if __name__ == "__main__":
    if "--stat" in sys.argv:                 # the driver's own options, with the count in place of the self-test
        sys.argv[sys.argv.index("--stat")] = "--selftest"
        B.selftest = stat
    B.main()
