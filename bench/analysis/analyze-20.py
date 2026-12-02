#!/usr/bin/env python3
"""Results and GPU state of a 20-colocation run: in each measurement window, for each loaded GPU, the SM clock, power,
utilization and clock throttle reasons (share of time). Usage: python3 bench/analysis/analyze-20.py <run ID or directory> [...]

Windows come from marks.txt (solo: begin/end e<i>; split / shared: begin all -> end all).
gpu.csv has one row every 100 ms: timestamp, index, util.gpu, util.mem, clocks.sm, clocks.mem, power.draw,
clocks_event_reasons.active (NVML bitmask), temperature.
"""

import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from statistics import mean
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import run_dir  # noqa: E402

REASONS = {  # NVML clocks event reasons
    0x1: "idle",
    0x2: "app-clocks",
    0x4: "sw-power-cap",
    0x8: "hw-slowdown",
    0x10: "sync-boost",
    0x20: "sw-thermal",
    0x40: "hw-thermal",
    0x80: "hw-power-brake",
    0x100: "display",
}


def windows(run: Path) -> list[tuple[str, float, float]]:
    marks = [line.split(maxsplit=1) for line in open(run / "marks.txt")]
    marks = [(float(t), m.strip()) for t, m in marks]
    out, begins = [], {}
    for t, m in marks:
        kind, _, who = m.partition(" ")
        if kind == "begin":
            begins[who] = t
        elif kind == "end" and who in begins:
            out.append((who, begins[who], t))
        elif kind == "end" and "all" in begins:  # symmetric measurement: end e<i> closes this engine's window
            out.append((who, begins["all"], t))
    return out


def samples(run: Path):
    for r in csv.reader(open(run / "gpu.csv")):
        if len(r) < 9:
            continue
        try:
            ts = datetime.strptime(r[0].strip()[:23], "%Y/%m/%d %H:%M:%S.%f").timestamp()
            yield ts, int(r[1]), float(r[2]), float(r[4]), float(r[6]), int(r[7].strip(), 16), float(r[8])
        except ValueError:
            continue


def gpm(run: Path):
    path = run / "gpm.csv"
    if not path.exists():
        return []
    out = []
    for r in csv.DictReader(open(path)):
        try:
            out.append((float(r["ts"]), int(r["gpu"]), float(r["sm_util"] or 0), float(r["sm_occupancy"] or 0),
                        float(r["dram_bw_util"] or 0), float(r["tensor_util"] or 0)))
        except (KeyError, ValueError):
            continue
    return out


def main() -> None:
    for arg in sys.argv[1:]:
        run = run_dir(arg)
        rows = list(samples(run))
        prof = gpm(run)
        print(f"== {run.name}")
        for who, t0, t1 in windows(run):
            if who == "all":
                continue
            i = who.removeprefix("e")
            try:
                b = json.load(open(run / f"bench-{who}.json"))
                res = (f"{b['output_throughput']:.0f} tok/s · TPOT p50 {b['median_tpot_ms']:.2f} · "
                       f"TTFT p99 {b['p99_ttft_ms']:.0f} ms")
            except (OSError, KeyError):
                res = "no result"
            print(f"  {who} [{t1 - t0:5.1f} s] {res}")
            win = [s for s in rows if t0 <= s[0] <= t1]
            for g in sorted({s[1] for s in win}):
                gs = [s for s in win if s[1] == g]
                if mean(s[2] for s in gs) < 5:
                    continue
                reasons = {}
                for bit, name in REASONS.items():
                    frac = sum(1 for s in gs if s[5] & bit) / len(gs)
                    if frac >= 0.01:
                        reasons[name] = f"{frac:.0%}"
                print(f"     gpu{g}: util {mean(s[2] for s in gs):3.0f}% · SM {mean(s[3] for s in gs):5.0f} MHz "
                      f"(min {min(s[3] for s in gs):.0f}) · {mean(s[4] for s in gs):5.1f} W "
                      f"(max {max(s[4] for s in gs):.0f}) · {mean(s[6] for s in gs):.0f}°C · {reasons or '-'}")
                ps = [p for p in prof if p[1] == g and t0 <= p[0] <= t1]
                if ps:
                    print(f"            GPM: SM active {mean(p[2] for p in ps):4.1f}% · occupancy {mean(p[3] for p in ps):4.1f}% "
                          f"· DRAM BW {mean(p[4] for p in ps):4.1f}% · tensor {mean(p[5] for p in ps):4.1f}%")


if __name__ == "__main__":
    main()
