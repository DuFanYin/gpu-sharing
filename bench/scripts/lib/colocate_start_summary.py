"""Summary for colocate-start.sh: timeline of each instance, the ledger of both sizing passes, final KV, actual memory and share.

Usage: colocate_start_summary.py <OUT> <total_MiB>
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

out, total_mib = Path(sys.argv[1]), float(sys.argv[2])
ANSI = re.compile(r"\x1b\[[0-9;]*m")
F = r"(-?[\d.]+)"
PAT = {
    "load_start": re.compile(r"Starting to load model"),
    "load_done": re.compile(rf"Model loading took {F} GiB memory and {F} seconds"),
    "profile": re.compile(rf"Available KV cache memory: {F} GiB"),
    "warm": re.compile(
        rf"Memory after warmup: {F} GiB free, {F} GiB committed to the KV cache, {F} GiB kept for transient "
        rf"activations \({F} GiB allocated at peak, {F} GiB of torch reservation growth\); (\d+) KV cache blocks "
        rf"\({F} GiB\) fit within the requested {F} GiB"
    ),
    "startup": re.compile(
        rf"Free memory on device \({F}/{F} GiB\) on startup\. Desired GPU memory utilization is \({F}, {F} GiB\)\. "
        rf"Actual usage is {F} GiB for consumed memory \(weights \+ non-torch\), {F} GiB for peak activation, and "
        rf"{F} GiB for CUDAGraph memory"
    ),
    "extended": re.compile(rf"Extended KV cache to (\d+) blocks \({F} GiB\)"),
    "kv_tokens": re.compile(r"GPU KV cache size: ([\d,]+) tokens"),
    "ready": re.compile(r"Application startup complete"),
    "other": re.compile(r"(Other processes (?:on \S+ changed their device memory usage by [-\d.]+ GiB|released [-\d.]+ GiB)[^;.]*)"),
    "error": re.compile(r"(\w*Error: .*|CUDA out of memory.*)"),
}


def ts(line):
    # docker logs -t prefix is UTC: 2026-11-19T03:12:01.123456789Z
    return datetime.fromisoformat(line[:26] + "+00:00").timestamp() if line[:4].isdigit() else None


events = {}
for line in (out / "events.txt").read_text().splitlines():
    t, *rest = line.split(" ", 1)
    events[rest[0] if rest else ""] = float(t)
t0 = events["t0"]

mem = {}
if (out / "mem.txt").exists():
    for line in (out / "mem.txt").read_text().splitlines():
        tag, name, mib = line.split()
        mem[(tag, name)] = float(mib)

rows = []
for spec in (out / "instances.txt").read_text().splitlines():
    name, model, util, at, port = spec.split()
    r = {"name": name, "model": model, "util": float(util), "start": at, "t": {}, "errors": []}
    logf = out / f"{name}.log"
    for raw in logf.read_text(errors="replace").splitlines() if logf.exists() else []:
        line = ANSI.sub("", raw)
        t = ts(line)
        for key, pat in PAT.items():
            m = pat.search(line)
            if not m:
                continue
            if key == "other":
                r.setdefault("other_procs", []).append(m.group(1)[:200])
                continue
            if key == "error":
                if len(r["errors"]) < 3 and m.group(1) not in r["errors"] and "Traceback" not in line:
                    r["errors"].append(m.group(1)[:220])
                continue
            if key not in r["t"] and t is not None:
                r["t"][key] = round(t - t0, 1)
            r.setdefault(key, [float(x.replace(",", "")) for x in m.groups()])
    r["launch"] = round(events.get(f"launch {name}", t0) - t0, 1)
    r["status"] = "ready" if f"ready {name}" in events else ("exit" if f"exit {name}" in events else "?")
    # vLLM's total memory (log "Free memory on device (x/total GiB)") is smaller than nvidia-smi's; shares use vLLM's value
    r["budget_gib"] = round(r["util"] * (r["startup"][1] if "startup" in r else total_mib / 1024), 2)
    if "warm" in r and "startup" in r:
        free, committed = r["warm"][0], r["warm"][1]
        r["non_kv_used_gib"] = round(r["startup"][0] - free - committed, 2)  # baseline formula of extensible KV
    r["proc_mib_ready"] = mem.get(("ready", name))
    r["proc_mib_woken"] = mem.get(("woken", name))
    rows.append(r)

(out / "summary.json").write_text(json.dumps({"rows": rows, "events": events, "total_mib": total_mib}, indent=1))

hdr = f"{'inst':<5}{'model':<16}{'util':>5}{'budget':>8}{'launch':>7}{'load':>7}{'prof':>7}{'warm':>7}{'ready':>7}  " \
      f"{'init_free':>9}{'consumed':>9}{'prof_kv':>8}{'non_kv':>8}{'final_kv':>9}{'proc_GiB':>9}  status"
print(hdr)
for r in rows:
    g = lambda k, i=0: (f"{r[k][i]:.2f}" if k in r else "-")  # noqa: E731
    tt = lambda k: (f"{r['t'][k]:.0f}" if k in r["t"] else "-")  # noqa: E731
    final = f"{r['extended'][1]:.2f}" if "extended" in r else (g("profile") if r["status"] == "ready" else "-")
    proc = f"{r['proc_mib_ready'] / 1024:.2f}" if r.get("proc_mib_ready") else "-"
    print(f"{r['name']:<5}{r['model'].split('/')[-1]:<16}{r['util']:>5.2f}{r['budget_gib']:>8.2f}{r['launch']:>7.0f}"
          f"{tt('load_done'):>7}{tt('profile'):>7}{tt('warm'):>7}{tt('ready'):>7}  "
          f"{g('startup'):>9}{g('startup', 4):>9}{g('profile'):>8}{r.get('non_kv_used_gib', '-')!s:>8}{final:>9}{proc:>9}  {r['status']}")
    for o in r.get("other_procs", [])[:2]:
        print(f"      ~ {o}")
    for e in r["errors"]:
        print(f"      ! {e}")
print("events:", ", ".join(f"{k} {v - t0:.1f}" for k, v in sorted(events.items(), key=lambda kv: kv[1]) if k != "t0"))
if any(r.get("proc_mib_woken") for r in rows):
    print("after wake (GiB):", ", ".join(f"{r['name']} {r['proc_mib_woken'] / 1024:.2f}" for r in rows if r.get("proc_mib_woken")))
dev = mem.get(("ready", "device"))
if dev:
    print(f"device used at ready: {dev / 1024:.2f} GiB of {total_mib / 1024:.2f}")
