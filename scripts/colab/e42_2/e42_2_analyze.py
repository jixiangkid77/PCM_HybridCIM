"""Analysis of E42.2: the decisions F to I of e42_2_plan.py from the ten new seeds, and the fifteen seeds together.

  python e42_2_analyze.py --resnet NEW_R.jsonl --densenet NEW_D.jsonl --e421-resnet R.jsonl --e421-densenet D.jsonl --e40 E40.jsonl --out DIR
"""
import argparse
import json
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.path.isdir(os.path.join(HERE, "..", "e42_1")):
    sys.path.insert(1, os.path.join(HERE, "..", "e42_1"))
import e42_2_plan as PL                       # noqa: E402
import e42_1_analyze as A                     # noqa: E402
import e22_io as IO                           # noqa: E402
import e32_analyze as A32                     # noqa: E402

TEXT = []


def say(s=""):
    print(s)
    TEXT.append(s)


def table(paths, seeds):
    rows = [r for p in paths if p and os.path.exists(p) for r in IO.load_rows(p)]
    return A32.Cells([r for r in rows if r.get("kind") == "eval" and r["readout"] == "ideal" and r.get("part") != "bridge" and r["seed"] in seeds])


def main():
    ap = argparse.ArgumentParser()
    for n in ("resnet", "densenet", "e421-resnet", "e421-densenet", "e40"):
        ap.add_argument("--" + n, default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    old, new, res = tuple(range(100, 105)), PL.SEEDS, {}
    say("E42.2: spread 0.03 after 10^6 s; ten new seeds, and together with the five of E40 and E42.1")
    for net, f, before in (("resnet50", a.resnet, (a.e421_resnet, a.e40)), ("densenet121", a.densenet, (a.e421_densenet,))):
        tabs = {"new seeds": table((f,), new), "all seeds": table((f, *before), old + new)}
        if not tabs["new seeds"].by:
            continue
        say(f"\n{net}")
        for al in PL.MORE[net]:
            res[f"{net} {al}"] = {}
            for tag, t in tabs.items():
                x = A.losses(t, (al,), (PL.MODEL,))
                if x:
                    res[f"{net} {al}"][tag] = [x[0]["loss"], x[0]["se"], x[0]["n"]]
            v = res[f"{net} {al}"]
            say(f"  {al:5s} loss " + ", ".join(f"{k} {m:.2f} +- {s:.2f} ({n})" for k, (m, s, n) in v.items()) + f"; predicted {PL.predicted(net, al):.2f}")
        for name, x, z in ((("F", "hr5", "la5"), ("G5", "hr5", "gm5"), ("G10", "hr10", "gm10")) if net == "resnet50" else (("H", "hr10", "gm10"),)):
            for tag, t in tabs.items():
                c = A.compare(t, x, t, z, (PL.MODEL,))
                if c:
                    m, lo, hi, w = c[0]
                    res[f"{name} {tag}"] = [m, lo, hi, w]
                    say(f"  {name}  {x} - {z}, {tag}: {m:+.2f} [{lo:+.2f}, {hi:+.2f}] {w}")
    done = {n: all(res.get(f"{n} {x}", {}).get("new seeds", (0, 0, 0))[2] == len(new) for x in al) for n, al in PL.MORE.items()}
    say()
    for n, ok in done.items():
        if not ok:
            say(f"{n}: not all ten new seeds are finished, no decision yet")
    if done["resnet50"]:
        say("F  half of the reads are " + ("enough" if res["F new seeds"][3] == "equal" else "not shown to be enough") + " at 5 % and the largest spread")
        for b in ("5", "10"):
            say(f"G  hr{b} is " + ("better" if res[f"G{b} new seeds"][1] > 0 else "not shown to be better") + f" than gm{b} on ResNet-50")
        e = [abs(res[f"resnet50 {x}"]["new seeds"][0] - PL.predicted("resnet50", x)) for x in PL.MORE["resnet50"] if "new seeds" in res[f"resnet50 {x}"]]
        say(f"I  largest error of the law {max(e):.2f} points: {'holds' if len(e) == len(PL.MORE['resnet50']) and max(e) <= 1 else 'does not hold'}")
    if done["densenet121"]:
        say("H  hr10 is " + ("better than gm10" if res["H new seeds"][1] > 0 else "not shown to be better than gm10") + " on DenseNet-121")
    open(os.path.join(a.out, "e42_2_summary.txt"), "w").write("\n".join(TEXT) + "\n")
    json.dump(res, open(os.path.join(a.out, "e42_2_summary.json"), "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
