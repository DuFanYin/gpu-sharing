"""Event stats from the elastic controller logs (mechanism numbers): map time when growing, cache-trim stalls, number of "squeezes", the interval from a demand being posted to this stage's next grow ("Reclaim waits" uses e6_demand.py instead, which counts how long a demand stays posted), and preemptions per burst.
Usage: python3 e6_events.py <run directory>... (needs bursts.txt and elastic/*.jsonl)"""
import glob
import json
import os
import sys

GiB = 1 << 30


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))] if xs else float("nan")


for d in sys.argv[1:]:
    b = [ln.split() for ln in open(os.path.join(d, "bursts.txt"))]
    spans = [(b[i][2], float(b[i][0]), float(b[i + 1][0])) for i in range(0, len(b) - 1, 2)]
    print(f"== {os.path.basename(d)}")
    for path in sorted(glob.glob(os.path.join(d, "elastic", "*.jsonl"))):
        stage = os.path.basename(path).split("-")[0]
        ev = [json.loads(ln) for ln in open(path)]
        grow = [e["map_ms"] / max(e["mapped_gib"], 1e-9) for e in ev if e.get("event") in ("grew", "restore") and e.get("mapped_gib", 0) > 0.5]
        trims = [e.get("ms") or e.get("trim_ms") for e in ev if "trim" in e.get("event", "") and (e.get("ms") or e.get("trim_ms"))]
        squeeze = sum(1 for e in ev if e.get("event") == "shrink_begin" and e.get("squeezed", 0) > 0)
        urgent = sum(1 for e in ev if e.get("event") == "shrink_begin" and e.get("reason") == "urgent")
        cancel = sum(1 for e in ev if e.get("event") == "shrink_cancelled")
        # wait from posting a demand to this stage's next grow (grew / restore)
        waits, t_dem = [], None
        for e in ev:
            if e.get("event") == "demand" and t_dem is None:
                t_dem = e["t"]
            elif e.get("event") in ("grew", "restore") and t_dem is not None:
                waits.append(e["t"] - t_dem)
                t_dem = None
        # preemptions per burst (difference of the cumulative preempted count in the state between the start and end of the burst)
        pre = {}
        st = [e for e in ev if e.get("event") == "s"]
        for name, t0, t1 in spans:
            inside = [e["preempted"] for e in st if t0 <= e["t"] <= t1 + 5]
            if inside:
                pre[name] = inside[-1] - inside[0]
        print(f"  {stage:8s} grow ms/GiB n={len(grow)} p50={q(grow, .5):.1f} min={min(grow, default=float('nan')):.1f} max={max(grow, default=float('nan')):.1f}"
              f" | trims n={len(trims)} p50={q(trims, .5):.0f} max={max(trims, default=float('nan')):.0f} ms"
              f" | urgent={urgent} squeeze={squeeze} cancelled={cancel}"
              f" | demand wait n={len(waits)} p50={q(waits, .5):.2f} p90={q(waits, .9):.2f} max={max(waits, default=float('nan')):.2f} s"
              f" | preempted {pre}")
