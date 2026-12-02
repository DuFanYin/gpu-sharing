"""State of each stage during one burst (the "s" events in the controller log, one every 0.1 s): capacity, in use, running / waiting, admission reserve and expected growth.
Usage: python3 e6_burst_stages.py <burst, e.g. a64> <run directory>... (run directories need bursts.txt and elastic/*.jsonl)"""
import glob
import json
import os
import sys

burst, runs = sys.argv[1], sys.argv[2:]
GiB = 1 << 30
print(f"{'run':28s} {'stage':8s} {'cap GiB':>8s} {'used max':>9s} {'run mean':>8s} {'run max':>7s} {'wait max':>8s} "
      f"{'growth':>7s} {'reserve max':>11s} {'denials':>7s} {'t_full s':>8s}")
for d in runs:
    lines = [ln.split() for ln in open(os.path.join(d, "bursts.txt"))]
    t0 = next(float(x[0]) for x in lines if x[1] == "burst" and x[2] == burst)
    t1 = next(float(x[0]) for x in lines if x[1] == "done" and x[2] == burst)
    for path in sorted(glob.glob(os.path.join(d, "elastic", "*.jsonl"))):
        stage = os.path.basename(path).split("-")[0]
        if stage not in ("thinker", "talker"):
            continue
        bpb, ss, d0 = None, [], None
        for ln in open(path):
            e = json.loads(ln)
            if e.get("event") == "start":
                bpb = e["bpb"]
            if e.get("event") == "s" and t0 <= e["t"] <= t1:
                ss.append(e)
                if d0 is None:
                    d0 = e["admit_denials"]
        if not ss or bpb is None:
            continue
        run = [e["running"] for e in ss]
        # first time running reaches this burst's concurrency (all requests admitted)
        n = int(burst[1:])
        full = next((e["t"] - t0 for e in ss if e["running"] >= n), float("nan"))
        print(f"{os.path.basename(d)[-28:]:28s} {stage:8s} {sum(e['n'] for e in ss) / len(ss) * bpb / GiB:8.2f} "
              f"{max(e['used'] for e in ss):9d} {sum(run) / len(run):8.1f} {max(run):7d} {max(e['waiting'] for e in ss):8d} "
              f"{ss[0]['admit_growth']:7d} {max(e['admit_reserve'] for e in ss):11d} {ss[-1]['admit_denials'] - d0:7d} {full:8.1f}")
