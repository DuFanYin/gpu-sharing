"""Rebuild the whole-GPU memory ledger of one elastic run (one bin every 0.5 s):
torch: allocated (in use), peak (peak per period), reserved (including cache) of each process; KV: committed (mapped) and in-use (used × bytes per block) of each stage.
Outputs per burst: peak required = Σ torch peak + Σ KV used; peak occupied = Σ reserved + Σ KV mapped; and the nvidia-smi peak."""
import csv, glob, json, os, sys
d = sys.argv[1]; G = 1 << 30
b = [l.split() for l in open(f"{d}/bursts.txt")]
spans = [(b[i][2], float(b[i][0]), float(b[i + 1][0])) for i in range(0, len(b) - 1, 2)]
t0, t1 = spans[0][1] - 5, spans[-1][2] + 5
B = 0.5; nb = int((t1 - t0) / B) + 1
def grid(): return [None] * nb
procs = {}
for f in glob.glob(f"{d}/memtrace/*.csv"):
    L = open(f).read().splitlines(); name = L[0]
    for l in L:
        if l.startswith("# name "): name = l[7:]
    if "stage" not in name: continue
    st = name.split("_")[1]
    rows = list(csv.DictReader([l for l in L if not l.startswith("#")]))
    a, p, r = grid(), grid(), grid()
    for x in rows:
        i = int((float(x["t"]) - t0) / B)
        if 0 <= i < nb:
            al = int(x["allocated"]); pk = int(x["peak"]) if x["peak"] else al; rs = int(x["reserved"])
            a[i] = max(a[i] or 0, al); p[i] = max(p[i] or 0, pk); r[i] = max(r[i] or 0, rs)
    procs[st] = (a, p, r)
kv = {}
bpb = {"stage0": 1572864, "stage1": 327680}
for f in glob.glob(f"{d}/elastic/*.jsonl"):
    nm = os.path.basename(f).rsplit("-", 1)[0]
    st = {"thinker": "stage0", "talker": "stage1"}.get(nm)
    if not st: continue
    m, u = grid(), grid()
    for l in open(f):
        x = json.loads(l)
        if x.get("event") != "s": continue
        i = int((x["t"] - t0) / B)
        if 0 <= i < nb:
            m[i] = max(m[i] or 0, x["mapped_gib"] * G); u[i] = max(u[i] or 0, x["used"] * bpb[st])
    kv[st] = (m, u)
def ffill(arr):
    last = 0
    for i in range(nb):
        if arr[i] is None: arr[i] = last
        last = arr[i]
for st in procs: [ffill(x) for x in procs[st]]
for st in kv: [ffill(x) for x in kv[st]]
smi = grid()
for l in open(f"{d}/mem-trace.txt"):
    t, v = l.split(); i = int((float(t) - t0) / B)
    if 0 <= i < nb: smi[i] = max(smi[i] or 0, int(v) * (1 << 20))
ffill(smi)
print(f"{'burst':>6} {'req peak':>8} {'= torch peak':>14} {'+KV used':>8} {'occ peak':>8} {'smi peak':>8}  per stage at the peak (torch peak / KV used)")
for tok, a_, z in spans:
    i0, i1 = int((a_ - t0) / B), int((z - t0) / B)
    best = None
    for i in range(i0, i1 + 1):
        tp = sum(procs[s][1][i] for s in procs); ku = sum(kv[s][1][i] for s in kv)
        occ = sum(procs[s][2][i] for s in procs) + sum(kv[s][0][i] for s in kv)
        if best is None or tp + ku > best[0]:
            best = (tp + ku, tp, ku, occ, i)
    occmax = max(sum(procs[s][2][i] for s in procs) + sum(kv[s][0][i] for s in kv) for i in range(i0, i1 + 1))
    smimax = max(smi[i] for i in range(i0, i1 + 1))
    i = best[4]
    det = " ".join(f"{s[-1]}:{procs[s][1][i]/G:.1f}/{(kv[s][1][i] if s in kv else 0)/G:.1f}" for s in sorted(procs))
    print(f"{tok:>6} {best[0]/G:8.1f} {best[1]/G:14.1f} {best[2]/G:8.1f} {occmax/G:8.1f} {smimax/G:8.1f}  {det}")
