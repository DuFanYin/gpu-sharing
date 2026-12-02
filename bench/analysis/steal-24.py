#!/usr/bin/env python3
"""Analysis of the GPU steal-time sentinel (lib/sentinel.cu) and pickup latency (lib/pickup.cu).

Usage:
  python3 bench/analysis/steal-24.py <run ID or directory>-24-steal        microbenchmark: sentinel readings vs the true value from spin; sentinel cost; pickup latency
  python3 bench/analysis/steal-24.py <run ID or directory>-20-colocation-...  vLLM: sentinel readings for each engine in the measurement window

Sentinel (continuous mode): kernels back to back on one stream, each spinning on the GPU for WIN. Everything uses the GPU global timer, never the host clock.
- Stolen share = sum of time switched out inside kernels / sum of kernel spans (start to end).
- Coverage holes = share of time between two adjacent sentinel kernels (end of one to start of the next); switch-outs that happen in a hole are not measured.
- SM clock = sum of clock64 deltas / sum of kernel spans (we measured that clock64 keeps counting while switched out); iteration rate = spin-loop iterations per µs on the GPU (slower with more warps on the same SM).
Pickup latency: globaltimer at the start of a small kernel - the value of the GPU clock mirror at launch; only samples with a fresh mirror (this process on the GPU at launch) count.
"""

import importlib.util
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import run_dir  # noqa: E402

spec = importlib.util.spec_from_file_location("ts22", Path(__file__).with_name("timeslice-22.py"))
ts22 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts22)


def load_sentinel(f: Path):
    params, clk, ss = {}, None, []
    for line in f.read_text().split("\n"):
        p = line.split()
        if not p:
            continue
        if p[0] == "clk":
            g, a, b = map(int, p[1:4])
            clk = (a + b) // 2 - g  # host CLOCK_REALTIME - globaltimer, used only to align the measurement window roughly
        elif p[0] == "params":
            params = dict(zip(p[1::2], p[2::2]))
        elif p[0] == "s" and len(p) == 8:
            ss.append(tuple(map(int, p[1:])))  # launch (host), t0, t1, steal, maxgap, clk, iters (the rest are GPU)
    return params, clk, ss


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else float("nan")


def stats(ss):
    if len(ss) < 2:
        return None
    span = sum(s[2] - s[1] for s in ss)
    steal = sum(s[3] for s in ss)
    on = span - steal
    holes = sum(max(0, b[1] - a[2]) for a, b in zip(ss, ss[1:]))
    total = ss[-1][2] - ss[0][1]
    return dict(n=len(ss), steal=steal / span, holes=holes / total, maxgap=max(s[4] for s in ss) / 1e3,
                mhz=sum(s[5] for s in ss) / span * 1e3, rate=sum(s[6] for s in ss) / on * 1e3)


def fmt(s):
    if not s:
        return "no samples"
    return (f"n={s['n']} **stolen {s['steal']:.1%}**; coverage holes {s['holes']:.2%}; longest switch-out {s['maxgap']:.0f} µs; "
            f"SM {s['mhz']:.0f} MHz; iterations {s['rate']:.1f}/µs")


def spin_off(f: Path, lo, hi):
    """Share of GPU-clock time [lo, hi] during which spin is off the GPU; also its run interval."""
    run, on = ts22.load(f)
    if lo is None:
        return None, run
    on = ts22.clip(on, lo, hi)
    return 1 - sum(e - s for s, e in on) / (hi - lo), run


def pickup(f: Path):
    rows = [l.split() for l in f.read_text().split("\n") if l.startswith("p ")]
    fresh = [(int(r[3]) - int(r[1])) / 1e3 for r in rows if r[4] == "1"]
    rt = [int(r[5]) / 1e3 for r in rows]
    return (f"samples {len(rows)} (on the GPU at launch {len(fresh)}); **pickup latency µs p10 {q(fresh, .1):.1f} / p50 {q(fresh, .5):.1f} / "
            f"p90 {q(fresh, .9):.1f} / max {max(fresh, default=float('nan')):.1f}**; host round trip p50 {q(rt, .5):.1f}")


def micro(run: Path):
    print(f"## {run.name}")
    for d in sorted(p for p in run.iterdir() if p.is_dir() and (p / "procs.txt").exists()):
        procs = [x for x in (d / "procs.txt").read_text().split("\n") if x]
        print(f"\n### {d.name}:{'; '.join(procs)}")
        spins = {f.stem: f for f in d.glob("p[0-9].txt")}
        runs = {k: spin_off(f, None, None)[1] for k, f in spins.items()}
        lo = hi = None
        if runs:
            lo = max(r[0] for r in runs.values()) + 200_000_000  # drop 0.2 s at each end
            hi = min(r[1] for r in runs.values()) - 200_000_000
        for sf in sorted(d.glob("sentinel-p*-*.txt")):
            p = sf.name.split("-")[1]
            params, _, ss = load_sentinel(sf)
            if lo is not None:
                ss = [s for s in ss if lo <= s[1] and s[2] <= hi]
            line = f"- sentinel {p} (period {params.get('period_us')} µs, window {params.get('win_us')} µs): {fmt(stats(ss))}"
            if p in spins and lo is not None:
                line += f"; actually off the GPU {spin_off(spins[p], lo, hi)[0]:.1%}"
            print(line)
        for k, f in sorted(spins.items()):
            if lo is not None:
                print(f"- spin {k}: on the GPU {1 - spin_off(f, lo, hi)[0]:.1%}")
        for f in sorted(d.glob("pickup-p*.txt")):
            print(f"- {f.stem}:{pickup(f)}")


def vllm(run: Path):
    a20s = importlib.util.spec_from_file_location("a20", Path(__file__).with_name("analyze-20.py"))
    a20 = importlib.util.module_from_spec(a20s)
    a20s.loader.exec_module(a20)
    wins = {w: (t0 * 1e9, t1 * 1e9) for w, t0, t1 in a20.windows(run) if w != "all"}
    print(f"## {run.name}")
    for sf in sorted(run.glob("sentinel-e*-*.txt")):
        eng = sf.name.split("-")[1]
        _, clk, ss = load_sentinel(sf)
        if eng in wins and clk is not None:
            lo, hi = wins[eng]
            ss = [s for s in ss if lo <= s[1] + clk and s[2] + clk <= hi]
        print(f"- {eng}({sf.name}):{fmt(stats(ss))}")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        r = run_dir(a)
        (micro if "24-steal" in r.name else vllm)(r)
