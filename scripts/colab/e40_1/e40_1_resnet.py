"""E40.1 on ResNet-50 (ImageNet): the cells of e40_1_plan with the driver of E35 and the arrays, draws and readout of E32.
What I add is the masks of the placements by score and by reads.

Usage
  python e40_1_resnet.py --parts check,reads --val-root DIR --out READS.jsonl
  python e40_1_resnet.py --selftest --val-root DIR --out SELFTEST.json   (the masks of every allocation)
  python e40_1_resnet.py --stat --val-root DIR --out STAT.json           (protected weights per conversion, as in E40)
  python e40_1_resnet.py ... --npy X.npy,Y.npy [--random-weights] [--only-seeds S]    (code checks on other images)
"""
import hashlib
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for sub in (("..", "e40"), ("..", "e35"), ("..", "e32"), ("..", "e22", "e22e")):
    if os.path.isdir(os.path.join(HERE, *sub)):
        sys.path.insert(1, os.path.join(HERE, *sub))
import e40_resnet as A         # noqa: E402
import e40_1_plan as PL        # noqa: E402

B, C, E, E32R = A.B, A.C, A.E, A.E32R
MODEL = {}                                   # scale of every output channel and output positions of every layer


def look(model, imc, im):
    """|gamma| / sqrt(variance + eps) of the batch normalization behind every convolution, 1 for the last layer, and the
    output positions of every layer for one image"""
    mods, scale, used, hooks = dict(model.named_modules()), {}, {}, []
    for p, m in imc.items():
        n = p[:-1] + "1" if p.endswith("downsample.0") else p.replace("conv", "bn")
        if n == p:
            scale[p] = np.ones(m.w_orig.shape[0])
        else:
            b = mods[n]
            scale[p] = (b.weight.detach().abs() / (b.running_var + b.eps).sqrt()).cpu().double().numpy()
        assert len(scale[p]) == m.w_orig.shape[0], (p, n)
        hooks.append(m.register_forward_hook(lambda mod, x, y, _p=p: used.__setitem__(_p, int(np.prod(y.shape[2:])) if y.dim() == 4 else 1)))
    B.R.set_mode(imc, "float")
    model(im.batch(0, 1))
    for h in hooks:
        h.remove()
    MODEL.update(scale=scale, uses=used)


def flat(m):
    return m.w_orig.detach().abs().cpu().numpy().reshape(m.w_orig.shape[0], -1)


def top(values, k):
    """mask of the k largest of a list of arrays"""
    a = np.concatenate([v.ravel() for v in values])
    mk = np.zeros(a.size, dtype=bool)
    mk[np.argpartition(a, a.size - k)[a.size - k:]] = True
    out, first = [], 0
    for v in values:
        out.append(mk[first:first + v.size].reshape(v.shape))
        first += v.size
    return out


def reads(imc, masks):
    return sum(int(masks[p].sum()) * MODEL["uses"][p] for p in imc)


def counts(s, u, k, mu):
    """weights per layer among the k of largest s - mu u; s: scores of every layer in ascending order"""
    lo, hi = -mu * max(u) - 1.0, max(x[-1] for x in s) + 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        n = sum(x.size - np.searchsorted(x, mid + mu * v) for x, v in zip(s, u))
        lo, hi = (mid, hi) if n > k else (lo, mid)
    return [int(x.size - np.searchsorted(x, hi + mu * v)) for x, v in zip(s, u)]


def masks_score(imc, sens_path, b, limit):
    """the weights of largest score, with a price per read so that they take at most `limit` reads (None: no price)"""
    sens, _ = E.load_sensitivity(sens_path)
    P = list(imc)
    w2 = [np.sort((flat(imc[p]).astype(np.float64) ** 2).ravel()) for p in P]
    s = [max(sens[p + ".weight"], 0.0) * x / x.sum() for p, x in zip(P, w2)]
    top_s = max(x[-1] for x in s)
    s = [x / top_s for x in s]
    u = [float(MODEL["uses"][p]) for p in P]
    k = int(round(b * sum(x.size for x in s)))
    cost = lambda n: sum(a * v for a, v in zip(n, u))
    n = counts(s, u, k, 0.0)
    if limit is not None and cost(n) > limit:
        lo, hi = 1e-14, 1.0                  # price: too low, high enough
        for _ in range(60):
            mid = (lo * hi) ** 0.5
            n = counts(s, u, k, mid)
            lo, hi = (mid, hi) if cost(n) > limit else (lo, mid)
        n = counts(s, u, k, hi)
    return dict(zip(P, top_per_layer(imc, P, n)))


def top_per_layer(imc, P, n):
    return [top([flat(imc[p])], c)[0] if c else np.zeros(flat(imc[p]).shape, dtype=bool) for p, c in zip(P, n)]


def make_masks(imc, alloc, sens_path):
    kind, b = alloc[:2], alloc[2:]
    if kind not in PL.KINDS:
        return A_make_masks(imc, alloc, sens_path)
    b = float(b) / 100.0
    if kind == "gn":
        v = [flat(imc[p]) * MODEL["scale"][p][:, None] for p in imc]
        return dict(zip(imc, top(v, int(round(b * sum(x.size for x in v))))))
    if kind == "gs":
        return masks_score(imc, sens_path, b, None)
    r = reads(imc, A_make_masks(imc, f"gm{alloc[2:]}", sens_path))
    return masks_score(imc, sens_path, b, r if kind == "ge" else r / 2.0)


class Prepared(A.Prepared):
    """E40's Prepared, also for gn, gs, ge and gh"""

    def __init__(self, imc, alloc, sens_path):
        if alloc[:2] not in PL.KINDS:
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
    for name, path in (("e40_1_plan.py", PL.__file__), ("e40_1_resnet.py", os.path.abspath(__file__))):
        with open(path, "rb") as f:
            out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


def selftest(args, model, imc, im, device):
    """The masks: every one at its budget; ge and gh within their reads; the score never lower inside than outside by more than
    the price of the reads; and the same number of weights of largest magnitude in every layer."""
    look(model, imc, im)
    out, ok = {}, True
    total = sum(m.w_orig.numel() for m in imc.values())
    every = sum(m.w_orig.numel() * MODEL["uses"][p] for p, m in imc.items())
    gm = {b: reads(imc, A_make_masks(imc, f"gm{b}", args.sens)) for b in PL.BUDGETS}
    for a in PL.ALLOCS:
        mk = make_masks(imc, a, args.sens)
        b, r, share = int(a[2:]), reads(imc, mk), E.protected_share(mk)
        good = abs(share - b / 100.0) < 1e-4
        if a[:2] in ("ge", "gh"):
            good &= r <= gm[b] / (1 if a[:2] == "ge" else 2)
        if a[:2] != "gn":
            for p in imc:
                w = flat(imc[p])
                good &= not mk[p].any() or mk[p].all() or w[mk[p]].min() >= w[~mk[p]].max()
        ok &= bool(good)
        out[a] = {"share": share, "reads": r / every, "layers_in_full": sum(bool(mk[p].all()) for p in imc), "layers_without": sum(not mk[p].any() for p in imc),
                  "layers": {p: float(mk[p].mean()) for p in imc}, "ok": bool(good)}
        print(f"  {a:5s} {100 * share:7.3f} % of the weights, {100 * r / every:6.2f} % of the reads (gm{b} {100 * gm[b] / every:.2f} %), {out[a]['layers_in_full']:2d} layers in full, "
              f"{out[a]['layers_without']:2d} without: {'ok' if good else 'WRONG'}", flush=True)
    out["weights"], out["pass"] = total, bool(ok)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print("SELFTEST", "PASS" if ok else "FAIL", flush=True)
    return ok


def stat(args, model, imc, im, device):
    look(model, imc, im)
    A.PL, A.make_masks = PL, make_masks
    return A.stat(args, model, imc, im, device)


def run(args, model, imc, im, device):
    look(model, imc, im)
    return RUN(args, model, imc, im, device)


A_make_masks, SHA40, RUN = A.make_masks, A.code_sha, B.run
B.PL, B.E32R.Prepared, B.code_sha, B.selftest, B.run = PL, Prepared, code_sha, selftest, run

if __name__ == "__main__":
    if "--stat" in sys.argv:                 # the driver's own options, with the count in place of the self-test
        sys.argv[sys.argv.index("--stat")] = "--selftest"
        B.selftest = stat
    B.main()
