#!/usr/bin/env python3
"""One image of every class of ImageNet-V2 (matched frequency), resized and cropped as for ImageNet, into work_e42/v2_1000.npz. The
archive is streamed and only the crops are kept. None of these images is in the ImageNet validation set on which I measure accuracy.

usage: python3 scripts/e42/e42_images.py
"""
import io
import os
import tarfile
import urllib.request

import numpy as np
from PIL import Image

import e42_common as C

URL = "https://huggingface.co/datasets/vaishaal/ImageNetV2/resolve/main/imagenetv2-matched-frequency.tar.gz"


def crop(raw):
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = im.size
    s = 256 / min(w, h)
    im = im.resize((max(256, round(w * s)), max(256, round(h * s))), Image.BILINEAR)
    w, h = im.size
    left, top = (w - 224) // 2, (h - 224) // 2
    return np.asarray(im.crop((left, top, left + 224, top + 224)), dtype=np.uint8)


def main():
    out = {}
    with urllib.request.urlopen(URL, timeout=60) as r, tarfile.open(fileobj=r, mode="r|*") as t:
        for m in t:
            p = m.name.split("/")
            if not m.isfile() or not p[-1].lower().endswith((".jpeg", ".jpg")) or not p[-2].isdigit() or int(p[-2]) in out or m.size > 2e7:
                continue
            out[int(p[-2])] = crop(t.extractfile(m).read())
            if len(out) == 1000:
                break
    k = sorted(out)
    os.makedirs(C.WORK, exist_ok=True)
    np.savez(os.path.join(C.WORK, "v2_1000.npz"), x=np.stack([out[c] for c in k]), y=np.array(k))
    print(len(k), "images")


if __name__ == "__main__":
    main()
