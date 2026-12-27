#!/usr/bin/env python3
"""P2R-E41: protected weights per conversion for the placements of the drift law on ResNet-50 (hb5 to hr20 of E42.1), counted as in E40, and la10 of E40 beside them.

The number of weights in every layer comes from scripts/colab/e42_1/e42_1_frozen.json, the largest of the layer are protected.
usage: python3 scripts/e41/e41_law_stat.py        (writes reports/e42_1/e42_1_stat.json; the weights of torchvision lie in work_e42 or are loaded)
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "e42"))
import e42_common as C  # noqa: E402

net = C.network("resnet50")
imc, uses = C.arrays(net)
import e42_1_net as N  # noqa: E402
stat = json.load(open(os.path.join(C.ROOT, "reports", "e40", "e40_stat.json")))
N.NET.update(name="resnet50")
assert all(uses[p] == stat["layers"][p]["uses"] for p in imc)
out = {"rows": stat["rows"], "layers": stat["layers"], "count": {"la10": stat["count"]["la10"]}}
for a in ("gm5", "hb5", "hb10", "hb20", "hr5", "hr10", "hr20"):
    q = N.make_masks(imc, a, C.SENS)
    c = {str(K): {p: {int(i): int(v) for i, v in enumerate(np.bincount(np.add.reduceat(m, np.arange(0, m.shape[1], K), axis=1, dtype=np.int64).ravel())) if v}
                  for p, m in q.items()} for K in stat["rows"]}
    if a == "gm5":                             # counted before in E40
        assert json.loads(json.dumps(c)) == stat["count"][a]
        print("gm5 equals the count of E40")
        continue
    out["count"][a] = c
    n = {p: int(m.sum()) for p, m in q.items()}
    print(f"{a:5s} {sum(n.values())} weights, {100 * sum(n[p] * uses[p] for p in n) / sum(m.size * uses[p] for p, m in q.items()):.1f} % of the reads")
json.dump(out, open(os.path.join(C.ROOT, "reports", "e42_1", "e42_1_stat.json"), "w"))
