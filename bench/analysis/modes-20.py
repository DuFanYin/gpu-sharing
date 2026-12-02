#!/usr/bin/env python3
"""20-colocation: comparison across three execution modes (graph = vLLM default, nog = only CUDA graphs removed, eager = --enforce-eager).

summarize-20.py compares only within one mode, against split in the same mode; here **split on the same machine in graph mode** is 1 for all modes, to show absolute throughput:
how much slower each engine runs alone once CUDA graphs are removed, and how much of that gap is left once they are co-located on the same GPU.

Usage: python3 bench/analysis/modes-20.py [runs root] [--since 20261105-133031]
"""

import argparse
import json
import sys
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import RUNS  # noqa: E402

NAME = re.compile(r"^(\d{8}-\d{6})-20-colocation-(\w+)-(split|shared|mps|mps50)(_eager|_nog)?-r(\d+)$")
MODES = [("", "graph"), ("_nog", "nog"), ("_eager", "eager")]
PLACES = ["split", "shared", "mps", "mps50"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="?", default=str(RUNS))
    ap.add_argument("--since", default="20261105-133031")
    args = ap.parse_args()
    res = defaultdict(list)  # (load, place, mode, eng, metric) -> [values]
    for run in sorted(Path(args.runs).iterdir()):
        m = NAME.match(run.name)
        if not m or m.group(1) < args.since:
            continue
        if not re.search(r"^exit: (0|143)\b", (run / "meta.txt").read_text(), re.M):
            continue
        _, load, place, sfx, _ = m.groups()
        for b in run.glob("bench-e[0-9].json"):
            r = json.load(open(b))
            for k in ("output_throughput", "median_tpot_ms", "median_ttft_ms"):
                res[(load, place, sfx or "", b.stem[-2:], k)].append(r[k])

    def v(load, place, mode, eng, k="output_throughput"):
        x = res.get((load, place, mode, eng, k))
        return mean(x) if x else None

    for load in ["light", "saturated", "mixed"]:
        if not any(k[0] == load for k in res):
            continue
        print(f"\n## {load} (throughput with graph-mode split = 1; TPOT p50 ms in parentheses; n = number of runs)")
        print("| placement | mode | n | e0 4B | e1 1.7B | sum of both | sum vs split in the same mode |")
        print("| --- | --- | --- | --- | --- | --- | --- |")
        base = {e: v(load, "split", "", e) for e in ("e0", "e1")}
        for place in PLACES:
            for sfx, label in MODES:
                vals = {e: v(load, place, sfx, e) for e in ("e0", "e1")}
                if None in vals.values() or None in base.values():
                    continue
                n = len(res[(load, place, sfx, "e0", "output_throughput")])
                rel = {e: vals[e] / base[e] for e in vals}
                own = {e: v(load, "split", sfx, e) for e in vals}
                own_sum = sum(vals[e] / own[e] for e in vals) if None not in own.values() else float("nan")
                cell = lambda e: f"{rel[e]:.2f}({v(load, place, sfx, e, 'median_tpot_ms'):.2f})"
                print(f"| {place} | {label} | {n} | {cell('e0')} | {cell('e1')} | {sum(rel.values()):.2f} | "
                      f"{'—' if place == 'split' else f'{own_sum:.2f}'} |")


if __name__ == "__main__":
    main()
