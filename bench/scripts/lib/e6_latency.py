"""E6: merge several runs of the same config and give latency p50 / p90 / max of successful requests per burst + request kind.
Usage: python3 e6_latency.py <group>=<directory>[,<directory>...] ..."""
import re
import sys


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))]


groups = []
for arg in sys.argv[1:]:
    name, dirs = arg.split("=", 1)
    lat = {}
    for d in dirs.split(","):
        for ln in open(f"{d}/burst-req.txt"):
            m = re.match(r"req (\w+?)-(\d+)([abtu]?): ([0-9.]+)s text (\d+) chars audio (\d+) bytes(.*)", ln)
            if m and "ERROR" not in m.group(7) and (int(m.group(6)) > 0 or (m.group(3) == "t" and int(m.group(5)) > 0)):
                lat.setdefault((m.group(1), m.group(3) or "a"), []).append(float(m.group(4)))
    groups.append((name, lat))
keys = []
for _, lat in groups:
    keys += [k for k in lat if k not in keys]
print(f"{'burst':>6} {'kind':>4} " + " ".join(f"{n + ' p50/p90/max s':>22}" for n, _ in groups))
for k in keys:
    cols = [f"{pct(l[k], .5):6.1f}/{pct(l[k], .9):6.1f}/{max(l[k]):6.1f}" if k in l else f"{'-':>20}" for _, l in groups]
    print(f"{k[0]:>6} {k[1]:>4} " + " ".join(f"{c:>22}" for c in cols))
