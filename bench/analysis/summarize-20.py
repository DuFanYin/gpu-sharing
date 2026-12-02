#!/usr/bin/env python3
"""Summary of the 20-colocation matrix: aggregate repeats by load x placement x engine, giving the mean and [min, max];
the loss of co-location vs split on the same machine; the sum of retained throughput ratios of the two sides; mean whole-GPU GPM / clock in the co-location window.

Usage: python3 bench/analysis/summarize-20.py [--since YYYYmmdd-HHMMSS] [--since-arm shared=YYYYmmdd-HHMMSS ...] [runs root]
Only takes runs whose directory name looks like <time>-20-colocation-<load>-<placement>-r<n> and whose exit is 0 / 143 (143 = exit code of stop_samplers;
the measurement is complete, see the notes of those runs).
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import RUNS  # noqa: E402
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("a20", Path(__file__).parent / "analyze-20.py")
a20 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a20)

NAME = re.compile(r"^(\d{8}-\d{6})-20-colocation-(\w+)-((?:solo|split|shared|mps\d*|mpssm|ts\d|sl\d+x\d+)(?:_eager|_nog)?(?:_sen)?(?:_w\d+)?)-r(\d+)$")
METRICS = [("output_throughput", "tok/s", "{:.0f}"), ("median_ttft_ms", "TTFT p50", "{:.0f}"),
           ("p99_ttft_ms", "TTFT p99", "{:.0f}"), ("median_tpot_ms", "TPOT p50", "{:.2f}"),
           ("p99_tpot_ms", "TPOT p99", "{:.2f}"), ("p99_itl_ms", "ITL p99", "{:.1f}")]


# display order of placements; solo / split are baselines, every other placement is compared with split on the same machine in the same execution mode (suffix _eager / _nog / none)
BASE_ARMS = ["solo", "split", "shared", "ts1", "ts2", "ts3", "mps", "mps50", "mpssm",
             "sl1x1", "sl2x2", "sl4x4", "sl8x8", "sl16x16", "sl2x8", "sl8x2", "sl2x16", "sl16x2"]
ARMS = BASE_ARMS + [a + sfx for sfx in ("_nog", "_eager") for a in BASE_ARMS]


def split_of(arm: str) -> str:
    # split with the same execution mode (_eager / _nog) and the same power cap (_w<watts>); sentinel (_sen) runs are compared with split without a sentinel
    sfx = "".join(p for p in re.findall(r"_(?:eager|nog|w\d+)", arm))
    return "split" + sfx


def fmt(vals, f):
    if not vals:
        return "-"
    m = mean(vals)
    return f.format(m) if len(vals) == 1 else f"{f.format(m)} [{f.format(min(vals))}–{f.format(max(vals))}]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="?", default=str(RUNS))
    ap.add_argument("--since", default="20261104-143743", help="default start time (directory name prefix)")
    ap.add_argument("--since-arm", action="append", default=[], metavar="ARM=TIME",
                    help="override the start time per placement, e.g. shared=20261104-161700 (repeatable)")
    args = ap.parse_args()

    res = defaultdict(lambda: defaultdict(list))      # (load, arm, engine) -> metric -> [values]
    gpm = defaultdict(lambda: defaultdict(list))      # (load, arm, engine), same-GPU placements -> key -> [values]
    for run in sorted(Path(args.runs).iterdir()):
        m = NAME.match(run.name)
        if not m:
            continue
        since = dict(a.split("=", 1) for a in args.since_arm).get(m.group(3), args.since)
        if m.group(1) < since:
            continue
        meta = (run / "meta.txt").read_text()
        if not re.search(r"^exit: (0|143)\b", meta, re.M):
            continue
        _, load, arm, rep = m.groups()
        for b in run.glob("bench-e[0-9].json"):
            eng = b.stem.removeprefix("bench-")
            r = json.load(open(b))
            for key, _, _ in METRICS:
                res[(load, arm, eng)][key].append(r[key])
        if arm.split("_")[0] not in ("solo", "split"):
            rows, prof = list(a20.samples(run)), a20.gpm(run)
            for who, t0, t1 in a20.windows(run):
                if who == "all":
                    continue
                gs = [s for s in rows if s[1] == 0 and t0 <= s[0] <= t1]
                ps = [p for p in prof if p[1] == 0 and t0 <= p[0] <= t1]
                if gs:
                    gpm[(load, arm, who)]["SM MHz"].append(mean(s[3] for s in gs))
                    gpm[(load, arm, who)]["W"].append(mean(s[4] for s in gs))
                if ps:
                    gpm[(load, arm, who)]["SM active %"].append(mean(p[2] for p in ps))
                    gpm[(load, arm, who)]["occupancy %"].append(mean(p[3] for p in ps))
                    gpm[(load, arm, who)]["DRAM BW %"].append(mean(p[4] for p in ps))

    order = ["light", "saturated", "mixed", "pp", "dd"]
    loads = sorted({k[0] for k in res}, key=lambda x: order.index(x) if x in order else len(order))
    engines = sorted({k[2] for k in res})
    seen = {k[1] for k in res}
    arms = [a for a in ARMS if a in seen] + sorted(seen - set(ARMS))
    for load in loads:
        print(f"\n## {load}")
        print("| engine | placement | n | " + " | ".join(lbl for _, lbl, _ in METRICS) + " |")
        print("| --- | --- | --- | " + " | ".join("---" for _ in METRICS) + " |")
        for eng in engines:
            for arm in arms:
                d = res.get((load, arm, eng))
                if not d:
                    continue
                n = len(d["output_throughput"])
                print(f"| {eng} | {arm} | {n} | " + " | ".join(fmt(d[k], f) for k, _, f in METRICS) + " |")
        for arm in arms:
            if arm.split("_")[0] in ("solo", "split") and "_sen" not in arm:
                continue
            fracs = []
            for eng in engines:
                split, shared = res.get((load, split_of(arm), eng)), res.get((load, arm, eng))
                if split and shared:
                    s, c = mean(split["output_throughput"]), mean(shared["output_throughput"])
                    tp, tc = mean(split["median_tpot_ms"]), mean(shared["median_tpot_ms"])
                    t1, t2 = mean(split["median_ttft_ms"]), mean(shared["median_ttft_ms"])
                    fracs.append(c / s)
                    print(f"- {arm} {eng}: vs {split_of(arm)} throughput {c / s - 1:+.0%}, TPOT p50 ×{tc / tp:.2f}, TTFT p50 ×{t2 / t1:.2f}")
            if fracs:
                print(f"- {arm}: sum of retained throughput ratios of the two sides {sum(fracs):.2f}")
            for eng in engines:
                g = gpm.get((load, arm, eng))
                if g:
                    print(f"- {arm} window ({eng}): " + ", ".join(f"{k} {mean(v):.1f}" for k, v in g.items()))


if __name__ == "__main__":
    main()
