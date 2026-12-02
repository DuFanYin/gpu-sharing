"""E6 summary: merge several runs of the same config and give, per burst, the success count (total) and the whole-burst time (min–max).
Usage: python3 e6_table.py <group>=<local run directory>[,<directory>...] ...
Example: python3 e6_table.py S3=dirA,dirB E=dirC,dirD"""
import os
import re
import sys


def load(d):
    bursts = [ln.split() for ln in open(os.path.join(d, "bursts.txt"))]
    spans = {bursts[i][2]: float(bursts[i + 1][0]) - float(bursts[i][0]) for i in range(0, len(bursts) - 1, 2)}
    ok, tot = {}, {}
    for ln in open(os.path.join(d, "burst-req.txt")):
        m = re.match(r"req (\w+?)-(\d+)([abtu]?): ([0-9.]+)s text (\d+) chars audio (\d+) bytes(.*)", ln)
        tok = ln.split("-")[0][4:]
        tot[tok] = tot.get(tok, 0) + 1
        if m and "ERROR" not in m.group(7) and (int(m.group(6)) > 0 or (m.group(3) == "t" and int(m.group(5)) > 0)):
            ok[tok] = ok.get(tok, 0) + 1
    return spans, ok, tot


groups = []
for arg in sys.argv[1:]:
    name, dirs = arg.split("=", 1)
    groups.append((name, [load(d) for d in dirs.split(",")]))
toks = []
for _, runs in groups:
    for spans, _, _ in runs:
        toks += [t for t in spans if t not in toks]
print(f"{'burst':>6} " + " ".join(f"{name + ' ok':>12} {name + ' time s':>14}" for name, _ in groups))
for t in toks:
    cols = []
    for _, runs in groups:
        ok = sum(r[1].get(t, 0) for r in runs)
        tot = sum(r[2].get(t, 0) for r in runs)
        # bursts after the server died: the whole-burst time is meaningless
        walls = [r[0][t] for r in runs if t in r[0] and r[1].get(t, 0) > 0]
        w = f"{min(walls):.0f}–{max(walls):.0f}" if walls else "-"
        cols.append(f"{ok:>5}/{tot:<6} {w:>14}")
    print(f"{t:>6} " + " ".join(cols))
