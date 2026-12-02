"""Split the Poisson phase into four quarters by arrival order (request number = arrival order) and give the median time to first token / first audio of each, to see whether queuing builds up over time.
Usage: python3 e7_quartile.py <run directory>... (needs burst-req.txt; only phases whose name starts with P)"""
import os
import re
import sys

REQ = re.compile(r"req (P\w+?)-(\d+)([abtu]?): ([0-9.]+)s .*?(ERROR)?.*?(?:ttft ([0-9.]+))?(?: ttfa ([0-9.]+))?$")


def med(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else float("nan")


for d in sys.argv[1:]:
    recs = {}
    for ln in open(os.path.join(d, "burst-req.txt")):
        m = REQ.match(ln.strip())
        if m:
            ttft = re.search(r"ttft ([0-9.]+)", ln)
            ttfa = re.search(r"ttfa ([0-9.]+)", ln)
            recs.setdefault(m.group(1), []).append((int(m.group(2)), "ERROR" in ln,
                                                    float(ttft.group(1)) if ttft else None, float(ttfa.group(1)) if ttfa else None))
    for phase, v in sorted(recs.items()):
        v.sort()
        n = len(v)
        cells = []
        for k in range(4):
            part = v[k * n // 4:(k + 1) * n // 4]
            tf = [x[2] for x in part if x[2] is not None and not x[1]]
            ta = [x[3] for x in part if x[3] is not None and not x[1]]
            cells.append(f"Q{k + 1} ttft {med(tf):5.2f} ttfa {med(ta):5.2f}")
        fails = sum(1 for x in v if x[1])
        print(f"{os.path.basename(d)[-12:]:12s} {phase:10s} n={n:3d} fail={fails} | " + " | ".join(cells))
