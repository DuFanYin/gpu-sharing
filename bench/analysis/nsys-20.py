#!/usr/bin/env python3
"""nsys timelines for 20-colocation (runs with NSYS=1): whether the kernels of two engines on the same GPU overlap on the GPU, how long
the stretches are when they take turns on the GPU, how big the gaps are at each switch, and how long a kernel waits from launch to start.

Usage: python3 bench/analysis/nsys-20.py <run ID or directory> [...]
One nsys report per engine (nsys-e<i>.nsys-rep); each is exported to sqlite under local:nsys-cache/<id>/ (run directories are read-only).
The times in the two reports are each relative to their own session start; we convert them to absolute time with the UTC ns in TARGET_INFO_SESSION_START_TIME to align them.

Definitions:
- busy: union of an engine's kernel intervals. overlap: intersection of the two engines' busy sets; it should be near 0 under default time-slicing and clearly above 0 under MPS.
- run: a stretch of the merged timeline in which only one engine has kernels running; a kernel from the other engine starts a new run.
  Gaps of the engine's own are allowed inside a run. The distribution of run lengths is the granularity of "taking turns on the GPU".
- switch gap: end of the last kernel of one run -> start of the first kernel of the next run.
- launch latency: start of a CUDA API call (cudaLaunchKernel / cudaGraphLaunch ...) -> start of its first kernel.
  Under time-slicing this includes waiting while the other engine holds the GPU.
"""

import sqlite3
import subprocess
import sys
from pathlib import Path
from statistics import mean
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import LOCAL, run_dir  # noqa: E402

LONG = 500_000  # ns; under this load the p99 of a normal kernel is under 100 µs; kernels over 500 µs are treated as having been switched out and suspended (see below)


def export(rep: Path) -> Path:
    out = LOCAL / "nsys-cache" / rep.parent.name / (rep.stem + ".sqlite")
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["nsys", "export", "--type", "sqlite", "--force-overwrite", "true", "-o", str(out), str(rep)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out


def load(rep: Path):
    """-> (kernels [(abs_start, abs_end)] sorted by start, launch latencies [ns])"""
    c = sqlite3.connect(export(rep))
    t0 = c.execute("select utcEpochNs from TARGET_INFO_SESSION_START_TIME").fetchone()[0]
    ks = c.execute("select start, end, correlationId, globalPid from CUPTI_ACTIVITY_KIND_KERNEL order by start").fetchall()
    first = {}
    for s, _, corr, pid in ks:
        first.setdefault((pid, corr), s)
    lat = []
    tables = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
    if "CUPTI_ACTIVITY_KIND_RUNTIME" in tables:
        for s, corr, tid in c.execute("select start, correlationId, globalTid from CUPTI_ACTIVITY_KIND_RUNTIME"):
            pid = tid >> 24 << 24  # the high bits of globalTid are the globalPid (nsys encoding: the low 24 bits are the tid)
            k = first.get((pid, corr))
            if k is not None and k >= s:
                lat.append(k - s)
    return [(t0 + s, t0 + e) for s, e, _, _ in ks], lat


def union(iv):
    out = []
    for s, e in iv:
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def clip(iv, lo, hi):
    return [(max(s, lo), min(e, hi)) for s, e in iv if e > lo and s < hi]


def total(iv):
    return sum(e - s for s, e in iv)


def intersect(a, b):
    i = j = 0
    out = 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if hi > lo:
            out += hi - lo
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))] if v else float("nan")


def dist(v, unit=1e3, f="{:.2f}"):  # ns -> µs (default)
    if not v:
        return "-"
    return (f"n={len(v)} p10 {f.format(pct(v, .1) / unit)} p50 {f.format(pct(v, .5) / unit)} "
            f"p90 {f.format(pct(v, .9) / unit)} p99 {f.format(pct(v, .99) / unit)} mean {f.format(mean(v) / unit)}")


def analyze(run: Path) -> None:
    reps = sorted(run.glob("nsys-e[0-9].nsys-rep"))
    print(f"\n## {run.name}")
    if len(reps) < 2:
        print(f"only {len(reps)} report(s), skipping")
        return
    data = {r.stem.removeprefix("nsys-"): load(r) for r in reps}
    names = list(data)
    lo = max(min(s for s, _ in data[n][0]) for n in names)
    hi = min(max(e for _, e in data[n][0]) for n in names)
    win = hi - lo
    print(f"common window {win / 1e6:.1f} ms")
    busy = {n: union(clip(data[n][0], lo, hi)) for n in names}
    for n in names:
        ks = clip(data[n][0], lo, hi)
        print(f"- {n}: {len(ks)} kernels, busy {total(busy[n]) / win:.1%}, "
              f"kernel duration (µs) {dist([e - s for s, e in ks])}")
    a, b = names[:2]
    # 1. By kernel start time: merge and sort the kernel start events of both engines; consecutive starts from the same engine form one segment.
    #    Under time-slicing each segment is about one time slice long and segment count ≈ window / time slice; under real concurrency (MPS) the start events of the two sides interleave finely and segments are short.
    #    Segment length = first start of this segment -> first start of the next segment.
    ev = sorted([(s, n) for n in (a, b) for s, _ in clip(data[n][0], lo, hi)])
    runs = []   # [engine, first start, kernel count]
    for s, n in ev:
        if runs and runs[-1][0] == n:
            runs[-1][2] += 1
        else:
            runs.append([n, s, 1])
    print(f"- segments by start time: {len(runs)}, mean {win / len(runs) / 1e3:.1f} µs per segment")
    for n in (a, b):
        span = [runs[i + 1][1] - runs[i][1] for i in range(1, len(runs) - 1) if runs[i][0] == n]
        cnt = [runs[i][2] for i in range(1, len(runs) - 1) if runs[i][0] == n]
        print(f"  - {n} segment length (ms): {dist(span, 1e6, '{:.3f}')}")
        print(f"  - {n} kernels per segment: {dist(cnt, 1, '{:.0f}')}")
    # 2. Stretched kernels: a kernel still running when the time slice expires is switched out, and the end time CUPTI records includes the time it is
    #    suspended waiting for the other side's time slice. So under time-slicing, overlapping kernel intervals do not mean concurrency; the number of stretched kernels should be ≈ the segment count (one per switch).
    for n in (a, b):
        long_ = [e - s for s, e in clip(data[n][0], lo, hi) if e - s > LONG]
        print(f"- {n} kernels over {LONG / 1e3:.0f} µs: {len(long_)}, duration (ms) {dist(long_, 1e6, '{:.3f}')}")
    # 3. Raw kernel intervals (including suspended time, see above)
    ov = intersect(busy[a], busy[b])
    both = union(sorted(busy[a] + busy[b]))
    print(f"- kernel interval overlap (includes time suspended after being switched out; under time-slicing this does not mean concurrency): {ov / win:.1%}; "
          f"at least one side has a kernel interval: {total(both) / win:.1%}")
    # 4. Sum of kernel durations (excluding stretched ones) / window: an estimate of the share of time each engine is really executing
    for n in (a, b):
        work = sum(e - s for s, e in clip(data[n][0], lo, hi) if e - s <= LONG)
        print(f"- {n} sum of kernel durations (excluding >{LONG / 1e3:.0f} µs) / window: {work / win:.1%}")
    for n in names:
        print(f"- {n} launch latency (API call -> first kernel start, µs; includes host-side queuing ahead of time): {dist(data[n][1])}")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        analyze(run_dir(arg))
