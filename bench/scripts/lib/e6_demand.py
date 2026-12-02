"""How long demands stay posted ("Reclaim waits"): runs of demand > 0 in the controller state events ("s", one every 0.1 s); per stage, the count, median, p90 and longest.
Differs from "demand wait" in e6_events.py: that one runs from posting to this stage's next grow, so it comes out long when the demand is withdrawn or met some other way.
Usage: python3 e6_demand.py <run directory>... (needs elastic/*.jsonl)"""
import glob
import json
import os
import sys


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1) + .5))] if xs else float("nan")


for d in sys.argv[1:]:
    for st in ("talker", "thinker"):
        for p in glob.glob(os.path.join(d, "elastic", st + "-*.jsonl")):
            ss = [e for e in (json.loads(ln) for ln in open(p)) if e.get("event") == "s"]
            ep, t0 = [], None
            for e in ss:
                if e["demand"] > 0 and t0 is None:
                    t0 = e["t"]
                elif e["demand"] == 0 and t0 is not None:
                    ep.append(e["t"] - t0)
                    t0 = None
            print(f"{os.path.basename(d)[-12:]:12s} {st:8s} n={len(ep):3d} p50={q(ep, .5):6.2f} p90={q(ep, .9):6.2f} max={max(ep, default=0):6.1f} s")
