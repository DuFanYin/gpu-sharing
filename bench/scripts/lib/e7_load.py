"""Summary of experiment 3 (streaming load from omni_load.py): per phase × request kind, the success count, whole-phase time, and p50 / p90 of end-to-end / time to first token (TTFT) / time to first audio (TTFA).
Usage: python3 e7_load.py <group>=<run dir,run dir,...> ... (runs in one group are merged for the percentiles; whole-phase time is given per run)
Optional --csv <file>: also write a CSV (group,phase,kind,n,ok,wall_min,wall_max,e2e_p50,e2e_p90,ttft_p50,ttft_p90,ttfa_p50,ttfa_p90)"""
import csv
import os
import re
import sys

REQ = re.compile(r"req (\w+?)-(\d+)([abtu]?): ([0-9.]+)s text (\d+) chars audio (\d+) bytes(.*)")


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))] if xs else float("nan")


args = sys.argv[1:]
out_csv = None
if "--csv" in args:
    k = args.index("--csv")
    out_csv = args[k + 1]
    args = args[:k] + args[k + 2:]
rows = []
for spec in args:
    group, dirs = spec.split("=", 1)
    walls, recs = {}, {}
    for d in dirs.split(","):
        b = [ln.split() for ln in open(os.path.join(d, "bursts.txt"))]
        for i in range(0, len(b) - 1, 2):
            walls.setdefault(b[i][2], []).append(float(b[i + 1][0]) - float(b[i][0]))
        for ln in open(os.path.join(d, "burst-req.txt")):
            m = REQ.match(ln)
            if not m:
                continue
            tail = m.group(7)
            ok = "ERROR" not in tail
            ttft = re.search(r"ttft ([0-9.]+)", tail)
            ttfa = re.search(r"ttfa ([0-9.]+)", tail)
            recs.setdefault((m.group(1), m.group(3)), []).append(
                (ok, float(m.group(4)), float(ttft.group(1)) if ttft else None, float(ttfa.group(1)) if ttfa else None))
    for (phase, kind), v in sorted(recs.items()):
        good = [x for x in v if x[0]]
        e2e = [x[1] for x in good]
        tf = [x[2] for x in good if x[2] is not None]
        ta = [x[3] for x in good if x[3] is not None]
        w = walls.get(phase, [])
        rows.append([group, phase, kind, len(v), len(good), round(min(w), 1) if w else "", round(max(w), 1) if w else "",
                     round(pct(e2e, .5), 1), round(pct(e2e, .9), 1), round(pct(tf, .5), 2), round(pct(tf, .9), 2),
                     round(pct(ta, .5), 2) if ta else "", round(pct(ta, .9), 2) if ta else ""])
hdr = ["group", "phase", "kind", "n", "ok", "wall_min", "wall_max", "e2e_p50", "e2e_p90", "ttft_p50", "ttft_p90", "ttfa_p50", "ttfa_p90"]
print(" ".join(f"{h:>9s}" for h in hdr))
for r in rows:
    print(" ".join(f"{str(x):>9s}" for x in r))
if out_csv:
    with open(out_csv, "w", newline="") as f:
        csv.writer(f).writerows([hdr] + rows)
