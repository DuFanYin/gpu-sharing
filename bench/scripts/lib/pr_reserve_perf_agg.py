"""Aggregates several pr-reserve-perf runs: python3 pr_reserve_perf_agg.py <config>=<run-dir>[,<run-dir>...]:<side> ...

Each argument is one set of repeats (same config, same side). Prints markdown: each set's 3 repeats per phase (every value), and per-request end-to-end latency (sorted).
"""

import json
import statistics
import sys


def load(d):
    return json.load(open(f"{d}/summary.json")), [json.loads(l) for l in open(f"{d}/requests.jsonl")]


def fmt(xs, nd=1):
    xs = [x for x in xs if x is not None]
    if not xs:
        return "-"
    m = statistics.mean(xs)
    return f"{m:.{nd}f} ({', '.join(f'{x:.{nd}f}' for x in xs)})"


groups = []
for arg in sys.argv[1:]:
    cfg, rest = arg.split("=", 1)
    dirs, side = rest.rsplit(":", 1)
    groups.append((cfg, side, dirs.split(",")))

print("| KV | side | phase | ok / failed | burst wall s | req/s | audio-s/s | e2e p50 s | e2e p99 s | admission held | Talker running max / median |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
per_req = []
for cfg, side, dirs in groups:
    runs = [load(d) for d in dirs]
    for phase in ("burst-A", "long", "burst-B"):
        rows = [next(r for r in s if r["phase"] == phase) for s, _ in runs]
        ok = sum(r["ok"] for r in rows)
        failed = sum(r["failed"] for r in rows)
        held = sum(r["held_log_lines"] > 0 for r in rows)
        t = [r.get("stage1", {}) for r in rows]
        rmax = "/".join(str(int(x["running_max"])) if x.get("running_max") is not None else "-" for x in t)
        rmed = "/".join(str(int(x["running_median_busy"])) if x.get("running_median_busy") is not None else "-" for x in t)
        print(f"| {cfg} | {side} | {phase} | {ok} / {failed} | {fmt([r['wall_s'] for r in rows])} | {fmt([r['req_per_s'] for r in rows], 3)} "
              f"| {fmt([r['audio_s_per_s'] for r in rows])} | {fmt([r['e2e_p50_s'] for r in rows])} | {fmt([r['e2e_p99_s'] for r in rows])} "
              f"| {held}/{len(rows)} runs | {rmax} / {rmed} |")
        for d, (_, reqs) in zip(dirs, runs):
            rs = sorted((r for r in reqs if r["phase"] == phase), key=lambda r: r["e2e_s"])
            okn = sum(r["ok"] for r in rs)
            per_req.append(f"{cfg} {side} {d.rstrip('/').split('/')[-1][:15]} {phase} ok {okn}/{len(rs)}, e2e s/audio s: "
                           + " ".join(f"{r['e2e_s']:.1f}/{r['audio_s']:.0f}" if r["ok"] else f"{r['e2e_s']:.1f}/FAIL" for r in rs))
print()
print("Per-request results:\n")
print("```")
print("\n".join(per_req))
print("```")
