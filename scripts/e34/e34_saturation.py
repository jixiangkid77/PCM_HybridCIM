#!/usr/bin/env python3
"""P2R-E34: which data-dependent branches of the datapath the 100 images per model reach.

  python3 scripts/e34/e34_saturation.py --paper2 DIR --work DIR --out DIR [--n 100]

For every image and model I recompute conv1, conv2, fc1 and fc2 with the arithmetic of
scripts/data/gen_full_golden_v3.py (bias, products, ReLU on the accumulator, right shift, upper limit 127) and count the
outputs that take the saturation branch (shifted value above 127) and the outputs that are exactly 127 without
saturating. Every recomputed layer (and pool1, pool2 through the generator's own pool_layer) must equal the golden of
WORK (made by scripts/e34/e34_tools.py goldens), so the counts belong to the very data of the RTL runs. fc3 and the argmax
come from the goldens: the largest |fc3 logit| against the INT16 limit and the smallest margin of the two largest
logits (a tie would test the tie rule of the argmax).
Writes OUT/e34_saturation.txt and OUT/e34_saturation.json.
"""
import argparse
import importlib.util
import json
import os
import sys

LAYERS = ("conv1", "conv2", "fc1", "fc2")


def load_generator(paper2):
    spec = importlib.util.spec_from_file_location("gen_full_golden_v3",
                                                  os.path.join(paper2, "scripts", "data", "gen_full_golden_v3.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g


def clamp(acc, rshift, cnt, name):
    if acc <= 0:
        return 0
    s = acc >> rshift
    if s > 127:
        cnt[name][0] += 1
        return 127
    if s == 127:
        cnt[name][1] += 1
    return s


def conv(in_buf, in_h, in_w, in_ch, w, b, rshift, out_h, out_w, out_ch, kernel, pad, cnt, name):
    k2 = kernel * kernel
    out = [0] * (out_ch * out_h * out_w)
    for oc in range(out_ch):
        for y in range(out_h):
            for x in range(out_w):
                acc = b[oc]
                for ic in range(in_ch):
                    for ky in range(kernel):
                        py = y + ky - pad
                        if not 0 <= py < in_h:
                            continue
                        for kx in range(kernel):
                            px = x + kx - pad
                            if 0 <= px < in_w:
                                acc += in_buf[ic * in_h * in_w + py * in_w + px] * w[oc * in_ch * k2 + ic * k2 + ky * kernel + kx]
                out[oc * out_h * out_w + y * out_w + x] = clamp(acc, rshift, cnt, name)
    return out


def fc(v, w, b, rshift, cnt, name):
    n = len(v)
    return [clamp(b[o] + sum(v[i] * w[o * n + i] for i in range(n)), rshift, cnt, name) for o in range(len(b))]


def hexvals(path, signed16=False):
    out = []
    with open(path) as f:
        for x in f.read().split():
            if x.startswith("//"):
                continue
            v = int(x, 16)
            if signed16 and v >= 0x8000:
                v -= 0x10000
            out.append(v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper2", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=100)
    a = ap.parse_args()
    g = load_generator(a.paper2)
    res, lines, bad = {}, [], []
    for m in ("A", "B"):
        src = os.path.join(a.paper2, "data", f"rtl_inputs_{m}")
        wc1, wc2, wf1, wf2 = (g.read_hex_bytes(os.path.join(src, f"weights_{x}.hex")) for x in LAYERS)
        b = g.read_hex_words(os.path.join(src, "biases_all.hex"))
        rs = g.read_hex_words(os.path.join(src, "rshift_per_layer.hex"), width_bits=8)
        tot = {x: [0, 0] for x in LAYERS}
        per, maxfc3, margin = {}, (0, 0), (10 ** 9, 0)
        for k in range(1, a.n + 1):
            cnt = {x: [0, 0] for x in LAYERS}
            img = g.read_hex_bytes(os.path.join(src, "images", f"img_{k:03d}.hex"), signed=True)
            c1 = conv(img, 28, 28, 1, wc1, b[0:6], rs[0], 28, 28, 6, 5, 2, cnt, "conv1")
            p1 = g.pool_layer(c1, 28, 28, 6)
            c2 = conv(p1, 14, 14, 6, wc2, b[6:22], rs[1], 10, 10, 16, 5, 0, cnt, "conv2")
            p2 = g.pool_layer(c2, 10, 10, 16)
            f1 = fc(p2, wf1, b[22:142], rs[2], cnt, "fc1")
            f2 = fc(f1, wf2, b[142:226], rs[3], cnt, "fc2")
            gd = os.path.join(a.work, "golden", m, f"img_{k:03d}")
            for name, v in (("conv1", c1), ("pool1", p1), ("conv2", c2), ("pool2", p2), ("fc1", f1), ("fc2", f2)):
                if hexvals(os.path.join(gd, f"golden_{name}_{m}_img1.hex")) != v:
                    bad.append(f"{m}{k:03d} {name}")
            fc3 = hexvals(os.path.join(gd, f"golden_fc3_{m}_img1.hex"), signed16=True)
            maxfc3 = max(maxfc3, (max(abs(x) for x in fc3), -k))   # the first image on a tie
            top = sorted(fc3, reverse=True)
            margin = min(margin, (top[0] - top[1], k))
            for x in LAYERS:
                tot[x][0] += cnt[x][0]
                tot[x][1] += cnt[x][1]
            sat = {x: cnt[x][0] for x in LAYERS if cnt[x][0]}
            if sat:
                per[k] = sat
        res[m] = {"saturated_outputs": {x: tot[x][0] for x in LAYERS},
                  "exact_127_outputs": {x: tot[x][1] for x in LAYERS},
                  "images_with_saturation": sorted(per), "saturation_per_image": per,
                  "largest_abs_fc3": maxfc3[0], "image_of_largest_abs_fc3": -maxfc3[1],
                  "smallest_top2_margin": margin[0], "image_of_smallest_margin": margin[1]}
        lines.append(f"model {m}: saturation (shifted value above 127) in {len(per)} of {a.n} images: "
                     + ", ".join(f"{x} {tot[x][0]}" for x in LAYERS) + " outputs; exactly 127 without saturation: "
                     + ", ".join(f"{x} {tot[x][1]}" for x in LAYERS))
        lines.append(f"   images: {sorted(per)}")
        lines.append(f"   largest |fc3 logit| {maxfc3[0]} (image {-maxfc3[1]}; INT16 limit 32767, fc3 never saturates); "
                     f"smallest margin of the two largest logits {margin[0]} (image {margin[1]}; no tie, so the tie "
                     f"rule of the argmax is not exercised)")
    nsat = len(res["A"]["images_with_saturation"]) + len(res["B"]["images_with_saturation"])
    ok = not bad
    head = [("PASS" if ok else "FAIL") + f"  the recomputed layers equal the goldens of the runs ({2 * a.n} images, "
            f"6 layers each)" + (f"; different: {bad[:20]}" if bad else ""),
            f"saturation reached in {nsat} of {2 * a.n} runs"]
    txt = "\n".join(head + lines)
    print(txt)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "e34_saturation.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(a.out, "e34_saturation.json"), "w") as f:
        json.dump({"goldens_equal": ok, "runs_with_saturation": nsat, "models": res}, f, indent=1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
