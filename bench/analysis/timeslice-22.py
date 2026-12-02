#!/usr/bin/env python3
"""Analysis of 22-timeslice: in each cell, how long each process stays on the GPU at a stretch (time slice), how long the whole GPU sits empty (switch overhead), and the share of time each process gets.

Usage: python3 bench/analysis/timeslice-22.py <run ID or directory>

Definitions (all times come from the GPU global timer, so processes can be compared directly):
- A process is "off the GPU" = the gaps it recorded (two consecutive timer reads > 3 µs apart) ∪ intervals > 3 µs between two adjacent short kernels.
- On-GPU runs = its run interval minus the off-GPU parts. Only the common window in which all processes are running counts.
- Time slice = run length; switch gap = time in the common window when no process is on the GPU, divided by the number of switches.
"""

import sys
from pathlib import Path
from statistics import mean
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import run_dir  # noqa: E402

GAP = 3000


def load(f: Path):
    run, gaps, ks = None, [], []
    for line in f.read_text().split("\n"):
        p = line.split()
        if not p:
            continue
        a, b = int(p[1]), int(p[2])
        if p[0] == "run":
            run = (a, b)
        elif p[0] == "gap":
            gaps.append((a, b))
        elif p[0] == "k":
            ks.append((a, b))
    off = list(gaps)
    ks.sort()
    for (_, e), (s, _) in zip(ks, ks[1:]):
        if s - e > GAP:
            off.append((e, s))
    off.sort()
    on, t = [], run[0]
    for s, e in off:
        if s > t:
            on.append((t, s))
        t = max(t, e)
    if run[1] > t:
        on.append((t, run[1]))
    return run, on


def clip(iv, lo, hi):
    return [(max(s, lo), min(e, hi)) for s, e in iv if e > lo and s < hi]


def union(iv):
    out = []
    for s, e in sorted(iv):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))]


def dist(v):
    if not v:
        return "-"
    return f"n={len(v)} p10 {pct(v, .1) / 1e3:.0f} p50 {pct(v, .5) / 1e3:.0f} p90 {pct(v, .9) / 1e3:.0f} mean {mean(v) / 1e3:.0f}"


def case(d: Path):
    files = sorted(d.glob("p[0-9].txt"))
    data = [load(f) for f in files]
    lo = max(r[0] for r, _ in data)
    hi = min(r[1] for r, _ in data)
    win = hi - lo
    print(f"\n### {d.name}: {len(files)} processes, common window {win / 1e6:.0f} ms")
    for f in sorted(d.glob("rmtrace-p*.log")):
        for line in f.read_text().split("\n"):
            if "0xa06c0103" in line:
                print(f"- {f.stem}: {line.split('params=')[1].split(' ', 1)[1]}")
    ons = [clip(on, lo, hi) for _, on in data]
    for f, on in zip(files, ons):
        inner = on[1:-1]  # drop the first and last runs, which the window cuts off
        print(f"- {f.stem}: on the GPU {sum(e - s for s, e in on) / win:.1%}; runs (µs) {dist([e - s for s, e in inner])}")
    if len(files) > 1:
        alls = union([iv for on in ons for iv in on])
        idle = win - sum(e - s for s, e in alls)
        nsw = sum(len(on) for on in ons) - 1
        print(f"- whole GPU idle: {idle / win:.2%}, {nsw} switches, mean {idle / max(nsw, 1) / 1e3:.0f} µs each")
        # distribution of the gap at each switch: merge all runs by start time, take the gap between adjacent runs (of different processes)
        segs = sorted((s, e, i) for i, on in enumerate(ons) for s, e in on)
        sw = [s2 - e1 for (_, e1, i1), (s2, _, i2) in zip(segs, segs[1:]) if i1 != i2 and s2 >= e1]
        ov = sum(1 for (_, e1, i1), (s2, _, i2) in zip(segs, segs[1:]) if i1 != i2 and s2 < e1)
        print(f"- switch gap (µs) {dist(sw)}; adjacent runs overlapping {ov} times")


if __name__ == "__main__":
    run = run_dir(sys.argv[1])
    print(f"## {run.name}")
    for d in sorted(p for p in run.iterdir() if p.is_dir() and list(p.glob("p0.txt"))):
        case(d)
