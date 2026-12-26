"""Shared parts of E42: the two networks in the arrays of E22 to E40, the 1,000 images without labels, the power of the cells of a
weight, the measured losses of E32, E40 and E40.1, and the curve of the law."""
import json
import os
import re
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
COLAB = os.path.join(ROOT, "scripts", "colab")
for _sub in ("e22/e22e", "e32", "e35", "e40", "e40_1", "e42_1"):
    sys.path.insert(0, os.path.join(COLAB, *_sub.split("/")))
WORK = os.path.join(ROOT, "work_e42")        # weights, images and Fisher information; not part of the repository
OUT = os.path.join(ROOT, "reports", "e42")
SENS = os.path.join(ROOT, "data", "p1_resnet50", "Data_StepB1_LayerSensitivity_AGG.csv")
WEIGHTS = {"resnet50": "resnet50-0676ba61.pth", "densenet121": "densenet121-a639ec97.pth"}
MODELS = {"0.008, 1e6 s": (0.008, 1e6), "0.008, 3e7 s": (0.008, 3e7), "0.016, 1e6 s": (0.016, 1e6), "0.03, 1e6 s": (0.03, 1e6)}
RECORDS = {"e32": "reports/e32/set_a/e32.jsonl", "e40": "reports/e40/e40_place.jsonl", "e40_1": "reports/e40_1/e40_1_reads.jsonl",
           "e35": "reports/e35/a_seeds_v2/e35_seeds_v2.jsonl"}
NEW = {"resnet50": "reports/e42_1/e42_1_resnet.jsonl", "densenet121": "reports/e42_1/e42_1_densenet.jsonl"}      # E42.1
L_RESNET = 75.4                              # accuracy of ResNet-50 at 1 s above chance, in points
# sum over the four 2-bit cells of the squares of what they hold, (4^j d_j)^2, for every 8-bit magnitude
CELL = np.array([sum((4.0 ** j * ((v >> (2 * j)) & 3)) ** 2 for j in range(4)) for v in range(256)])


def network(name):
    """The public ImageNet weights of torchvision, as in E22 to E40"""
    import torch
    import torchvision
    path = os.path.join(WORK, "weights", WEIGHTS[name])
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        torch.hub.download_url_to_file("https://download.pytorch.org/models/" + WEIGHTS[name], path, hash_prefix=WEIGHTS[name][-12:-4], progress=False)
    sd = torch.load(path, weights_only=True, map_location="cpu")
    if name == "densenet121":                # this file holds the older names of the layers inside a block
        pat = re.compile(r"^(.*denselayer\d+\.(?:norm|relu|conv))\.((?:[12])\.(?:weight|bias|running_mean|running_var))$")
        for k in list(sd):
            m = pat.match(k)
            if m:
                sd[m.group(1) + m.group(2)] = sd.pop(k)
    net = getattr(torchvision.models, name)()
    net.load_state_dict(sd)
    return net.eval()


def images():
    """1,000 crops, one of every class of ImageNet-V2, normalized as for ImageNet (e42_images.py)"""
    import torch
    z = np.load(os.path.join(WORK, "v2_1000.npz"))
    mean = torch.tensor([0.485, 0.456, 0.406])[:, None, None]
    std = torch.tensor([0.229, 0.224, 0.225])[:, None, None]
    return (lambda i: (torch.from_numpy(z["x"][i]).permute(2, 0, 1).float() / 255 - mean) / std), z["y"]


def layers(net):
    """Names of the layers with weights in the arrays, in the order of the network"""
    return [k[:-7] for k, v in net.named_parameters() if k.endswith(".weight") and v.dim() > 1]


def arrays(net):
    """The layers as arrays of E22, with 8-bit weights, and the output positions of every layer"""
    import torch
    import e40_1_resnet as R
    imc, uses, hooks = R.B.R.wrap(net), {}, []
    for p, x in imc.items():
        hooks.append(x.register_forward_hook(lambda mod, i, y, _p=p: uses.__setitem__(_p, int(np.prod(y.shape[2:])) if y.dim() == 4 else 1)))
    R.B.R.set_mode(imc, "float")
    with torch.no_grad():
        net(torch.zeros(1, 3, 224, 224))
    for h in hooks:
        h.remove()
    return imc, uses


def codes(imc, p):
    return np.abs(imc[p].Wq4.reshape(imc[p].shape[0], -1).cpu().numpy().astype(np.int64))


def strength(s):
    """Variance of a drifted cell after the gain of the layer, relative to its square: exp(s^2) - 1, s = sigma ln(t / t0)"""
    return np.exp(np.square(s)) - 1


def curve(d, c, p, top=L_RESNET):
    return top * (1 - np.exp(-(c * np.asarray(d)) ** p))


def fit(d, loss, top=L_RESNET, floor=0.3, one=False):
    """c and p by least squares; a loss counts with an error of `floor` points and 8 % of its value. one: c alone, p = 1"""
    from scipy.optimize import least_squares
    w = 1 / np.sqrt(floor ** 2 + (0.08 * np.maximum(loss, 0)) ** 2)
    if one:
        return float(np.exp(least_squares(lambda q: (curve(d, np.exp(q[0]), 1.0, top) - loss) * w, [np.log(1 / np.median(d))]).x[0])), 1.0
    o = least_squares(lambda q: (curve(d, np.exp(q[0]), np.exp(q[1]), top) - loss) * w, [np.log(1 / np.median(d)), 0.0])
    return tuple(float(x) for x in np.exp(o.x))


def measured(key, family="g", check=True):
    """Drift loss of every placement and drift model of a record: accuracy at 1 s less accuracy at t with the same seed, in points.
    family "g": one normal distribution of the exponent for all cells; "ibm": mean and spread that depend on the level of the cell.
    The check cells of a record are its seed 100 for the placements that they hold; the predictions written before E40.1 and E42.1 left
    them out (check=False)."""
    acc, out = defaultdict(dict), []
    for line in open(os.path.join(ROOT, {**RECORDS, **NEW}[key])):
        r = json.loads(line)
        if r["kind"] == "eval" and r["wn"] == "phys" and r.get("readout", "ideal") == "ideal" and r.get("part") not in (("bridge",) if check else ("check", "bridge")):
            acc[r["alloc"], r["model"] if r["t"] > 1 else "t0", r["t"]][r["seed"]] = (r["acc"], r.get("spec"))
    for (a, m, t), d in acc.items():
        ref, spec = acc.get((a, "t0", 1.0), {}), next(iter(d.values()))[1]
        seeds = [s for s in d if s in ref]
        if t <= 1 or len(seeds) < 3 or not spec or spec.get("fam") != family:
            continue
        x = np.array([ref[s][0] - d[s][0] for s in seeds]) * 100
        out.append({"record": key, "alloc": a, "t": t, "loss": float(x.mean()), "se": float(x.std(ddof=1) / len(x) ** 0.5), "seeds": len(x), "draw": spec["draw"],
                    "loop": spec["loop"], **({"sd": spec["sd"], "s": spec["sd"] * np.log(t)} if family == "g" else {"window": spec["w"]})})
    return out


def score(pred, loss, se=None, seeds=5):
    """Rank correlation over all cases, the errors of the losses below 10 points and above, and the cases inside the 95 % interval of
    the seeds"""
    from scipy.stats import spearmanr, t
    pred, loss = np.asarray(pred), np.asarray(loss)
    e, low = pred - loss, loss < 10
    more = {} if low.all() else {"n_above": int((~low).sum()), "rms_above": float(np.sqrt((e[~low] ** 2).mean())), "ratio_above": float(np.median(pred[~low] / loss[~low]))}
    if se is not None:
        more["inside"] = int((np.abs(e) <= t.ppf(.975, np.asarray(seeds) - 1) * np.asarray(se)).sum())
    return {**more, "n": int(loss.size), "rank": float(spearmanr(pred, loss)[0]), "rms": float(np.sqrt((e ** 2).mean())), "n10": int(low.sum()),
            "rms10": float(np.sqrt((e[low] ** 2).mean())), "bias10": float(e[low].mean()), "max10": float(np.abs(e[low]).max())}
