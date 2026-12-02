#!/usr/bin/env python3
"""Analysis of 23-pause: the effect of user-space pause / resume / preempt / time-slice changes.

Usage: python3 bench/analysis/pause-23.py <run ID or directory>

Definitions:
- Each process's spin output has two lines, one before it starts and one after it ends, "clk <globaltimer> <host before launch> <host after return>"; from these we map the GPU global timer linearly to
  host CLOCK_MONOTONIC_RAW (the two drift by about 10 µs/s; CLOCK_REALTIME is slewed by NTP and cannot be used). Command times in the rmctl log are also MONOTONIC_RAW.
- Pause: the first "off the GPU" interval > 50 ms of the target process after stop is issued. Effect latency = interval start - stop issued; resume latency = interval end - cont issued.
  If the target process happens to be switched out by time-slicing when stop is issued, the interval starts before stop and the effect latency is negative, meaning "it was already off the GPU".
- Neighbors during the pause: within the pause interval, the share of time each other process is on the GPU and its longest switch-out.
"""

import importlib.util
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import run_dir  # noqa: E402

spec = importlib.util.spec_from_file_location("ts22", Path(__file__).with_name("timeslice-22.py"))
ts22 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts22)

LONG = 50_000_000  # 50 ms


def offset(f: Path):
    """One clk line before spin starts and one after it ends: return (function mapping globaltimer -> host MONOTONIC_RAW, error in ns)."""
    pts = []
    for line in f.read_text().split("\n"):
        p = line.split()
        if p and p[0] == "clk":
            g, a, b = map(int, p[1:4])
            pts.append((g, (a + b) // 2, (b - a) // 2))
    if not pts:
        return None, None
    (g1, h1, e1), (g2, h2, e2) = pts[0], pts[-1]
    k = (h2 - h1) / (g2 - g1) if g2 != g1 else 1.0
    return (lambda g: int(h1 + (g - g1) * k)), max(e1, e2)


def cmds(f: Path):
    out = []
    for line in f.read_text().split("\n") if f.exists() else []:
        m = re.match(r"cmd (\S+(?: \S+)?) issue_ns (\d+) ret_ns (\d+) tsg (\d+) h=(\S+) id=(\d+) st=(-?\d+) r=(-?\d+)", line)
        if m:
            out.append(dict(name=m[1], t0=int(m[2]), t1=int(m[3]), tsg=int(m[4]), h=m[5], id=int(m[6]), st=int(m[7]), r=int(m[8])))
    return out


def first_per_cmd(cs):
    """When one command acts on several TSGs, group them in issue order; return (name, first issue time, last return time, [(tsg, st)])."""
    groups = []
    for c in cs:
        if groups and groups[-1][0] == c["name"] and c["t0"] - groups[-1][2] < 5_000_000 and c["tsg"] > groups[-1][3][-1][0]:
            g = groups[-1]
            groups[-1] = (g[0], g[1], c["t1"], g[3] + [(c["tsg"], c["st"])])
        else:
            groups.append((c["name"], c["t0"], c["t1"], [(c["tsg"], c["st"])]))
    return groups


def case(d: Path):
    files = sorted(d.glob("p[0-9].txt"))
    print(f"\n### {d.name}")
    ev = (d / "events.log").read_text().strip().replace("\n", ";") if (d / "events.log").exists() else ""
    print(f"- events: {ev}")
    for f in sorted(d.glob("rmctl-p*.log")):
        allocs = [l for l in f.read_text().split("\n") if " alloc " in l]
        print(f"- {f.stem}: {len(allocs)} TSGs")
        for name, t0, t1, sts in first_per_cmd(cmds(f)):
            print(f"  - {name}: ioctl took {(t1 - t0) / 1e3:.0f} µs, status {', '.join(f'tsg{t}={s}' for t, s in sts)}")
    for f in sorted(d.glob("check-p*.txt")):
        for line in f.read_text().split("\n"):
            if line.startswith(("calib", "verify")):
                print(f"- {f.stem}: {line}")
        ph = {p[1]: (int(p[2]), int(p[3])) for p in (l.split() for l in f.read_text().split("\n")) if p and p[0] == "phase"}
        for name, t0, _, _ in first_per_cmd(cmds(d / f"rmctl-p{f.stem[-1]}.log")):
            where = [k for k, (a, b) in ph.items() if a <= t0 <= b]
            print(f"  - {name} issued during phase: {where or 'none'}")
        for k, (a, b) in ph.items():
            print(f"  - phase {k} took {(b - a) / 1e9:.3f} s")
    if not files:
        return
    data, convs = [], []
    for f in files:
        run, on = ts22.load(f)
        conv, err = offset(f)
        data.append((run, on))
        convs.append(conv)
        print(f"- {f.stem}: clock mapping error ±{err / 1e3:.0f} µs, ran {(run[1] - run[0]) / 1e9:.2f} s")
    host = [[(c(s), c(e)) for s, e in on] for (run, on), c in zip(data, convs)]
    runs = [(c(r[0]), c(r[1])) for (r, _), c in zip(data, convs)]
    for i, f in enumerate(files):
        cs = first_per_cmd(cmds(d / f"rmctl-{f.stem}.log"))
        # pause: stop, or setting the time slice to 0 / 1; resume: cont, or setting the time slice back to a value other than 0 / 1
        stops = [c for c in cs if c[0] == "stop" or c[0] in ("ts 0", "ts 1")]
        conts = [c for c in cs if c[0] == "cont" or (c[0].startswith("ts ") and c[0] not in ("ts 0", "ts 1"))]
        offs_i = []  # intervals when this process is off the GPU (host clock)
        t = runs[i][0]
        for s, e in host[i]:
            if s > t:
                offs_i.append((t, s))
            t = max(t, e)
        if runs[i][1] > t + 1:
            offs_i.append((t, runs[i][1]))
        for k, (_, ts, tr, _) in enumerate(stops):
            cand = [(s, e) for s, e in offs_i if e - s > LONG and e > ts]
            if not cand:
                print(f"- {f.stem} stop #{k + 1}: no stall > 50 ms seen (pause had no effect?)")
                continue
            s, e = cand[0]
            line = f"- {f.stem} stop #{k + 1}: stalled {(e - s) / 1e6:.1f} ms; effect latency {(s - ts) / 1e3:.0f} µs (ioctl returned after {(tr - ts) / 1e3:.0f} µs)"
            if k < len(conts):
                tc = conts[k][1]
                line += f"; resume latency {(e - tc) / 1e3:.0f} µs"
            print(line)
            for j in range(len(files)):
                if j == i:
                    continue
                lo, hi = max(s, runs[j][0]), min(e, runs[j][1])
                if hi <= lo:
                    continue
                on = ts22.clip(host[j], lo, hi)
                gaps = [b - a for (_, a), (b, _) in zip(on, on[1:])]
                print(f"  - during the pause {files[j].stem} on the GPU {sum(b - a for a, b in on) / (hi - lo):.1%}, "
                      f"longest switch-out {max(gaps, default=0) / 1e3:.0f} µs")
        # time-slice change: this process's run lengths within 1 s before and after the command
        for name, ts, _, _ in cs:
            if not name.startswith("ts") or name in ("ts 0", "ts 1"):
                continue
            before = [e - s for s, e in host[i] if ts - 1e9 < s and e < ts]
            after = [e - s for s, e in host[i] if ts + 50e6 < s and e < ts + 1e9]
            print(f"- {f.stem} {name}: runs before (µs) {ts22.dist(before[1:])}; after {ts22.dist(after[:-1])}")
        for name, ts, _, _ in cs:
            if name != "preempt":
                continue
            seg = [(s, e) for s, e in host[i] if s <= ts <= e]
            if seg:
                print(f"- {f.stem} preempt: on the GPU when issued; its run ended {(seg[0][1] - ts) / 1e3:.0f} µs after issue")
            else:
                nxt = [s for s, _ in host[i] if s > ts]
                print(f"- {f.stem} preempt: off the GPU when issued; back on the GPU {(nxt[0] - ts) / 1e3 if nxt else float('nan'):.0f} µs later")
    h = d / "health.txt"
    print(f"- health check afterwards: {'passed' if h.exists() and h.read_text().startswith('clk') else 'missing'}")


if __name__ == "__main__":
    run = run_dir(sys.argv[1])
    print(f"## {run.name}")
    for d in sorted(p for p in run.iterdir() if p.is_dir() and list(p.glob("rmctl-p*.log"))):
        case(d)
