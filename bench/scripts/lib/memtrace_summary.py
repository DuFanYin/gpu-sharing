"""Summarize lib/memtrace samples: baseline and peak allocated / reserved for each process, and
"sum of per-process peaks" vs "peak of the total at the same moment"; the first is what a static split must reserve, the second is what one shared pool actually needs.
Usage: python3 memtrace_summary.py <run>/memtrace [bursts.txt]"""
import csv
import glob
import os
import sys

GiB = 1 << 30
d = sys.argv[1]
procs = {}
for path in glob.glob(os.path.join(d, "*.csv")):
    with open(path) as f:
        name = f.readline().lstrip("# ").strip().split("/")[-1]
        lines = f.read().splitlines()
    for ln in lines:
        if ln.startswith("# name "):
            name = ln[len("# name "):].replace("StageEngineCoreProc_", "").replace("_replica0_DP0", "")
    name += ":" + os.path.basename(path)[:-4]
    rows = list(csv.DictReader([ln for ln in lines if not ln.startswith("#")]))
    if len(rows) < 5 or max(int(r["reserved"]) for r in rows) == 0:
        continue
    pts = []
    for r in rows:
        a = int(r["allocated"]); res = int(r["reserved"])
        pk = int(r["peak"]) if r["peak"] else a
        kv = r.get("kv_usage") or ""
        pts.append((float(r["t"]), a, res, max(pk, a), float(kv) if kv else None))
    procs[name] = pts
ready_t = None
rp = os.path.join(d, "ready")
if os.path.exists(rp):
    ready_t = os.path.getmtime(rp)
print(f"{'process':40s} {'base alloc':>10s} {'max alloc':>10s} {'max peak':>9s} {'max reserved':>12s} {'KV max':>7s} {'KV mean':>7s}  (GiB, after ready)")
series = {}
for name, pts in sorted(procs.items()):
    after = [p for p in pts if ready_t is None or p[0] >= ready_t]
    if not after:
        continue
    base = after[0][1]
    kvs = [p[4] for p in after if p[4] is not None]
    kvtxt = f"{max(kvs):7.3f} {sum(kvs)/len(kvs):7.3f}" if kvs else f"{'-':>7s} {'-':>7s}"
    print(f"{name[:40]:40s} {base/GiB:10.2f} {max(p[1] for p in after)/GiB:10.2f} {max(p[3] for p in after)/GiB:9.2f} {max(p[2] for p in after)/GiB:12.2f} {kvtxt}")
    series[name] = after
# bucket into 0.1 s bins to align the processes
if len(series) >= 2:
    t0 = max(s[0][0] for s in series.values()); t1 = min(s[-1][0] for s in series.values())
    B = 0.1; nb = int((t1 - t0) / B)
    tot = [0.0] * nb; per = {}
    for name, s in series.items():
        arr = [0] * nb
        for t, a, res, pk, _kv in s:
            i = int((t - t0) / B)
            if 0 <= i < nb:
                arr[i] = max(arr[i], pk)
        # empty buckets keep the previous value
        for i in range(1, nb):
            if arr[i] == 0:
                arr[i] = arr[i - 1]
        per[name] = arr
        for i in range(nb):
            tot[i] += arr[i]
    sum_of_peaks = sum(max(a) for a in per.values())
    peak_of_sum = max(tot)
    print(f"\nsum of per-process peaks {sum_of_peaks/GiB:.2f} GiB; peak of the total at the same moment {peak_of_sum/GiB:.2f} GiB; difference {(sum_of_peaks-peak_of_sum)/GiB:.2f} GiB")
    # only the "dynamic part" (peak minus baseline)
    dyn_sum = sum(max(a) - min(a) for a in per.values())
    base_sum = sum(min(a) for a in per.values())
    print(f"dynamic part (peak minus minimum): sum over processes {dyn_sum/GiB:.2f} GiB; total at the same moment {(peak_of_sum-base_sum)/GiB:.2f} GiB")
    if len(sys.argv) > 2:
        for line in open(sys.argv[2]):
            ts, kind, c = line.split()
            print(f"  {kind:5s} {c:>3s} at +{float(ts)-t0:7.1f} s")
