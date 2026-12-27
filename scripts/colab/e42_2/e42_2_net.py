"""E42.2: the cells of e42_2_plan with the driver, masks and networks of E42.1 (e42_1_net.py).

  python e42_2_net.py --net resnet50 --parts check,more --val-root DIR --out RESNET.jsonl
  python e42_2_net.py --net densenet121 --parts more_dense --val-root DIR --out DENSENET.jsonl
  python e42_2_net.py --net NET --selftest --val-root DIR --out SELFTEST.json
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.path.isdir(os.path.join(HERE, "..", "e42_1")):
    sys.path.insert(1, os.path.join(HERE, "..", "e42_1"))
import e42_1_net as N          # noqa: E402
import e42_2_plan as PL        # noqa: E402

SHA = N.code_sha


def code_sha():
    out = SHA()
    for name in ("e42_2_plan.py", "e42_2_net.py"):
        with open(os.path.join(HERE, name), "rb") as f:
            out[name] = hashlib.sha256(f.read()).hexdigest()
    return out


def check_meta(path, meta):
    model = "random weights (code check)" if N.NET["random"] else f"torchvision {N.NET['name']} IMAGENET1K_V1"
    return N.CHECK(path, dict(meta, script="e42_2_net", model=model))


N.PL = N.B.PL = PL
N.B.code_sha, N.B.IO.check_meta = code_sha, check_meta

if __name__ == "__main__":
    N.main()
